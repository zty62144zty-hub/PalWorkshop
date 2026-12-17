"""Palworld Steam save envelopes. All operations are in memory.

PlM1 uses Mermaid blocks. A changed block and everything after it are
written as independently decodable, uncompressed Mermaid blocks. This
avoids a proprietary compressor and keeps the original container type.
"""

import struct
import zlib


_HEADER = struct.Struct("<II4s")
_BLOCK = 256 * 1024
_LIMIT = 512 * 1024 * 1024  # Single-player saves, before allocating a decoder buffer.
_STORE = b"\xcc\x0a"  # Restart, uncompressed block, Mermaid.
_VC_RUNTIME = "https://aka.ms/vc14/vc_redist.x64.exe"


def _header(data: bytes) -> tuple[int, int, bytes]:
    if len(data) <= _HEADER.size:
        raise ValueError("存档容器不完整")
    size, packed, kind = _HEADER.unpack_from(data)
    if kind not in (b"PlM1", b"PlZ1", b"PlZ2"):
        raise ValueError("仅支持 PlM1、PlZ1 和 PlZ2 存档")
    if not 4 <= size <= _LIMIT or not 0 < packed <= _LIMIT * 2:
        raise ValueError("存档长度异常或解压后超过 512 MiB")
    # For PlZ2, packed is the length AFTER the first decompression.
    if kind != b"PlZ2" and len(data) != _HEADER.size + packed:
        raise ValueError("存档封装长度与文件不符")
    return size, packed, kind


def describe(data: bytes) -> str:
    """Identify the envelope by its header, without invoking a decompressor."""
    return _header(data)[2].decode("ascii")


def _inflate(data: bytes, size: int) -> bytes:
    reader = zlib.decompressobj()
    try:
        raw = reader.decompress(data, size + 1)
    except zlib.error as exc:
        raise ValueError("存档的 zlib 压缩流损坏") from exc
    if len(raw) != size or not reader.eof or reader.unused_data or reader.unconsumed_tail:
        raise ValueError("存档解压长度异常或含多余数据")
    return raw


def _block_ends(data: bytes, size: int) -> list[int]:
    """Check all Mermaid block boundaries before passing data to native code."""
    ends = []
    pos = _HEADER.size
    for start in range(0, size, _BLOCK):
        count = min(size - start, _BLOCK)
        if pos + 2 > len(data) or data[pos] & 0x3F != 0x0C or data[pos + 1] != 10:
            raise ValueError("存档的 Mermaid 块头损坏或格式不受支持")
        stored = data[pos] & 0x40
        pos += 2
        if stored:
            pos += count
        else:
            if pos + 3 > len(data):
                raise ValueError("存档的 Mermaid 压缩块缺少长度")
            code = int.from_bytes(data[pos:pos + 3], "big")
            pos += 3
            chunk = (code & 0x3FFFF) + 1
            if code == 0x07FFFF:
                pos += 1  # A block filled by repeating one byte.
            elif chunk > count or chunk == _BLOCK:
                raise ValueError("存档的 Mermaid 压缩块长度异常")
            else:
                pos += chunk
        if pos > len(data):
            raise ValueError("存档的 Mermaid 数据截断")
        ends.append(pos)
    if pos != len(data):
        raise ValueError("存档的 Mermaid 数据尾部异常")
    return ends


def _decoder():
    try:
        import ooz
    except ModuleNotFoundError as exc:
        raise RuntimeError("缺少 pyooz 解码组件，请重新完整解压或安装帕鲁工坊。") from exc
    except (ImportError, OSError) as exc:
        raise RuntimeError(
            "PlM1 解码组件加载失败。请安装或修复 Microsoft Visual C++ x64 运行库"
            f"（MSVCP140.dll）并重启工坊。官方下载 {_VC_RUNTIME}"
        ) from exc
    return ooz


def runtime_warning() -> str | None:
    """Probe the same native decoder the application will use, without accessing saves."""
    try:
        _decoder()
    except RuntimeError as exc:
        return str(exc)
    return None


def _read_mermaid(data: bytes, size: int) -> bytes:
    ooz = _decoder()
    try:
        return ooz.decompress(data[_HEADER.size:], size)
    except (ValueError, RuntimeError, OSError) as exc:
        raise ValueError("无法解开 PlM1 存档，请检查文件是否完整") from exc


def _unpack(data: bytes) -> tuple[bytes, bytes, list[int]]:
    size, packed, kind = _header(data)
    ends = []
    if kind == b"PlM1":
        ends = _block_ends(data, size)
        raw = _read_mermaid(data, size)
    else:
        stream = data[_HEADER.size:]
        if kind == b"PlZ2":
            stream = _inflate(stream, packed)
        raw = _inflate(stream, size)
    if len(raw) != size or not raw.startswith(b"GVAS"):
        raise ValueError("解压结果不是有效的 GVAS 存档")
    return raw, kind, ends


def decode(data: bytes) -> bytes:
    """Return the unmodified GVAS byte stream or raise on an invalid envelope."""
    return _unpack(data)[0]


def encode(raw: bytes, original: bytes) -> bytes:
    """Wrap GVAS bytes like the original. Return a no-op save byte-for-byte."""
    if not raw.startswith(b"GVAS") or len(raw) > _LIMIT:
        raise ValueError("待保存的数据缺少 GVAS 标记或超过 512 MiB")
    previous, kind, ends = _unpack(original)
    if raw == previous:
        return original
    if kind == b"PlM1":
        # Only whole, unchanged prefix blocks may be reused. Later blocks
        # could still refer to earlier decoded bytes via a match distance.
        pos = _HEADER.size
        start = 0
        for end in ends:
            stop = start + _BLOCK
            if stop > len(raw) or previous[start:stop] != raw[start:stop]:
                break
            pos = end
            start = stop
        stream = bytearray(original[_HEADER.size:pos])
        for offset in range(start, len(raw), _BLOCK):
            stream.extend(_STORE)
            stream.extend(raw[offset:offset + _BLOCK])
        packed = len(stream)
    else:
        stream = zlib.compress(raw)
        packed = len(stream)
        if kind == b"PlZ2":
            stream = zlib.compress(stream)
    return _HEADER.pack(len(raw), packed, kind) + stream
