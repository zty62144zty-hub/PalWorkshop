"""Guild work assignments and per-individual permanent handbook upgrades."""

from collections import Counter

from . import level as lv
from .catalog import PALS
from .level import _check, _HOST, _ZERO, _INT, _NONE, _name

_RANKS = "GotWorkSuitabilityAddRankList"
_INFO = "PalWorkSuitabilityInfo"
_ENUM = "EPalWorkSuitability"
_KIND = {
    "生火": "EmitFlame", "浇水": "Watering", "播种": "Seeding", "发电": "GenerateElectricity",
    "手工": "Handcraft", "采集": "Collection", "伐木": "Deforest", "采矿": "Mining",
    "制药": "ProductMedicine", "冷却": "Cool", "搬运": "Transport", "牧场": "MonsterFarm",
}
_JOBS = {f"{_ENUM}::{value}": key for key, value in _KIND.items()}
_NATURAL = {k.casefold(): value["jobs"] for k, value in PALS.items()}


def _tag(name, kind, payload, metadata=b""):
    return (_name(name) + _name(kind) + _INT.pack(len(payload)) + bytes(4)
            + metadata + b"\0" + payload)


def _encode(bonuses):
    data = b"".join(
        _tag("WorkSuitability", "EnumProperty", _name(f"{_ENUM}::{_KIND[job]}"), _name(_ENUM))
        + _tag("Rank", "IntProperty", _INT.pack(value)) + _NONE
        for job, value in bonuses.items()
    )
    return _INT.pack(len(bonuses)) + _tag(_RANKS, "StructProperty", data, _name(_INFO) + bytes(16))


def _read_bonuses(src, fields):
    bonuses = {}
    if _RANKS not in fields:
        return bonuses
    _, length, records = lv._array(src, fields, _RANKS, _INFO)
    _check(length <= len(_KIND))
    for _ in range(length):
        record = records.properties()
        lv._field(record, "WorkSuitability", "EnumProperty", _ENUM)
        key = _JOBS.get(lv._string(src, record, "WorkSuitability", "EnumProperty"))
        amount = lv._int(src, record, "Rank")
        _check(key and key not in bonuses and 1 <= amount <= 9)
        bonuses[key] = amount
    records.finish()
    # No rewrite of custom tags, extensions, GUIDs or unknown enum values.
    tag = fields[_RANKS]
    _check(src[tag.start:tag.end] == _tag(_RANKS, "ArrayProperty", _encode(bonuses), _name("StructProperty")))
    return bonuses


def read_jobs(src, fields, row, curve):
    # The save stores permanent increases, not absolute work levels.
    # The current species table has different natural ranks than the early
    # access versions. In old saves expose only the stored bonus, never guess
    # a historical natural rank. Condensation and temporary effects are separate.
    legacy = curve is lv._V1_XP
    natural = _NATURAL.get(row["id"].casefold().removeprefix("boss_"), {})
    low = {job: 0 if legacy else n for job, n in natural.items()}
    high = {job: 4 if legacy else 10 for job in low}
    row.update(jobs={}, jobBase=low, jobMax=high, jobsLegacy=legacy, jobsEditable=False)
    try:
        extra = _read_bonuses(src, fields)
        _check(extra.keys() <= low.keys())
        jobs = {key: n + extra.get(key, 0) for key, n in low.items()}
        _check(all(value <= high[key] for key, value in jobs.items()))
    except ValueError:
        return
    row["jobs"] = jobs
    row["jobsEditable"] = bool(curve and row["editable"] and jobs)


def edit_jobs(src, fields, row, jobs, field):
    _check(row["jobsEditable"] and type(jobs) is dict and jobs.keys() == row["jobs"].keys(),
           "请仅调整已核实的原有工种，保留全部工种")
    _check(all(type(n) is int and row["jobBase"][k] <= n <= row["jobMax"][k] for k, n in jobs.items()),
           "工作适应性超出可调整范围")
    if jobs == row["jobs"]:
        return
    # Keep the stored order. New entries follow the catalogue, never request order.
    order = dict.fromkeys([*_read_bonuses(src, fields), *row["jobs"]])
    extra = {key: jobs[key] - row["jobBase"][key] for key in order if jobs[key] > row["jobBase"][key]}
    field(_RANKS, "ArrayProperty", _encode(extra) if extra else None, _name("StructProperty"))


