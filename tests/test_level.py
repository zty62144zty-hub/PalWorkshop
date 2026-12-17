"""Tiny synthetic worlds. No player data or installed game is required."""

import struct
import unittest

from palworkshop import level


def i(value):
    return struct.pack("<i", value)


def text(value):
    return i(len(value) + 1) + value.encode("ascii") + b"\0"


END = text("None")
HOST = bytes(12) + i(1)
PERSON, BAG, KEY, BOX, PARTY, PAL, GROUP, FOREIGN = (bytes([n]) * 16 for n in range(20, 28))


def tag(name, kind, payload, metadata=b""):
    return (text(name) + text(kind + "Property") + i(len(payload)) + i(0)
            + metadata + b"\0" + payload)


def obj(name, kind, fields):
    return tag(name, "Struct", fields + END, text(kind) + bytes(16))


def guid(name, data):
    return tag(name, "Struct", data, text("Guid") + bytes(16))


def container(name, uid):
    return obj(name, "PalContainerId", guid("ID", uid))


def blob(data, name="RawData"):
    return tag(name, "Array", i(len(data)) + data, text("ByteProperty"))


def mapping(name, rows, key_type="StructProperty"):
    return tag(name, "Map", i(0) + i(len(rows)) + b"".join(k + v + END for k, v in rows),
               text(key_type) + text("StructProperty"))


def array(name, kind, rows):
    inner = tag(name, "Struct", b"".join(row + END for row in rows), text(kind) + bytes(16))
    return tag(name, "Array", i(len(rows)) + inner, text("StructProperty"))


def gvas(player, data):
    kind = "PalWorldPlayer" if player else "PalWorld"
    header = (b"GVAS" + i(3) + i(522) + i(1008) + bytes(10) + text("Engine")
              + i(3) + i(0) + text("/Script/Pal." + kind + "SaveGame"))
    root = obj("SaveData" if player else "worldSaveData", kind + "SaveData", data)
    return header + root + END + i(0)


def individual(player, instance):
    return guid("PlayerUId", player) + guid("InstanceId", instance)


def player(storage=False, extra_reference=False):
    links = container("CommonContainerId", BAG) + container("EssentialContainerId", KEY)
    return gvas(True, guid("PlayerUId", HOST) + obj("IndividualId", "PalInstanceID", individual(HOST, PERSON))
                + obj("InventoryInfo", "PalPlayerDataInventoryInfo", links)
                + container("PalStorageContainerId" if storage else "OtomoCharacterContainerId", PARTY)
                + (blob(PAL, "FutureData") if extra_reference else b""))


def item(idx, amount, name, dynamic=False):
    tail = bytes(51) + bytes([dynamic])
    return (blob(i(idx) + i(amount) + text(name) + tail)
            + blob(i(2) + bytes(40), "CustomVersionData"))


def chest(builder, locked):
    raw = bytearray(261)
    raw[48:64] = GROUP
    raw[-57:-41] = builder
    prefix = "EPalMapObjectConcreteModelModuleType::"
    modules = mapping("ModuleMap", [
        (text(prefix + "ItemContainer"), blob(BOX + bytes(17))),
        (text(prefix + "PasswordLock"), blob(i(1) + bytes(8) + bytes([locked]))),
    ], "EnumProperty")
    return (tag("MapObjectId", "Name", text("ItemChest"))
            + obj("Model", "PalMapObjectModelSaveData", blob(raw))
            + obj("ConcreteModel", "PalMapObjectConcreteModelSaveData", modules))


