"""Isolated worlds for work assignments and technical handbook rank changes."""

import unittest

from palworkshop import level as lv

if __package__:
    from . import test_level as f
else:
    import test_level as f

CAMP = bytes([45]) * 16
PAL_ID = "pal:" + f.PAL.hex()
RANKS = "GotWorkSuitabilityAddRankList"


def rank(job, n, extension=b""):
    return (f.tag("WorkSuitability", "Enum", f.text("EPalWorkSuitability::" + job), f.text("EPalWorkSuitability"))
            + f.tag("Rank", "Int", f.i(n)) + extension)


def bonuses(*entries):
    return f.array(RANKS, "PalWorkSuitabilityInfo", list(entries))


class TestWorkRanks(unittest.TestCase):
    def setUp(self):
        self.host = f.player()
        self.start = f.world(revision=106683, profile=b"", species="BOSS_Anubis")

    def read(self, source):
        return lv.inspect(source, self.host)["pals"][0]

    def write(self, source, jobs):
        return lv.apply(source, self.host, {PAL_ID: {"jobs": jobs}})

    def test_roundtrip_and_independent_wire_format(self):
        pal = self.read(self.start)
        self.assertTrue(pal["jobsEditable"])
        self.assertFalse(pal["jobsLegacy"])
        self.assertEqual(pal["jobs"], {"手工": 6, "采矿": 6, "搬运": 4})
        changed = self.write(self.start, {"手工": 6, "采矿": 7, "搬运": 6})
        self.assertEqual(self.read(changed)["jobs"], {"手工": 6, "采矿": 7, "搬运": 6})
        self.assertIn(bonuses(rank("Mining", 1), rank("Transport", 2)), changed)
        top = self.write(changed, pal["jobMax"])
        self.assertEqual(self.read(top)["jobs"], {"手工": 10, "采矿": 10, "搬运": 10})
        self.assertIn(bonuses(rank("Mining", 4), rank("Transport", 6), rank("Handcraft", 4)), top)
        self.assertEqual(self.write(top, pal["jobBase"]), self.start)

    def test_early_access_uses_permanent_bonuses_only(self):
        src = f.world(revision=90464, species="Anubis", profile=bonuses(rank("Mining", 1), rank("Transport", 2)))
        pal = self.read(src)
        self.assertTrue(pal["jobsLegacy"])
        self.assertEqual(pal["jobs"], {"手工": 0, "采矿": 1, "搬运": 2})
        with self.assertRaises(ValueError):
            self.write(src, dict(pal["jobs"], 搬运=5))
        out = self.write(src, dict(pal["jobs"], 采矿=4))
        self.assertEqual(self.read(out)["jobs"]["采矿"], 4)
        self.assertEqual(src, self.write(out, pal["jobs"]))

    def test_exact_shape_and_range(self):
        baseline = self.read(self.start)["jobs"]
        for jobs in ([], None, {}, {"手工": 7}, dict(baseline, 浇水=1), dict(baseline, 手工=True),
                     dict(baseline, 手工=11), dict(baseline, 手工=5), dict(baseline, 手工=7.0)):
            with self.subTest(jobs=jobs), self.assertRaises(ValueError):
                self.write(self.start, jobs)
        for src in (f.world(revision=9999), f.world(revision=106683, imported=True)):
            row = self.read(src)
            self.assertFalse(row["jobsEditable"])
            with self.assertRaises(ValueError):
                self.write(src, row["jobs"])

    def test_unknown_or_malformed_bonus_data_stays_intact(self):
        for profile in (bonuses(rank("Watering", 1)), bonuses(rank("Transport", 0)),
                        bonuses(rank("Transport", 2), rank("Transport", 1)),
                        bonuses(rank("Mining", 1, f.blob(b"future", "Extension"))),
                        bonuses(rank("NewJob", 1)), bonuses(rank("Handcraft", 6)),
                        f.tag(RANKS, "Array", f.i(9999), f.text("StructProperty"))):
            with self.subTest(profile=profile[:50]):
                src = f.world(revision=106683, profile=profile, species="Anubis")
                row = self.read(src)
                self.assertFalse(row["jobsEditable"])
                self.assertIn(profile, lv.apply(src, self.host, {PAL_ID: {"hp": 38}}))
                with self.assertRaises(ValueError):
                    self.write(src, row["jobBase"])

    def test_well_formed_work_bonuses_allow_cloning(self):
        data = f.world(revision=106683, profile=bonuses(rank("Transport", 1)), storage=True)
        host = f.player(storage=True)
        self.assertTrue(lv.inspect(data, host)["pals"][0]["cloneable"])
        out = lv.apply(data, host, {PAL_ID: {"clone": True}})
        self.assertEqual(out.count(bonuses(rank("Transport", 1))), 2)
        invalid = f.world(revision=106683, profile=bonuses(rank("Future", 1)), storage=True)
        self.assertFalse(lv.inspect(invalid, host)["pals"][0]["cloneable"])


