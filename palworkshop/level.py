"""Bounded reader and targeted edits for a Steam host's uncompressed Level.sav.

Only open tagged objects that lead to the host's containers and Pals. Preserve
unknown fields, GUIDs, binary payloads and custom versions byte for byte.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import struct
import uuid

from .catalog import ITEMS, PALS

_INT = struct.Struct("<i")
_ZERO = bytes(16)
_HOST = bytes(12) + _INT.pack(1)
_NONE = b"\x05\0\0\0None\0"
_ITEM_NAMES = {name.casefold(): name for name in ITEMS}
_SPECIES = {name.casefold() for name in PALS}
_TALENTS = {"hp": "Talent_HP", "attack": "Talent_Shot", "defense": "Talent_Defense"}
_BAGS = {"CommonContainerId": "bag", "EssentialContainerId": "key", "FoodEquipContainerId": "food"}
_PAL_BOXES = {"PalStorageContainerId": "storage", "OtomoCharacterContainerId": "party"}
_CHESTS = {"ItemChest": 10, "ItemChest_02": 24, "ItemChest_03": 40, "ItemChest_04": 54}
# Exclude imported, traded, working, injured, arena, boss and other special
# records. Copying a new field could duplicate a unique external reference.
_COPY_FIELDS = frozenset("""
    CharacterID Gender Level Exp EquipWaza MasteredWaza Hp Talent_HP Talent_Shot Talent_Defense
    FullStomach PassiveSkillList OwnedTime OwnerPlayerUId OldOwnerPlayerUIds SlotId
    GotStatusPointList GotExStatusPointList LastJumpedLocation LastNickNameModifierPlayerUid
    FriendshipPoint FriendshipOtomoSec FriendshipActiveOtomoSec FriendshipBasecampSec
    NickName FilteredNickName Rank Rank_HP Rank_Attack Rank_Defence
