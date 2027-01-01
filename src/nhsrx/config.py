"""Settings, paths and the months the project covers."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = tomllib.loads((ROOT / "config" / "settings.toml").read_text(encoding="utf-8"))
SEED = SETTINGS["seed"]

RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
HOLDOUT = ROOT / "data" / "holdout"

FIRST_TEST_MONTH = 202511
# Practices that closed before the first patient list are out of scope.
ROSTER_START = "2020-10-01"


def months(start, end):
    """Months as integers, 202011 meaning November 2020."""
    out, month = [], start
    while month <= end:
        out.append(month)
        month = month + 89 if month % 100 == 12 else month + 1
    return out


HISTORY_MONTHS = months(201401, 202610)
PRACTICE_MONTHS = months(202011, 202610)
OVERLAP_MONTHS = months(202011, 202506)
