"""Storage guard, optimistic concurrency, transaction and recovery tests."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from palworkshop import storage
from palworkshop.fields import HOST, LEVEL, META, OPTIONS


class TestStorage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.guard = mock.Mock()
        self.store = storage.Storage(self.root / "saves", self.root / "backup", self.guard)
        self.world = self.store.root / "123" / ("A" * 32)
        (self.world / "Players").mkdir(parents=True)
        self.original = {LEVEL: b"world", HOST: b"owner", META: b"meta", OPTIONS: b"options"}
        for name, data in self.original.items():
            (self.world / name).write_bytes(data)
        self.extra = self.world / "Players" / ("2" * 32 + ".sav")
        self.extra.write_bytes(b"untouched")
        self.key = self.store.worlds()[0]["key"]
        self.log = self.store.backups / self.key / "pending.json"
        self.changes = {LEVEL: b"new level", HOST: b"new owner"}

    def write(self):
        return self.store.write(self.key, self.original, self.changes, "test")

    def test_enumeration_and_keys(self):
        for account, name in [("other", "A" * 32), ("123", "backup"), ("123", "Z" * 32)]:
            folder = self.store.root / account / name
            folder.mkdir(parents=True)
            (folder / LEVEL).write_bytes(b"unknown")
        self.assertEqual(list(self.store.folders()), [(self.key, self.world)])
        for key in ("../", str(self.world), self.world.name, "", None):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.store.find(key)
        for token in ("../", str(self.world), "0" * 31, "z" * 32, None):
            with self.subTest(token=token), self.assertRaises(ValueError):
                self.store.load(self.key, token)
        with mock.patch.object(Path, "is_junction", return_value=True), self.assertRaises(ValueError):
            self.write()
        with mock.patch.object(Path, "is_symlink", return_value=True), self.assertRaises(ValueError):
            storage.readfiles(self.world)
        self.assertEqual(storage.readfiles(self.world), self.original)

    def test_backup_readback_and_integrity(self):
        token = self.write()
        self.assertEqual(self.store.load(self.key, token), self.original)
        self.assertEqual(storage.readfiles(self.world), self.original | self.changes)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.extra.read_bytes(), b"untouched")
        self.assertEqual(self.store.history(self.key)[0]["id"], token)
        (self.log.parent / token / HOST).write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            self.store.load(self.key, token)

    def test_guard_blocks_before_and_after_snapshot(self):
        for checks in ([ValueError("busy")], [None, ValueError("busy")]):
            self.guard.side_effect = checks
            with self.assertRaisesRegex(ValueError, "busy"):
                self.write()
            self.assertEqual(storage.readfiles(self.world), self.original)
            self.assertFalse(self.log.exists())
        self.assertEqual(len(self.store.history(self.key)), 1)

    def test_file_set_and_concurrent_changes(self):
        for edits in ({}, {"../elsewhere.sav": b"x"}, {"Players/other.sav": b"x"}):
            with self.assertRaises(ValueError):
                self.store.write(self.key, self.original, edits, "test")
        with mock.patch.object(storage, "LIMIT", 1), self.assertRaises(ValueError):
            self.write()
        (self.world / LEVEL).write_bytes(b"external")
        with self.assertRaises(ValueError):
            self.write()
        self.assertFalse(self.log.exists())
        self.assertEqual(self.store.history(self.key), [])
        (self.world / LEVEL).write_bytes(self.original[LEVEL])

        def race():
            if self.guard.call_count == 2:
                (self.world / META).write_bytes(b"changed during backup")

        self.guard.reset_mock()
        self.guard.side_effect = race
        with self.assertRaises(ValueError):
            self.write()
        self.assertEqual(storage.readfiles(self.world), self.original | {META: b"changed during backup"})
        self.assertFalse(self.log.exists())

    def inject_failure(self, exc):
        write = storage.atomic_write

        def intercept(path, data):
            if path == self.world / HOST:
                self.assertTrue(self.log.exists())
                self.assertEqual((self.world / LEVEL).read_bytes(), self.changes[LEVEL])
                raise exc
            write(path, data)

        with mock.patch.object(storage, "atomic_write", side_effect=intercept):
            with self.assertRaises(type(exc)):
                self.write()

    def test_failed_second_write_rolls_back_first(self):
        self.inject_failure(OSError("simulated disk error"))
        self.assertEqual(storage.readfiles(self.world), self.original)
        self.assertFalse(self.log.exists())
        self.assertEqual(len(self.store.history(self.key)), 1)
        self.assertEqual(self.extra.read_bytes(), b"untouched")

    def test_interrupted_transaction_and_recovery(self):
        # Emulate process death, bypassing ordinary exception rollback.
        self.inject_failure(SystemExit())
        self.assertTrue(self.store.worlds()[0]["pending"])
        interrupted = self.original | {LEVEL: self.changes[LEVEL]}
        self.assertEqual(storage.readfiles(self.world), interrupted)
        with self.assertRaises(ValueError):
            self.store.write(self.key, interrupted, self.changes, "blocked")
        (self.world / HOST).write_bytes(b"changed by game")
        with self.assertRaises(ValueError):
            self.store.recover(self.key)
        self.assertTrue(self.log.exists())
        self.assertEqual((self.world / HOST).read_bytes(), b"changed by game")
        (self.world / HOST).write_bytes(self.original[HOST])
        self.store.recover(self.key)
        self.assertEqual(storage.readfiles(self.world), self.original)
        self.assertFalse(self.log.exists())
        self.assertEqual(len(self.store.history(self.key)), 2)

    def test_failed_replace_keeps_original_and_cleans_temp(self):
        with mock.patch.object(storage.os, "replace", side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                storage.atomic_write(self.world / LEVEL, b"changed")
        self.assertEqual((self.world / LEVEL).read_bytes(), self.original[LEVEL])
        self.assertFalse(list(self.world.glob(".pw-*.tmp")))


class TestProcessGuard(unittest.TestCase):
    def test_detect_game_or_unavailable_process_list(self):
        for name in ("Palworld.exe", "Pal-Win64-Shipping.exe", "PalServer.exe",
                     "Pal-WinGDK-Shipping.exe", ""):
            with self.subTest(name=name), mock.patch.dict("sys.modules", winreg=mock.Mock()), \
                    mock.patch.dict(storage.os.environ, SystemRoot="system"), \
                    mock.patch.object(storage.subprocess, "run") as run:
                run.return_value.stdout = f'"{name}","123"'.encode()
                with self.assertRaises(ValueError):
                    storage.closed()

    def test_steam_claims_game_still_open(self):
        registry = mock.MagicMock()
        with mock.patch.dict("sys.modules", winreg=registry), \
                mock.patch.dict(storage.os.environ, SystemRoot="system"), \
                mock.patch.object(storage.subprocess, "run") as run:
            run.return_value.stdout = b'"steam.exe","456"'
            registry.QueryValueEx.return_value = (1, 4)
            with self.assertRaises(ValueError):
                storage.closed()
            registry.QueryValueEx.return_value = (0, 4)
            storage.closed()


if __name__ == "__main__":
    unittest.main()
