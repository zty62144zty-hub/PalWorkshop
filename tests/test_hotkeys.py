"""Exercise opt-in installation only in an isolated imitation Steam folder."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from palworkshop import hotkeys as hk


class Hotkeys(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "Palworld.exe").touch()
        self.pak = self.root / "Pal/Content/Paks/Pal-Windows.pak"
        self.pak.parent.mkdir(parents=True)
        self.pak.touch()
        self.mods = self.root / hk.LOCATIONS[0] / "Mods"
        self.mods.mkdir(parents=True)
        self.loader = self.mods.parent / "UE4SS.dll"
        self.loader.touch()
        self.target = self.mods / hk.PACKAGE
        for obj, name, value in ((hk.icons, "find_pak", self.pak), (hk, "closed", None)):
            stub = patch.object(obj, name, return_value=value)
            self.addCleanup(stub.stop)
            stub.start()

    def install(self, **kwargs):
        return hk.manage(hk.manage({}) | dict(action="install") | kwargs)

    def test_custom_install_update_remove(self):
        (self.mods / "mods.txt").write_bytes(b"user mod")
        keys = ["F12", "F2", "F4", "F9"]
        installed = self.install(keys=keys, speed="1.75")
        self.assertTrue(installed["installed"])
        self.assertEqual(installed["keys"], keys)
        source = self.target / "Scripts/main.lua"
        self.assertIn(b'F5="F12"', source.read_bytes())
        self.assertIn(b'local walk = 1.75', source.read_bytes())
        self.assertEqual(self.install(speed="1.25")["speed"], "1.25")
        with self.assertRaises(ValueError):
            hk.manage(installed | dict(action="remove"))
        self.assertFalse(hk.manage(hk.manage({}) | dict(action="remove"))["installed"])
        self.assertFalse(self.target.exists())
        self.assertEqual((self.mods / "mods.txt").read_bytes(), b"user mod")

    def test_refuse_foreign_file_conflict(self):
        state = self.install()
        path = self.target / "Scripts/main.lua"
        path.write_bytes(b"my own mod")
        for action in ("install", "remove"):
            with self.assertRaises(ValueError):
                hk.manage(state | dict(action=action))
            self.assertEqual(path.read_bytes(), b"my own mod")

    def test_directory_in_place_of_enabled_file_is_not_a_valid_install(self):
        state = self.install()
        marker = self.target / "enabled.txt"
        marker.unlink()
        marker.mkdir()
        with self.assertRaises(ValueError):
            hk.manage(state | dict(action="remove"))
        self.assertTrue(marker.is_dir())

    def test_validate_binding_and_guard_game(self):
        for values in (dict(keys=["F1"]*4), dict(speed="123"), dict(keys=["F1","F2","F3","bad"])):
            with self.assertRaises(ValueError):
                self.install(**values)
        with patch.object(hk, "closed", side_effect=ValueError("running")):
            with self.assertRaises(ValueError):
                self.install()
        self.assertFalse(self.target.exists())

    def test_missing_or_ambiguous_loader(self):
        self.loader.unlink()
        self.assertFalse(hk.manage({})["ready"])
        with self.assertRaises(ValueError):
            self.install()
        self.loader.touch()
        second = self.root / hk.LOCATIONS[1]
        (second/"Mods").mkdir(parents=True)
        (second/"UE4SS.dll").touch()
        with self.assertRaises(ValueError):
            self.install()