def base_world(*, camp_group=f.GROUP, trailer=f.GROUP, character=f.HOST, owner=None, worker_slot=0,
               member=f.PAL, registered=CAMP, director=CAMP, duplicate=False, foreign_ref=False,
               imported=False, history=f.HOST):
    items = f.mapping("ItemContainerSaveData", [
        (f.guid("ID", uid) + f.END, f.tag("SlotNum", "Int", f.i(3)) + f.array("Slots", "PalItemSlotSaveData", []))
        for uid in (f.BAG, f.KEY)
    ])
    slot = f.tag("SlotIndex", "Int", f.i(0)) + f.blob(character + f.PAL + bytes(6))
    containers = f.mapping("CharacterContainerSaveData", [
        (f.guid("ID", uid) + f.END, f.tag("bReferenceSlot", "Bool", b"", bytes([uid == f.BOX and foreign_ref]))
         + f.tag("SlotNum", "Int", f.i(4)) + f.array("Slots", "PalCharacterSlotSaveData", slots))
        for uid, slots in ((f.PARTY, []), (f.BOX, [slot]), (f.FOREIGN, [slot] if duplicate else []))
    ])
    workers = director + bytes(82) + f.BOX + f.i(0)
    body = CAMP + f.text("A label of arbitrary length") + bytes(85) + camp_group + bytes(100)
    camps = f.mapping("BaseCampSaveData", [
        (CAMP, f.obj("WorkerDirector", "PalBaseCampSaveData_WorkerDirector", f.blob(workers)) + f.blob(body))
    ])
    group_data = (f.GROUP + f.text("Guild") + f.i(2) + f.HOST + f.PERSON + character + member
                  + bytes(5) + f.i(1) + registered + b"preserved")
    guild = f.mapping("GroupSaveDataMap", [
        (f.GROUP, f.tag("GroupType", "Enum", f.text("EPalGroupType::Guild"), f.text("EPalGroupType"))
         + f.blob(group_data))
    ])
    pal = (f.tag("CharacterID", "Name", f.text("Anubis"))
           + f.tag("Gender", "Enum", f.text("EPalGenderType::Male"), f.text("EPalGenderType"))
           + f.tag("Talent_HP", "Byte", b"\x28", f.END)
           + f.tag("OldOwnerPlayerUIds", "Array", f.i(1) + f.guid("OldOwnerPlayerUIds", history),
                   f.text("StructProperty"))
           + f.obj("SlotId", "PalCharacterSlotId",
                   f.container("ContainerId", f.BOX) + f.tag("SlotIndex", "Int", f.i(worker_slot)))
           + f.blob(b"unrelated", "FutureData"))
    if owner is not None:
        pal += f.guid("OwnerPlayerUId", owner)
    if imported:
        pal += f.tag("bImportedCharacter", "Bool", b"", b"\1")
    actors = [(f.HOST, f.PERSON, f.tag("IsPlayer", "Bool", b"", b"\1"), f.GROUP),
              (character, f.PAL, pal, trailer)]
    characters = f.mapping("CharacterSaveParameterMap", [
        (f.individual(player, uid) + f.tag("DebugName", "Str", f.i(0)) + f.END,
         f.blob(f.obj("SaveParameter", "PalIndividualCharacterSaveParameter", props) + f.END
                + f.i(0) + gid + f.i(0)))
        for player, uid, props, gid in actors
    ])
    return f.gvas(False, characters + containers + guild + camps + items, revision=106683)


class TestBaseWorkers(unittest.TestCase):
    def setUp(self):
        self.host = f.player(storage=True)

    def test_shared_worker_slot_history_and_profile(self):
        for params in ({}, {"character": bytes(16)}, {"owner": f.HOST}, {"history": f.FOREIGN}):
            src = base_world(**params)
            before = lv.inspect(src, self.host)
            self.assertEqual(before["createLevelMax"], 80)
            self.assertEqual(len(before["pals"]), 1)
            p = before["pals"][0]
            self.assertEqual((p["container"], p["box"], p["slot"], p["sex"]), ("base", 1, 1, "M"))
            self.assertTrue(p["editable"])
            self.assertFalse(p["cloneable"])
            values = {"jobs": p["jobMax"], "nick": "小桃", "hp": 100, "passives": ["Legend"],
                      "actives": ["AirCanon"], "stars": 3, "level": 35}
            changed = lv.apply(src, self.host, {PAL_ID: values})
            self.assertIn(f.blob(b"unrelated", "FutureData"), changed)
            old = lv._Snapshot(src, self.host)
            new = lv._Snapshot(changed, self.host)
            for key, tag in old.world.items():
                if key == "CharacterSaveParameterMap":
                    continue
                after = new.world[key]
                self.assertEqual(src[tag.start:tag.end], changed[after.start:after.end])
            for key, value in values.items():
                self.assertEqual(new.pals[PAL_ID][0][key], value)
            with self.assertRaises(ValueError):
                lv.apply(src, self.host, {PAL_ID: {"clone": True}})

    def test_exclude_foreign_or_unverifiable_worker(self):
        for args in ({"camp_group": f.FOREIGN}, {"trailer": f.FOREIGN}, {"owner": f.FOREIGN},
                     {"worker_slot": 1}, {"character": f.FOREIGN}, {"registered": f.FOREIGN},
                     {"director": f.FOREIGN}, {"member": f.FOREIGN}, {"duplicate": True},
                     {"foreign_ref": True}, {"history": bytes(16)}):
            with self.subTest(**args):
                src = base_world(**args)
                state = lv.inspect(src, self.host)
                self.assertFalse(state["pals"])
                self.assertEqual(state["createLevelMax"], 80)
                with self.assertRaises(ValueError):
                    lv.apply(src, self.host, {PAL_ID: {"hp": 80}})

    def test_keep_imported_workers_read_only(self):
        src = base_world(imported=True)
        row = lv.inspect(src, self.host)["pals"][0]
        self.assertEqual(row["container"], "base")
        self.assertFalse(row["editable"])
        self.assertFalse(row["jobsEditable"])
        with self.assertRaises(ValueError):
            lv.apply(src, self.host, {PAL_ID: {"jobs": row["jobs"]}})
