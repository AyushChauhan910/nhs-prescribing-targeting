"""Match practices that disappear from the patient lists to practices that took them on.

Three signals, as defined in PLAN.md: distance, a jump in the receiver's list and a
step up in the receiver's diabetes items, the last two beyond the area's usual change.
"""

import numpy as np
import pandas as pd
import requests

from . import config

NEAR_KM = 5.0
SHARE = 0.5          # receiver must gain at least half of what the closed practice had
WINDOW = 6           # months either side for the item step
QUIET = 0.25         # a month below this share of the usual level counts as stopped
POSTCODES = config.RAW / "postcodes.csv"


def locate(postcodes):
    """Latitude and longitude from postcodes.io (built on ONS data). Cached.

    Only practice postcodes, which are public, are sent.
    """
    known = pd.read_csv(POSTCODES) if POSTCODES.exists() else pd.DataFrame(columns=["postcode", "lat", "lon"])
    wanted = sorted(set(postcodes) - set(known["postcode"]) - {""})
    found = []
    for start in range(0, len(wanted), 100):
        batch = wanted[start:start + 100]
        reply = requests.post("https://api.postcodes.io/postcodes", json={"postcodes": batch}, timeout=60)
        reply.raise_for_status()
        for entry in reply.json()["result"]:
            result = entry["result"]
            if result is None:  # retired postcodes have their own lookup
                old = requests.get(f"https://api.postcodes.io/terminated_postcodes/{entry['query']}", timeout=60)
                result = old.json().get("result") if old.ok else None
            found.append((entry["query"], result and result["latitude"], result and result["longitude"]))
    if found:
        new = pd.DataFrame(found, columns=["postcode", "lat", "lon"])
        known = new if known.empty else pd.concat([known, new], ignore_index=True)
        POSTCODES.parent.mkdir(parents=True, exist_ok=True)
        known.to_csv(POSTCODES, index=False)
    return {r.postcode: (r.lat, r.lon) for r in known.itertuples() if pd.notna(r.lat)}


def distance_km(a, b):
    lat1, lon1, lat2, lon2 = map(np.radians, (*a, *b))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return float(2 * 6371 * np.arcsin(np.sqrt(h)))


def disappearances(lists):
    """lists: practice x snapshot patient counts (NaN when absent), columns in date order.

    Returns {code: (last snapshot listed, first snapshot not listed)}.
    """
    gone = {}
    columns = list(lists.columns)
    for code, row in lists.iterrows():
        present = [i for i, v in enumerate(row.to_numpy()) if v > 0]
        if present and present[-1] < len(columns) - 1:
            gone[code] = (columns[present[-1]], columns[present[-1] + 1])
    return gone


def last_active_month(series):
    """series: monthly items for the closed practice, indexed by position, NaN as 0."""
    active = series[series > 0]
    if active.empty:
        return None
    usual = active.median()
    return int(series[series >= QUIET * usual].index.max())


def signals(closed, receiver, lists, items, areas, event, snapshots):
    """The two data signals for one closed/receiver pair.

    items: practice x month position. event: month position of the last active month.
    """
    last, after = snapshots
    size = lists.at[closed, last]
    before_list = lists.at[receiver, last]
    before_list = 0.0 if pd.isna(before_list) else before_list
    same_area = areas[areas == areas[closed]].index.intersection(lists.index)
    pair = lists.loc[same_area, [last, after]].dropna()
    pair = pair[(pair[last] > 0) & (pair[after] > 0)]
    usual = float((pair[after] / pair[last]).median())
    list_gain = lists.at[receiver, after] - before_list * usual

    months_before = [m for m in range(event - WINDOW + 1, event + 1) if m in items.columns]
    months_after = [m for m in range(event + 1, event + WINDOW + 1) if m in items.columns]
    step = closed_average = None
    if months_before and len(months_after) >= 3:
        area_rows = items.index.intersection(same_area).difference([closed, receiver])
        area_before = items.loc[area_rows, months_before].to_numpy().sum() / len(months_before)
        area_after = items.loc[area_rows, months_after].to_numpy().sum() / len(months_after)
        trend = area_after / area_before if area_before else 1.0
        row = items.loc[receiver] if receiver in items.index else pd.Series(0.0, index=items.columns)
        step = float(row[months_after].mean() - row[months_before].mean() * trend)
        mine = items.loc[closed] if closed in items.index else pd.Series(0.0, index=items.columns)
        closed_average = float(mine[months_before].mean())
    return {
        "closed_patients": float(size),
        "list_gain": float(list_gain),
        "list_jump": bool(list_gain >= SHARE * size),
        "item_step_value": step,
        "closed_items": closed_average,
        "item_step": bool(step is not None and closed_average > 0 and step >= SHARE * closed_average),
    }


