"""Windows-only tests for the packaged file transaction. Never run Setup.Main."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


HARNESS = r"""
using System;
using System.IO;
using System.Collections.Generic;

internal static class TestRetirement
{
    static readonly string Root = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "fixture");
    static readonly string Temp = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "staging");
    static readonly List<string> Files = new List<string> {
        "PalWorkshop.exe", "Uninstall.exe", @"runtime\python.exe",
        @"runtime\python312.dll", @"web\app.js", ".palworkshop-files"
    };

    static void Require(bool ok) { if (!ok) throw new Exception("Unexpected transaction state"); }
    static string At(string name) { return Path.Combine(Root, name); }
    static void Intact()
    {
        foreach (string name in Files) Require(File.ReadAllText(At(name)) == name);
        Require(File.ReadAllText(At("personal.txt")) == "keep");
    }

    public static int Main()
    {
        foreach (string name in Files)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(At(name)));
            File.WriteAllText(At(name), name);
        }
        File.WriteAllText(At("personal.txt"), "keep");

        // A late locked file must prevent removal of any earlier files.
        using (File.Open(At(@"runtime\python312.dll"), FileMode.Open, FileAccess.Read, FileShare.None))
        {
            try { Setup.RetireFiles(Root, Temp, Files, delegate { throw new Exception(); }); return 1; }
            catch (IOException) { Require(!Directory.Exists(Temp)); }
        }
        Intact();

        // Emulate a failing last move after several files have been staged.
        File.Move(At("Uninstall.exe"), At("held.exe"));
        try { Setup.RetireFiles(Root, Temp, Files, delegate { throw new Exception(); }); return 2; }
        catch (FileNotFoundException) { File.Move(At("held.exe"), At("Uninstall.exe")); }
        Intact();

        // A registry or shortcut failure should restore everything including the launcher.
        string shortcut = At("fake-shortcut");
        File.WriteAllText(shortcut, "shortcut");
        try {
            Setup.RetireFiles(Root, Temp, Files, delegate(Dictionary<string, byte[]> saved) {
                saved.Add(shortcut, File.ReadAllBytes(shortcut));
                File.Delete(shortcut);
                throw new UnauthorizedAccessException();
            });
            return 3;
        }
        catch (UnauthorizedAccessException) { Require(File.ReadAllText(shortcut) == "shortcut"); }
        Intact();
        Require(Directory.GetFileSystemEntries(Temp).Length == 0);

        Setup.RetireFiles(Root, Temp, Files, delegate {});
        foreach (string name in Files) Require(!File.Exists(At(name)));
        Require(File.ReadAllText(At("personal.txt")) == "keep");
        Require(Directory.GetFileSystemEntries(Temp).Length == 1);
        return 0;
    }
}
"""


@unittest.skipUnless(os.name == "nt", "Windows .NET Framework only")
class TestSetup(unittest.TestCase):
    def test_reversible_uninstall(self):
        compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        source = Path(__file__).resolve().parents[1] / "native/Setup.cs"
        with tempfile.TemporaryDirectory() as directory:
            test = Path(directory, "Test.cs")
            test.write_text(HARNESS, encoding="utf-8")
            exe = Path(directory, "test.exe")
            subprocess.run([
                str(compiler), "/nologo", "/codepage:65001", "/define:UNINSTALLER",
                "/target:exe", "/platform:x64", "/r:Microsoft.CSharp.dll",
                "/r:System.IO.Compression.dll", "/main:TestRetirement",
                "/out:" + str(exe), str(source), str(test),
            ], cwd=directory, check=True, timeout=30)
            subprocess.run([str(exe)], cwd=directory, check=True, timeout=30)
