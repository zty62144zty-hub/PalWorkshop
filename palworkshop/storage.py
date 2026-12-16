"""Local Steam worlds. All paths for writes are derived from a freshly enumerated world."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

from . import codec
from .fields import META, HOST, LEVEL, OPTIONS, metadata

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
    if re.search(rb'"(?:palworld|pal-win(?:64|gdk)[^"]*|palserver[^"]*)\.exe"',text):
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


def safe(p):
    if p.is_symlink() or p.is_junction():
        raise ValueError("出于存档安全考虑，已跳过链接目录或文件")
    return p


def readfiles(folder):
    safe(folder)
    safe(folder/"Players")
    out = {}
    for rel in ACTIVE:
        path = safe(folder/rel)
        if path.is_file():
            if path.stat().st_size > LIMIT:
                raise ValueError("文件过大，已停止操作")
            out[rel] = path.read_bytes()
    if LEVEL not in out:
        raise ValueError("找不到 Level.sav")
    return out


def atomic_write(path,data):
    safe(path)
    fd,name = tempfile.mkstemp(prefix=".pw-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)


def stamp(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


class Storage:
    def __init__(self, saves, backups, guard=closed):
        self.root = Path(saves)
        self.backups = Path(backups)
        self.guard = guard

    def folders(self):
        if not safe(self.root).is_dir():
            return
        for account in self.root.iterdir():
            if not re.fullmatch("[0-9]{1,20}",account.name) or not safe(account).is_dir():
                continue
            for world in account.iterdir():
                if re.fullmatch("[a-fA-F0-9]{32}",world.name) and safe(world).is_dir() and safe(world/LEVEL).is_file():
                    yield sha((account.name+"/"+world.name.upper()).encode())[:24],world

    def worlds(self):
        result = []
        for key,folder in self.folders():
            row = dict(key=key,name="世界 · "+folder.name[-6:],suffix=folder.name[-6:],
                       modified=stamp((folder/LEVEL).stat().st_mtime),host=safe(folder/"Players").is_dir() and safe(folder/HOST).is_file())
            try:
                src = safe(folder/META)
                if src.stat().st_size < 8*1024*1024:
                    row.update(metadata(codec.decode(src.read_bytes())))
            except (OSError,ValueError,RuntimeError):
                pass
            row["pending"] = (self.backups/key/"pending.json").is_file()
            result.append(row)
        return sorted(result,key=lambda r:r["modified"],reverse=True)

    def find(self,key):
        for token,folder in self.folders():
            if key == token:
                return folder
        raise ValueError("找不到这个世界，请重新扫描")

    def history(self,key):
        base = safe(safe(self.backups)/key)
        if not base.is_dir():
            return []
        out = []
        for p in base.glob("*/info.json"):
            if re.fullmatch("[a-f0-9]{32}",p.parent.name):
                try:
                    safe(p.parent)
                    data = json.loads(safe(p).read_text("utf-8"))
                    out.append(dict(id=p.parent.name,date=data["date"],reason=data["reason"],size=data["size"]))
                except (OSError,ValueError,KeyError,TypeError):
                    continue
        return sorted(out,key=lambda x:x["date"],reverse=True)

    def snapshot(self,key,files,reason):
        base = safe(safe(self.backups)/key)
        token = uuid.uuid4().hex
        folder = base/token
        folder.mkdir(parents=True)
        for name,data in files.items():
            (folder/name).parent.mkdir(exist_ok=True)
            atomic_write(folder/name,data)
        if readfiles(folder)!=files:
            raise ValueError("备份校验失败，未写入游戏")
        info = dict(key=key,date=stamp(time.time()),size=sum(map(len,files.values())),
                    reason=reason,signature=signature(files))
        atomic_write(folder/"info.json",json.dumps(info).encode())
        return token

    def load(self,key,token):
        if not isinstance(token,str) or not re.fullmatch("[0-9a-f]{32}",token):
            raise ValueError("无效的备份编号")
        folder = safe(safe(safe(self.backups)/key)/token)
        info = json.loads(safe(folder/"info.json").read_text("utf-8"))
        result = readfiles(folder)
        if info.get("key")!=key or info.get("signature")!=signature(result):
            raise ValueError("备份校验失败，未恢复")
        return result

    def write(self,key,previous,updates,reason,recover=False):
        folder = self.find(key)
        log = safe(safe(safe(self.backups)/key)/"pending.json")
        if log.exists() and not recover:
            raise ValueError("上次写入中断，请先恢复")
        if not updates or not set(updates).issubset(previous):
            raise ValueError("没有可写入的改动，或存档文件集合已变化")
        self.guard()
        if readfiles(folder)!=previous:
            raise ValueError("存档已被其他程序改动，请重新加载")
        backup = self.snapshot(key,previous,reason)
        if reason=="手动备份":
            return backup
        self.guard()
        if readfiles(folder)!=previous:
            raise ValueError("备份期间存档发生变化，已停止写入")
        if not recover:
            atomic_write(log,json.dumps(dict(backup=backup,updated={k:sha(v) for k,v in updates.items()})).encode())
        replaced = []
        try:
            for rel,data in updates.items():
                if safe(folder/rel).read_bytes()!=previous[rel]:
                    raise ValueError("存档已变化")
                atomic_write(folder/rel,data)
                replaced.append(rel)
            if readfiles(folder)!=(previous|updates):
                raise ValueError("磁盘回读校验失败")
            log.unlink()
        except Exception:
            for rel in reversed(replaced):
                if safe(folder/rel).read_bytes()!=updates[rel]:
                    raise ValueError("检测到写入冲突，请保留备份并检查存档")
                atomic_write(folder/rel,previous[rel])
            if not recover and readfiles(folder)==previous:
                log.unlink(missing_ok=True)
            raise
        return backup

    def recover(self,key):
        folder = self.find(key)
        log = json.loads(safe(safe(safe(self.backups)/key)/"pending.json").read_text("utf-8"))
        before = self.load(key,log["backup"])
        now = readfiles(folder)
        if set(before)!=set(now) or any(v!=before[k] and sha(v)!=log["updated"].get(k) for k,v in now.items()):
            raise ValueError("中断后存档发生了其他变化，请从备份目录手动核对")
        self.write(key,now,before,"中断恢复前",True)
