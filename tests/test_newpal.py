"""New Pal creation against synthetic worlds, including a completely empty terminal."""

import struct
import unittest

from palworkshop import catalog, level, newpal

if __package__:
    from . import test_level as f
else:
    import test_level as f


def empty_world(capacity=4, revision=106683, member=f.PERSON):
    items = f.mapping("ItemContainerSaveData", [
        (f.guid("ID", uid) + f.END, f.tag("SlotNum", "Int", f.i(4))
         + f.array("Slots", "PalItemSlotSaveData", [f.item(0, 3, "Wood")] if uid == f.BAG else []))
        for uid in (f.BAG, f.KEY)
    ])
    terminal = f.mapping("CharacterContainerSaveData", [
        (f.guid("ID", f.PARTY) + f.END, f.tag("bReferenceSlot", "Bool", b"", b"\0")
         + f.tag("SlotNum", "Int", f.i(capacity)) + f.array("Slots", "PalCharacterSlotSaveData", []))
    ])
    guild = f.mapping("GroupSaveDataMap", [
        (f.GROUP, f.tag("GroupType", "Enum", f.text("EPalGroupType::Guild"), f.text("EPalGroupType"))
         + f.blob(f.GROUP + f.text("Guild") + f.i(1) + f.HOST + member + b"extra"))
    ])
    param = f.obj("SaveParameter", "PalIndividualCharacterSaveParameter", f.tag("IsPlayer", "Bool", b"", b"\1"))
    characters = f.mapping("CharacterSaveParameterMap", [
        (f.individual(f.HOST, f.PERSON) + f.tag("DebugName", "Str", f.i(0)) + f.END,
         f.blob(param + f.END + f.i(0) + f.GROUP + f.i(0)))
    ])
    return f.gvas(False, characters + terminal + guild + items, revision)


def pal(**changes):
    base = dict(id="Anubis", sex="F", level=42, nick="桃桃一号", hp=100, attack=80, defense=0,
                passives=["Legend", "None", "Witch", "Invader"], actives=["AirCanon", "DragonMeteor"])
    return base | changes


