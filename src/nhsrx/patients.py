"""Registered patients per practice, from the files downloaded by hand.

The files can be called anything: the snapshot date is read from inside each one.
Column names differ between years, so several spellings are accepted and anything
else stops with a message listing what was found.
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "data" / "raw" / "patient_lists"
CODE_NAMES = ("CODE", "ORG_CODE", "PRACTICE_CODE", "GP_PRACTICE_CODE")
COUNT_NAMES = ("NUMBER_OF_PATIENTS", "TOTAL_PATIENTS", "TOTAL_ALL")
DATE_NAMES = ("EXTRACT_DATE",)
# "01OCT2020" in older files, "2025-10-01" in newer ones. Never guess: a guessed
# day-first reading turns 2025-10-01 into 10 January.
DATE_FORMATS = ("%d%b%Y", "%Y-%m-%d")
EXPECTED = [pd.Timestamp(2020, 10, 1)] + [
    pd.Timestamp(year, month, 1) for year in range(2021, 2027) for month in (4, 10)
]
FIRST_TEST_MONTH = pd.Timestamp(2025, 11, 1)


def _pick(columns, names, path):
    for name in names:
        if name in columns:
            return name
    raise ValueError(f"{path.name}: none of {names} found. Columns are {sorted(columns)}")


def _parse_dates(text, path):
    for form in DATE_FORMATS:
        when = pd.to_datetime(text, format=form, errors="coerce")
        if when.notna().all():
            if (when.dt.day != 1).any():
                raise ValueError(f"{path.name}: snapshot dates should be the 1st of a month")
            return when
    raise ValueError(f"{path.name}: unknown date format, for example {text.iloc[0]!r}")


def read_file(path):
    """One file -> columns snapshot, code, patients."""
    table = pd.read_csv(path, dtype=str, encoding="utf-8-sig", encoding_errors="replace")
    table.columns = [c.strip().upper() for c in table.columns]
    code = _pick(table.columns, CODE_NAMES, path)
    count = _pick(table.columns, COUNT_NAMES, path)
    date = _pick(table.columns, DATE_NAMES, path)
    for column in ("SEX", "AGE"):
        if column in table.columns:
            table = table[table[column].str.upper() == "ALL"]
    when = _parse_dates(table[date], path)
    out = pd.DataFrame({
        "snapshot": when.dt.to_period("M").dt.to_timestamp(),
        "code": table[code].str.strip(),
        "patients": pd.to_numeric(table[count]),
    })
    if out.empty or out["snapshot"].nunique() != 1:
        raise ValueError(f"{path.name}: expected rows for exactly one snapshot date")
    if out["code"].duplicated().any():
        raise ValueError(f"{path.name}: a practice appears twice. Is this the age-band file?")
    return out


def load(folder=FOLDER):
    """All files together, plus the list of expected snapshots that are missing."""
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".csv", ".zip"))
    if not files:
        return None, list(EXPECTED)
    table = pd.concat([read_file(p) for p in files], ignore_index=True)
    if table.duplicated(["snapshot", "code"]).any():
        raise ValueError("Two files cover the same month")
    missing = [d for d in EXPECTED if d not in set(table["snapshot"])]
    return table, missing


def split_holdout(table):
    """Snapshots inside the test year are kept apart from everything else."""
    in_test = table["snapshot"] >= FIRST_TEST_MONTH
    return table[~in_test], table[in_test]
