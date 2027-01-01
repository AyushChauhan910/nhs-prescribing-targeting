"""Phase 1 after the download: quality checks, database, areas and mergers."""

import pandas as pd

from . import areas, checks, config, mapping, mergers, patients, practices, store, download
from .results import record

REVIEW = config.ROOT / "reports" / "merger_review.csv"
ITEM_SHARE_LIMIT = 0.01


class CheckFailed(RuntimeError):
    pass


def require(problems, what):
    if len(problems):
        raise CheckFailed(f"{what}: {len(problems)} problems, for example\n{problems.head()}")
    print(f"  pass: {what}")


def summarise(ours, lists, found, rows, weight):
    """Figures quoted in the phase 1 report. rows: pre-test month, practice, items."""
    source = "src/nhsrx/pipeline.py"
    closed = ours[ours["closed"] >= "2020-11-01"]
    never = closed[~closed["code"].isin(set(lists.index))]
    unlisted = rows[rows["practice"].isin(set(never["code"]))]
    figures = {
        "roster_practices_england": len(ours),
        "areas_today": int(ours["area"].nunique()),
        "practices_prescribing_pre_test": int(rows["practice"].nunique()),
        "practice_items_total_pre_test": int(rows["items"].sum()),
        "closures_official_since_202011": len(closed),
        "closures_on_merger_list": int(closed["code"].isin(found["closed_code"]).sum()),
        "closures_never_on_a_patient_list": len(never),
        "closures_never_listed_but_prescribed_pre_test": int(unlisted["practice"].nunique()),
        "closures_never_listed_items_pre_test": int(unlisted["items"].sum()),
        "merger_test_year_closures": int(found["in_test_year"].sum()),
    }
    earlier = found[~found["in_test_year"]]
    strong = earlier[earlier["strength"] == "strong"]
    figures["merger_strong_median_list_gain_per_closed_patient"] = round(
        float((strong["list_gain"].astype(float) / strong["closed_patients"].astype(float)).median()), 2)
    weak = earlier[earlier["strength"] == "weak"]  # which signals: earlier closures only
    figures["merger_weak_several_receivers"] = int(weak["note"].str.contains("dispersed").sum())
    figures["merger_weak_list_jump_same_postcode"] = int((weak["note"] == "only list jump and same postcode").sum())
    figures["merger_weak_list_jump_only"] = int((weak["note"] == "only list jump").sum())
    national = store.read("national", [202310, 202510, 202610])
    drug_map = mapping.build()[0]
    in_class = set(drug_map.loc[drug_map["class"] == mapping.CLASS_GLP1, "substance_code"])
    national = national[national["code"].str[:9].isin(in_class) & ~national["code"].isin(set(weight["code"]))]
    for month, items in national.groupby("month")["items"].sum().items():
        figures[f"class_items_without_weight_loss_{month}"] = int(items)
    for key, value in figures.items():
        record(key, value, source)
        print(f"  {key}: {value}")


def run():
    missing = download.jobs()
    if missing:
        raise CheckFailed(f"{len(missing)} downloads still missing, for example {missing[:3]}")
    gp = practices.load_gp_practices()
    ours = areas.roster()
    lists_long, absent = patients.load()
    if absent:
        raise CheckFailed(f"Patient lists missing: {absent}")
    before, held = patients.split_holdout(lists_long)
    lists = lists_long.pivot(index="code", columns="snapshot", values="patients").sort_index(axis=1)

    print("Quality checks")
    require(checks.duplicate_rows(), "a practice and product appear once a month")
    require(checks.practice_total_differences(), "practice detail adds up to the national totals, every month")
    differences = checks.old_new_differences()
    require(differences, "old and new datasets agree, every product, all shared months")
    record("old_new_months_compared", len(config.OVERLAP_MONTHS), "national and national_old files")
    record("old_new_product_differences", len(differences), "national and national_old files")
    drug_map, weight, problems = mapping.build()
    require(pd.DataFrame({"problem": problems}), "every section 6.1 code is in the map")

    print("Areas")
    amap = areas.area_map()
    require(areas.outside_roster(amap, gp, ours), "no GP practice with prescribing is left off the roster")
    elsewhere = areas.filed_elsewhere(amap, ours)
    source = "data areamap files against the official practice list, 72 months"
    record("area_filed_elsewhere_practices", int(elsewhere["practice"].nunique()), source)
    record("area_filed_elsewhere_practice_months", len(elsewhere), source)
    print(f"  filed under another current area: {elsewhere['practice'].nunique()} practices, "
          f"{len(elsewhere)} practice-months")

    print("Database")
    store.build(ours, before, held)
    rows = store.practice_month_items(store.DB)
    unlisted = checks.items_without_patient_count(rows, before)
    share = float(unlisted["items"].sum() / rows["items"].sum())
    record("items_share_without_patient_count", share, "data/processed/nhsrx.duckdb", "Nov 2020 to Oct 2025")
    record("practices_without_patient_count_but_prescribing", int(unlisted["practice"].nunique()),
           "data/processed/nhsrx.duckdb", "Nov 2020 to Oct 2025")
    if share > ITEM_SHARE_LIMIT:
        raise CheckFailed(f"{share:.2%} of items are from practice-months with no patient count")
    print(f"  items with no patient count: {share:.3%} ({unlisted['practice'].nunique()} practices)")

    print("Mergers")
    found = mergers.match(ours, gp, lists, store.monthly_items(), config.PRACTICE_MONTHS)
    REVIEW.parent.mkdir(parents=True, exist_ok=True)
    mergers.hide_test_year_values(found).to_csv(REVIEW, index=False)
    counts = found["strength"].value_counts()
    record("merger_closures_examined", len(found), "reports/merger_review.csv")
    for strength in ("strong", "weak", "none"):
        record(f"merger_{strength}", int(counts.get(strength, 0)), "reports/merger_review.csv")
    print(f"  practices that left the patient lists: {len(found)}; {counts.to_dict()}")

    print("Summary")
    summarise(ours, lists, found, rows, weight)