class TestNewPal(unittest.TestCase):
    def setUp(self):
        self.host = f.player(storage=True)
        self.src = empty_world()

    def test_all_species_have_a_valid_recommended_skill(self):
        starters = catalog.CATALOG["starters"]
        self.assertEqual(starters.keys(), catalog.PALS.keys())
        self.assertLessEqual(set(starters.values()), catalog.CATALOG["actives"].keys())
        self.assertEqual(starters["SheepBall"], "Unique_SheepBall_Roll")
        self.assertEqual(starters["PinkCat"], "Unique_PinkCat_CatPunch")
        self.assertEqual(starters["Anubis"], "StoneShotgun")
        self.assertEqual(starters["WorldTreeDragon"], "Unique_WorldTreeDragon_PaldiumShot")

    def create(self, params, source=None):
        return level.apply(source or self.src, self.host, {"create:1": params}, "1" * 32)

    def test_creation_without_any_owned_pals(self):
        before = level.inspect(self.src, self.host)
        self.assertEqual(before["pals"], [])
        self.assertEqual(before["createLevelMax"], 80)
        expected = pal()
        out = self.create(expected)
        self.assertEqual(self.create(expected), out)
        after = level.inspect(out, self.host)
        self.assertEqual(after["cloneSlots"], 3)
        row, = after["pals"]
        self.assertEqual({k: row[k] for k in expected}, expected)
        self.assertEqual(row["learned"], expected["actives"])
        self.assertEqual((row["container"], row["slot"], row["exp"]), ("storage", 1, 621186))
        self.assertTrue(row["cloneable"] and row["editable"] and row["activeEditable"])
        snap = level._Snapshot(out, self.host)
        _, fields, _, _ = snap.pals[row["key"]]
        instance = bytes.fromhex(row["key"][4:])
        self.assertEqual(out.count(instance), 3)
        self.assertIn((f.HOST, instance), snap.guild.members)
        self.assertEqual(level._guid(out, fields, "OwnerPlayerUId"), f.HOST)
        self.assertEqual(level._moves(out, fields, "MasteredWaza"), expected["actives"])
        self.assertEqual(level._string(out, fields, "FilteredNickName", "StrProperty"), expected["nick"])
        self.assertEqual(level._guid(out, fields, "LastNickNameModifierPlayerUid"), f.HOST)
        # Active skills can be replaced without losing those selected at creation.
        edited = level.apply(out, self.host, {row["key"]: dict(actives=["MudShot"], passives=["Rare"])})
        updated, = level.inspect(edited, self.host)["pals"]
        self.assertEqual(updated["actives"], ["MudShot"])
        self.assertEqual(updated["passives"], ["Rare"])
        self.assertEqual(set(updated["learned"]), {"AirCanon", "DragonMeteor", "MudShot"})

    def test_mixed_creation_clone_and_item_order(self):
        out = self.create(pal())
        initial = level.inspect(out, self.host)
        source = initial["pals"][0]["key"]
        item = next(e["key"] for e in initial["empty"] if e["container"] == "bag")
        edits = {source: dict(clone=True), "create:10": pal(id="PinkCat", nick="十"),
                 item: dict(id="Stone", count=8), "create:2": pal(id="SheepBall", nick="二")}
        out = level.apply(out, self.host, edits)
        result = level.inspect(out, self.host)
        self.assertEqual([r["id"] for r in result["pals"]], ["Anubis", "SheepBall", "PinkCat", "Anubis"])
        self.assertEqual([r["slot"] for r in result["pals"]], [1, 2, 3, 4])
        self.assertEqual(len({r["key"] for r in result["pals"]}), 4)
        self.assertEqual(result["cloneSlots"], 0)
        self.assertIsNone(result["createLevelMax"])
        self.assertTrue(any(r["id"] == "Stone" and r["count"] == 8 for r in result["items"]))
        with self.assertRaises(ValueError):
            self.create(pal(), out)

    def test_both_revision_families_and_health(self):
        for revision, cap, threshold in ((90464, 65, 32706331), (106683, 80, 144829235)):
            src = empty_world(revision=revision)
            self.assertEqual(level.inspect(src, self.host)["createLevelMax"], cap)
            first = pal(id="FlyingManta", sex="M", nick="", hp=76, level=1, passives=[])
            out = level.apply(src, self.host, {"create:1": first, "create:2": pal(level=cap)})
            a, b = level.inspect(out, self.host)["pals"]
            self.assertEqual({k: a[k] for k in first}, first)
            self.assertEqual((a["exp"], b["exp"]), (0, threshold))
            _, fields, _, _ = level._Snapshot(out, self.host).pals[a["key"]]
            hp = level._object(out, fields, "Hp", "FixedPoint64")["Value"]
            self.assertEqual(struct.unpack_from("<q", out, hp.data)[0], 554000)
            with self.assertRaises(ValueError):
                self.create(pal(level=cap + 1), src)

    def test_entire_catalogue_in_one_world(self):
        self.assertEqual(set(catalog.PALS), set(newpal._STATS))
        self.assertEqual(len(newpal._STATS), 301)
        active = list(catalog.CATALOG["actives"])
        passive = list(catalog.CATALOG["passives"])
        edits = {}
        for i, species in enumerate(catalog.PALS):
            edits["create:" + str(i)] = pal(
                id=species, nick="", passives=passive[4 * i:4 * i + 4],
                actives=active[3 * i:3 * i + 3] or ["AirCanon"])
        out = level.apply(empty_world(capacity=301), self.host, edits)
        rows = level.inspect(out, self.host)["pals"]
        self.assertEqual([p["id"] for p in rows], list(catalog.PALS))
        self.assertEqual({m for p in rows for m in p["learned"]}, set(active))
        self.assertEqual({m for p in rows for m in p["passives"]}, set(passive))

    def test_reject_invalid_and_foreign_values(self):
        for change in [
                {"id": "BOSS_SheepBall"}, {"id": "Unknown"}, {"id": []}, {"sex": "Male"},
                {"sex": True}, {"level": 0}, {"level": False}, {"level": 81}, {"hp": -1},
                {"attack": True}, {"defense": 101}, {"nick": " 桃"}, {"nick": "桃" * 15},
                {"actives": []}, {"actives": ["Unknown"]}, {"actives": [["AirCanon"]]},
                {"actives": ["AirCanon", "AirCanon"]}, {"passives": ["Legend", "Legend"]},
                {"passives": ["Unknown"]}, {"passives": ["None"] * 5}, {"clone": True},
                {"OwnerPlayerUId": "arbitrary"}, {"SlotId": 1}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.create(pal(**change))
        for src in [empty_world(0), empty_world(revision=123456), empty_world(member=f.FOREIGN)]:
            with self.assertRaises(ValueError):
                self.create(pal(), src)
        with self.assertRaises(ValueError):
            level.apply(empty_world(1), self.host, {"create:1": pal(), "create:2": pal()})
        with self.assertRaises(ValueError):
            level.apply(self.src, self.host, {"create:bad": pal()})
        with self.assertRaises(ValueError):
            self.create(pal(), self.create(pal()))  # duplicate seed and request ID


if __name__ == "__main__":
    unittest.main()
