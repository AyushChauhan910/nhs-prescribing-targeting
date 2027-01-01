"""Every month including the test year, for use only once the test has run."""

import json

import duckdb

from . import analysis, config, store

MARKER = config.ROOT / "results" / "test_run.json"


def connect_all():
    """Both databases as one, with the shared views running to October 2026."""
    if not MARKER.exists() or "finished" not in json.loads(MARKER.read_text(encoding="utf-8")):
        raise RuntimeError("The test has not run: practice data for the test year stays closed")
    db = duckdb.connect()
    db.execute(f"ATTACH '{store.DB.as_posix()}' AS pre (READ_ONLY)")
    db.execute(f"ATTACH '{store.HELD_DB.as_posix()}' AS held (READ_ONLY)")
    db.execute("CREATE SCHEMA base")
    for name in ("practice_items", "patients"):
        db.execute(f"CREATE VIEW base.{name} AS SELECT * FROM pre.{name} UNION ALL BY NAME SELECT * FROM held.{name}")
    for name in ("practices", "drug_map", "weight_loss_products", "national"):
        db.execute(f"CREATE VIEW base.{name} AS SELECT * FROM pre.{name}")
    analysis.build_views(db)
    # The same views again, with the year list one year longer.
    sql = (analysis.SQL / "00_views.sql").read_text(encoding="utf-8")
    later = sql.replace("range(2021, 2026)", "range(2021, 2027)")
    if later == sql:
        raise RuntimeError("The year list in sql/00_views.sql has moved")
    db.execute(later.replace("CREATE TABLE", "CREATE OR REPLACE TABLE").replace("CREATE VIEW", "CREATE OR REPLACE VIEW"))
    return db
