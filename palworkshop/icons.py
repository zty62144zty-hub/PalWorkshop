"""Resolve catalogue IDs to PNGs from a local, unencrypted Steam install.

paths.json contains resource names only. No original images are distributed.
Only the requested .uexp and optional .ubulk entries are decoded, in memory.
"""

from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import threading
import zlib


_PAK = Path("Pal/Content/Paks/Pal-Windows.pak")
_INIT = threading.Lock()


def _steam_roots():
    if os.name != "nt":
        return
    import ctypes
    import winreg

    for branch, key, field in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(branch, key) as handle:
                yield Path(winreg.QueryValueEx(handle, field)[0])
        except OSError:
            pass
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(var):
            yield Path(os.environ[var]) / "Steam"
    for disk in os.listdrives():
        if ctypes.windll.kernel32.GetDriveTypeW(disk) == 3:  # fixed drive
            yield Path(disk) / "SteamLibrary"
            yield Path(disk) / "Steam"


def _candidates():
    if os.environ.get("PALWORLD_DIR"):
        yield Path(os.environ["PALWORLD_DIR"]) / _PAK
    for root in dict.fromkeys(_steam_roots()):
        yield root / "steamapps/common/Palworld" / _PAK
        vdf = root / "steamapps/libraryfolders.vdf"
        try:
            text = vdf.read_text("utf-8-sig")
        except (OSError, UnicodeError):
            continue
        for value in re.findall(r'"path"\s*"([^"]+)"', text, re.I):
            library = Path(value.replace("\\\\", "\\"))
            if library.is_absolute():
                yield library / "steamapps/common/Palworld" / _PAK


@lru_cache(maxsize=1)
def find_pak() -> Path | None:
    """Find the base game archive once per process, ignoring mod archives."""
    return next((path for path in _candidates() if path.is_file()), None)


@lru_cache(maxsize=1)
def _paths():
    obj = json.loads(Path(__file__).with_name("paths.json").read_text("utf-8"))
    return {key: {name.casefold(): path for name, path in table.items()}
            for key, table in obj.items()}


def _require(ok):
    if not ok:
        raise ValueError("不支持的游戏资源格式或校验失败")


def _read(fp, offset, size, digest=None):
    _require(offset >= 0 and 0 < size <= 128 * 1024 * 1024)
    fp.seek(offset)
    data = fp.read(size)
    _require(len(data) == size and (digest is None or hashlib.sha1(data).digest() == digest))
    return data


class _Cursor:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, fmt):
        result = struct.unpack_from("<" + fmt, self.data, self.pos)
        self.pos += struct.calcsize("<" + fmt)
        return result

    def count(self):
        n, = self.take("i")
        _require(0 <= n <= 2_000_000)
        return n

    def name(self):
        n, = self.take("i")
        size = n if n > 0 else -2 * n
        start = self.pos
        self.pos += size
        _require(size <= 8192 and self.pos <= len(self.data))
        if n < 0:
            return self.data[start:self.pos - 2].decode("utf-16le")
        return self.data[start:self.pos - 1].decode("utf-8") if n else ""


@lru_cache(maxsize=1)
def _index(pak, stamp):
    """Pak v11. Keep only offsets for known icons, never extract paths to disk."""
    targets = {path + ext for table in _paths().values() for path in table.values()
               for ext in (".uexp", ".ubulk")}
    with pak.open("rb") as fp:
        footer = _read(fp, stamp[0] - 221, 221)
        _require(footer[16:25] == b"\0\xe1\x12\x6f\x5a\x0b\0\0\0")
        _require(footer[61:67] == b"Oodle\0")
        index = _Cursor(_read(fp, *struct.unpack_from("<qq20s", footer, 25)))
        index.name()
        index.take("iQ")
        if index.take("i")[0]:
            index.take("qq20s")
        _require(index.take("i")[0] == 1)
        directory = _Cursor(_read(fp, *index.take("qq20s")))
    encoded_size, = index.take("i")
    _require(0 <= encoded_size <= len(index.data) - index.pos)
    offsets = {}
    for _ in range(directory.count()):
        folder = directory.name()
        for _ in range(directory.count()):
            path = folder + directory.name()
            ref, = directory.take("i")
            if path in targets and 0 <= ref <= encoded_size - 8:
                pos = index.pos + ref
                flags, = struct.unpack_from("<I", index.data, pos)
                fmt = "<I" if flags >> 31 else "<Q"
                offsets[path], = struct.unpack_from(fmt, index.data, pos + 4)
    return offsets


def _entry(fp, offset):
    header = _read(fp, offset, 53)
    _, packed, size, method, sha = struct.unpack_from("<qqqI20s", header)
    _require(0 < packed <= 8 * 1024 * 1024 and 0 < size <= 8 * 1024 * 1024)
    if not method:
        _require(not header[48] and packed == size)
        return _read(fp, offset + 53, size, sha)
    import ooz

    count, = struct.unpack_from("<I", header, 48)
    _require(method == 1 and 0 < count <= 256)
    table = _Cursor(_read(fp, offset + 52, count * 16 + 5))
    blocks = [table.take("qq") for _ in range(count)]
    encrypted, chunk = table.take("BI")
    _require(not encrypted and (count - 1) * chunk < size <= count * chunk)
    begin = 57 + count * 16
    data = _read(fp, offset + begin, packed, sha)
    result = bytearray()
    cursor = begin
    for start, end in blocks:
        _require(cursor == start and start < end <= begin + packed)
        payload = data[start - begin:end - begin]
        n = min(chunk, size - len(result))
        if payload[:2] == b"\xcc\x06":
            _require(len(payload) == n + 2)
            result.extend(payload[2:])
        else:
            result.extend(ooz.decompress(payload, n))
        cursor = end
    _require(cursor == begin + packed and len(result) == size)
    return bytes(result)