def _camp_boxes(snapshot):
    """Intersect the host guild's base list with the camp's guild and worker director."""
    guild = snapshot.guild
    src = snapshot.src
    group = snapshot.group
    tail = lv._Reader(src, guild.insert_at, guild.raw.end)
    tail.skip(5)
    count = tail.integer()
    _check(0 <= count <= (tail.end - tail.pos) // 16)
    ids = {tail.take(16): i + 1 for i in range(count)}
    _check(len(ids) == count and _ZERO not in ids)
    if not ids:
        return {}
    tag = lv._field(snapshot.world, "BaseCampSaveData", "MapProperty", "StructProperty/StructProperty")
    reader = tag.reader(src)
    _check(reader.integer() == 0)
    size = reader.integer()
    _check(0 <= size <= tag.size // 25)
    boxes = {}
    seen = set()
    for _ in range(size):
        uid = reader.take(16)
        fields = reader.properties()
        if uid not in ids:
            continue
        _check(uid not in seen)
        seen.add(uid)
        camp = lv._raw(src, fields)
        _check(camp.take(16) == uid)
        camp.string()  # The camp's label has variable byte length.
        _check(camp.end - camp.pos == 201)
        camp.skip(85)
        _check(camp.take(16) == group)
        director = lv._object(src, fields, "WorkerDirector", "PalBaseCampSaveData_WorkerDirector")
        worker = lv._raw(src, director)
        _check(worker.end - worker.pos == 118 and worker.take(16) == uid)
        worker.skip(82)
        box = worker.take(16)
        _check(box != _ZERO and box not in boxes)
        boxes[box] = ids[uid]
    reader.finish()
    return boxes


def _worker_slots(snapshot, boxes):
    """Read physical slots, rejecting duplicate occupancy or an extra physical copy."""
    src = snapshot.src
    counts = Counter()
    seen = set()
    workers = {}
    for key, fields in lv._entries(src, snapshot.world, "CharacterContainerSaveData"):
        uid = lv._guid(src, key, "ID")
        _check(uid not in seen)
        seen.add(uid)
        ref = lv._field(fields, "bReferenceSlot", "BoolProperty")
        if ref.size != 0 or src[ref.size_pos:ref.data] != bytes(10):
            _check(uid not in boxes)
            continue
        _, n, slots = lv._array(src, fields, "Slots", "PalCharacterSlotSaveData")
        capacity = lv._int(src, fields, "SlotNum")
        _check(0 <= n <= capacity)
        occupied = set()
        for _ in range(n):
            slot = slots.properties()
            idx = lv._int(src, slot, "SlotIndex")
            raw = lv._raw(src, slot)
            player, instance = raw.take(16), raw.take(16)
            if instance == _ZERO:
                continue
            counts[instance] += 1
            if uid not in boxes:
                continue
            _check(0 <= idx < capacity and idx not in occupied)
            occupied.add(idx)
            _check(instance not in workers)
            workers[instance] = (player, uid, idx)
        slots.finish()
    _check(boxes.keys() <= seen and all(counts[k] == 1 for k in workers))
    return workers


def base_workers(snapshot, host_id, private):
    """Return only shared workers with matching guild, character and physical slot links."""
    src = snapshot.src
    guild = snapshot.guild
    _check(guild and (_HOST, host_id) in guild.members)
    boxes = _camp_boxes(snapshot)
    _check(not boxes.keys() & private.keys())
    if not boxes:
        return {}
    slots = _worker_slots(snapshot, boxes)
    members = Counter(uid for _, uid in guild.members)
    workers = {}
    seen = set()
    for key, value in lv._entries(src, snapshot.world, "CharacterSaveParameterMap"):
        instance = lv._guid(src, key, "InstanceId")
        if instance not in slots:
            continue
        _check(instance not in seen and instance != host_id)
        seen.add(instance)
        player, uid, idx = slots[instance]
        _check(player == lv._guid(src, key, "PlayerUId"))
        if (player not in (_ZERO, _HOST) or (player, instance) not in guild.members
                or members[instance] != 1):
            continue
        raw = lv._raw(src, value)
        record = raw.properties()
        _check(raw.take(24) == bytes(4) + snapshot.group + bytes(4))
        raw.finish()
        fields = lv._object(src, record, "SaveParameter", "PalIndividualCharacterSaveParameter")
        # Workers normally have *no* current private owner. OldOwnerPlayerUIds
        # is transfer history, not a grant of access to anyone's private Pals.
        if "IsPlayer" in fields or ("OwnerPlayerUId" in fields and lv._guid(src, fields, "OwnerPlayerUId") != _HOST):
            continue
        _, num, history = lv._array(src, fields, "OldOwnerPlayerUIds", "Guid")
        _check(num > 0 and all(history.take(16) != _ZERO for _ in range(num)))
        history.finish()
        slot = lv._object(src, fields, "SlotId", "PalCharacterSlotId")
        _check(lv._container(src, slot, "ContainerId") == uid and lv._int(src, slot, "SlotIndex") == idx)
        token = "pal:" + instance.hex()
        _check(token not in snapshot.pals)
        row = snapshot._pal_row(token, fields, "base", idx)
        row["box"] = boxes[uid]
        workers[token] = row, fields, record["SaveParameter"], value["RawData"]
    _check(seen == slots.keys())
    return workers
