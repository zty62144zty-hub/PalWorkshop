"""JSON messages over local stdin/stdout. No HTTP listener, socket or account required."""
import base64
import json
import os
from pathlib import Path
import sys
import uuid

from . import __version__, catalog, codec, level
from .fields import fields, check, HOST, LEVEL, OPTIONS
from .storage import Storage, readfiles, signature


def unpack(files):
    raw = {}
    for name in (HOST,LEVEL,OPTIONS):
        if name in files:
            raw[name] = codec.decode(files[name])
            check(raw[name],name)
    if HOST not in raw:
        raise ValueError("未发现单机房主存档，已停用编辑")
    return raw


def call(store,req):
    op = req.get("op")
    if op=="list":
        return dict(worlds=store.worlds(),version=__version__,runtimeWarning=codec.runtime_warning())
    if op=="hotkeys":
        from .hotkeys import manage
        return manage(req)
    if op=="catalog":
        return dict(**catalog.CATALOG,add={c:[k for k in catalog.ITEMS if level.addable(k,c)] for c in ("bag","key")})
    if op=="icons":
        from . import icons
        result = {}
        ids = req["ids"]
        if type(ids)!=list or len(ids)>32:
            raise ValueError("图标请求过长")
        for k in ids:
            pal = req.get("pal")==True
            if k not in (catalog.PALS if pal else catalog.ITEMS):
                continue
            data = icons.get(k,pal)
            result[k] = "data:image/png;base64,"+base64.b64encode(data).decode() if data else None
        return result
    key = req["key"]
    if op=="rescue":
        return store.rescue_info(key)
    if op=="export":
        return {"folder":str(store.export(key,req["id"]))}
    if op=="restore":
        # Storage verifies all candidate files and the current revision under
        # the write guard. Live files may be missing or undecodable.
        if not req.get("signature") or not req.get("id"):
            raise ValueError("请先核对当前世界状态和备份版本")
        store.restore(key,req["id"],req["signature"])
        return {}
    folder = store.find(key)
    if op=="recover":
        store.recover(key)
        return {}
    files = readfiles(folder)
    sig = signature(files)
    if op=="read":
        raw = unpack(files)
        rows,_ = fields(raw)
        try:
            state = level.inspect(raw[LEVEL],raw[HOST])
        except (ValueError,KeyError,IndexError):
            state = dict(items=[],empty=[],pals=[],cloneSlots=0,warnings=["无法核对背包与帕鲁数据，已停用相关编辑。旧版世界请先在游戏中载入并保存退出。"])
        if OPTIONS not in raw:
            state["warnings"].append("此世界没有 WorldOption.sav。可在游戏里自定义世界设置并保存后重试。")
        return dict(**state,signature=sig,fields=rows,format=codec.describe(files[LEVEL]),
                    backups=store.history(key))
    if sig!=req.get("signature"):
        raise ValueError("存档已经变化，请重新读取后再试")
    if op=="backup":
        store.write(key,files,files,"手动备份")
        return store.history(key)
    if op not in ("preview","commit"):
        raise ValueError("无法识别的命令")
    raw = unpack(files)
    if not isinstance(req["fields"],dict) or not isinstance(req["changes"],dict):
        raise ValueError("无效的修改内容")
    _,patched = fields(raw,req["fields"])
    seed = uuid.uuid4().hex if op=="preview" else uuid.UUID(req["seed"]).hex
    if req["changes"]:
        patched[LEVEL] = level.apply(raw[LEVEL],raw[HOST],req["changes"],seed)
    updates = {}
    for name,data in patched.items():
        if data!=raw[name]:
            out = codec.encode(data,files[name])
            if codec.decode(out)!=data:
                raise ValueError("重新封装后校验失败")
            updates[name] = out
    if not updates:
        raise ValueError("没有可写入的改动")
    digest = signature(files|updates)
    if op=="preview":
        return dict(digest=digest,seed=seed,files=[dict(name="房主.sav" if n==HOST else n,
                                                before=len(files[n]),after=len(v)) for n,v in updates.items()])
    if digest!=req.get("digest"):
        raise ValueError("预览已过期，请重新预览")
    store.write(key,files,updates,"修改前")
    return {}


def main():
    local = Path(os.environ["LOCALAPPDATA"])
    store = Storage(local/"Pal/Saved/SaveGames",local/"PalWorkshop/Backups")
    for line in sys.stdin.buffer:
        rid = None
        try:
            req=json.loads(line)
            rid=req.get("rid")
            result={"rid":rid,"value":call(store,req)}
        except (ValueError,RuntimeError) as e:
            result={"rid":rid,"error":str(e)[:240]}
        except PermissionError:
            result={"rid":rid,"error":"无法访问文件，请检查权限和文件占用。"}
        except OSError as e:
            result={"rid":rid,"error":"磁盘操作失败，请检查可用空间或存档路径。错误码 "+str(e.errno)}
        except Exception as e:
            result={"rid":rid,"error":"操作中断，请重新扫描。错误类型 "+type(e).__name__}
        sys.stdout.buffer.write(json.dumps(result,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode()+b"\n")
        sys.stdout.buffer.flush()

if __name__=="__main__":
    main()