@lru_cache(maxsize=65536)
def _rgb565(value):
    r, g, b = value >> 11, (value >> 5) & 63, value & 31
    return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))


@lru_cache(maxsize=8192)
def _palette(c0, c1, alpha):
    a, b = _rgb565(c0), _rgb565(c1)
    if alpha or c0 > c1:
        c = tuple((2 * x + y) // 3 for x, y in zip(a, b))
        d = tuple((x + 2 * y) // 3 for x, y in zip(a, b))
    else:
        c = tuple((x + y) // 2 for x, y in zip(a, b))
        d = (0, 0, 0)
    return tuple(bytes(rgb) + bytes([0 if i == 3 and not alpha and c0 <= c1 else 255])
                 for i, rgb in enumerate((a, b, c, d)))


@lru_cache(maxsize=2048)
def _opacity(a, b):
    if a > b:
        return (a, b) + tuple(((7 - i) * a + i * b) // 7 for i in range(1, 7))
    return (a, b) + tuple(((5 - i) * a + i * b) // 5 for i in range(1, 5)) + (0, 255)


def _rgba(pixels, w, h, fmt):
    """Decode the top mip without scaling, tinting or replacing its alpha."""
    out = bytearray(w * h * 4)
    if fmt == b"PF_B8G8R8A8":
        _require(len(pixels) == len(out))
        out[0::4], out[1::4] = pixels[2::4], pixels[1::4]
        out[2::4], out[3::4] = pixels[0::4], pixels[3::4]
        return out
    alpha = fmt == b"PF_DXT5"
    _require(fmt in (b"PF_DXT1", b"PF_DXT5") and len(pixels) == w * h // (1 if alpha else 2))
    pos = 0
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            if alpha:
                levels = _opacity(pixels[pos], pixels[pos + 1])
                bits = int.from_bytes(pixels[pos + 2:pos + 8], "little")
                pos += 8
            c0, c1, colors = struct.unpack_from("<HHI", pixels, pos)
            pos += 8
            p = _palette(c0, c1, alpha)
            dest = (y * w + x) * 4
            for _ in range(4):
                out[dest:dest + 16] = (p[colors & 3] + p[colors >> 2 & 3]
                                       + p[colors >> 4 & 3] + p[colors >> 6 & 3])
                colors >>= 8
                if alpha:
                    out[dest + 3] = levels[bits & 7]
                    out[dest + 7] = levels[bits >> 3 & 7]
                    out[dest + 11] = levels[bits >> 6 & 7]
                    out[dest + 15] = levels[bits >> 9 & 7]
                    bits >>= 12
                dest += w * 4
    return out


_PNG = b"\x89PNG\r\n\x1a\n"


def _png_chunk(tag, body):
    return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))


def _decode(pak, offsets, resource):
    with pak.open("rb") as fp:
        data = _entry(fp, offsets[resource + ".uexp"])
        match = re.search(rb"(PF_\w+)\0", data)
        _require(match is not None and match.start() >= 16)
        w, h, layers = struct.unpack_from("<III", data, match.start() - 16)
        first, mips, flags, size, stored, offset = struct.unpack_from("<IIIIIQ", data, match.end())
        _require(layers == 1 and first == 0 and size == stored and 0 < w <= 1024 and 0 < h <= 1024)
        _require(w % 4 == h % 4 == 0)
        at = match.end() + 28
        if flags == 72 and mips == 1:
            pixels = data[at:at + size]
            at += size
        else:
            _require(flags == 66817 and mips > 1)
            pixels = _entry(fp, offsets[resource + ".ubulk"])[offset:offset + size]
        _require(len(pixels) == size and struct.unpack_from("<III", data, at) == (w, h, 1))
    raw = _rgba(pixels, w, h, match.group(1))
    rows = b"".join(b"\0" + raw[pos:pos + w * 4] for pos in range(0, len(raw), w * 4))
    header = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return (_PNG + _png_chunk(b"IHDR", header) + _png_chunk(b"IDAT", zlib.compress(rows, 3))
            + _png_chunk(b"IEND", b""))


def _cache_file(pak, stamp, resource):
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    key = hashlib.sha256(f"1|{pak}|{stamp}|{resource}".encode()).hexdigest()
    return base / "PalWorkshop/Icons" / (key + ".png")


def _cache_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


@lru_cache(maxsize=128)
def _load(pak, stamp, resource):
    cache = _cache_file(pak, stamp, resource)
    try:
        if cache.stat().st_size <= 8 * 1024 * 1024:
            data = cache.read_bytes()
            if data.startswith(_PNG) and data.endswith(_png_chunk(b"IEND", b"")):
                return data
    except OSError:
        pass
    with _INIT:
        offsets = _index(pak, stamp)
    data = _decode(pak, offsets, resource)
    try:
        _cache_write(cache, data)
    except OSError:
        pass  # Read-only profiles can still show the image.
    return data


def get(item_id: str, is_pal: bool = False) -> bytes | None:
    """Return PNG bytes, or None if the game or a matching resource is unavailable."""
    if not isinstance(item_id, str):
        return None
    try:
        resource = _paths()["pals" if is_pal else "items"].get(item_id.casefold())
        if resource:
            pak = find_pak()
            if pak:
                info = pak.stat()
                return _load(pak, (info.st_size, info.st_mtime_ns), resource)
    except (OSError, ValueError, ImportError, KeyError, RuntimeError, struct.error, OverflowError):
        pass
    return None
