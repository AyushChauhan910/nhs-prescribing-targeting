"""Clean the downloads into one DuckDB database, plus a held-apart test-year file.

The analysis database never holds practice-level data from the test year.
"""

import duckdb
import pandas as pd

from . import config, download, mapping

DB = config.PROCESSED / "nhsrx.duckdb"
HELD_DB = config.HOLDOUT / "nhsrx_test_year.duckdb"
KEYS = ["month", "practice", "code"]


def read(kind, months):
    frames = []
    for month in months:
        file = download.path(kind, month)
        if file.exists():
            frames.append(pd.read_parquet(file).assign(month=month))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def scan(kind, months):
    """SQL reading many monthly files at once, with the month taken from the file name."""
    names = ", ".join(f"'{download.path(kind, m).as_posix()}'" for m in months)
    return (f"SELECT CAST(regexp_extract(filename, '([0-9]{{6}})[.]parquet$', 1) AS INTEGER) AS month, "
            f"* EXCLUDE (filename) FROM read_parquet([{names}], filename=true, union_by_name=true)")


def write(path, tables, queries):
    """tables: name -> data frame. queries: name -> SQL, run after the frames are loaded."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    with duckdb.connect(str(path)) as db:
        for name, frame in tables.items():
            db.register("incoming", frame)
            db.execute(f"CREATE TABLE {name} AS SELECT * FROM incoming")
            db.unregister("incoming")
        for name, sql in queries.items():
            db.execute(f"CREATE TABLE {name} AS {sql}")


def _practice_items(months):
    """Practices on the roster only. Other prescribers are left behind."""
    return (f"SELECT month, practice, code, items, quantity, nic FROM ({scan('england', months)}) "
            f"WHERE practice IN (SELECT code FROM practices)")


def build(roster, patients_before, patients_held):
    drug_map, weight, problems = mapping.build()
    if problems:
        raise ValueError("Mapping is incomplete: " + "; ".join(problems[:5]))
    before = [m for m in config.PRACTICE_MONTHS if m < config.FIRST_TEST_MONTH]
    held = [m for m in config.PRACTICE_MONTHS if m >= config.FIRST_TEST_MONTH]
    write(DB, {
        "national": read("national", config.HISTORY_MONTHS),
        "practices": roster,
        "patients": patients_before,
        "drug_map": drug_map,
        "weight_loss_products": weight,
    }, {"practice_items": _practice_items(before)})
    write(HELD_DB, {"practices": roster, "patients": patients_held},
          {"practice_items": _practice_items(held)})


def practice_month_items(database):
    """Diabetes medicine items by month and practice."""
    medicines = f"'{download.INSULINS}', '{download.OTHER_MEDICINES}'"
    with duckdb.connect(str(database), read_only=True) as db:
        return db.execute(f"SELECT month, practice, CAST(SUM(items) AS BIGINT) AS items FROM practice_items "
                          f"WHERE left(code, 6) IN ({medicines}) GROUP BY 1, 2").df()


def monthly_items():
    """Practice x month position matrix, all 72 months.

    Used only for merger matching, which is an automatic check.
    """
    rows = pd.concat([practice_month_items(DB), practice_month_items(HELD_DB)], ignore_index=True)
    table = rows.pivot_table(index="practice", columns="month", values="items", aggfunc="sum")
    table = table.reindex(columns=config.PRACTICE_MONTHS).fillna(0.0)
    table.columns = range(len(config.PRACTICE_MONTHS))
    return table
