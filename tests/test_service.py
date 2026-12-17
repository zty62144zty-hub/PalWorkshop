"""Local service contract and optional integration tests against save copies.

Set PALWORKSHOP_TEST_SAVES to a disposable copy of a Steam SaveGames tree
to opt in. Every edit and restore is run inside a fresh temporary sandbox.
"""

import base64
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock
import zlib

from palworkshop import __main__ as api, codec, icons, storage
from palworkshop.fields import CLASSES, HOST, LEVEL, META, OPTIONS, string


def tag(name, kind, payload):
    return string(name) + string(kind + "Property") + struct.pack("<QB", len(payload), 0) + payload


def sample(name, payload=b""):
    raw = b"GVAS" + string("/Script/Pal." + CLASSES[name]) + payload
    compressed = zlib.compress(raw)
    return struct.pack("<II4s", len(raw), len(compressed), b"PlZ1") + compressed


def sandbox(root, files):
    store = storage.Storage(root / "saves", root / "backup", guard=lambda: None)
    folder = store.root / "1234" / ("B" * 32)
    (folder / "Players").mkdir(parents=True)
    for name, body in files.items():
        (folder / name).write_bytes(body)
    return store, folder, store.worlds()[0]["key"]


class TestService(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.initial = {
            LEVEL: sample(LEVEL),
            HOST: sample(HOST, tag("TechnologyPoint", "Int", struct.pack("<i", 10))),
            OPTIONS: sample(OPTIONS, tag("ExpRate", "Float", struct.pack("<f", 1.0))),
            META: sample(META, tag("WorldName", "Str", string("Test World"))),
        }
        self.store, self.world, self.key = sandbox(self.root, self.initial)
        self.sig = storage.signature(self.initial)
        self.edits = dict(signature=self.sig, fields={"TechnologyPoint": 222, "ExpRate": 2.5}, changes={})

    def call(self, op, **args):
        return api.call(self.store, dict(key=self.key, op=op, **args))

    def test_preview_commit_backup_restore(self):
        listing = self.call("list")
        self.assertEqual(listing["worlds"][0]["name"], "Test World")
        state = self.call("read")
        self.assertEqual(state["signature"], self.sig)
        # The fixture lacks a full Level graph, so its item editor must fail closed.
        self.assertFalse(state["items"])
        self.assertTrue(state["warnings"])
        preview = self.call("preview", **self.edits)
        self.assertEqual(len(preview["files"]), 2)
        self.assertEqual(storage.readfiles(self.world), self.initial)
        self.assertFalse(self.store.backups.exists())
        self.call("commit", **self.edits, digest=preview["digest"], seed=preview["seed"])
        changed = self.call("read")
        self.assertEqual(changed["signature"], preview["digest"])
        self.assertEqual({r["key"]: r["value"] for r in changed["fields"]}, self.edits["fields"])
        result = storage.readfiles(self.world)
        self.assertEqual(result[LEVEL], self.initial[LEVEL])
        self.assertEqual(result[META], self.initial[META])
        token = changed["backups"][0]["id"]
        self.assertEqual(self.store.load(self.key, token), self.initial)
        self.call("restore", signature=changed["signature"], id=token)
        self.assertEqual(storage.readfiles(self.world), self.initial)
        after = self.call("read")
        self.assertEqual(len(after["backups"]), 2)
        other = next(r["id"] for r in after["backups"] if r["id"] != token)
        self.assertEqual(self.store.load(self.key, other), result)
        with self.assertRaises(ValueError):
            self.call("restore", signature=self.sig, id=token)

    def test_changed_preview_or_external_save_blocks_commit(self):
        preview = self.call("preview", **self.edits)
        args = dict(self.edits, digest=preview["digest"], seed=preview["seed"])
        for diff in ({"digest": "0" * 64}, {"fields": {"ExpRate": 2}}, {"seed": "bad"}):
            with self.assertRaises(ValueError):
                self.call("commit", **(args | diff))
        (self.world / META).write_bytes(sample(META))
        disk = storage.readfiles(self.world)
        for op in ("backup", "restore", "preview", "commit"):
            with self.subTest(op=op), self.assertRaises(ValueError):
                self.call(op, **args)
        self.assertEqual(storage.readfiles(self.world), disk)
        self.assertFalse(self.store.backups.exists())

    def test_restore_repairs_missing_files_but_rejects_tampering(self):
        history = self.call("backup", signature=self.sig)
        self.assertEqual(storage.readfiles(self.world), self.initial)
        self.assertEqual(len(history), 1)
        token = history[0]["id"]
        (self.world / OPTIONS).unlink()
        current = self.call("read")
        self.assertTrue(current["warnings"])
        self.call("restore", signature=current["signature"], id=token)
        self.assertEqual(storage.readfiles(self.world), self.initial)
        (self.world / OPTIONS).write_bytes(sample(OPTIONS))
        (self.store.backups / self.key / token / META).write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            self.call("restore", signature=self.call("read")["signature"], id=token)
        self.assertEqual((self.world / OPTIONS).read_bytes(), sample(OPTIONS))

    def test_independent_rescue_routes_and_complete_exports(self):
        token = self.call("backup", signature=self.sig)[0]["id"]
        for index, name in enumerate((LEVEL, HOST, OPTIONS, META)):
            for missing in (False, True):
                with self.subTest(file=index, missing=missing):
                    if missing:
                        (self.world / name).unlink()
                    else:
                        (self.world / name).write_bytes(b"damaged")
                    info = self.call("rescue")
                    self.assertTrue(info["canRestore"])
                    self.assertTrue(any(b["id"] == token for b in info["backups"]))
                    with self.assertRaises(ValueError):
                        self.call("restore", signature=self.sig, id=token)
                    self.call("restore", signature=info["signature"], id=token)
                    self.assertEqual(storage.readfiles(self.world), self.initial)
        self.world.rename(self.root / "isolated-copy")
        info = self.call("rescue")
        self.assertTrue(info["archived"])
        self.assertFalse(info["canRestore"])
        self.assertEqual(self.call("list")["worlds"][0]["key"], self.key)
        with self.assertRaises(ValueError):
            self.call("restore", signature=info["signature"], id=token)
        self.assertFalse(self.world.exists())
        exported = Path(self.call("export", id=token)["folder"])
        self.assertTrue(exported.is_relative_to(self.root / "Rescue"))
        self.assertEqual(storage.readfiles(exported), self.initial)
        with self.assertRaises(ValueError):
            self.call("export", id="../other")

    def test_export_only_damage_snapshot_cannot_replace_repaired_world(self):
        token = self.call("backup", signature=self.sig)[0]["id"]
        (self.world / LEVEL).write_bytes(b"damaged")
        info = self.call("rescue")
        self.call("restore", signature=info["signature"], id=token)
        after = self.call("rescue")
        broken = next(b for b in after["backups"] if b["id"] != token)
        self.assertTrue(broken["exportOnly"])
        with self.assertRaises(ValueError):
            self.call("restore", signature=after["signature"], id=broken["id"])
        self.assertEqual(storage.readfiles(self.world), self.initial)
        exported = Path(self.call("export", id=broken["id"])["folder"])
        self.assertEqual((exported / LEVEL).read_bytes(), b"damaged")

    def test_field_validation_and_readback_verification(self):
        invalid = [{}, {"Fake": 1}, {"TechnologyPoint": 10}, {"TechnologyPoint": 2.5},
                   {"TechnologyPoint": True}, {"TechnologyPoint": -1}, {"TechnologyPoint": 10000},
                   {"ExpRate": 21}, {"ExpRate": float("nan")}, {"ExpRate": float("inf")}, []]
        for values in invalid:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.call("preview", signature=self.sig, fields=values, changes={})
        with mock.patch.object(codec, "encode", return_value=self.initial[HOST]):
            with self.assertRaises(ValueError):
                self.call("preview", **self.edits)
        self.assertEqual(storage.readfiles(self.world), self.initial)
        self.assertFalse(self.store.backups.exists())
        (self.world / HOST).write_bytes(sample(OPTIONS))
        with self.assertRaises(ValueError):
            self.call("read")
        (self.world / HOST).unlink()
        with self.assertRaises(ValueError):
            self.call("read")

    def test_catalog_and_icon_request_boundaries(self):
        data = self.call("catalog")
        self.assertIn("Wood", data["add"]["bag"])
        self.assertIn("SkillUnlock_Kitsunebi", data["add"]["key"])
        self.assertIn("SheepBall", data["pals"])
        self.assertNotIn("Wood", data["add"]["key"])
        with mock.patch.object(icons, "get", return_value=b"png") as read:
            self.assertEqual(self.call("icons", ids=["../private", "Wood"]),
                             {"Wood": "data:image/png;base64," + base64.b64encode(b"png").decode()})
            read.assert_called_once_with("Wood", False)
            self.call("icons", ids=["SheepBall"], pal=True)
            read.assert_called_with("SheepBall", True)
            for ids in (["Wood"] * 33, "Wood"):
                with self.assertRaises(ValueError):
                    self.call("icons", ids=ids)

    def test_stdio_errors_do_not_end_session(self):
        data = b'invalid\n{"rid":2,"op":"read","key":"../"}\n{"rid":3,"op":"list"}\n'
        stdin = mock.Mock(buffer=io.BytesIO(data))
        stdout = mock.Mock(buffer=io.BytesIO())
        with mock.patch.dict(os.environ, LOCALAPPDATA=str(self.root)), \
                mock.patch.object(api.sys, "stdin", stdin), mock.patch.object(api.sys, "stdout", stdout):
            api.main()
        replies = [json.loads(line) for line in stdout.buffer.getvalue().splitlines()]
        self.assertEqual([r["rid"] for r in replies], [None, 2, 3])
        self.assertIn("error", replies[0])
        self.assertIn("error", replies[1])
        self.assertEqual(replies[2]["value"]["worlds"], [])


@unittest.skipUnless(os.environ.get("PALWORKSHOP_TEST_SAVES"), "需要设置 PALWORKSHOP_TEST_SAVES 副本目录")
class TestSaveCopies(unittest.TestCase):
    def test_preview_commit_and_restore_every_copy(self):
        source = Path(os.environ["PALWORKSHOP_TEST_SAVES"]).resolve(strict=True)
        count = 0
        # Enumerate and read only known filenames. No link, alias or filesystem
        # object from the source is ever handed to the write-capable service.
        for _, folder in storage.Storage(source, source).folders():
            initial = storage.readfiles(folder)
            if HOST not in initial:
                continue
            count += 1
            with self.subTest(world=count), tempfile.TemporaryDirectory() as work:
                store, target, key = sandbox(Path(work), initial)

                def call(op, **kwargs):
                    return api.call(store, dict(op=op, key=key, **kwargs))

                state = call("read")
                fields = {}
                for row in state["fields"]:
                    if row["key"] in ("TechnologyPoint", "ExpRate", "PalEggDefaultHatchingTime"):
                        fields[row["key"]] = 2 if row["value"] != 2 else 1
                if not fields and state["fields"]:
                    row = state["fields"][0]
                    fields[row["key"]] = row["max"] if row["value"] == row["min"] else row["min"]
                changes = {}
                slot = next((r for r in state["empty"] if r["container"] == "bag"), None)
                if slot:
                    changes[slot["key"]] = {"id": "Wood", "count": 7}
                special = next((r for r in state["empty"] if r["container"] == "key"), None)
                owned = {r["id"] for r in state["items"] if r["container"] == "key"}
                equipment = next((k for k in call("catalog")["add"]["key"] if k not in owned), None)
                if special and equipment:
                    changes[special["key"]] = {"id": equipment, "count": 1}
                source_pal = next((r for r in state["pals"] if r.get("cloneable")), None)
                if source_pal and state.get("cloneSlots"):
                    changes[source_pal["key"]] = {"clone": True}
                else:
                    source_pal = None
                if not (fields or changes):
                    self.skipTest("这份副本没有支持修改的字段或空背包格")
                args = dict(signature=state["signature"], fields=fields, changes=changes)
                preview = call("preview", **args)
                self.assertEqual(storage.signature(storage.readfiles(target)), state["signature"])
                if source_pal:
                    with self.assertRaises(ValueError):
                        call("commit", **args, seed="0" * 32, digest=preview["digest"])
                    self.assertEqual(storage.signature(storage.readfiles(target)), state["signature"])
                    self.assertEqual(store.history(key), [])
                call("commit", **args, seed=preview["seed"], digest=preview["digest"])
                after = call("read")
                self.assertEqual(after["signature"], preview["digest"])
                self.assertNotEqual(after["signature"], state["signature"])
                self.assertEqual(after["format"], state["format"])
                observed = {r["key"]: r["value"] for r in after["fields"]}
                for name, value in fields.items():
                    self.assertEqual(observed[name], value)
                self.assertEqual(len(after["items"]), len(state["items"]) +
                                 int(bool(slot)) + int(bool(special and equipment)))
                if slot:
                    self.assertTrue(any(r["container"] == "bag" and r["slot"] == slot["slot"]
                                        and r["id"] == "Wood" and r["count"] == 7
                                        for r in after["items"]))
                if special and equipment:
                    self.assertTrue(any(r["container"] == "key" and r["slot"] == special["slot"]
                                        and r["id"] == equipment and r["count"] == 1
                                        for r in after["items"]))
                if source_pal:
                    previous = {r["key"] for r in state["pals"]}
                    new = [r for r in after["pals"] if r["key"] not in previous]
                    self.assertEqual(len(new), 1)
                    self.assertEqual(after["cloneSlots"], state["cloneSlots"] - 1)
                    for attr in ("id", "hp", "attack", "defense", "passives"):
                        self.assertEqual(new[0][attr], source_pal[attr])
                call("restore", signature=after["signature"], id=after["backups"][0]["id"])
                self.assertEqual(storage.signature(storage.readfiles(target)), storage.signature(initial))
                self.assertEqual(storage.signature(storage.readfiles(folder)), storage.signature(initial))
        self.assertGreater(count, 0, "副本目录中没有可读取的房主存档")


if __name__ == "__main__":
    unittest.main()
