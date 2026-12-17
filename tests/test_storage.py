"""Storage guard, optimistic concurrency, transaction and recovery tests."""

from pathlib import Path
import os
import tempfile
import unittest
from unittest import mock

from palworkshop import _replace, storage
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
        write = storage.conditional

        def intercept(path, data, expected, archive):
            if path == self.world / HOST:
                self.assertTrue(self.log.exists())
                self.assertEqual((self.world / LEVEL).read_bytes(), self.changes[LEVEL])
                raise exc
            write(path, data, expected, archive)

        with mock.patch.object(storage, "conditional", side_effect=intercept):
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

    def test_competing_revision_at_the_actual_swap_is_preserved(self):
        exchange = _replace.exchange
        target = self.world / HOST
        contender = self.root / "elsewhere.sav"
        contender.write_bytes(b"external, new")

        def collide(path, temp, displaced):
            if path == target and contender.exists():
                contender.replace(path)
            exchange(path, temp, displaced)

        with mock.patch.object(_replace, "exchange", side_effect=collide):
            with self.assertRaisesRegex(ValueError, "同时写入"):
                self.write()
        self.assertEqual(storage.readfiles(self.world), self.original | {HOST: b"external, new"})
        self.assertFalse(self.log.exists())
        token = self.store.history(self.key)[0]["id"]
        self.assertEqual(self.store.load(self.key, token), self.original)
        preserved = self.log.parent / token / "Conflicts"
        self.assertIn(b"external, new", [f.read_bytes() for f in preserved.iterdir()])

    @unittest.skipUnless(os.name=="nt","Windows 路径")
    def test_extended_windows_paths(self):
        with tempfile.TemporaryDirectory(dir=_replace._absolute(self.root)) as t:
            plain = self.root / Path(t).name / ("长路径" * 50) / ("b" * 98)
            self.assertGreater(len(str(plain)), 260)
            store = storage.Storage(plain/"saves", plain/"backup", self.guard)
            folder = store.root / "123" / ("A"*32)
            (folder/"Players").mkdir(parents=True)
            for name, data in self.original.items():
                (folder/name).write_bytes(data)
            token = store.write(self.key, self.original, self.changes, "test")
            self.assertEqual(store.load(self.key, token), self.original)
            self.assertEqual(storage.readfiles(folder), self.original | self.changes)

    def test_unverified_exchange_rolls_back_current_file_too(self):
        read = _replace.optional
        intercepted = []

        def failed_readback(path):
            if not intercepted and path.parent.name=="Conflicts" and path.name.endswith("-Host.sav"):
                intercepted.append(path)
                raise PermissionError("readback interrupted")
            return read(path)

        with mock.patch.object(_replace,"optional",side_effect=failed_readback):
            with self.assertRaisesRegex(ValueError,"已保留恢复记录"):
                self.write()
        self.assertEqual(len(intercepted), 1)
        self.assertTrue(self.log.exists())
        self.assertEqual(storage.readfiles(self.world), self.original)
        self.store.recover(self.key)
        self.assertFalse(self.log.exists())

    def test_unrelated_external_change_does_not_leave_stale_journal(self):
        exchange = _replace.exchange

        def collide(path, temp, displaced):
            if path == self.world / LEVEL:
                (self.world / OPTIONS).write_bytes(b"external")
            exchange(path, temp, displaced)

        with mock.patch.object(_replace, "exchange", side_effect=collide):
            with self.assertRaisesRegex(ValueError, "其他文件发生变化"):
                self.write()
        self.assertFalse(self.log.exists())
        changed = self.original | {OPTIONS: b"external"}
        self.assertEqual(storage.readfiles(self.world), changed)
        self.store.write(self.key, changed, self.changes, "test")
        self.assertEqual(storage.readfiles(self.world), changed | self.changes)

    def test_one_writer_per_world(self):
        with storage._exclusive(self.log.parent), self.assertRaisesRegex(ValueError, "另一个进程"):
            self.write()
        self.assertEqual(storage.readfiles(self.world), self.original)
        self.write()

    def test_guarded_export_and_orphaned_backup(self):
        token = self.write()
        self.world.rename(self.root / "archived")
        [world] = self.store.worlds()
        self.assertEqual(world["key"], self.key)
        self.assertTrue(world["archived"])
        info = self.store.rescue_info(self.key)
        self.assertFalse(info["canRestore"])
        self.assertEqual(info["backups"][0]["id"], token)
        paths = [Path(self.store.export(self.key, token)) for _ in range(2)]
        self.assertNotEqual(*paths)
        for folder in paths:
            self.assertEqual(folder.parent, self.root / "Rescue")
            self.assertEqual(storage.readfiles(folder), self.original)
        self.assertFalse(self.world.exists())
        for key, value in (("../", token), (self.key, "../bad")):
            with self.assertRaises(ValueError):
                self.store.export(key, value)
        (self.log.parent / token / LEVEL).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "校验失败"):
            self.store.export(self.key, token)

    def valid_copy(self):
        import struct
        import zlib
        from palworkshop.fields import CLASSES, string
        for name in self.original:
            plain = b"GVAS" + string("/Script/Pal." + CLASSES[name])
            zipped = zlib.compress(plain)
            (self.world / name).write_bytes(struct.pack("<II4s", len(plain), len(zipped), b"PlZ1") + zipped)
        files = storage.readfiles(self.world)
        return self.store.write(self.key, files, files, "手动备份"), files

    def test_restore_incomplete_world_and_keep_damaged_snapshot(self):
        token, valid = self.valid_copy()
        for name in valid:
            with self.subTest(file=name):
                (self.world / name).unlink()
                self.assertEqual(self.store.worlds()[0]["key"], self.key)
                info = self.store.rescue_info(self.key)
                self.assertTrue(info["canRestore"])
                self.store.restore(self.key, token, info["signature"])
                self.assertEqual(storage.readfiles(self.world), valid)
                (self.world / name).write_bytes(b"broken")
                info = self.store.rescue_info(self.key)
                prior = self.store.restore(self.key, token, info["signature"])
                self.assertEqual(self.store.load(self.key, prior)[name], b"broken")
                self.assertTrue(next(r for r in self.store.history(self.key) if r["id"]==prior)["exportOnly"])
                self.assertEqual(storage.readfiles(self.world), valid)
        self.assertEqual(self.extra.read_bytes(), b"untouched")

    def test_restore_does_not_overwrite_a_newly_created_file(self):
        token, valid = self.valid_copy()
        (self.world / LEVEL).unlink()
        info = self.store.rescue_info(self.key)
        create = _replace._create

        def compete(source, target):
            target.write_bytes(b"appeared")
            create(source, target)

        with mock.patch.object(_replace, "_create", side_effect=compete), self.assertRaises(FileExistsError):
            self.store.restore(self.key, token, info["signature"])
        self.assertEqual(storage.readfiles(self.world), valid | {LEVEL:b"appeared"})
        self.assertFalse(self.log.exists())
        with self.assertRaisesRegex(ValueError, "已经变化"):
            self.store.restore(self.key, token, info["signature"])

    def test_explicit_restore_after_interruption_with_conflict(self):
        token, valid = self.valid_copy()
        self.original = valid
        self.inject_failure(SystemExit())
        (self.world / HOST).write_bytes(b"arrived later")
        current = storage.readfiles(self.world)
        original_log = self.log.read_bytes()
        with self.assertRaisesRegex(ValueError, "其他变化"):
            self.store.recover(self.key)
        info = self.store.rescue_info(self.key)
        self.assertTrue(info["pending"])
        prior = self.store.restore(self.key, token, info["signature"])
        self.assertFalse(self.log.exists())
        self.assertEqual(self.store.load(self.key, prior), current)
        self.assertEqual((self.log.parent / prior / "prior-journal.json").read_bytes(), original_log)
        self.assertEqual(storage.readfiles(self.world), valid)


class TestProcessGuard(unittest.TestCase):
    def test_server_utilities_are_not_the_game(self):
        registry = mock.MagicMock()
        registry.OpenKey.side_effect = FileNotFoundError
        with mock.patch.dict("sys.modules", winreg=registry), \
                mock.patch.dict(storage.os.environ, SystemRoot="system"), \
                mock.patch.object(storage.subprocess, "run") as run:
            run.return_value.stdout = (b'"PalServerManager.exe","1"\r\n"PalServerWeb.exe","2"\r\n'
                                       b'"PalServerLauncher.exe","3"\r\n"Pal-Win64-Recorder.exe","4"')
            storage.closed()
            run.return_value.stdout += b'\r\n"PalServer-Win64-Shipping.exe","5"'
            with self.assertRaisesRegex(ValueError, "退出"):
                storage.closed()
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
