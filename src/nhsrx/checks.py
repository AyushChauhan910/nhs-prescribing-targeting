"""Data-quality checks. Each returns a table of problems; empty means it passed."""

import duckdb
import numpy as np
import pandas as pd

from . import config, download
from .store import read, scan

VALUES = ["items", "quantity", "nic"]


def old_new_differences():
    """Every shared month, product by product: the two published datasets must agree."""
    keys = ["month", "code"]
    new = read("national", config.OVERLAP_MONTHS).groupby(keys)[VALUES].sum()
    old = read("national_old", config.OVERLAP_MONTHS).groupby(keys)[VALUES].sum()
    both = new.join(old, how="outer", lsuffix="_new", rsuffix="_old").fillna(0)
    same = np.ones(len(both), dtype=bool)
    for value in VALUES:
        same &= np.isclose(both[f"{value}_new"], both[f"{value}_old"], rtol=0, atol=0.01)
    return both[~same].reset_index()


def practice_total_differences():
    """Practice detail must add up to the separate national query, every month."""
    detail = duckdb.sql(f"SELECT month, CAST(SUM(items) AS BIGINT) AS items "
                        f"FROM ({scan('england', config.PRACTICE_MONTHS)}) GROUP BY 1").df()
    national = read("national", config.PRACTICE_MONTHS)
    medicines = national["code"].str[:6].isin([download.INSULINS, download.OTHER_MEDICINES])
    both = pd.DataFrame({"detail": detail.set_index("month")["items"],
                         "total": national[medicines].groupby("month")["items"].sum()})
    both = both.reindex(config.PRACTICE_MONTHS)
    return both[~(both["detail"] == both["total"])]


def duplicate_rows():
    """A practice and product must appear once a month."""
    return duckdb.sql(f"SELECT month, practice, code, COUNT(*) AS n "
                      f"FROM ({scan('england', config.PRACTICE_MONTHS)}) "
                      f"GROUP BY 1, 2, 3 HAVING COUNT(*) > 1").df()


def items_without_patient_count(rows, patients):
    """rows: month, practice, items. A month uses the latest April or October list."""
    snapshot = patients["snapshot"].dt.year * 100 + patients["snapshot"].dt.month
    listed = set(zip(snapshot, patients["code"]))
    taken = sorted(set(snapshot))
    latest = {m: max((s for s in taken if s <= m), default=None) for m in rows["month"].unique()}
    missing = [(latest[m], p) not in listed for m, p in zip(rows["month"], rows["practice"])]
    return rows[np.array(missing, dtype=bool)]
