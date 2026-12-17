"""Construct a new individual and slot without copying another Pal's instance data."""

import json
from pathlib import Path
import struct

from .catalog import CATALOG, PALS
from .level import (_HOST, _INT, _NONE, _TALENTS, _V1_XP, _WAZA, _ZERO,
                    _array_tag, _check, _name, _nickname, _root_fields, _valid_passives)


# Species -> [HP growth, stomach capacity] from DT_PalMonsterParameter_Common.
_STATS = json.loads(Path(__file__).with_name("palstats.json").read_text(encoding="utf-8"))
# Custom-version FGuids and revisions used by both supported XP curves.
_SLOT_VERSION = bytes.fromhex("380b00de4949d7ce97df2d99c0c1c369") + _INT.pack(1)
_CHARACTER_VERSION = bytes.fromhex("6cf6fc0f99489011f89c60b15e47464a") + _INT.pack(1)
_KEYS = {"id", "sex", "level", "nick", "hp", "attack", "defense", "passives", "actives"}


def _tag(name, kind, payload, metadata=b""):
    return (_name(name) + _name(kind + "Property") + struct.pack("<Q", len(payload))
            + metadata + b"\0" + payload)


def _struct(name, inner, payload):
    return _tag(name, "Struct", payload, _name(inner) + _ZERO)


def _guid(name, uid):
    return _struct(name, "Guid", uid)


def _blob(name, payload):
    return _array_tag(name, "ByteProperty", _INT.pack(len(payload)) + payload)


def _version(*entries):
    return _blob("CustomVersionData", _INT.pack(len(entries)) + b"".join(entries))


def _moves(name, skills):
    return _array_tag(name, "EnumProperty",
                      _INT.pack(len(skills)) + b"".join(_name(_WAZA + s) for s in skills))


