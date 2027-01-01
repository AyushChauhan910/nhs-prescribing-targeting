"""Small client for the NHSBSA Open Data Portal SQL API.

Two traps it guards against:
- A reply over 32,000 rows says "success" but holds no rows, only a file link.
- A query that matches nothing looks the same as "no prescribing".
"""

import threading
import time

import requests

URL = "https://opendata.nhsbsa.net/api/3/action/datastore_search_sql"
PAUSE_SECONDS = 0.8  # between request starts, across all threads: at most 75 a minute
RETRY_STATUS = {429, 502, 503, 504}


class ApiError(RuntimeError):
    pass


class TruncatedError(ApiError):
    """The reply was over the row limit, so it held no rows."""


_lock = threading.Lock()
_next_start = 0.0


def _wait_for_turn():
    global _next_start
    with _lock:
        now = time.monotonic()
        start = max(now, _next_start)
        _next_start = start + PAUSE_SECONDS
    time.sleep(start - now)


def parse_reply(payload, allow_empty=False):
    """Return the rows from a decoded API reply, or raise."""
    if payload.get("success") not in (True, "true"):
        raise ApiError(f"API reported failure: {str(payload.get('error'))[:500]}")
    outer = payload["result"]
    inner = outer.get("result", outer)
    for level in (outer, inner):
        if str(level.get("records_truncated", "")).lower() == "true":
            raise TruncatedError("Reply is over the row limit, so no rows were returned. Narrow the query.")
    records = inner.get("records", [])
    if not records and not allow_empty:
        raise ApiError("Query returned no rows. Check the month, column names and filter.")
    return records


def query(table, sql, allow_empty=False, tries=4, timeout=170):
    """Run one SQL query against one monthly table."""
    for attempt in range(1, tries + 1):
        _wait_for_turn()
        try:
            reply = requests.get(URL, params={"resource_id": table, "sql": sql}, timeout=timeout)
        except (requests.ConnectionError, requests.Timeout) as error:
            if attempt == tries:
                raise ApiError(f"{table}: no reply after {tries} tries ({type(error).__name__})")
            time.sleep(15 * attempt)
            continue
        if reply.status_code in RETRY_STATUS and attempt < tries:
            time.sleep(15 * attempt)
            continue
        try:
            payload = reply.json()
        except ValueError:
            raise ApiError(f"HTTP {reply.status_code}, not JSON: {reply.text[:300]}")
        return parse_reply(payload, allow_empty)


def _first(row, names, table, needed=True):
    for name in names:
        if name in row:
            return name
    if needed:
        raise ApiError(f"Unknown layout in {table}: {sorted(row)}")
    return None


def layout(table):
    """Column names differ between months, so read them from one row."""
    row = query(table, f"SELECT * FROM `{table}` LIMIT 1")[0]
    return {
        "code": _first(row, ("BNF_PRESENTATION_CODE", "BNF_CODE"), table),
        "name": _first(row, ("BNF_PRESENTATION_NAME", "BNF_DESCRIPTION"), table),
        "substance": _first(row, ("CHEMICAL_SUBSTANCE_BNF_DESCR", "BNF_CHEMICAL_SUBSTANCE"), table),
        # Older months have no area column; only the national totals use those.
        "area": _first(row, ("ICB_CODE", "STP_CODE"), table, needed=False),
    }


def bnf_column(table):
    """The medicine code column changed name in early 2025."""
    return layout(table)["code"]


def table_name(year, month):
    """EPD with SNOMED from November 2020, the retired EPD before that."""
    stamp = f"{year}{month:02d}"
    return f"EPD_SNOMED_{stamp}" if stamp >= "202011" else f"EPD_{stamp}"
