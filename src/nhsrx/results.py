"""Every reported number goes into results/results.json with where it came from."""

import json
from datetime import date
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "results" / "results.json"


def claim(path, details):
    """Create the marker for something that may happen only once. Raises if it exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as file:
        json.dump(details, file, indent=2)


def record(key, value, source, note="", path=PATH):
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[key] = {"value": value, "source": source, "note": note, "recorded": date.today().isoformat()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
