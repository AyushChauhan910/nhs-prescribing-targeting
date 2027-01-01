"""Exploratory measures. National figures may run to October 2026; anything about
areas or practices comes from views that stop at October 2025."""

import pandas as pd

from .workdays import working_days

CLASS = "GLP-1 and tirzepatide"


def per_working_day(db, by="class", only_class=None):
    """National items per working day, one column per class or medicine."""
    where = f"WHERE class = '{only_class}'" if only_class else ""
    rows = db.execute(f"SELECT month, {by} AS name, CAST(SUM(items) AS BIGINT) AS items "
                      f"FROM national_monthly {where} GROUP BY 1, 2").df()
    table = rows.pivot(index="month", columns="name", values="items")
    table = table.div([working_days(int(m)) for m in table.index], axis=0)
    table.index = pd.to_datetime(table.index.astype(str), format="%Y%m")
    return table


def quantity_per_item_change(db, pairs):
    """Did each item come to hold more or less medicine?

    pairs: substance -> (earlier year, later year). Products are compared with
    themselves and weighted by their items in the later year, so switching between
    strengths does not count as a change.
    """
    rows = db.execute("SELECT year_to_oct, substance, product, SUM(items) AS items, SUM(quantity) AS quantity "
                      "FROM national_monthly GROUP BY 1, 2, 3").df()
    rows["per_item"] = rows["quantity"] / rows["items"]
    out = []
    for substance, (earlier, later) in pairs.items():
        mine = rows[rows["substance"] == substance].set_index("product")
        a, b = mine[mine["year_to_oct"] == earlier], mine[mine["year_to_oct"] == later]
        both = a.join(b, how="inner", suffixes=("_a", "_b"))
        change = ((both["per_item_b"] / both["per_item_a"]) * both["items_b"]).sum() / both["items_b"].sum() - 1
        out.append((substance, earlier, later, round(100 * change, 1),
                    round(100 * float(both["items_b"].sum() / b["items"].sum()), 1)))
    return pd.DataFrame(out, columns=["medicine", "from_year", "to_year", "quantity_per_item_change_pct",
                                      "items_covered_pct"])


def _overlap_top_tenth(a, b):
    n = len(a) // 10
    return 100 * len(set(a.nlargest(n).index) & set(b.nlargest(n).index)) / n


def without_tirzepatide(db, year=2025):
    """Does the picture hold if tirzepatide is taken out?"""
    rows = db.execute(f"SELECT practice, area_name, patients, class_items, tirzepatide_items "
                      f"FROM practice_year WHERE year_to_oct = {year} ORDER BY practice").df().set_index("practice")
    rows["other_items"] = rows["class_items"] - rows["tirzepatide_items"]
    with_it = 1000 * rows["class_items"] / rows["patients"]
    without = 1000 * rows["other_items"] / rows["patients"]
    area = rows.groupby("area_name")[["class_items", "other_items", "patients"]].sum()
    return {
        "practices": len(rows),
        "practice_rank_correlation": round(float(with_it.corr(without, method="spearman")), 3),
        "practices_in_both_top_tenths_pct": round(_overlap_top_tenth(with_it, without), 1),
        "area_rank_correlation": round(float((area["class_items"] / area["patients"]).corr(
            area["other_items"] / area["patients"], method="spearman")), 3),
    }


def area_tirzepatide_share(db, year=2025):
    """Tirzepatide as a share of each area's class items."""
    return db.execute(f"SELECT area_name, ROUND(100.0 * SUM(tirzepatide_items) / SUM(class_items), 1) AS share_pct "
                      f"FROM practice_year WHERE year_to_oct = {year} GROUP BY 1 ORDER BY 2 DESC, 1").df()


def national_class_without_tirzepatide(db):
    return db.execute(f"SELECT year_to_oct, CAST(SUM(items) AS BIGINT) AS items FROM national_monthly "
                      f"WHERE class = '{CLASS}' AND substance <> 'Tirzepatide' AND year_to_oct BETWEEN 2021 AND 2026 "
                      f"GROUP BY 1 ORDER BY 1").df()


def practice_spread(db, year=2025):
    """Practice rates with a list-size quarter and an outlier mark (above Q3 + 1.5 x IQR)."""
    rows = db.execute(f"SELECT practice, patients, 1000.0 * class_items / patients AS rate "
                      f"FROM practice_year WHERE year_to_oct = {year} ORDER BY practice").df()
    q1, q3 = rows["rate"].quantile([0.25, 0.75])
    rows["outlier"] = rows["rate"] > q3 + 1.5 * (q3 - q1)
    rows["size_quarter"] = pd.qcut(rows["patients"], 4, labels=["smallest", "second", "third", "largest"])
    return rows, float(q3 + 1.5 * (q3 - q1))
