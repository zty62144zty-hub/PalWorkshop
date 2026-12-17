"""Build the x64 Windows installer and portable ZIP using Python 3.12 and .NET Framework 4.8."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
VERSION = "0.9.0-rc.4"
NAME = f"PalWorkshop-{VERSION}-win-x64"
WHEEL = "pyooz-0.0.8-cp38-abi3-win_amd64.whl"
SOURCE = "pyooz-0.0.8.tar.gz"
DEPS = {
    "runtime.zip": (
        "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
        "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3",
    ),
    "webview.nupkg": (
        "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.3537.50/"
        "microsoft.web.webview2.1.0.3537.50.nupkg",
        "5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa",
    ),
    WHEEL: (
        "https://files.pythonhosted.org/packages/cf/5d/"
        "767b4cea8a864c558dad4df0ce3282abbc4d462dac415014bccd10605527/" + WHEEL,
        "9c0f22b8bec3277f807215a6256bdc6b77375e4d01067dfb580422c35b1d2d65",
    ),
    SOURCE: (
        "https://files.pythonhosted.org/packages/97/95/"
        "025dc21dbfe92855d6ab7b3c960159a682f647f71ac748714f0512695af6/" + SOURCE,
        "98916331773493764483bc6448c9c6166bf2440939abe77cd140509038cc3adf",
    ),
}
CORE = "Microsoft.Web.WebView2.Core.dll"
FORMS = "Microsoft.Web.WebView2.WinForms.dll"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(cache):
    cache.mkdir(exist_ok=True, parents=True)
    for name, (url, expected) in DEPS.items():
        dest = cache / name
        if dest.exists():
            if digest(dest) != expected:
                raise ValueError(f"SHA-256 mismatch in cache: {dest}")
            continue
        print(f"Downloading {name}")
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            partial = Path(temp) / name
            with urllib.request.urlopen(url, timeout=90) as response, partial.open("wb") as f:
                shutil.copyfileobj(response, f)
            if digest(partial) != expected:
                raise ValueError(f"SHA-256 mismatch: {url}")
            partial.replace(dest)


def dependencies(cache, payload):
    runtime, licenses, sources = [payload / folder for folder in ("runtime", "licenses", "sources")]
    for folder in (runtime, licenses, sources):
        folder.mkdir()
    with ZipFile(cache / "runtime.zip") as z:
        for name in z.namelist():
            if Path(name).name != name:
                raise ValueError(f"Unexpected runtime member: {name}")
            (runtime / name).write_bytes(z.read(name))
    # Isolated Python reads the package from the parent directory without site imports.
    (runtime / "python312._pth").write_text("python312.zip\n.\n..\n", encoding="ascii")
    with ZipFile(cache / "webview.nupkg") as z:
        for dll in (CORE, FORMS):
            (payload / dll).write_bytes(z.read("lib/net462/" + dll))
        (payload / "WebView2Loader.dll").write_bytes(z.read("runtimes/win-x64/native/WebView2Loader.dll"))
        for notice in ("LICENSE.txt", "NOTICE.txt"):
            (licenses / ("WebView2-" + notice)).write_bytes(z.read(notice))
    with ZipFile(cache / WHEEL) as z:
        (runtime / "ooz.pyd").write_bytes(z.read("ooz.pyd"))
        (licenses / "pyooz-METADATA.txt").write_bytes(z.read("pyooz-0.0.8.dist-info/METADATA"))
    shutil.copyfile(cache / SOURCE, sources / SOURCE)
    (licenses / "README.txt").write_text(
        "PalWorkshop and pyooz 0.0.8: see ../LICENSE and ../sources/.\n"
        "Python 3.12.10 embedded: see ../runtime/LICENSE.txt.\n"
        "For pyooz on Windows, use the Microsoft Visual C++ x64 runtime: "
        "https://aka.ms/vc14/vc_redist.x64.exe\n"
        "Microsoft WebView2 SDK 1.0.3537.50: see WebView2-LICENSE.txt and WebView2-NOTICE.txt.\n",
        encoding="utf-8",
    )


def write_zip(dest, files, base):
    with ZipFile(dest, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
        for file in sorted(files):
            if file.is_file():
                z.write(file, file.relative_to(base).as_posix())
    with ZipFile(dest) as z:
        damaged = z.testzip()
        if damaged:
            raise ValueError(f"Failed CRC check: {damaged}")


def application(payload):
    # Include only our optional Lua module. No third-party loader or game data files.
    files = [ROOT / "LICENSE", ROOT / "official-mod/README.md", ROOT / "official-mod/tests.lua",
             ROOT / "official-mod/PalWorkshopSolo/Info.json", ROOT / "official-mod/PalWorkshopSolo/Scripts/main.lua"]
    for name in ("README.md", "THIRD_PARTY_NOTICES.md"):
        if (ROOT / name).is_file():
            files.append(ROOT / name)
    for folder, suffixes in (
        ("palworkshop", {".py", ".json"}),
        ("web", {".html", ".js", ".css", ".svg"}),
    ):
        for file in (ROOT / folder).rglob("*"):
            if file.is_file() and file.suffix in suffixes and "__pycache__" not in file.parts:
                files.append(file)
    for file in files:
        if file.is_symlink() or not file.resolve().is_relative_to(ROOT):
            raise ValueError(f"Unexpected source link: {file}")
        if file.suffix == ".py":
            compile(file.read_bytes(), str(file), "exec")
        elif file.suffix == ".json":
            json.loads(file.read_text(encoding="utf-8"))
        dest = payload / file.relative_to(ROOT)
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(file, dest)
    html = (payload / "web/index.html").read_text(encoding="utf-8")
    for item in re.findall(r'(?:src|href)="([^"]+)"', html):
        if not (payload / "web" / item).is_file():
            raise FileNotFoundError(f"Incomplete UI: {item}")
    for file in ("native/Program.cs", "native/Setup.cs", "palworkshop/__init__.py"):
        if VERSION not in (ROOT / file).read_text(encoding="utf-8"):
            raise ValueError(f"Version mismatch: {file}")
    native = [ROOT / "native" / file for file in ("Program.cs", "Setup.cs", "peach.ico")]
    tests = sorted((ROOT / "tests").glob("test_*.py")) + sorted((ROOT / "tests").glob("test_*.cjs"))
    write_zip(payload / "sources" / f"PalWorkshop-{VERSION}-src.zip",
              files + native + tests + [ROOT / "build.py"], ROOT)


def compile_exe(source, output, *options):
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    cmd = [str(compiler), "/nologo", "/codepage:65001", "/target:winexe", "/platform:x64",
           "/optimize+", "/r:Microsoft.CSharp.dll", "/r:System.IO.Compression.dll",
           "/r:System.IO.Compression.FileSystem.dll"]
    icon = ROOT / "native/peach.ico"
    if icon.is_file():
        cmd.append("/win32icon:" + str(icon))
    subprocess.run([*cmd, *options, "/out:" + str(output), str(ROOT / "native" / source)],
                   cwd=ROOT, check=True)


def build(cache):
    if sys.platform != "win32" or sys.version_info < (3, 12):
        raise SystemExit("Build on Windows x64 using Python 3.12 or later.")
    prepare(cache)
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="stage-", dir=OUT) as temp:
        work = Path(temp)
        payload = work / "payload"
        payload.mkdir()
        dependencies(cache, payload)
        application(payload)
        compile_exe("Program.cs", payload / "PalWorkshop.exe",
                    "/r:" + str(payload / CORE), "/r:" + str(payload / FORMS))
        portable = work / f"{NAME}-portable.zip"
        write_zip(portable, payload.rglob("*"), payload)
        compile_exe("Setup.cs", payload / "Uninstall.exe", "/define:UNINSTALLER")
        installer = work / f"{NAME}-setup.exe"
        embedded = work / "payload.zip"
        write_zip(embedded, payload.rglob("*"), payload)
        compile_exe("Setup.cs", installer, f"/resource:{embedded},payload.zip")
        sums = work / "SHA256SUMS.txt"
        sums.write_text("".join(f"{digest(file)}  {file.name}\n" for file in (installer, portable)),
                        encoding="ascii", newline="\n")
        for file in (installer, portable, sums):
            file.replace(OUT / file.name)
            print(OUT / file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache",
                        help="Directory for SHA-256 checked dependencies (default: .cache)")
    build(parser.parse_args().cache.resolve())
