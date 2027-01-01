"""Phase 6: two statistics tests and the dulaglutide fall by area. Run after the test.

Definitions, written down before any result was looked at:

A. Momentum. "Fastest growers" are the top quarter by rise in rate between the two
   years before. The outcome is "clearly increased" (the project's target) the
   next year. Shown for each year; 2025-26 is the headline. A gap under 5 points
   is too small to change the plan.

B. Switching. Exposure is dulaglutide items per 1,000 patients in 2022-23, before
   the fall. Practices are compared inside 16 groups (quarters of list size x
   quarters of other diabetes prescribing), top third against bottom third. The
   outcome is tirzepatide items per 1,000 in 2024-25 (mostly before tirzepatide
   was funded for obesity), with 2025-26 as a second look. A gap under 10% of the
   average rate is too small to change the plan.
   Extra check, not in the plan: the same comparison with semaglutide as the
   exposure. If it gives a similar gap, the link is about being keen on this kind
   of medicine, not about replacing dulaglutide.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nhsrx import after_test, config, model, rootcause, stats  # noqa: E402
from nhsrx.results import record  # noqa: E402

TABLES = config.ROOT / "results" / "tables"
SOURCE = "scripts/phase6.py"
BASE_YEAR = 2023
MEDICINES = ("Dulaglutide", "Semaglutide", "Tirzepatide")


def momentum(data):
    rows = []
    for year in (2023, 2024, 2025, 2026):
        outcome, _ = model.outcomes(data, year)
        earlier, later = model.year_table(data, year - 2), model.year_table(data, year - 1)
        prior = (later["rate"] - earlier["rate"]).reindex(outcome.index).dropna()
        fast = prior > prior.quantile(0.75)
        rows.append({"year_to_oct": year, **stats.proportion_gap(
            fast, outcome.loc[prior.index, "label"], data.areas.reindex(prior.index), config.SEED)})
    return pd.DataFrame(rows)


def switching(db):
    years = db.execute("SELECT year_to_oct, practice, area_name, patients, diabetes_items, class_items, "
                       "tirzepatide_items, dulaglutide_items FROM practice_year ORDER BY ALL").df()
    sema = db.execute(f"SELECT practice, SUM(items) AS items FROM monthly WHERE substance = 'Semaglutide' "
                      f"AND year_to_oct = {BASE_YEAR} GROUP BY 1").df().set_index("practice")["items"]
    base = years[years["year_to_oct"] == BASE_YEAR].set_index("practice")
    rows = []
    for outcome_year in (2025, 2026):
        later = years[years["year_to_oct"] == outcome_year].set_index("practice")
        both = base.index.intersection(later.index)
        table = pd.DataFrame(index=both)
        table["size"] = base.loc[both, "patients"]
        table["other"] = 1000 * (base.loc[both, "diabetes_items"] - base.loc[both, "class_items"]) / table["size"]
        table["Dulaglutide"] = 1000 * base.loc[both, "dulaglutide_items"] / table["size"]
        table["Semaglutide"] = 1000 * sema.reindex(both, fill_value=0) / table["size"]
        tirzepatide = 1000 * later.loc[both, "tirzepatide_items"] / later.loc[both, "patients"]
        for exposure in ("Dulaglutide", "Semaglutide"):
            stratum, arm = stats.strata_and_arms(table, exposure, "size", "other")
            rows.append({"exposure": exposure, "outcome_year": outcome_year, "practices": len(both),
                         **stats.median_gap(stratum, arm, tirzepatide, base.loc[both, "area_name"], config.SEED)})
    return pd.DataFrame(rows)


def by_area(db):
    """The October 2023 to October 2026 fall, area by area, on the same counts as phase 3."""
    counts = db.execute(f"""
        SELECT a.area_name, i.month, COUNT(DISTINCT i.practice) AS open_practices,
               COUNT(DISTINCT i.practice) FILTER (WHERE left(i.code, 9) = '{rootcause.DULAGLUTIDE}' AND i.items > 0)
                   AS prescribing,
               COALESCE(SUM(i.items) FILTER (WHERE left(i.code, 9) = '{rootcause.DULAGLUTIDE}'), 0) AS items
        FROM base.practice_items i
        JOIN base.practices p ON p.code = i.practice
        JOIN area_names a ON a.area = p.area
        WHERE i.month IN (202310, 202610) AND (left(i.code, 6) IN ('060101', '060102'))
        GROUP BY 1, 2""").df().set_index(["area_name", "month"])
    medicines = db.execute("""
        SELECT a.area_name, i.month, d.substance, SUM(i.items) AS items
        FROM base.practice_items i
        JOIN base.drug_map d ON d.substance_code = left(i.code, 9) AND d.in_scope
        JOIN base.practices p ON p.code = i.practice
        JOIN area_names a ON a.area = p.area
        WHERE i.month IN (202310, 202610) AND i.code NOT IN (SELECT code FROM base.weight_loss_products)
          AND d.substance IN ('Dulaglutide', 'Semaglutide', 'Tirzepatide')
        GROUP BY 1, 2, 3""").df()
    medicines = medicines.pivot_table(index=["area_name", "month"], columns="substance", values="items").fillna(0)
    patients = db.execute("""
        SELECT a.area_name, CAST(strftime(s.snapshot, '%Y%m') AS INTEGER) AS month, SUM(s.patients) AS patients
        FROM base.patients s
        JOIN base.practices p ON p.code = s.code
        JOIN area_names a ON a.area = p.area
        WHERE s.snapshot IN (DATE '2023-10-01', DATE '2026-10-01')
        GROUP BY 1, 2""").df().set_index(["area_name", "month"])["patients"]
    rows = []
    for area in sorted(counts.index.get_level_values(0).unique()):
        a, b = counts.loc[(area, 202310)], counts.loc[(area, 202610)]
        parts = rootcause.split(a["open_practices"], a["prescribing"], a["items"],
                                b["open_practices"], b["prescribing"], b["items"])
        row = {"area": area, "items_before": int(a["items"]), "items_after": int(b["items"]),
               "fall_pct": -100 * parts["change"] / a["items"], **parts}
        for name in MEDICINES:
            before = 1000 * medicines.at[(area, 202310), name] / patients[(area, 202310)]
            after = 1000 * medicines.at[(area, 202610), name] / patients[(area, 202610)]
            row[f"{name.lower()}_change_per_1000"] = after - before
            if name == "Dulaglutide":
                row["dulaglutide_per_1000_before"] = before
        rows.append(row)
    return pd.DataFrame(rows)


def area_links(areas, seed, resamples=2000):
    """Across areas: what goes with a bigger rise in semaglutide or tirzepatide?

    The third line is an extra check added after seeing the second: if areas that merely
    used more dulaglutide at the start also rose more, the drop itself may not matter.
    """
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(areas), (resamples, len(areas)))
    drop = -areas["dulaglutide_change_per_1000"]
    pairs = [("drop_vs_semaglutide", drop, "semaglutide"), ("drop_vs_tirzepatide", drop, "tirzepatide"),
             ("start_vs_tirzepatide", areas["dulaglutide_per_1000_before"], "tirzepatide")]
    rows = []
    for name, x, medicine in pairs:
        y = areas[f"{medicine}_change_per_1000"]
        values = [x.iloc[d].corr(y.iloc[d], method="spearman") for d in draws]
        rows.append({"link": name, "rank_correlation": x.corr(y, method="spearman"),
                     "low": np.percentile(values, 2.5), "high": np.percentile(values, 97.5)})
    return pd.DataFrame(rows)


def save(table, name, prefix, keys):
    table.round(4).to_csv(TABLES / name, index=False)
    for row in table.to_dict("records"):
        key = "_".join([prefix, *(str(row[k]).lower() for k in keys)])
        for column, value in row.items():
            if column not in keys:
                record(f"{key}_{column}", round(float(value), 4), SOURCE)


def main():
    db = after_test.connect_all()
    data = model.load(db)

    a = momentum(data)
    save(a, "26_momentum_test.csv", "stat_momentum", ["year_to_oct"])
    print(a.round(1).T.to_string())

    b = switching(db)
    save(b, "27_switching_test.csv", "stat_switching", ["exposure", "outcome_year"])
    print(b.round(3).T.to_string())

    areas = by_area(db)
    national = pd.read_csv(TABLES / "11_dulaglutide_monthly.csv").set_index("month")["gp_items"]
    if not (areas["items_before"].sum() == national[202310] and areas["items_after"].sum() == national[202610]):
        raise SystemExit("Areas do not add up to the national figures from phase 3")
    areas.round(3).to_csv(TABLES / "28_dulaglutide_by_area.csv", index=False)
    record("area_split_areas", len(areas), SOURCE)
    record("area_split_fall_pct_smallest", round(float(areas["fall_pct"].min()), 1), SOURCE)
    record("area_split_fall_pct_largest", round(float(areas["fall_pct"].max()), 1), SOURCE)
    record("area_split_fall_pct_median", round(float(areas["fall_pct"].median()), 1), SOURCE)
    per_practice_share = areas["from_items_per_practice"] / areas["change"]
    record("area_split_areas_where_per_practice_is_the_larger_part", int((per_practice_share > 0.5).sum()), SOURCE)
    record("area_split_per_practice_share_pct_smallest", round(float(100 * per_practice_share.min()), 1), SOURCE)
    record("area_split_per_practice_share_pct_largest", round(float(100 * per_practice_share.max()), 1), SOURCE)
    links = area_links(areas, config.SEED)
    save(links, "29_area_medicine_links.csv", "area_link", ["link"])
    print("areas", len(areas), "fall pct", round(areas["fall_pct"].min(), 1), "to", round(areas["fall_pct"].max(), 1))
    print(links.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
