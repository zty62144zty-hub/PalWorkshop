"""Fixed-width GVAS properties. Refuse missing, duplicated or unfamiliar tags."""
import math
import struct

HOST = "Players/" + "0" * 31 + "1.sav"
OPTIONS = "WorldOption.sav"
META = "LevelMeta.sav"
LEVEL = "Level.sav"
CLASSES = {HOST:"PalWorldPlayerSaveGame", OPTIONS:"PalWorldOptionSaveGame",
           LEVEL:"PalWorldSaveGame", META:"PalWorldBaseInfoSaveGame"}

POINTS = [
    ("TechnologyPoint","科技点",0,9999),
    ("bossTechnologyPoint","古代科技点",0,9999),
]
RATES = [
    ("ExpRate","经验获取",0.1,20),
    ("PalCaptureRate","捕获概率",0.1,2),
    ("PalSpawnNumRate","帕鲁出现数量",0.5,3),
    ("PalEggDefaultHatchingTime","巨大蛋孵化时长（小时）",0,240),
    ("WorkSpeedRate","工作速度",0.1,5),
    ("DayTimeSpeedRate","白天流速",0.1,5),
    ("NightTimeSpeedRate","夜晚流速",0.1,5),
    ("PlayerStaminaDecreaceRate","玩家耐力消耗",0.1,5),
    ("PlayerStomachDecreaceRate","玩家饱腹消耗",0.1,5),
    ("PlayerAutoHPRegeneRate","玩家自然回血",0.1,5),
    ("PlayerAutoHpRegeneRateInSleep","玩家睡眠回血",0.1,5),
    ("PalStaminaDecreaceRate","帕鲁耐力消耗",0.1,5),
    ("PalStomachDecreaceRate","帕鲁饱腹消耗",0.1,5),
    ("PalAutoHPRegeneRate","帕鲁自然回血",0.1,5),
    ("PalAutoHpRegeneRateInSleep","帕鲁睡眠回血",0.1,5),
    ("CollectionDropRate","采集掉落量",0.5,3),
    ("CollectionObjectHpRate","采集物耐久",0.5,3),
    ("CollectionObjectRespawnSpeedRate","采集物重生间隔",0.5,3),
    ("EnemyDropItemRate","敌人掉落量",0.5,3),
    ("ItemWeightRate","物品重量",0,5),
    ("EquipmentDurabilityDamageRate","装备耐久消耗",0,5),
    ("ItemCorruptionMultiplier","食物腐败速度",0,5),
    ("BuildObjectDeteriorationDamageRate","建筑劣化速度",0,10),
    ("MonsterFarmActionSpeedRate","牧场生产速度",0.1,3),
    ("FishingDifficultyRate","钓鱼难度",0.1,5),
]

def string(s):
    data = s.encode("ascii") + b"\0"
    return struct.pack("<i",len(data)) + data

def check(data, name):
    if not data.startswith(b"GVAS") or string("/Script/Pal." + CLASSES[name]) not in data[:65536]:
        raise ValueError("不支持的存档类型，请在游戏里保存并退出后重试")

def locate(data, key, kind):
    tag = string(key) + string(kind + "Property")
    start = data.find(tag)
    if start < 0 or data.find(tag, start + 1) >= 0:
        return None
    pos = start + len(tag)
    if pos + 9 > len(data) or data[pos+8]:
        return None
    n, = struct.unpack_from("<Q",data,pos)
    if n < 4 or n > 4096 or pos+9+n > len(data) or (kind != "Str" and n != 4):
        return None
    return pos+9,n

def metadata(data):
    check(data,META)
    info = {}
    for key, kind, alias in (("WorldName","Str","name"),("HostPlayerName","Str","player"),
                              ("InGameDay","Int","day"),("HostPlayerLevel","Int","level")):
        result = locate(data,key,kind)
        if result:
            at,n = result
            val, = struct.unpack_from("<i",data,at)
            if kind == "Int":
                info[alias] = val
            elif val and (val if val>0 else val*-2) == n-4:
                info[alias] = data[at+4:at+n].decode("utf-8" if val>0 else "utf-16-le","replace").rstrip("\0")[:96]
    return info

def fields(raw, updates=None):
    updates = dict(updates or {})
    rows, patched = [], {}
    for file, schema, kind, fmt in ((HOST,POINTS,"Int","<i"),(OPTIONS,RATES,"Float","<f")):
        if file not in raw:
            continue
        data = raw[file]
        check(data,file)
        out = bytearray(data)
        for key,label,low,high in schema:
            loc = locate(data,key,kind)
            if not loc:
                continue
            pos = loc[0]
            value, = struct.unpack_from(fmt,data,pos)
            if not math.isfinite(value):
                continue
            rows.append(dict(key=key,label=label,min=low,max=high,integer=kind=="Int",
                             value=round(value,6)))
            if key in updates:
                value = updates.pop(key)
                if type(value) not in (float,int) or not low <= value <= high or (
                        kind=="Int" and type(value)!=int):
                    raise ValueError(f"{label} 需要在 {low} 到 {high} 之间" + ("，且为整数" if kind=="Int" else ""))
                struct.pack_into(fmt,out,pos,value)
        if out != data:
            patched[file] = bytes(out)
    if updates:
        raise ValueError("存在无法识别的修改，请重新加载存档")
    return rows,patched
