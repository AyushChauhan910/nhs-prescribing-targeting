"""Phase 0: load the practice list and patient lists and check they match.

Prints only counts. For snapshots inside the test year it prints nothing but
pass or fail counts, as the plan requires.
"""

import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nhsrx import areas, patients, practices  # noqa: E402
from nhsrx.api import query  # noqa: E402
from nhsrx.results import record  # noqa: E402

MAX_STEP = 0.02


def check_unlisted_prescribing(codes):
    """Did practices with no patient list in October 2020 prescribe much the month after?"""
    table = "EPD_SNOMED_202011"
    wanted = ",".join(f"'{c}'" for c in codes)
    rows = query(table, f"SELECT PRACTICE_CODE, SUM(ITEMS) AS items FROM `{table}` "
                        f"WHERE BNF_CODE LIKE '0601%' AND PRACTICE_CODE IN ({wanted}) GROUP BY 1",
                 allow_empty=True)
    items = [int(r["items"]) for r in rows]
    for key, value in (("prescribing", len(items)), ("items", sum(items)), ("largest", max(items, default=0))):
        record(f"unlisted_202010_{key}_202011", value, table, f"section 6.1, {len(codes)} practices checked")
    print(f"    of those {len(codes)}, {len(items)} prescribed section 6.1 in Nov 2020: "
          f"{sum(items)} items in total, largest {max(items, default=0)}")


def main():
    settings = tomllib.loads((ROOT / "config" / "settings.toml").read_text(encoding="utf-8"))
    published = settings["published_patient_totals"]
    if not practices.PATH.exists():
        practices.download()
    gp = practices.load_gp_practices()
    ours = areas.roster()
    active = int((ours["status"] == "ACTIVE").sum())
    closed = int((ours["closed"] >= "2020-11-01").sum())
    source = "NHS ODS report epraccur, data/raw/practices/epraccur.csv"
    record("gp_practices_england_active", active, source)
    record("gp_practices_england_closed_since_202011", closed, source)
    print(f"GP practices in England: {active} active, {closed} closed since November 2020")

    table, missing = patients.load()
    if table is None:
        print(f"No patient list files yet in {patients.FOLDER}. Need {len(missing)}.")
        return
    print(f"Snapshots loaded: {table['snapshot'].nunique()}; missing: {[f'{d:%b %Y}' for d in missing]}")
    everything = practices.all_codes()
    test_year = set(patients.split_holdout(table)[1]["snapshot"])
    for snapshot, rows in table.groupby("snapshot"):
        open_then = ours[(ours["opened"] <= snapshot) & ~(ours["closed"] <= snapshot)]
        without = open_then[~open_then["code"].isin(rows["code"])]
        closing = int(without["closed"].notna().sum())
        other = rows[~rows["code"].isin(gp["code"])]
        absent = int((~other["code"].isin(everything)).sum())
        status = "ok" if absent == 0 else "FAIL"
        if snapshot in test_year:
            print(f"  {snapshot:%b %Y}: {status}")
            continue
        print(f"  {snapshot:%b %Y}: {status}. Open practices with no list {len(without)} "
              f"({closing} closed later); listed codes with a non-GP role {len(other) - absent}, "
              f"unknown codes {absent}")
        if f"{snapshot:%Y-%m}" == "2020-10":
            check_unlisted_prescribing(list(without["code"]))
        key = f"{snapshot:%Y%m}"
        record(f"open_practices_without_list_{key}", len(without), source, f"{closing} closed later")
        record(f"listed_codes_non_gp_role_{key}", len(other) - absent, source)

    for snapshot, rows in table.groupby("snapshot"):
        month = f"{snapshot:%Y-%m}"
        if month in published:
            total = int(rows["patients"].sum())
            record(f"patients_england_{month.replace('-', '')}", total, "data/raw/patient_lists",
                   f"published page total {published[month]}")
            print(f"  {snapshot:%b %Y}: national total {total:,}, published {published[month]:,} -> "
                  f"{'ok' if total == published[month] else 'MISMATCH'}")

    # A file that is cut short, or the wrong file, shows up as a jump in the national total.
    totals = table.groupby("snapshot")["patients"].sum()
    change = totals.pct_change()
    print("  National registered patients by snapshot (change from the one before):")
    for snapshot, total in totals.items():
        step = change[snapshot]
        flag = "" if not abs(step) > MAX_STEP else "  <- CHECK"
        print(f"    {snapshot:%b %Y}: {int(total):,}" + ("" if step != step else f" ({step:+.2%})") + flag)
        record(f"patients_england_{snapshot:%Y%m}", int(total), "data/raw/patient_lists",
               f"published page total {published[f'{snapshot:%Y-%m}']}" if f"{snapshot:%Y-%m}" in published else "")

    before, held = patients.split_holdout(table)
    (ROOT / "data" / "processed").mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "holdout").mkdir(parents=True, exist_ok=True)
    before.to_parquet(ROOT / "data" / "processed" / "patients.parquet", index=False)
    held.to_parquet(ROOT / "data" / "holdout" / "patients.parquet", index=False)


if __name__ == "__main__":
    main()