def world(*, owner=HOST, builder=HOST, locked=False, index=0, duplicate=False,
          storage=False, extra_reference=False, species="SheepBall", imported=None,
          passives=("TestSkill", "SecondSkill")):
    bag = [item(0, 3, "Wood"), item(0 if duplicate else 3, 4, "Stone", dynamic=True)]
    items = mapping("ItemContainerSaveData", [
        (guid("ID", uid) + END, tag("SlotNum", "Int", i(capacity)) + array("Slots", "PalItemSlotSaveData", stack))
        for uid, capacity, stack in ((BAG, 5, bag), (KEY, 3, []), (BOX, 10, [item(5, 7, "Stone")]),
                                     (FOREIGN, 7, [item(0, 99, "Wood")]))
    ])
    version = blob(i(1) + bytes(20), "CustomVersionData")
    slot = tag("SlotIndex", "Int", i(0)) + blob(HOST + PAL + bytes(6)) + version
    party = mapping("CharacterContainerSaveData", [
        (guid("ID", PARTY) + END, tag("bReferenceSlot", "Bool", b"", b"\0")
         + tag("SlotNum", "Int", i(2)) + array("Slots", "PalCharacterSlotSaveData", [slot]))
    ])
    nickname = "测试帕鲁"
    pal = (guid("OwnerPlayerUId", owner) + tag("CharacterID", "Name", text(species))
           + tag("NickName", "Str", i(-len(nickname) - 1) + nickname.encode("utf-16-le") + bytes(2))
           + obj("SlotId", "PalCharacterSlotId", container("ContainerId", PARTY) + tag("SlotIndex", "Int", i(index)))
           + tag("Talent_HP", "Byte", b"\x28", END)
           + tag("Talent_Shot", "Byte", b"\x14", END)
           + tag("PassiveSkillList", "Array", i(len(passives)) + b"".join(map(text, passives)), text("NameProperty")))
    if imported is not None:
        pal += tag("bImportedCharacter", "Bool", b"", bytes([imported]))
    guild = b""
    if storage:
        pal += (tag("Gender", "Enum", text("Male"), text("Gender"))
                + obj("Hp", "FixedPoint64", tag("Value", "Int64", bytes(8)))
                + tag("OwnedTime", "Struct", bytes(8), text("DateTime") + bytes(16))
                + tag("EquipWaza", "Array", i(0), text("EnumProperty"))
                + tag("OldOwnerPlayerUIds", "Array", i(1) + guid("OldOwnerPlayerUIds", HOST), text("StructProperty")))
        raw = GROUP + text("Guild") + i(2) + HOST + PERSON + HOST + PAL + b"unrelated"
        guild = mapping("GroupSaveDataMap", [
            (GROUP, tag("GroupType", "Enum", text("EPalGroupType::Guild"), text("EPalGroupType")) + blob(raw))
        ])
    characters = mapping("CharacterSaveParameterMap", [
        (individual(HOST, uid) + tag("DebugName", "Str", i(0)) + END,
         blob(obj("SaveParameter", "PalIndividualCharacterSaveParameter", data) + END + i(0) + GROUP + i(0)) + version)
        for uid, data in ((PERSON, tag("IsPlayer", "Bool", b"", b"\1")), (PAL, pal))
    ])
    objects = array("MapObjectSaveData", "PalMapObjectSaveData", [chest(builder, locked)])
    future = blob(PAL if extra_reference else b"untouched", "FutureData")
    return gvas(False, characters + party + objects + items + guild + future)