def _initial_points(name, statuses):
    # These are the invariant engine keys even on non-Japanese clients.
    rows = []
    for status in statuses:
        text = (status + "\0").encode("utf-16-le")
        rows.append(_tag("StatusName", "Name", _INT.pack(-len(text) // 2) + text)
                    + _tag("StatusPoint", "Int", _INT.pack(0)) + _NONE)
    return _array_tag(name, "StructProperty",
                      _INT.pack(len(rows)) + _struct(name, "PalGotStatusPoint", b"".join(rows)))


_POINTS = (_initial_points("GotStatusPointList", ["最大HP", "最大SP", "攻撃力", "所持重量", "捕獲率", "作業速度"])
           + _initial_points("GotExStatusPointList", ["最大HP", "最大SP", "攻撃力", "所持重量", "作業速度"]))


def _health(pal, growth):
    # Uncondensed, no soul, trust or awakening bonuses. Hp uses thousandths.
    lv = pal["level"]
    hp = 500 + 5 * lv + growth * lv * (1000 + 3 * pal["hp"]) // 2000
    modifier = sum({"WorldTree_FullStomach": -20, "WorldTree_ATK_DEF": -50}.get(name, 0)
                   for name in pal["passives"])
    return (hp * (100 + modifier) // 100) * 1000


def _validate(pal, curve):
    _check(pal.keys() == _KEYS, "创建帕鲁的字段不完整或无效")
    _check(isinstance(pal["id"], str) and pal["id"] in PALS and pal["id"] in _STATS,
           "请选择图鉴中的帕鲁")
    _check(pal["sex"] in ("M", "F"), "请选择帕鲁性别")
    _check(type(pal["level"]) is int and 1 <= pal["level"] < len(curve), "新帕鲁等级超出当前存档范围")
    _check(all(type(pal[k]) is int and 0 <= pal[k] <= 100 for k in _TALENTS),
           "新帕鲁的个体值必须为 0 到 100 的整数")
    active = pal["actives"]
    _check(isinstance(active, list) and 1 <= len(active) <= 3
           and all(isinstance(k, str) and k in CATALOG["actives"] for k in active)
           and len({k.casefold() for k in active}) == len(active),
           "请从图鉴选择 1 到 3 个不同的主动技能")
    _check(_valid_passives(pal["passives"])
           and all(k == "None" or k in CATALOG["passives"] for k in pal["passives"]),
           "请从图鉴选择不超过 4 个不同的被动词条")
    return _nickname(pal["nick"])


def build(snapshot, pal, instance, index):
    """Return the map record, the terminal slot, and fields to verify on re-read."""
    _check(snapshot.can_create and snapshot.storage_id and snapshot.group, "无法核实帕鲁终端或公会")
    nick = _validate(pal, snapshot.curve)
    species, lv = pal["id"], pal["level"]
    active, passive = pal["actives"], pal["passives"]
    exp = snapshot.curve[lv]
    growth, capacity = _STATS[species]
    sex = "Male" if pal["sex"] == "M" else "Female"

    fields = [
        _tag("CharacterID", "Name", _name(species)),
        _tag("Gender", "Enum", _name("EPalGenderType::" + sex), _name("EPalGenderType")),
    ]
    if lv > 1:
        fields += [_tag("Level", "Byte", bytes([lv]), _NONE), _tag("Exp", "Int64", struct.pack("<q", exp))]
    if nick:
        fields += [_tag("NickName", "Str", nick), _tag("FilteredNickName", "Str", nick)]
    fields += [_moves("EquipWaza", active), _moves("MasteredWaza", active),
               _struct("Hp", "FixedPoint64",
                       _tag("Value", "Int64", struct.pack("<q", _health(pal, growth))) + _NONE)]
    for k, field in _TALENTS.items():
        fields.append(_tag(field, "Byte", bytes([pal[k]]), _NONE))
    # Older worlds used different species capacities. Their default is 100.
    if snapshot.curve is not _V1_XP and capacity != 100:
        fields.append(_tag("FullStomach", "Float", struct.pack("<f", capacity)))
    if passive:
        fields.append(_array_tag("PassiveSkillList", "NameProperty",
                                 _INT.pack(len(passive)) + b"".join(map(_name, passive))))

    # Preview and commit must generate identical bytes. Use the world's save time.
    stamp = _root_fields(snapshot.src).get("Timestamp")
    owned = bytes(8)
    if stamp is not None:
        _check(stamp.kind == "StructProperty" and stamp.inner == "DateTime" and stamp.size == 8,
               "无法核实存档时间")
        owned = snapshot.src[stamp.data:stamp.end]
    slot_index = _tag("SlotIndex", "Int", _INT.pack(index))
    container = _struct("ContainerId", "PalContainerId", _guid("ID", snapshot.storage_id) + _NONE)
    fields += [
        _struct("OwnedTime", "DateTime", owned),
        _guid("OwnerPlayerUId", _HOST),
        _array_tag("OldOwnerPlayerUIds", "StructProperty",
                   _INT.pack(1) + _guid("OldOwnerPlayerUIds", _HOST)),
        _struct("SlotId", "PalCharacterSlotId", container + slot_index + _NONE),
        _POINTS, _guid("LastNickNameModifierPlayerUid", _HOST), _NONE,
    ]
    key = (_guid("PlayerUId", _HOST) + _guid("InstanceId", instance)
           + _tag("DebugName", "Str", _INT.pack(0)) + _NONE)
    param = _struct("SaveParameter", "PalIndividualCharacterSaveParameter", b"".join(fields))
    character = (key + _blob("RawData", param + _NONE + bytes(4) + snapshot.group + bytes(4))
                 + _version(_CHARACTER_VERSION, _SLOT_VERSION) + _NONE)
    slot = slot_index + _blob("RawData", _HOST + instance + bytes(6)) + _version(_SLOT_VERSION) + _NONE
    expected = dict(pal, container="storage", exp=exp, learned=active, editable=True,
                    stars=0, soulHp=0, soulAttack=0, soulDefense=0, soulWork=0)
    return character, slot, expected
