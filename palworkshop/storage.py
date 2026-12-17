"""Local Steam worlds. All paths for writes are derived from a freshly enumerated world."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import uuid

from . import codec
from .fields import META, HOST, LEVEL, OPTIONS, check, metadata
from ._replace import IncompleteExchange, native, safe, optional, staged, conditional

ACTIVE = (LEVEL, HOST, OPTIONS, META)
LIMIT = 512*1024**2


def closed():
    import winreg
    # Cloud sync must be checked by the user in Steam.
    result = subprocess.run([str(Path(os.environ["SystemRoot"])/"System32/tasklist.exe"),"/FO","CSV","/NH"],
                            check=True, capture_output=True, timeout=15, creationflags=0x08000000)
    text = result.stdout.lower()
    if b".exe" not in text:
        raise ValueError("无法确认游戏是否已退出")
    # Match full executable names, not server management apps.
    if re.search(rb'^"(?:palworld|palserver|(?:pal|palserver)-win(?:64|gdk)'
                 rb'(?:-(?:shipping|test|development))?(?:-cmd)?)\.exe",',text,re.M):
        raise ValueError("请完全退出幻兽帕鲁，等待 Steam 同步完成后再操作")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Valve\Steam\Apps\1623730") as key:
            if winreg.QueryValueEx(key,"Running")[0]:
                raise ValueError("Steam 仍显示游戏运行中，请稍候再试")
    except FileNotFoundError:
        pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def signature(files):
    return sha(json.dumps({name:sha(data) for name,data in files.items()},sort_keys=True).encode())


def readfiles(folder,*,partial=False):
    folder = safe(folder)
    safe(folder/"Players")
    out = {}
    for rel in ACTIVE:
        path = safe(folder/rel)
        if path.is_file():
            if path.stat().st_size > LIMIT:
                raise ValueError("文件过大，已停止操作")
            out[rel] = path.read_bytes()
    if not partial and LEVEL not in out:
        raise ValueError("找不到 Level.sav")
    return out


def atomic_write(path,data):
    path = safe(path)
    with staged(path,data) as temp:
        os.replace(temp,path)


def stamp(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def _key(value):
    if not isinstance(value,str) or not re.fullmatch("[a-f0-9]{24}",value):
        raise ValueError("无效的世界编号")
    return value


def _token(value):
    if not isinstance(value,str) or not re.fullmatch("[0-9a-f]{32}",value):
        raise ValueError("无效的备份编号")
    return value


def _validate(files):
    if not {LEVEL,HOST}.issubset(files):
        raise ValueError("备份缺少世界或房主文件，仅可导出")
    for rel,data in files.items():
        check(codec.decode(data),rel)


def _export_only(files):
    try:
        _validate(files)
        return False
    except (ValueError,RuntimeError,OSError):
        return True


def _metadata(src):
    try:
        if safe(src).stat().st_size < 8*1024*1024:
            return metadata(codec.decode(src.read_bytes()))
    except (OSError,ValueError,RuntimeError):
        pass
    return {}


def _copy_files(folder,files):
    if not set(files).issubset(ACTIVE):
        raise ValueError("无法识别备份中的文件")
    folder = safe(folder)
    folder.mkdir(parents=True)
    for name,data in files.items():
        safe((folder/name).parent).mkdir(exist_ok=True)
        atomic_write(folder/name,data)
    if readfiles(folder,partial=True)!=files:
        raise ValueError("备份校验失败，未写入游戏")


@contextmanager
def _exclusive(base):
    """Serialize cooperating writers. Closing the handle also releases a crash lock."""
    base.mkdir(parents=True,exist_ok=True)
    with safe(base/"writer.lock").open("a+b") as fp:
        try:
            if os.name=="nt":
                import msvcrt
                fp.seek(0)
                msvcrt.locking(fp.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("另一个进程正在写入此世界，请稍后再试") from exc
        yield


class Storage:
    def __init__(self, saves, backups, guard=closed):
        self.root = native(Path(saves))
        self.backups = native(Path(backups))
        self.guard = guard

    def _base(self,key):
        safe(self.backups.parent)
        return safe(safe(self.backups)/_key(key))

    def folders(self):
        if not safe(self.root).is_dir():
            return
        for account in self.root.iterdir():
            if not re.fullmatch("[0-9]{1,20}",account.name) or not safe(account).is_dir():
                continue
            for world in native(account).iterdir():
                if not re.fullmatch("[a-fA-F0-9]{32}",world.name) or not safe(world).is_dir():
                    continue
                key = sha((account.name+"/"+world.name.upper()).encode())[:24]
                if safe(world/LEVEL).is_file() or self._base(key).is_dir():
                    yield key,native(world)

    def worlds(self):
        result = []
        seen = set()
        for key,folder in self.folders():
            seen.add(key)
            host = safe(folder/"Players").is_dir() and safe(folder/HOST).is_file()
            level = safe(folder/LEVEL)
            modified = level if level.is_file() else folder
            row = dict(key=key,name="世界 · "+folder.name[-6:],suffix=folder.name[-6:],
                       modified=stamp(modified.stat().st_mtime),host=host,archived=False,
                       missing=not host or not level.is_file())
            row.update(_metadata(folder/META))
            row["pending"] = safe(self._base(key)/"pending.json").is_file()
            result.append(row)
        # A previously backed-up world may no longer be on disk. Do not use
        # backup metadata to fabricate a path in the live Steam directory.
        if safe(self.backups).is_dir():
            for base in self.backups.iterdir():
                key = base.name
                if key in seen or not re.fullmatch("[0-9a-f]{24}",key):
                    continue
                history = self.history(key)
                if history:
                    item = history[0]
                    row = dict(key=key,name="已归档世界 · "+key[-6:],suffix=key[-6:],
                               modified=item["date"],host=False,archived=True,
                               missing=True,pending=safe(base/"pending.json").is_file())
                    row.update(_metadata(safe(base/item["id"])/META))
                    result.append(row)
        return sorted(result,key=lambda r:r["modified"],reverse=True)

    def find(self,key):
        _key(key)
        for token,folder in self.folders():
            if key == token:
                return folder
        raise ValueError("找不到这个世界，请重新扫描")

    def history(self,key):
        base = self._base(key)
        if not base.is_dir():
            return []
        out = []
        for folder in base.iterdir():
            if not re.fullmatch("[a-f0-9]{32}",folder.name):
                continue
            try:
                manifest = safe(safe(folder)/"info.json")
                data = json.loads(manifest.read_text("utf-8"))
                if (data["key"]!=key or not isinstance(data["date"],str)
                        or not isinstance(data["reason"],str) or type(data["size"]) is not int):
                    continue
                out.append((manifest.stat().st_mtime_ns,
                            dict(id=folder.name,date=data["date"],reason=data["reason"],
                                 size=data["size"],exportOnly=bool(data.get("exportOnly")))))
            except (OSError,ValueError,KeyError,TypeError):
                continue
        return [row for _,row in sorted(out,key=lambda x:(x[1]["date"],x[0]),reverse=True)]

    def rescue_info(self,key):
        """The recovery UI must work without decoding the live save."""
        history = self.history(key)
        info = dict(signature=None,backups=history,canRestore=False,hasFiles=False,
                    missing=True,archived=False,pending=safe(self._base(key)/"pending.json").is_file())
        try:
            folder = self.find(key)
        except ValueError:
            if not history:
                raise
            return dict(info,archived=True)
        try:
            files = readfiles(folder,partial=True)
        except (OSError,ValueError):
            return info
        return dict(info,signature=signature(files),canRestore=True,hasFiles=bool(files),
                    missing=not {LEVEL,HOST}.issubset(files))

    def snapshot(self,key,files,reason,*,export_only=False):
        token = uuid.uuid4().hex
        folder = self._base(key)/token
        _copy_files(folder,files)
        info = dict(key=key,date=stamp(time.time()),size=sum(map(len,files.values())),
                    reason=reason,signature=signature(files),exportOnly=export_only)
        atomic_write(folder/"info.json",json.dumps(info).encode())
        return token

    def load(self,key,token):
        folder = safe(self._base(key)/_token(token))
        info = json.loads(safe(folder/"info.json").read_text("utf-8"))
        result = readfiles(folder,partial=True)
        if not isinstance(info,dict) or info.get("key")!=key or info.get("signature")!=signature(result):
            raise ValueError("备份校验失败，未恢复")
        return result

    def export(self,key,token):
        files = self.load(key,token)
        if not files:
            raise ValueError("此快照没有可导出的文件")
        base = safe(self.backups.parent/"Rescue")
        name = f"{key[-6:]}-{token[:8]}-{uuid.uuid4().hex[:8]}"
        folder = base/name
        _copy_files(folder,files)
        return str(folder.resolve())

    def restore(self,key,token,expected_signature):
        candidate = self.load(key,token)
        _validate(candidate)
        folder = self.find(key)
        now = readfiles(folder,partial=True)
        if signature(now)!=expected_signature:
            raise ValueError("存档已经变化，请重新读取后再试")
        updates = {rel:v for rel,v in candidate.items() if now.get(rel)!=v}
        # An explicit restore can supersede a stale journal. Preserve both
        # the journal and the current files before doing anything to the world.
        previous_log = optional(self._base(key)/"pending.json")
        if not updates and previous_log is None:
            raise ValueError("当前存档与这份备份相同")
        return self._write(key,now,updates,"恢复前",previous_log=previous_log,partial=True)

    def write(self,key,previous,updates,reason,recover=False):
        if not updates or not set(updates).issubset(previous):
            raise ValueError("没有可写入的改动，或存档文件集合已变化")
        if recover:
            return self.recover(key)
        return self._write(key,previous,updates,reason)

    def _write(self,key,previous,updates,reason,*,previous_log=None,partial=False,recovery=False):
        if not set(previous).union(updates).issubset(ACTIVE):
            raise ValueError("无效的存档文件名")
        folder = self.find(key)
        base = self._base(key)
        log = safe(base/"pending.json")
        self.guard()
        with _exclusive(base):
            if optional(log)!=previous_log:
                raise ValueError("上次写入中断，请先恢复")
            if readfiles(folder,partial=partial)!=previous:
                raise ValueError("存档已被其他程序改动，请重新加载")
            backup = self.snapshot(key,previous,reason,export_only=partial and _export_only(previous))
            if reason=="手动备份":
                return backup
            snapshot = base/backup
            if previous_log is not None:
                atomic_write(snapshot/"prior-journal.json",previous_log)
            self.guard()
            if readfiles(folder,partial=partial)!=previous or optional(log)!=previous_log:
                raise ValueError("备份期间存档发生变化，已停止写入")
            archive = snapshot/"Conflicts"
            if not recovery:
                marker = dict(backup=backup,updated={k:sha(v) for k,v in updates.items()})
                atomic_write(log,json.dumps(marker).encode())
            expected = previous.copy()
            replaced = []
            try:
                for rel,data in updates.items():
                    target = folder/rel
                    if rel==HOST:
                        safe(target.parent).mkdir(exist_ok=True)
                    conditional(target,data,previous.get(rel),archive)
                    replaced.append(rel)
                    if data is None:
                        expected.pop(rel,None)
                    else:
                        expected[rel] = data
                if readfiles(folder,partial=partial)!=expected:
                    raise ValueError("写入期间其他文件发生变化，已停止操作")
                log.unlink()
            except Exception as error:
                # Roll back our completed writes only. An unrelated file may
                # have changed externally. That alone must not strand a journal.
                failed = isinstance(error,IncompleteExchange)
                rollback = previous.copy()
                if failed:
                    # The OS may have swapped the file even if readback
                    # failed. Prefer the actual displaced revision if readable.
                    replaced.append(rel)
                    try:
                        captured = optional(error.parked)
                        if captured is not None:
                            rollback[rel] = captured
                    except (OSError,ValueError):
                        pass
                for rel in reversed(replaced):
                    target = folder/rel
                    try:
                        if optional(target)==updates[rel]:
                            conditional(target,rollback.get(rel),updates[rel],archive)
                    except (OSError,ValueError):
                        failed = True
                if failed:
                    raise ValueError("回滚受到干扰，已保留恢复记录，请从备份恢复")
                if not recovery:
                    if previous_log is None:
                        log.unlink(missing_ok=True)
                    else:
                        atomic_write(log,previous_log)
                raise
            return backup

    def recover(self,key):
        folder = self.find(key)
        previous_log = safe(self._base(key)/"pending.json").read_bytes()
        log = json.loads(previous_log)
        before = self.load(key,log["backup"])
        # The process can terminate between swapping files and checking the
        # displaced bytes. An unknown revision must never be auto-discarded.
        sidecars = safe(self._base(key)/log["backup"]/"Conflicts")
        if sidecars.is_dir():
            for parked in sidecars.iterdir():
                name = parked.name.partition("-")[2]
                rel = next((k for k in before if Path(k).name==name or (k==HOST and name=="Host.sav")),None)
                if rel is None or optional(parked)!=before[rel]:
                    raise ValueError("中断时检测到其他版本，请先核对备份目录的 Conflicts 文件")
        now = readfiles(folder,partial=True)
        updates = {}
        for rel in set(now)|set(before):
            if now.get(rel)==before.get(rel):
                continue
            if rel not in now or sha(now[rel])!=log["updated"].get(rel):
                raise ValueError("中断后存档发生了其他变化，请导出核对或明确选择备份恢复")
            updates[rel] = before.get(rel)
        return self._write(key,now,updates,"中断恢复前",recovery=True,partial=True,previous_log=previous_log)
