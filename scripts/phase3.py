"""National split of the dulaglutide fall. "--refresh" downloads the counts again."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402

from nhsrx import config, rootcause, store  # noqa: E402
from nhsrx.results import record  # noqa: E402

TABLES = config.ROOT / "results" / "tables"
MONTHLY = TABLES / "11_dulaglutide_monthly.csv"
ANNUAL = TABLES / "13_dulaglutide_annual.csv"
SOURCE = "scripts/phase3.py"


def database():
    return duckdb.connect(str(store.DB), read_only=True)


def download():
    """One request a month; keep only national counts."""
    with database() as db:
        gp_codes = {r[0] for r in db.execute("SELECT code FROM practices").fetchall()}
    monthly, prescribed, open_ = [], {}, {}
    with ThreadPoolExecutor(3) as pool:
        months = rootcause.months()
        for month, rows in zip(months, pool.map(rootcause.fetch_month, months)):
            figures, prescribing, opened = rootcause.summarise(rows, gp_codes)
            monthly.append({"month": month, **figures})
            year = rootcause.year_to_oct(month)
            prescribed.setdefault(year, set()).update(prescribing)
            open_.setdefault(year, set()).update(opened)
            print(month, figures)
    table = pd.DataFrame(monthly)
    TABLES.mkdir(parents=True, exist_ok=True)
    table.to_csv(MONTHLY, index=False)
    yearly = table.groupby(table["month"].map(rootcause.year_to_oct))["gp_items"].sum()
    pd.DataFrame([{"year_to_oct": y, "open_practices": len(open_[y]),
                   "prescribing_practices": len(prescribed[y]), "gp_items": int(yearly[y])}
                  for y in sorted(open_)]).to_csv(ANNUAL, index=False)


def check(monthly):
    """The fresh counts must match the national totals and, to Oct 2025, the database."""
    with database() as db:
        national = dict(db.execute(
            f"SELECT month, CAST(SUM(items) AS BIGINT) FROM national "
            f"WHERE left(code, 9) = '{rootcause.DULAGLUTIDE}' GROUP BY 1").fetchall())
        stored = {r[0]: r[1:] for r in db.execute(
            f"SELECT month, COUNT(DISTINCT practice) FILTER (WHERE left(code, 9) = '{rootcause.DULAGLUTIDE}' "
            f"AND items > 0), CAST(SUM(items) FILTER (WHERE left(code, 9) = '{rootcause.DULAGLUTIDE}') AS BIGINT), "
            f"COUNT(DISTINCT practice) FROM practice_items GROUP BY 1").fetchall()}
    wrong_national = [r.month for r in monthly.itertuples() if national.get(r.month) != r.all_items]
    wrong_stored = [r.month for r in monthly.itertuples() if r.month in stored
                    and stored[r.month] != (r.prescribing_practices, r.gp_items, r.open_practices)]
    if wrong_national or wrong_stored:
        raise SystemExit(f"Counts disagree. National: {wrong_national}. Database: {wrong_stored}")
    return len(monthly), sum(m in stored for m in monthly["month"])


def splits(monthly, annual):
    m = monthly.set_index("month")
    y = annual.set_index("year_to_oct")
    pairs = [("October", rootcause.october(a), rootcause.october(b), m, a, b)
             for a, b in ((2022, 2023), (2023, 2024), (2024, 2025), (2025, 2026), (2023, 2026))]
    pairs.append(("Year to October", 2023, 2026, y, 2023, 2026))
    rows = []
    for basis, before, after, table, first, last in pairs:
        a, b = table.loc[before], table.loc[after]
        parts = rootcause.split(a["open_practices"], a["prescribing_practices"], a["gp_items"],
                                b["open_practices"], b["prescribing_practices"], b["gp_items"])
        if abs(parts["from_number_of_practices"] + parts["from_items_per_practice"] - parts["change"]) > 1e-6:
            raise SystemExit("The split does not add up")
        rows.append({"basis": basis, "from": first, "to": last,
                     "items_before": int(a["gp_items"]), "items_after": int(b["gp_items"]),
                     "practices_before": int(a["prescribing_practices"]),
                     "practices_after": int(b["prescribing_practices"]),
                     "per_practice_before": round(a["gp_items"] / a["prescribing_practices"], 2),
                     "per_practice_after": round(b["gp_items"] / b["prescribing_practices"], 2),
                     "open_before": int(a["open_practices"]), "open_after": int(b["open_practices"]),
                     **{k: round(float(v), 1) for k, v in parts.items()}})
    return pd.DataFrame(rows)


def main():
    if "--refresh" in sys.argv or not (MONTHLY.exists() and ANNUAL.exists()):
        download()
    monthly, annual = pd.read_csv(MONTHLY), pd.read_csv(ANNUAL)
    checked, in_database = check(monthly)
    record("phase3_months_matching_national_totals", checked, SOURCE)
    record("phase3_months_matching_database", in_database, SOURCE, "to October 2025")
    table = splits(monthly, annual)
    table.to_csv(TABLES / "12_dulaglutide_split.csv", index=False)
    for row in table.to_dict("records"):
        key = f"phase3_{'oct' if row['basis'] == 'October' else 'year'}_{row['from']}_{row['to']}"
        for name, value in row.items():
            if name not in ("basis", "from", "to"):
                record(f"{key}_{name}", value, SOURCE, "dulaglutide, GP practices, national")
        if row["from"] == 2023 and row["to"] == 2026:
            for part in ("from_number_of_practices", "of_which_practices_open",
                         "of_which_share_prescribing", "from_items_per_practice"):
                record(f"{key}_{part}_pct_of_change", round(100 * row[part] / row["change"], 1), SOURCE,
                       "share of the fall")
    context(monthly, table)
    print(table.T.to_string())


def context(monthly, table):
    """Other national figures the report quotes."""
    peak = monthly.loc[monthly["gp_items"].idxmax()]
    record("phase3_dulaglutide_peak_month", int(peak["month"]), SOURCE, "GP practices, since November 2020")
    record("phase3_dulaglutide_peak_items", int(peak["gp_items"]), SOURCE)
    m = monthly.set_index("month")
    for month in (202310, 202610):
        share = 100 * m.at[month, "prescribing_practices"] / m.at[month, "open_practices"]
        record(f"phase3_share_of_practices_prescribing_{month}_pct", round(float(share), 1), SOURCE)
    octobers = table[table["basis"] == "October"].set_index(["from", "to"])["change"]
    record("phase3_first_year_share_of_three_year_fall_pct",
           round(float(100 * octobers[(2023, 2024)] / octobers[(2023, 2026)]), 1), SOURCE)
    fall = table[(table["basis"] == "October") & (table["from"] == 2023) & (table["to"] == 2026)].iloc[0]
    record("phase3_three_year_fall_pct", round(float(-100 * fall["change"] / fall["items_before"]), 1), SOURCE,
           "monthly GP items, October 2023 to October 2026")
    with database() as db:
        rows = db.execute(
            "SELECT d.substance, n.month, CAST(SUM(n.items) AS BIGINT) AS items FROM national n "
            "JOIN drug_map d ON d.substance_code = left(n.code, 9) AND d.in_scope "
            "WHERE d.class = 'GLP-1 and tirzepatide' AND n.month IN (202310, 202410, 202510, 202610) "
            "AND n.code NOT IN (SELECT code FROM weight_loss_products) GROUP BY 1, 2").df()
    others = rows.pivot(index="substance", columns="month", values="items").fillna(0).astype(int)
    others.to_csv(TABLES / "14_glp1_october_items.csv")
    for name in ("Semaglutide", "Tirzepatide"):
        for month in (202310, 202610):
            record(f"phase3_national_{name.lower()}_items_{month}", int(others.at[name, month]), SOURCE,
                   "all prescribers, weight-loss brands removed")


if __name__ == "__main__":
    main()