def decide(candidates):
    """candidates: dicts for receivers within range of one closure. Returns (row, strength, note)."""
    strong = [c for c in candidates if c["list_jump"] and c["item_step"]]
    if len(strong) == 1:
        return strong[0], "strong", ""
    if len(strong) > 1:
        best = max(strong, key=lambda c: c["list_gain"])
        return best, "weak", f"{len(strong)} receivers pass both signals: patients may have dispersed"
    partial = [c for c in candidates if c["list_jump"] or c["item_step"] or c["same_postcode"]]
    if not partial:
        return None, "none", "no receiver shows either signal"
    best = max(partial, key=lambda c: (c["same_postcode"], c["list_jump"], c["list_gain"]))
    only = [n for n, k in (("list jump", "list_jump"), ("item step", "item_step"),
                           ("same postcode", "same_postcode")) if best[k]]
    return best, "weak", "only " + " and ".join(only)


def match(ours, gp, lists, items, months):
    """ours/gp: practice tables. lists: code x snapshot. items: code x month position.

    months: month integers for each position. Returns one row per disappeared practice.
    """
    info = gp.set_index("code")
    gone = disappearances(lists.reindex(ours["code"]).dropna(how="all"))
    codes = set(gone) | set(lists.index)
    where = locate(info.loc[info.index.intersection(list(codes)), "postcode"])
    rows = []
    for closed, (last, after) in sorted(gone.items()):
        series = items.loc[closed] if closed in items.index else pd.Series(0.0, index=items.columns)
        event = last_active_month(series)
        if event is None:
            event = max((i for i, m in enumerate(months) if m <= after.year * 100 + after.month), default=0)
        postcode = info.at[closed, "postcode"]
        base = {"closed_code": closed, "closed_name": info.at[closed, "name"], "area": info.at[closed, "area"],
                "last_listed": f"{last:%Y-%m}", "last_active_month": months[event],
                "official_close": info.at[closed, "closed"],
                "in_test_year": months[event] >= config.FIRST_TEST_MONTH or after >= pd.Timestamp(2025, 11, 1)}
        candidates = []
        for receiver in lists.index[lists[after] > 0]:
            if receiver == closed or receiver not in info.index:
                continue
            other = info.at[receiver, "postcode"]
            if postcode not in where or other not in where:
                continue
            km = distance_km(where[postcode], where[other])
            if km > NEAR_KM:
                continue
            found = signals(closed, receiver, lists, items, info["area"], event, (last, after))
            candidates.append({"receiver_code": receiver, "receiver_name": info.at[receiver, "name"],
                               "distance_km": round(km, 2), "same_postcode": other == postcode, **found})
        best, strength, note = decide(candidates)
        if postcode not in where:
            note = "postcode could not be located"
        rows.append({**base, **(best or {}), "strength": strength, "note": note,
                     "receivers_within_5km": len(candidates)})
    return pd.DataFrame(rows)


def hide_test_year_values(table):
    """The list shown for review carries no numbers for test-year closures."""
    values = ["closed_patients", "list_gain", "list_jump", "item_step_value", "closed_items", "item_step"]
    shown = table.copy()
    present = [c for c in values if c in shown]
    shown[present] = shown[present].astype(object)
    shown.loc[shown["in_test_year"], present] = None
    shown.loc[shown["in_test_year"] & (shown["strength"] == "weak"), "note"] = "weak match"
    return shown


def crosswalk(table):
    """{closed code: receiver} for strong matches, following chains."""
    direct = dict(table.loc[table["strength"] == "strong", ["closed_code", "receiver_code"]].to_numpy())
    final = {}
    for start in direct:
        seen, code = {start}, direct[start]
        while code in direct and direct[code] not in seen:
            seen.add(code)
            code = direct[code]
        final[start] = code
    return final