""".split())


def addable(item_id: str, container: str) -> bool:
    """Only catalogued stacks without per-instance IDs, timers or extra state."""
    item = ITEMS.get(item_id) if isinstance(item_id, str) else None
    if not item or item["status"] != 0 or item["stack"] <= 1:
        return False
    if container == "key":
        return item["sub"] == "伙伴装备" and item_id.startswith("SkillUnlock_")
    if container == "bag":
        return (item["group"] in {"资源材料", "帕鲁球", "弹药", "技能果实", "设计图"}
                or item["group"] == "消耗品" and item["sub"] not in {"藏宝图", "其他道具"})
    return False


def _check(ok, reason="存档结构不匹配，已停止编辑"):
    if not ok:
        raise ValueError(reason)


@dataclass(frozen=True, slots=True)
class _Tag:
    start: int
    name: str
    kind: str
    inner: str
    size_pos: int
    data: int
    end: int

    @property
    def size(self):
        return self.end - self.data

    def reader(self, src):
        return _Reader(src, self.data, self.end)


class _Reader:
    """Unreal tagged properties. Every nested payload has its own hard end."""

    __slots__ = ("src", "pos", "end")

    def __init__(self, src, pos=0, end=None):
        self.src = src
        self.pos = pos
        self.end = len(src) if end is None else end
        _check(0 <= pos <= self.end <= len(src))

    def finish(self):
        _check(self.pos == self.end)

    def skip(self, n):
        _check(0 <= n <= self.end - self.pos)
        self.pos += n

    def take(self, n):
        self.skip(n)
        return self.src[self.pos-n:self.pos]

    def integer(self):
        self.skip(4)
        return _INT.unpack_from(self.src, self.pos - 4)[0]

    def string(self):
        size = self.integer()
        if size == 0:
            return ""
        _check(abs(size) <= 65536)
        if size < 0:
            raw = self.take(-2 * size)
            _check(raw.endswith(b"\0\0"))
            return raw[:-2].decode("utf-16-le")
        raw = self.take(size)
        _check(raw.endswith(b"\0"))
        return raw[:-1].decode("utf-8")

    def tag(self):
        start = self.pos
        name = self.string()
        if name == "None":
            return None
        kind = self.string()
        pos = self.pos
        size = self.integer()
        _check(self.integer() == 0)
        inner = ""
        if kind == "StructProperty":
            inner = self.string()
            self.skip(16)
        elif kind in ("ArrayProperty", "SetProperty", "ByteProperty", "EnumProperty"):
            inner = self.string()
        elif kind == "MapProperty":
            inner = self.string() + "/" + self.string()
        elif kind == "BoolProperty":
            self.skip(1)
        flag = self.take(1)[0]
        _check(flag in (0, 1))
        self.skip(flag * 16)
        data = self.pos
        self.skip(size)
        return _Tag(start, name, kind, inner, pos, data, self.pos)

    def properties(self, *, exact=False):
        fields = {}
        while (tag := self.tag()) is not None:
            _check(tag.name and tag.name not in fields)
            fields[tag.name] = tag
        if exact:
            self.finish()
        return fields


def _field(fields, name, kind, inner=None):
    tag = fields.get(name)
    _check(tag and tag.kind == kind and (inner is None or tag.inner == inner))
    return tag


def _root(src, player=False):
    reader = _Reader(src)
    _check(reader.take(16) == b"GVAS" + struct.pack("<iii", 3, 522, 1008),
           "不支持此 GVAS 版本")
    reader.skip(10)
    reader.string()
    _check(reader.integer() == 3)
    reader.skip(20 * reader.integer())
    name = "PalWorldPlayerSaveGame" if player else "PalWorldSaveGame"
    _check(reader.string() == "/Script/Pal." + name)
    fields = reader.properties()
    _check(reader.take(4) == bytes(4))
    reader.finish()
    return _field(fields, "SaveData" if player else "worldSaveData", "StructProperty")


def _entries(src, fields, name):
    tag = _field(fields, name, "MapProperty", "StructProperty/StructProperty")
    reader = tag.reader(src)
    _check(reader.integer() == 0)
    count = reader.integer()
    _check(0 <= count <= tag.size // 18)
    for _ in range(count):
        yield reader.properties(), reader.properties()
    reader.finish()


def _raw(src, fields):
    tag = _field(fields, "RawData", "ArrayProperty", "ByteProperty")
    reader = tag.reader(src)
    _check(reader.integer() == tag.size - 4)
    return reader


def _object(src, fields, name, inner):
    return _field(fields, name, "StructProperty", inner).reader(src).properties(exact=True)


def _guid(src, fields, name):
    tag = _field(fields, name, "StructProperty", "Guid")
    _check(tag.size == 16)
    return src[tag.data:tag.end]


def _container(src, fields, name):
    return _guid(src, _object(src, fields, name, "PalContainerId"), "ID")


def _int(src, fields, name):
    tag = _field(fields, name, "IntProperty")
    _check(tag.size == 4)
    return tag.reader(src).integer()


def _string(src, fields, name, kind="NameProperty"):
    reader = _field(fields, name, kind).reader(src)
    text = reader.string()
    reader.finish()
    return text


def _byte(src, fields, name, default=None):
    if name not in fields:
        return default
    tag = _field(fields, name, "ByteProperty", "None")
    _check(tag.size == 1)
    return src[tag.data]


def _array(src, fields, name, inner):
    reader = _field(fields, name, "ArrayProperty", "StructProperty").reader(src)
    count = reader.integer()
    tag = reader.tag()
    reader.finish()
    _check(tag and tag.name == name and tag.kind == "StructProperty" and tag.inner == inner)
    _check(0 <= count <= tag.size // len(_NONE))
    return tag, count, tag.reader(src)


def _containers(src, world, field, wanted):
    found = set()
    for key, fields in _entries(src, world, field):
        uid = _guid(src, key, "ID")
        if uid in wanted:
            _check(uid not in found, "重复的容器编号")
            found.add(uid)
            yield uid, fields


@dataclass(frozen=True, slots=True)
class _Record:
    start: int
    end: int
    guid_at: int
    index_at: int

    def copy(self, src, new_guid, new_index):
        data = bytearray(src[self.start:self.end])
        pos = self.guid_at - self.start
        data[pos:pos + 16] = new_guid
        _INT.pack_into(data, self.index_at - self.start, new_index)
        return bytes(data)


@dataclass(frozen=True, slots=True)
class _Storage:
    slots: _Tag
    inner: _Tag
    records: dict
    vacancies: list


@dataclass(frozen=True, slots=True)
class _Guild:
    raw: _Tag
    count_at: int
    insert_at: int
    members: set


def _guild(src, world, group):
    if not group or group == _ZERO or "GroupSaveDataMap" not in world:
        return None
    tag = _field(world, "GroupSaveDataMap", "MapProperty", "StructProperty/StructProperty")
    reader = tag.reader(src)
    _check(reader.integer() == 0)
    count = reader.integer()
    _check(0 <= count <= tag.size // 25)
    guild = None
    for _ in range(count):
        uid = reader.take(16)
        fields = reader.properties()
        if uid != group:
            continue
        _check(guild is None and _string(src, fields, "GroupType", "EnumProperty") == "EPalGroupType::Guild")
        raw = _raw(src, fields)
        _check(raw.take(16) == group)
        raw.string()  # Group name
        count_at = raw.pos
        length = raw.integer()
        _check(0 < length <= (raw.end - raw.pos) // 32)
        members = {(raw.take(16), raw.take(16)) for _ in range(length)}
        _check(len(members) == length)
        guild = _Guild(fields["RawData"], count_at, raw.pos, members)
    reader.finish()
    return guild


def _pal_slots(src, world, wanted):
    slots = {}
    storage = None
    for uid, fields in _containers(src, world, "CharacterContainerSaveData", wanted):
        capacity = _int(src, fields, "SlotNum")
        tag, count, reader = _array(src, fields, "Slots", "PalCharacterSlotSaveData")
        _check(0 <= count <= capacity)
        occupied = {}
        records = {}
        for _ in range(count):
            start = reader.pos
            slot = reader.properties()
            idx = _int(src, slot, "SlotIndex")
            raw = _raw(src, slot)
            player, instance = raw.take(16), raw.take(16)
            _check(0 <= idx < capacity and (uid, idx) not in slots)
            slots[uid, idx] = (player, instance)
            occupied[idx] = start
            if (tuple(slot) == ("SlotIndex", "RawData", "CustomVersionData") and player == _HOST
                    and instance != _ZERO and src[raw.pos:raw.end] == bytes(6)):
                records[idx] = _Record(start, reader.pos, raw.pos - 16, slot["SlotIndex"].data)
        reader.finish()
        ref = fields.get("bReferenceSlot")
        if (wanted[uid] == "storage" and capacity <= 4096 and list(occupied) == sorted(occupied)
                and ref and ref.kind == "BoolProperty" and ref.size == 0
                and src[ref.size_pos:ref.data] == bytes(10)):
            vacancies = []
            insert = tag.end
            for idx in reversed(range(capacity)):
                if idx in occupied:
                    insert = occupied[idx]
                else:
                    vacancies.append((idx, insert))
            storage = _Storage(fields["Slots"], tag, records, vacancies[::-1])
    return slots, storage


def _template(src, key, value, fields, slot, species):
    if (species.casefold() not in _SPECIES or not fields.keys() <= _COPY_FIELDS
            or not {"Hp", "Gender", "OwnedTime", "EquipWaza", "OldOwnerPlayerUIds"} <= fields.keys()
            or tuple(key) != ("PlayerUId", "InstanceId", "DebugName")
            or tuple(value) != ("RawData", "CustomVersionData")
            or tuple(slot) != ("ContainerId", "SlotIndex")
            or _string(src, key, "DebugName", "StrProperty")):
        return None
    _, count, owners = _array(src, fields, "OldOwnerPlayerUIds", "Guid")
    if count != 1 or owners.take(16) != _HOST or owners.pos != owners.end:
        return None
    return _Record(key["PlayerUId"].start, value["CustomVersionData"].end + len(_NONE),
                   key["InstanceId"].data, slot["SlotIndex"].data)


def _passives(src, fields):
    if "PassiveSkillList" not in fields:
        return []
    reader = _field(fields, "PassiveSkillList", "ArrayProperty", "NameProperty").reader(src)
    count = reader.integer()
    _check(0 <= count <= 128)
    names = [reader.string() for _ in range(count)]
    reader.finish()
    return names


def _valid_passives(names, *, unique=True):
    # "None" is an empty position in the game's NameProperty array, not a skill.
    if not isinstance(names, list) or len(names) > 4:
        return False
    seen = set()
    for name in names:
        if not isinstance(name, str) or not name or not name.isascii() or "\0" in name:
            return False
        if name == "None":
            continue
        key = name.casefold()
        if key == "none" or (unique and key in seen):
            return False
        seen.add(key)
    return True


def _editable_pal(src, fields, species, passives):
    # The owner's containers can also hold captured NPCs and special characters.
    # Only regular catalogue entries and their identified alpha variants qualify.
    # Preserve existing duplicate skills when only changing talents. Do not
    # propagate them to a newly created character or a replacement skill list.
    if (species.casefold().removeprefix("boss_") not in _SPECIES
            or not _valid_passives(passives, unique=False)):
        return False
    imported = fields.get("bImportedCharacter")
    return imported is None or (imported.kind == "BoolProperty" and imported.size == 0
                                and src[imported.size_pos:imported.data] == bytes(10))


def _only_known_refs(src, host, token):
    # The character map, storage slot and guild are the three known references.
    instance = bytes.fromhex(token[4:])
    return instance not in host and src.count(instance) == 3


def _chests(src, world, group):
    """Host-built standard chests only. Never scan all item containers as storage."""
    if not group or group == _ZERO or "MapObjectSaveData" not in world:
        return {}
    _, count, objects = _array(src, world, "MapObjectSaveData", "PalMapObjectSaveData")
    chests = {}
    for _ in range(count):
        entry = objects.properties()
        if "MapObjectId" not in entry:
            continue
        name = _string(src, entry, "MapObjectId")
        if name not in _CHESTS:
            continue
        model = _object(src, entry, "Model", "PalMapObjectModelSaveData")
        raw = _raw(src, model)
        # These two layouts have different transform data but the same trailing
        # builder ID. Unrecognised layouts must not grant access to a container.
        if (raw.end - raw.pos not in (257, 261)
                or src[raw.pos+48:raw.pos+64] != group
                or src[raw.end-57:raw.end-41] != _HOST):
            continue
        concrete = _object(src, entry, "ConcreteModel", "PalMapObjectConcreteModelSaveData")
        reader = _field(concrete, "ModuleMap", "MapProperty", "EnumProperty/StructProperty").reader(src)
        _check(reader.integer() == 0)
        size = reader.integer()
        _check(0 <= size <= 64)
        modules = {}
        for _ in range(size):
            key = reader.string().removeprefix("EPalMapObjectConcreteModelModuleType::")
            _check(key not in modules)
            raw = _raw(src, reader.properties())
            modules[key] = src[raw.pos:raw.end]
        reader.finish()
        data = modules.get("ItemContainer", b"")
        if (len(data) != 33 or modules.get("PasswordLock") != b"\1" + bytes(12)
                or "GuildSecurity" in modules and modules["GuildSecurity"] != b"\2\0\0\0\2\3" + bytes(4)):
            continue
        uid = data[:16]
        _check(uid != _ZERO and uid not in chests)
        chests[uid] = (len(chests) + 1, _CHESTS[name])
    objects.finish()
    return chests


class _Snapshot:
    def __init__(self, src, host):
        self.src = src
        self.root = _root(src)
        player_tag = _root(host, True)
        _check(self.root.inner == "PalWorldSaveData" and player_tag.inner == "PalWorldPlayerSaveData")
        self.world = self.root.reader(src).properties(exact=True)
        player = player_tag.reader(host).properties(exact=True)
        person = _object(host, player, "IndividualId", "PalInstanceID")
        _check(_guid(host, player, "PlayerUId") == _guid(host, person, "PlayerUId") == _HOST,
               "仅支持本地房主存档")
        inventory = _object(host, player, "InventoryInfo", "PalPlayerDataInventoryInfo")
        bags = {_container(host, inventory, key): value for key, value in _BAGS.items() if key in inventory}
        boxes = {_container(host, player, key): value for key, value in _PAL_BOXES.items() if key in player}
        _check("bag" in bags.values() and len(bags) == sum(k in inventory for k in _BAGS)
               and len(boxes) == sum(k in player for k in _PAL_BOXES)
               and not bags.keys() & boxes.keys() and _ZERO not in bags and _ZERO not in boxes)
        self.pals = {}
        self.items = {}
        self.empty = {}
        self.warnings = []
        self.version = None
        self.group = None
        self.templates = {}
        self.guild = self.storage = None
        self._read_pals(boxes, _guid(host, person, "InstanceId"))
        try:
            chests = _chests(src, self.world, self.group)
            _check(not chests.keys() & bags.keys())
        except ValueError:
            self.warnings.append("无法核实储物箱归属，已略过储物箱")
            chests = {}
        self._read_items(bags, chests)

    def _read_pals(self, boxes, host_id):
        src = self.src
        slots, self.storage = _pal_slots(src, self.world, boxes)
        wanted = {pair for pair in slots.values() if pair[1] != _ZERO}
        host_found = False
        for key, value in _entries(src, self.world, "CharacterSaveParameterMap"):
            player, instance = _guid(src, key, "PlayerUId"), _guid(src, key, "InstanceId")
            is_host = (player, instance) == (_HOST, host_id)
            if not is_host and (player, instance) not in wanted:
                continue
            raw = _raw(src, value)
            record = raw.properties()
            fields = _object(src, record, "SaveParameter", "PalIndividualCharacterSaveParameter")
            if is_host:
                _check(not host_found and host_id != _ZERO and "IsPlayer" in fields)
                host_found = True
                if raw.end - raw.pos == 24:
                    self.group = src[raw.pos+4:raw.pos+20]
                continue
            if (player not in (_ZERO, _HOST) or "IsPlayer" in fields or "OwnerPlayerUId" not in fields
                    or _guid(src, fields, "OwnerPlayerUId") != _HOST or "SlotId" not in fields):
                continue
            slot = _object(src, fields, "SlotId", "PalCharacterSlotId")
            uid = _container(src, slot, "ContainerId")
            idx = _int(src, slot, "SlotIndex")
            if slots.get((uid, idx)) != (player, instance):
                continue
            token = "pal:" + instance.hex()
            _check(token not in self.pals)
            row = {"key": token, "container": boxes[uid], "slot": idx + 1,
                   "id": _string(src, fields, "CharacterID"),
                   "nick": _string(src, fields, "NickName", "StrProperty") if "NickName" in fields else "",
                   "level": _byte(src, fields, "Level", 1),
                   "passives": _passives(src, fields), "cloneable": False}
            row["editable"] = _editable_pal(src, fields, row["id"], row["passives"])
            for field, name in _TALENTS.items():
                row[field] = _byte(src, fields, name)
            self.pals[token] = (row, fields, record["SaveParameter"], value["RawData"])
            if (row["editable"] and _valid_passives(row["passives"])
                    and self.storage and boxes[uid] == "storage" and idx in self.storage.records
                    and tuple(record) == ("SaveParameter",) and raw.end - raw.pos == 24):
                try:
                    template = _template(src, key, value, fields, slot, row["id"])
                except ValueError:
                    template = None
                if template:
                    self.templates[token] = (template, self.storage.records[idx], src[raw.pos:raw.end])
        _check(host_found, "角色与世界不匹配，找不到本地房主")
        if len(self.pals) != len(wanted):
            self.warnings.append("部分帕鲁与终端或队伍的归属不一致，已略过")
        if self.storage:
            try:
                self.guild = _guild(src, self.world, self.group)
            except ValueError:
                self.warnings.append("公会记录无法验证，已停用帕鲁复制")
            if (self.guild and self.storage.vacancies and (_HOST, host_id) in self.guild.members
                    and len(slots) == len(wanted) == len(self.pals)):
                for token, (_, _, trailer) in self.templates.items():
                    if (trailer == bytes(4) + self.group + bytes(4)
                            and (_HOST, bytes.fromhex(token[4:])) in self.guild.members):
                        self.pals[token][0]["cloneable"] = True

    def _read_items(self, bags, chests):
        src = self.src
        found = set()
        for uid, fields in _containers(src, self.world, "ItemContainerSaveData", bags.keys() | chests.keys()):
            found.add(uid)
            kind = bags.get(uid, "box")
            capacity = _int(src, fields, "SlotNum")
            if uid in chests and capacity != chests[uid][1]:
                continue
            tag, count, reader = _array(src, fields, "Slots", "PalItemSlotSaveData")
            _check(0 <= count <= capacity <= 4096)
            occupied = {}
            for _ in range(count):
                start = reader.pos
                slot = reader.properties()
                raw = _raw(src, slot)
                idx = raw.integer()
                count_pos = raw.pos
                amount, name = raw.integer(), raw.string()
                _check(0 <= idx < capacity and idx not in occupied, "背包格位异常")
                occupied[idx] = start
                item_id = _ITEM_NAMES.get(name.casefold(), name)
                static = src[raw.pos:raw.end] == bytes(52)
                if kind in ("bag", "key") and static and tuple(slot) == ("RawData", "CustomVersionData"):
                    version = _field(slot, "CustomVersionData", "ArrayProperty", "ByteProperty")
                    blob = src[version.data:version.end]
                    if len(blob) == 48 and blob.startswith(struct.pack("<ii", 44, 2)):
                        _check(self.version is None or self.version == blob, "物品格式版本不一致")
                        self.version = blob
                token = f"item:{uid.hex()}:{idx}"
                editable = (static and kind in ("bag", "box") and addable(item_id, "bag")
                            and 1 <= amount <= ITEMS[item_id]["stack"])
                row = {"key": token, "container": kind, "slot": idx + 1,
                       "id": item_id, "count": amount, "editable": editable}
                if kind == "box":
                    row["box"] = chests[uid][0]
                self.items[token] = (row, count_pos)
            reader.finish()
            if kind in ("bag", "key") and list(occupied) == sorted(occupied):
                # Sparse slots are stored by index. Keep the original order, even
                # when several insertions land before the same occupied slot.
                insert_at = tag.end
                for idx in reversed(range(capacity)):
                    if idx in occupied:
                        insert_at = occupied[idx]
                    else:
                        token = f"empty:{uid.hex()}:{idx}"
                        row = {"key": token, "container": kind, "slot": idx + 1}
                        self.empty[token] = (row, insert_at, fields["Slots"], tag, count)
        _check(all(uid in found for uid in bags), "世界与玩家的背包不匹配")
        if self.version is None:
            if self.empty:
                self.warnings.append("未找到可核实的物品格式。请在游戏中拾取木材或石头，保存退出后再添加物品。")
            self.empty.clear()


def inspect(level: bytes, host: bytes) -> dict:
    snapshot = _Snapshot(level, host)
    # Apply the same reference check as a clone request before showing templates.
    # Regular writes do not need to rescan the full world for every candidate.
    for row, *_ in snapshot.pals.values():
        if row["cloneable"]:
            row["cloneable"] = _only_known_refs(level, host, row["key"])

    def rows(index):
        return sorted((entry[0] for entry in index.values()),
                      key=lambda row: (row["container"], row.get("box", 0), row["slot"]))

    return {"items": rows(snapshot.items), "empty": rows(snapshot.empty),
            "cloneSlots": len(snapshot.storage.vacancies) if snapshot.storage and snapshot.guild else 0,
            "pals": rows(snapshot.pals), "warnings": snapshot.warnings}


def _name(value):
    data = value.encode("ascii") + b"\0"
    return _INT.pack(len(data)) + data


def _array_tag(name, inner, data):
    return (_name(name) + _name("ArrayProperty") + _INT.pack(len(data)) + bytes(4)
            + _name(inner) + b"\0" + data)


def _new_slot(item_id, amount, index, version):
    raw = struct.pack("<ii", index, amount) + _name(item_id) + bytes(52)
    return (_array_tag("RawData", "ByteProperty", _INT.pack(len(raw)) + raw)
            + _array_tag("CustomVersionData", "ByteProperty", version) + _NONE)


class _Patches:
    """Accumulate original-file offsets, then emit one non-overlapping pass."""

    def __init__(self):
        self.edits = []
        self.deltas = defaultdict(int)

    def replace(self, start, end, data, *size_positions):
        self.edits.append((start, end, data))
        for pos in size_positions:
            self.deltas[pos] += len(data) - (end - start)

    def build(self, src):
        for pos, delta in self.deltas.items():
            value = _INT.unpack_from(src, pos)[0] + delta
            _check(0 <= value <= 0x7fffffff)
            self.replace(pos, pos + 4, _INT.pack(value))
        cursor = 0
        pieces = []
        view = memoryview(src)
        for start, end, data in sorted(self.edits, key=lambda edit: edit[:2]):
            _check(cursor <= start <= end <= len(src))
            pieces.extend((view[cursor:start], data))
            cursor = end
        pieces.append(view[cursor:])
        return b"".join(pieces)


def _amount(value, item_id):
    limit = ITEMS[item_id]["stack"]
    _check(type(value) is int and 1 <= value <= limit, f"物品数量必须是 1 到 {limit} 的整数")
    return value


def _edit_pal(snapshot, patches, token, values, skills):
    row, fields, parameter, raw = snapshot.pals[token]
    _check(row["editable"], "未确认的角色、导入角色或异常词条仅支持查看")
    _check(values.keys() <= _TALENTS.keys() | {"passives"}, "帕鲁修改字段无效")
    for key, name in _TALENTS.items():
        if key in values:
            value = values[key]
            _check(name in fields and type(value) is int and 0 <= value <= 100,
                   "个体值字段必须存在，且为 0 到 100 的整数")
            patches.replace(fields[name].data, fields[name].end, bytes([value]))
    if "passives" not in values or values["passives"] == row["passives"]:
        return
    names = values["passives"]
    _check(_valid_passives(names) and all(name == "None" or name in skills for name in names),
           "仅支持可编辑帕鲁已拥有的词条，最多 4 格且非空词条不能重复")
    data = _INT.pack(len(names)) + b"".join(_name(name) for name in names)
    sizes = (parameter.size_pos, raw.data, raw.size_pos,
             snapshot.world["CharacterSaveParameterMap"].size_pos, snapshot.root.size_pos)
    if "PassiveSkillList" in fields:
        tag = fields["PassiveSkillList"]
        patches.replace(tag.data, tag.end, data, tag.size_pos, *sizes)
    else:
        pos = parameter.end - len(_NONE)
        _check(snapshot.src[pos:parameter.end] == _NONE)
        patches.replace(pos, pos, _array_tag("PassiveSkillList", "NameProperty", data), *sizes)


def _clone(snapshot, patches, host, tokens, seed):
    """Create a new instance, its storage slot and its membership together."""
    storage, guild = snapshot.storage, snapshot.guild
    _check(storage and guild and len(tokens) <= len(storage.vacancies), "终端空位不足或无法核实公会信息")
    _check(seed is None or type(seed) is str, "复制标识无效")
    namespace = uuid.UUID(hex=seed) if seed is not None else uuid.uuid4()
    src = snapshot.src
    world = snapshot.world
    characters = world["CharacterSaveParameterMap"]
    result = {}
    for token, (idx, pos) in zip(sorted(tokens), storage.vacancies):
        template, slot, _ = snapshot.templates[token]
        _check(_only_known_refs(src, host, token), "该帕鲁还关联其他数据，无法安全复制")
        new = uuid.uuid5(namespace, token).bytes
        new_token = "pal:" + new.hex()
        _check(new not in src and new not in host and new_token not in result, "帕鲁编号冲突")
        patches.replace(characters.end, characters.end, template.copy(src, new, idx),
                        characters.size_pos, snapshot.root.size_pos)
        patches.deltas[characters.data + 4] += 1
        patches.replace(pos, pos, slot.copy(src, new, idx), storage.inner.size_pos,
                        storage.slots.size_pos, world["CharacterContainerSaveData"].size_pos,
                        snapshot.root.size_pos)
        patches.deltas[storage.slots.data] += 1
        patches.replace(guild.insert_at, guild.insert_at, _HOST + new, guild.raw.data,
                        guild.raw.size_pos, world["GroupSaveDataMap"].size_pos, snapshot.root.size_pos)
        patches.deltas[guild.count_at] += 1
        result[new_token] = (idx, snapshot.pals[token][0])
    return result


def apply(level: bytes, host: bytes, changes: dict, seed: str | None = None) -> bytes:
    """Validate the entire request, patch in memory and re-read before returning."""
    _check(type(changes) is dict, "无效的修改内容")
    if not changes:
        return level
    snapshot = _Snapshot(level, host)
    patches = _Patches()
    skills = {name for row, *_ in snapshot.pals.values() if row["editable"]
              for name in row["passives"] if name != "None"}
    existing = {row["id"] for row, _ in snapshot.items.values() if row["container"] == "key"}
    additions = []
    clones = []
    for token, values in changes.items():
        _check(type(token) is str and type(values) is dict and values, "无效的修改内容")
        if token in snapshot.items:
            row, pos = snapshot.items[token]
            _check(row["editable"] and values.keys() == {"count"}, "该格物品仅支持查看")
            count = _amount(values["count"], row["id"])
            patches.replace(pos, pos + 4, _INT.pack(count))
        elif token in snapshot.empty:
            row, pos, slots, inner, _ = snapshot.empty[token]
            _check(values.keys() == {"id", "count"} and addable(values["id"], row["container"]),
                   "此物品无法放入所选容器")
            item_id = values["id"]
            amount = _amount(values["count"], item_id)
            if row["container"] == "key":
                _check(amount == 1 and item_id not in existing, "每件伙伴装备只能拥有一件")
                existing.add(item_id)
            additions.append((pos, row["slot"] - 1, item_id, amount, slots, inner))
        elif token in snapshot.pals:
            if "clone" in values:
                _check(len(values) == 1 and values["clone"] is True and snapshot.pals[token][0]["cloneable"],
                       "请选择可复制的普通终端帕鲁，复制与属性编辑需分开操作")
                clones.append(token)
            else:
                _edit_pal(snapshot, patches, token, values, skills)
        else:
            raise ValueError("找不到指定格位或帕鲁，请重新读取存档")
    for pos, idx, item_id, amount, slots, inner in sorted(additions):
        data = _new_slot(item_id, amount, idx, snapshot.version)
        patches.deltas[slots.data] += 1
        patches.replace(pos, pos, data, inner.size_pos, slots.size_pos,
                        snapshot.world["ItemContainerSaveData"].size_pos, snapshot.root.size_pos)

    new_pals = _clone(snapshot, patches, host, clones, seed) if clones else {}
    result = patches.build(level)
    check = _Snapshot(result, host)
    _check(len(check.items) == len(snapshot.items) + len(additions)
           and check.pals.keys() == snapshot.pals.keys() | new_pals.keys(), "修改后存档校验失败")
    for token, (idx, source) in new_pals.items():
        instance = bytes.fromhex(token[4:])
        row = check.pals[token][0]
        _check(check.guild and (_HOST, instance) in check.guild.members and result.count(instance) == 3
               and row == dict(source, key=token, slot=idx + 1, cloneable=row["cloneable"]),
               "复制后帕鲁的属性、终端或公会关联校验失败")
    for token, values in changes.items():
        if token in clones:
            continue
        if token in snapshot.pals:
            row = check.pals[token][0]
        else:
            key = token.replace("empty:", "item:", 1)
            _check(key in check.items, "修改后找不到指定物品")
            row = check.items[key][0]
        _check(all(row[field] == value for field, value in values.items()), "修改结果与预期不符")
    return result
