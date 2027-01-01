"""Download through the API, one file per month and kind, resumable.

Practice results for the test year are written under data/holdout/.
"""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import pandas as pd

from . import config
from .api import ApiError, TruncatedError, layout, query

WORKERS = 3
INSULINS, OTHER_MEDICINES = "060101", "060102"
# Cost is stored as text in some months (March 2025), so always convert it.
NIC = "SUM(CAST(NIC AS FLOAT64))"
# Practices per request: about 23,000 rows, under the 32,000 limit.
CHUNK = 350
# Kinds whose values are about practices, so the test year is held apart.
HELD = {"england", "areamap"}
MANIFEST = config.RAW / "manifest.jsonl"
_manifest_lock = threading.Lock()


def path(kind, month):
    root = config.HOLDOUT / "raw" if kind in HELD and month >= config.FIRST_TEST_MONTH else config.RAW
    return root / kind / f"{month}.parquet"


def table_for(kind, month):
    old = kind == "national_old" or month < 202011
    return f"EPD_{month}" if old else f"EPD_SNOMED_{month}"


def _medicines(column):
    return f"({column} LIKE '{INSULINS}%' OR {column} LIKE '{OTHER_MEDICINES}%')"


def _national(table, col, month):
    sql = (f"SELECT {col['code']} AS code, {col['name']} AS name, {col['substance']} AS substance, "
           f"SUM(ITEMS) AS items, SUM(TOTAL_QUANTITY) AS quantity, {NIC} AS nic "
           f"FROM `{table}` WHERE {col['code']} LIKE '0601%' GROUP BY 1,2,3")
    return [query(table, sql)]


def _practice_range(table, col, codes, low, high):
    """All diabetes medicine rows for practices with low <= code < high (None is open).

    Halves the range if the reply is over the row limit.
    """
    where = [_medicines(col["code"])]
    if low is not None:
        where.append(f"PRACTICE_CODE >= '{low}'")
    if high is not None:
        where.append(f"PRACTICE_CODE < '{high}'")
    sql = (f"SELECT PRACTICE_CODE AS practice, {col['code']} AS code, SUM(ITEMS) AS items, "
           f"SUM(TOTAL_QUANTITY) AS quantity, {NIC} AS nic FROM `{table}` "
           f"WHERE {' AND '.join(where)} GROUP BY 1,2")
    try:
        return [query(table, sql)]
    except TruncatedError:
        inside = [c for c in codes if (low is None or c >= low) and (high is None or c < high)]
        if len(inside) < 2:
            raise
        middle = inside[len(inside) // 2]
        return (_practice_range(table, col, codes, low, middle)
                + _practice_range(table, col, codes, middle, high))


def _england(table, col, month):
    """Every practice, split by practice code so area renames cannot lose anyone."""
    codes = sorted(set(pd.read_parquet(path("areamap", month))["practice"].dropna()))
    edges = [None] + codes[CHUNK::CHUNK] + [None]
    return [rows for low, high in zip(edges, edges[1:])
            for rows in _practice_range(table, col, codes, low, high)]


def _areamap(table, col, month):
    sql = (f"SELECT DISTINCT PRACTICE_CODE AS practice, {col['area']} AS area FROM `{table}` "
           f"WHERE {_medicines(col['code'])}")
    return [query(table, sql)]


FETCHERS = {"national": _national, "national_old": _national, "england": _england, "areamap": _areamap}


def save(kind, month, replies, table, seconds):
    frame = pd.DataFrame([row for rows in replies for row in rows])
    for column, dtype in (("items", "int64"), ("quantity", "float64"), ("nic", "float64")):
        if column in frame:
            frame[column] = pd.to_numeric(frame[column]).astype(dtype)
    target = path(kind, month)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    frame.to_parquet(temporary, index=False)
    temporary.replace(target)
    entry = {"kind": kind, "month": month, "table": table, "rows": len(frame), "requests": len(replies),
             "seconds": round(seconds, 1), "retrieved": datetime.now().isoformat(timespec="seconds")}
    with _manifest_lock, open(MANIFEST, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")


def fetch(kind, month):
    table = table_for(kind, month)
    start = time.monotonic()
    col = layout(table)
    if kind in HELD and col["area"] is None:
        raise ApiError(f"{table}: no area column")
    replies = FETCHERS[kind](table, col, month)
    save(kind, month, replies, table, time.monotonic() - start)


def jobs():
    wanted = [("national", m) for m in config.HISTORY_MONTHS]
    wanted += [("national_old", m) for m in config.OVERLAP_MONTHS]
    for kind in ("areamap", "england"):  # england needs that month's areamap first
        wanted += [(kind, m) for m in config.PRACTICE_MONTHS]
    return [(kind, m) for kind, m in wanted if not path(kind, m).exists()]


def _fetch_all(todo):
    failures, start = [], time.monotonic()
    with ThreadPoolExecutor(WORKERS) as pool:
        running = {pool.submit(fetch, *job): job for job in todo}
        for done, future in enumerate(as_completed(running), 1):
            if future.exception():
                failures.append((running[future], str(future.exception())[:200]))
                print("FAILED", running[future], failures[-1][1], flush=True)
                if len(failures) >= 15:
                    pool.shutdown(cancel_futures=True)
                    break
            if done % 12 == 0:
                print(f"  {done}/{len(todo)} after {(time.monotonic() - start) / 60:.1f} min", flush=True)
    return failures


def run():
    """Fetch everything still missing. Returns the failures."""
    todo = jobs()
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    print(f"{len(todo)} downloads to do", flush=True)
    failures = _fetch_all([job for job in todo if job[0] != "england"])
    return failures or _fetch_all([job for job in todo if job[0] == "england"])
