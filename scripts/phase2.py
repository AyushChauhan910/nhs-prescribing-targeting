"""Run every SQL query and exploratory measure and save what gets reported."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nhsrx import analysis, config, eda  # noqa: E402
from nhsrx.results import record  # noqa: E402

TABLES = config.ROOT / "results" / "tables"
PAIRS = {"Dulaglutide": (2022, 2026), "Semaglutide": (2022, 2026), "Liraglutide": (2022, 2026),
         "Tirzepatide": (2024, 2026), "Dapagliflozin": (2022, 2026), "Metformin hydrochloride": (2022, 2026)}


def main():
    db = analysis.connect()
    TABLES.mkdir(parents=True, exist_ok=True)
    totals = analysis.reconcile(db)
    if not totals["practice_rows"] == totals["after_merger_folding"] == totals["sum_of_areas"]:
        raise SystemExit(f"Totals do not reconcile: {totals}")
    for key, value in totals.items():
        record(f"phase2_{key}", value, "src/nhsrx/analysis.py reconcile")
    for name in analysis.queries():
        analysis.run(db, name).to_csv(TABLES / f"{name}.csv", index=False)
        print("saved", name)
    change = eda.quantity_per_item_change(db, PAIRS)
    change.to_csv(TABLES / "eda_quantity_per_item.csv", index=False)
    for key, value in eda.without_tirzepatide(db).items():
        record(f"without_tirzepatide_{key}", value, "src/nhsrx/eda.py", "year to October 2025")
    share = eda.area_tirzepatide_share(db)
    share.to_csv(TABLES / "eda_area_tirzepatide_share.csv", index=False)
    for label, row in (("highest", share.iloc[0]), ("lowest", share.iloc[-1])):
        record(f"area_tirzepatide_share_{label}_pct", float(row["share_pct"]), "src/nhsrx/eda.py",
               f"{row['area_name']}, year to October 2025")
    without = eda.national_class_without_tirzepatide(db)
    without.to_csv(TABLES / "eda_national_class_without_tirzepatide.csv", index=False)
    print(share.head(3).to_string(index=False), share.tail(3).to_string(index=False), without.to_string(index=False), sep="\n")
    spread, limit = eda.practice_spread(db)
    record("practice_rate_outlier_limit_2025", round(limit, 1), "src/nhsrx/eda.py", "items per 1,000 patients")
    record("practice_rate_outliers_2025", int(spread["outlier"].sum()), "src/nhsrx/eda.py")
    by_size = spread.groupby("size_quarter", observed=True).agg(
        practices=("rate", "size"), median_patients=("patients", "median"),
        p10=("rate", lambda r: r.quantile(0.1)), median=("rate", "median"),
        p90=("rate", lambda r: r.quantile(0.9)), outliers=("outlier", "sum")).round(1)
    by_size.to_csv(TABLES / "eda_rate_by_list_size.csv")
    print(totals, change.to_string(index=False), eda.without_tirzepatide(db),
          f"outlier limit {limit:.1f}, outliers {int(spread['outlier'].sum())}", by_size.to_string(), sep="\n")


if __name__ == "__main__":
    main()
