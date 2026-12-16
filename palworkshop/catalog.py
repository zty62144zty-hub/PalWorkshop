"""Search index for Steam build 27199634. Contains no game textures."""
import json
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
ITEMS = CATALOG["items"]
PALS = CATALOG["pals"]
