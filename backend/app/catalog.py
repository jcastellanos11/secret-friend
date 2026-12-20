import json
import os
from pathlib import Path


def load_catalog():
    root = Path(__file__).resolve().parents[2]
    configured = os.getenv("MISSION_CATALOG")
    if os.getenv("RENDER") == "true" and not configured:
        raise RuntimeError("Set MISSION_CATALOG to the reviewed mission catalog on Render.")
    path = root / (configured or "data/missions.example.json")
    entries = json.loads(path.read_text(encoding="utf-8"))["missions"]
    catalog = {entry["id"]: entry["text"] for entry in entries}
    if configured and (
        not 100 <= len(entries) <= 200 or len(catalog) != len(entries)
        or any(entry.get("reviewed") is not True for entry in entries)
        or any(not isinstance(prompt.get(lang), str) or not prompt[lang].strip()
               for prompt in catalog.values() for lang in ("en", "es", "tr"))
    ):
        raise RuntimeError("MISSION_CATALOG requires 100–200 reviewed, unique EN/ES/TR missions.")
    return catalog


CATALOG = load_catalog()
