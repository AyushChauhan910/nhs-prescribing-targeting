"""Run the SQL in sql/ against the analysis database, never the test-year one."""

import duckdb
import pandas as pd

from . import config, mergers, store
from .pipeline import REVIEW

SQL = config.ROOT / "sql"
AREA_NAMES = config.ROOT / "data" / "area_names.csv"


def crosswalk():
    """Closed practices and the practice each strong merger match folds them into."""
    final = mergers.crosswalk(pd.read_csv(REVIEW, dtype={"closed_code": str, "receiver_code": str}))
    return pd.DataFrame({"closed_code": list(final), "code": list(final.values())}, dtype=str)


def connect(database=None):
    """A scratch connection with the database attached read-only and the views built."""
    db = duckdb.connect()
    db.execute(f"ATTACH '{(database or store.DB).as_posix()}' AS base (READ_ONLY)")
    latest = db.execute("SELECT MAX(month), (SELECT MAX(snapshot) FROM base.patients) "
                        "FROM base.practice_items").fetchall()[0]
    first_test = pd.Timestamp(2025, 11, 1)
    if latest[0] >= config.FIRST_TEST_MONTH or pd.Timestamp(latest[1]) >= first_test:
        raise RuntimeError("The analysis database holds test-year practice data")
    build_views(db)
    return db


def build_views(db):
    """Add the merger table and area names, then the shared views over schema "base"."""
    for name, frame in (("crosswalk", crosswalk()), ("area_names", pd.read_csv(AREA_NAMES))):
        db.register("incoming", frame)
        db.execute(f"CREATE TABLE {name} AS SELECT * FROM incoming")
        db.unregister("incoming")
    db.execute((SQL / "00_views.sql").read_text(encoding="utf-8"))


def queries():
    return sorted(p.stem for p in SQL.glob("*.sql") if not p.stem.startswith("00"))


def run(db, name):
    return db.execute((SQL / f"{name}.sql").read_text(encoding="utf-8")).df()


def reconcile(db):
    """Do practice totals survive the joins and add up to area totals?"""
    def one(sql):
        return db.execute(sql).fetchall()[0][0]

    base = one("SELECT SUM(i.items) FROM base.practice_items i JOIN base.drug_map d "
               "ON d.substance_code = left(i.code, 9) AND d.in_scope "
               "WHERE i.code NOT IN (SELECT code FROM base.weight_loss_products)")
    monthly = one("SELECT SUM(items) FROM monthly")
    areas = one("SELECT SUM(items) FROM (SELECT area_name, SUM(items) AS items FROM monthly "
                "JOIN practices USING (practice) GROUP BY 1)")
    national = one(f"SELECT SUM(items) FROM national_monthly WHERE month BETWEEN "
                   f"{config.PRACTICE_MONTHS[0]} AND {config.FIRST_TEST_MONTH - 1}")
    in_years = one("SELECT SUM(class_items) FROM practice_year")
    all_class = one("SELECT SUM(items) FROM monthly WHERE class = 'GLP-1 and tirzepatide'")
    return {"practice_rows": int(base), "after_merger_folding": int(monthly), "sum_of_areas": int(areas),
            "gp_share_of_national_pct": round(100 * monthly / national, 2),
            "class_items_kept_in_practice_year_pct": round(100 * in_years / all_class, 2)}
