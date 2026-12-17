"""Install only the bundled, opt-in Lua mod for an existing local UE4SS loader."""
import hashlib
import os
from pathlib import Path
import re
import tempfile

from . import icons
from ._replace import safe, optional, conditional
from .storage import closed

PACKAGE = "PalWorkshopSolo"
DEFAULT = ["F5", "F6", "F7", "F8"]
SPEEDS = ["1.25", "1.50", "1.75", "2.00"]
LUA = Path(__file__).resolve().parents[1] / "official-mod" / PACKAGE / "Scripts" / "main.lua"
LOCATIONS = ("Mods/NativeMods/UE4SS", "Pal/Binaries/Win64/ue4ss", "Pal/Binaries/Win64")


def script(keys, speed):
    if (type(keys) is not list or len(keys) != 4 or speed not in SPEEDS
            or not all(type(key) is str and re.fullmatch(r"F(?:[1-9]|1[0-2])", key) for key in keys)
            or len(set(keys)) != 4):
        raise ValueError("请选择四个不同的功能键和可用的步行倍率")
    source = LUA.read_text("utf-8").splitlines()
    source[1] = "local binding = { " + ", ".join(f'{k}="{v}"' for k, v in zip(DEFAULT, keys)) + " }"
    source[2] = "local walk = " + speed
    return ("\n".join(source) + "\n").encode("utf-8")


def _location():
    pak = icons.find_pak()
    if not pak:
        return None
    root = safe(pak.parents[3])
    if not safe(root / "Palworld.exe").is_file():
        return None
    found = []
    for relative in LOCATIONS:
        path = root
        for part in relative.split("/"):
            path = safe(path / part)
        mods = safe(path / "Mods")
        if safe(path / "UE4SS.dll").is_file() and mods.is_dir():
            found.append(mods)
    if len(found) > 1:
        raise ValueError("找到多个 UE4SS 加载器，请只保留一套后再试")
    return found[0] if found else None


def _inspect(mods):
    state = dict(ready=mods is not None, installed=False, keys=DEFAULT, speed="1.50", fingerprint="")
    if not mods:
        return state
    target = safe(mods / PACKAGE)
    state["target"] = str(target)
    if not target.exists():
        return state
    scripts = safe(target / "Scripts")
    path = safe(scripts / "main.lua")
    error = "热键目录包含其他版本或手动修改，工坊不会覆盖。请先检查 " + str(target)
    marker = safe(target / "enabled.txt")
    if (not target.is_dir() or not scripts.is_dir() or not path.is_file() or not marker.is_file()
            or {p.name for p in target.iterdir()} != {"Scripts", "enabled.txt"}
            or {p.name for p in scripts.iterdir()} != {"main.lua"}
            or path.stat().st_size > 65536 or marker.stat().st_size):
        raise ValueError(error)
    content = path.read_bytes()
    try:
        lines = content.decode("utf-8").splitlines()
        keys = re.findall(r'="(F\d+)"', lines[1])
        speed = lines[2].removeprefix("local walk = ")
        if script(keys, speed) != content:
            raise ValueError()
    except (ValueError, IndexError):
        raise ValueError(error) from None
    state.update(installed=True, keys=keys, speed=speed, fingerprint=hashlib.sha256(content).hexdigest())
    return state


def manage(req):
    action = req.get("action", "status")
    mods = _location()
    state = _inspect(mods)
    if action == "status":
        return state
    if action not in ("install", "remove") or not mods:
        raise ValueError("请先在本机启用兼容的 UE4SS 4 加载器，并重启工坊")
    closed()
    if state["fingerprint"] != req.get("fingerprint") or state["target"] != req.get("target"):
        raise ValueError("热键安装状态已变化，请重新打开单机热键面板")
    target = safe(mods / PACKAGE)
    before = script(state["keys"], state["speed"]) if state["installed"] else None
    if action == "remove":
        if before is None:
            raise ValueError("扩展尚未安装")
        # Park the whole directory, validate it again, then remove only our two files.
        with tempfile.TemporaryDirectory(dir=mods.parent, prefix=".pw-hot-",
                                         delete=False) as tmp:
            archive = Path(tmp)
            parked = archive / PACKAGE
            os.rename(target, parked)
            try:
                if _inspect(archive)["fingerprint"] != state["fingerprint"]:
                    raise ValueError("扩展内容已更改")
            except Exception:
                os.rename(parked, target)
                raise
            try:
                (parked / "enabled.txt").unlink()
                (parked / "Scripts/main.lua").unlink()
                (parked / "Scripts").rmdir()
                parked.rmdir()
                archive.rmdir()
            except OSError as error:
                if parked.is_dir():
                    try:
                        (parked / "Scripts").mkdir(exist_ok=True)
                        if not (parked / "Scripts/main.lua").exists():
                            with (parked / "Scripts/main.lua").open("xb") as stream:
                                stream.write(before)
                        (parked / "enabled.txt").touch(exist_ok=True)
                        os.rename(parked, target)
                    except OSError:
                        raise ValueError("扩展移除被中断，请检查 " + str(parked)) from error
                raise ValueError("扩展移除被中断，请关闭占用文件的程序并重新检测") from error
    else:
        output = script(req.get("keys"), req.get("speed"))
        if before is None:
            with tempfile.TemporaryDirectory(dir=mods.parent, prefix=".pw-hot-") as tmp:
                stage = Path(tmp) / PACKAGE
                (stage / "Scripts").mkdir(parents=True)
                (stage / "Scripts/main.lua").write_bytes(output)
                (stage / "enabled.txt").touch()
                if target.exists():
                    raise ValueError("扩展目录已存在")
                os.rename(stage, target)
        elif before != output:
            conditional(target / "Scripts/main.lua", output, before, mods.parent / "PalWorkshopConflicts")
        if optional(target / "Scripts/main.lua") != output:
            raise ValueError("未能核对已写入的热键脚本")
    return _inspect(mods)
