"""Conditional file replacement for the Windows desktop editor.

A hash read just before replacing a file cannot tell which revision was
actually displaced. ReplaceFileW keeps that exact revision for comparison.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
import uuid


class IncompleteExchange(ValueError):
    """A replacement may already have landed. Keep its transaction journal."""

    def __init__(self, message, parked):
        super().__init__(message)
        self.parked = parked


def native(path):
    # On machines where Python's standard file calls still use MAX_PATH,
    # add the extended prefix before probing or creating long directories.
    if os.name == "nt" and len(os.fspath(path)) >= 230:
        return Path(_absolute(path))
    return path


def safe(path):
    path = native(path)
    if path.is_symlink() or path.is_junction():
        raise ValueError("出于存档安全考虑，已跳过链接目录或文件")
    return path


def optional(path):
    try:
        return safe(path).read_bytes()
    except FileNotFoundError:
        return None


@contextmanager
def staged(path, data):
    parent = safe(path.parent)
    fd, name = tempfile.mkstemp(prefix=".pw-", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        yield Path(name)
    finally:
        Path(name).unlink(missing_ok=True)


def _create(source, target):
    """Install into an absent slot only. Never overwrite a concurrently created file."""
    if os.name == "nt":
        os.rename(source, target)
    else:
        os.link(source, target)
        source.unlink()


def _absolute(path):
    """ReplaceFileW receives native absolute paths even for long profile names."""
    name = os.path.abspath(path)
    if name.startswith("\\\\?\\"):
        return name
    if name.startswith("\\\\"):
        return "\\\\?\\UNC\\" + name[2:]
    return "\\\\?\\" + name


def exchange(path, replacement, displaced):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
        replace.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                            wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p)
        replace.restype = wintypes.BOOL
        if replace(_absolute(path), _absolute(replacement), _absolute(displaced), 0, None, None):
            return
        # Some filesystem errors leave the original at the backup name.
        err = ctypes.get_last_error()
        if displaced.is_file() and not path.exists():
            _create(displaced, path)
        raise ctypes.WinError(err)
    # For non-Windows test environments, preserve the original first and
    # refuse to replace anything that appears in the interval.
    os.rename(path, displaced)
    try:
        _create(replacement, path)
    except OSError:
        if not path.exists():
            _create(displaced, path)
        raise


def _park(directory, name):
    safe(directory.parent)
    directory = safe(directory)
    directory.mkdir(exist_ok=True)
    label = "Host.sav" if len(name)>32 else name
    return safe(directory / (uuid.uuid4().hex[:20] + "-" + label))


def conditional(path, data, expected, archive):
    """Write or roll back one file, preserving any competing revision."""
    path = safe(path)
    safe(path.parent)
    if data is None:
        # Undo an addition to a previously absent slot without deleting it.
        if optional(path) != expected:
            raise ValueError("回滚时存档发生变化")
        parked = _park(archive, path.name)
        os.rename(path, parked)
        if optional(parked) != expected:
            _create(parked, path)
            raise ValueError("回滚时存档发生变化")
        return
    with staged(path, data) as temp:
        if optional(path) != expected:
            raise ValueError("写入时存档发生变化，请等待同步完成后重新加载")
        if expected is None:
            _create(temp, path)
            return
        parked = _park(archive, path.name)
        try:
            exchange(path, temp, parked)
        except OSError as exc:
            if parked.exists():
                raise IncompleteExchange("文件替换中断，已保留原件和恢复记录",parked) from exc
            raise
        try:
            competing = optional(parked)
            if competing is None:
                raise ValueError("无法确认被替换的文件版本")
            if competing != expected:
                # An external writer beat the final check. Preserve their
                # exact bytes and put them back if our revision is still live.
                if optional(path) == data:
                    with staged(path, competing) as undo:
                        if optional(path) == data:
                            exchange(path, undo, _park(archive, path.name))
        except (OSError,ValueError) as exc:
            raise IncompleteExchange("未能核对被替换的版本，已保留冲突文件和恢复记录",parked) from exc
        if competing == expected:
            # Only discard a revision already captured by the verified snapshot.
            try:
                parked.unlink()
            except OSError:
                pass
            return
        raise ValueError("其他程序同时写入了此存档。已在备份的 Conflicts 目录保留冲突版本，请核对后再试")