class TestLevel(unittest.TestCase):
    def setUp(self):
        self.src, self.host = world(), player()
        state = level.inspect(self.src, self.host)
        self.items = state["items"]
        self.empties = [row["key"] for row in state["empty"] if row["container"] == "bag"]
        self.keys = [row["key"] for row in state["empty"] if row["container"] == "key"]
        self.pal = state["pals"][0]

    def test_fixed_width_patches_touch_only_requested_bytes(self):
        self.assertEqual([r["editable"] for r in self.items], [True, False, True])
        self.assertEqual((self.pal["nick"], self.pal["defense"]), ("测试帕鲁", None))
        self.assertEqual(level.apply(self.src, self.host, {}), self.src)
        changes = {self.items[0]["key"]: {"count": 9999}, self.items[2]["key"]: {"count": 12},
                   self.pal["key"]: {"hp": 0, "attack": 100}}
        actual = level.apply(self.src, self.host, changes)
        expected = self.src.replace(item(0, 3, "Wood"), item(0, 9999, "Wood"))
        expected = expected.replace(item(5, 7, "Stone"), item(5, 12, "Stone"))
        expected = expected.replace(tag("Talent_HP", "Byte", b"\x28", END), tag("Talent_HP", "Byte", b"\0", END))
        expected = expected.replace(tag("Talent_Shot", "Byte", b"\x14", END), tag("Talent_Shot", "Byte", b"d", END))
        self.assertEqual(actual, expected)

    def test_sparse_insertions_and_variable_length_lists(self):
        changes = {self.empties[1]: {"id": "Stone", "count": 4},
                   self.empties[0]: {"id": "Wood", "count": 6},
                   self.empties[2]: {"id": "Fiber", "count": 8},
                   self.keys[0]: {"id": "SkillUnlock_Kitsunebi", "count": 1},
                   self.pal["key"]: {"passives": ["SecondSkill"], "hp": 99}}
        result = level.apply(self.src, self.host, changes)
        self.assertIn(item(1, 6, "Wood") + END + item(2, 4, "Stone") + END + item(3, 4, "Stone", True), result)
        self.assertIn(blob(b"untouched", "FutureData"), result)
        state = level.inspect(result, self.host)
        self.assertEqual(state["pals"][0]["passives"], ["SecondSkill"])
        self.assertEqual(len(state["items"]), 7)
        with self.assertRaises(ValueError):
            level.apply(result, self.host, {self.keys[1]: changes[self.keys[0]]})

    def test_ownership_and_container_checks(self):
        for src in (world(owner=FOREIGN), world(index=1)):
            self.assertEqual(level.inspect(src, self.host)["pals"], [])
            with self.assertRaises(ValueError):
                level.apply(src, self.host, {self.pal["key"]: {"hp": 100}})
        for src in (world(builder=FOREIGN), world(locked=True)):
            self.assertEqual([r["container"] for r in level.inspect(src, self.host)["items"]], ["bag", "bag"])
        for host in (self.host.replace(HOST, FOREIGN), self.host.replace(PERSON, FOREIGN)):
            with self.assertRaises(ValueError):
                level.inspect(self.src, host)

    def test_read_only_characters_cannot_be_edited_or_cloned(self):
        host = player(storage=True)
        for attrs in (dict(species="Blacksmith01"), dict(species="GYM_BlackGriffon"),
                      dict(species="BOSS_KingWhale_otomo"), dict(species="BOSS_FuturePal"),
                      dict(imported=True), dict(passives=("A", "B", "C", "D", "E"))):
            with self.subTest(attrs=attrs):
                src = world(storage=True, **attrs)
                row = level.inspect(src, host)["pals"][0]
                self.assertFalse(row["editable"])
                self.assertFalse(row["cloneable"])
                for change in ({"hp": 90}, {"passives": []}, {"clone": True}):
                    with self.assertRaises(ValueError):
                        level.apply(src, host, {row["key"]: change})
                # Read-only records must not prevent unrelated inventory edits.
                level.apply(src, host, {self.empties[0]: {"id": "Wood", "count": 1}})

    def test_known_normal_and_alpha_variants_remain_editable(self):
        for species in ("Sheepball", "BOSS_SheepBall"):
            src = world(species=species, imported=False)
            row = level.inspect(src, self.host)["pals"][0]
            self.assertTrue(row["editable"])
            out = level.apply(src, self.host, {row["key"]: {"attack": 87}})
            self.assertEqual(level.inspect(out, self.host)["pals"][0]["attack"], 87)

    def test_duplicate_skills_can_be_preserved_but_not_introduced_or_cloned(self):
        host = player(storage=True)
        names = ["First", "FIRST", "SecondSkill"]
        src = world(storage=True, passives=names)
        row = level.inspect(src, host)["pals"][0]
        self.assertTrue(row["editable"])
        self.assertFalse(row["cloneable"])
        key = row["key"]
        for change in ({"attack": 60}, {"attack": 60, "passives": names}):
            out = level.apply(src, host, {key: change})
            updated = level.inspect(out, host)["pals"][0]
            self.assertEqual(updated["attack"], 60)
            self.assertEqual(updated["passives"], names)
        for change in ({"passives": ["First", "FIRST"]}, {"clone": True}):
            with self.assertRaises(ValueError):
                level.apply(src, host, {key: change})
        out = level.apply(src, host, {key: {"passives": ["First", "None", "SecondSkill"]}})
        self.assertTrue(level.inspect(out, host)["pals"][0]["cloneable"])

    def test_passive_holes_preserve_all_positions_and_do_not_count_as_skills(self):
        names = ["TestSkill", "None", "SecondSkill", "None"]
        src = world(passives=names)
        row = level.inspect(src, self.host)["pals"][0]
        self.assertTrue(row["editable"])
        self.assertEqual(row["passives"], names)
        key = row["key"]
        self.assertEqual(level.apply(src, self.host, {key: {"passives": names}}), src)
        expected = src.replace(tag("Talent_HP", "Byte", b"\x28", END), tag("Talent_HP", "Byte", b"d", END))
        for change in ({"hp": 100}, {"hp": 100, "passives": names}):
            self.assertEqual(level.apply(src, self.host, {key: change}), expected)
        for replacement in (["None", "SecondSkill", "None", "TestSkill"], ["None", "TestSkill"], []):
            out = level.apply(src, self.host, {key: {"passives": replacement}})
            self.assertEqual(level.inspect(out, self.host)["pals"][0]["passives"], replacement)
        for invalid in (["None", "TestSkill", "None", "TestSkill"], ["None"] * 5,
                        ["None", "Unknown"], ["NONE"], [""], [None]):
            with self.assertRaises(ValueError):
                level.apply(src, self.host, {key: {"passives": invalid}})

    def test_clone_requires_storage_and_consistent_references(self):
        host, src = player(storage=True), world(storage=True)
        info = level.inspect(src, host)
        self.assertEqual(info["cloneSlots"], 1)
        self.assertTrue(info["pals"][0]["cloneable"])
        self.assertFalse(self.pal["cloneable"])
        key = info["pals"][0]["key"]
        edits = {key: {"clone": True}, self.empties[0]: {"id": "Stone", "count": 42}}
        result = level.apply(src, host, edits, "1a" * 16)
        self.assertEqual(result, level.apply(src, host, edits, "1a" * 16))
        self.assertNotEqual(result, level.apply(src, host, edits, "1b" * 16))
        new = level.inspect(result, host)
        self.assertEqual(new["cloneSlots"], 0)
        original, created = new["pals"]
        self.assertEqual(created, dict(original, key=created["key"], slot=2))
        self.assertNotEqual(created["key"], key)
        self.assertEqual(result.count(bytes.fromhex(created["key"][4:])), 3)
        self.assertIn(b"unrelated", result)
        with self.assertRaises(ValueError):
            level.apply(result, host, {key: {"clone": True}})
        for linked_src, linked_host in ((world(storage=True, extra_reference=True), host),
                                        (src, player(storage=True, extra_reference=True))):
            self.assertFalse(level.inspect(linked_src, linked_host)["pals"][0]["cloneable"])
            with self.assertRaises(ValueError):
                level.apply(linked_src, linked_host, edits)
        with self.assertRaises(ValueError):
            level.apply(src, host, {key: {"clone": True, "hp": 88}})
        with self.assertRaises(ValueError):
            level.apply(self.src, self.host, edits)

    def test_reject_untrusted_edits(self):
        invalid = [
            ("made-up", {"count": 10}), (self.items[1]["key"], {"count": 8}),
            (self.items[0]["key"], {"count": True}), (self.items[0]["key"], {"count": 10000}),
            (self.pal["key"], {"attack": -1}), (self.pal["key"], {"hp": 101}),
            (self.pal["key"], {"defense": 42}), (self.pal["key"], {"passives": ["Unknown"]}),
            (self.pal["key"], {"passives": ["TestSkill"] * 2}),
            (self.keys[0], {"id": "Wood", "count": 1}),
            (self.keys[0], {"id": "SkillUnlock_Kitsunebi", "count": 2}),
            (self.empties[0], {"id": "ClothArmor", "count": 1}),
            (self.empties[0], {"id": "Missing", "count": 1}),
        ]
        for key, edits in invalid:
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                level.apply(self.src, self.host, {key: edits})

    def test_reject_malformed_streams(self):
        for src in (world(duplicate=True), self.src[:-1], self.src + b"x", self.src[:100],
                    self.src.replace(text("Wood"), i(-2**31) + b"Wood\0")):
            with self.assertRaises(ValueError):
                level.inspect(src, self.host)


if __name__ == "__main__":
    unittest.main()
