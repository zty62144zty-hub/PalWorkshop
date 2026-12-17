"""Search index for Steam build 27199634. Contains no game textures."""
import json
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
ITEMS = CATALOG["items"]
PALS = CATALOG["pals"]


def _load(key):
    return json.loads(Path(__file__).with_name(key + ".json").read_text(encoding="utf-8"))


for key, jobs in _load("jobs").items():
    PALS[key]["jobs"] = jobs
for key in ("passives", "actives", "breeding", "starters"):
    CATALOG[key] = _load(key)
