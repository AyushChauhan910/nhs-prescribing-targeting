"""Which practices are in scope, and their area.

Every GP practice in England open at any time since October 2020. The area is the
one on today's official practice list, which already carries the April 2026 merged
codes, closed practices included. The data's own area column uses the code of the
day, so it is only used as a check.
"""

import pandas as pd

from . import config, download, practices


def area_map():
    frames = [pd.read_parquet(download.path("areamap", m)).assign(month=m) for m in config.PRACTICE_MONTHS]
    return pd.concat(frames, ignore_index=True)


def roster():
    gp = practices.load_gp_practices()
    # Practices outside England have no area code on the official list.
    keep = (gp["area"] != "") & ~(gp["closed"] < config.ROSTER_START)
    return gp[keep].reset_index(drop=True)


def current_codes(amap):
    return set(amap.loc[amap["month"] == amap["month"].max(), "area"]) - {"-"}


def outside_roster(amap, gp, ours):
    """GP practices with prescribing that the roster would lose. Should be none."""
    lost = set(gp["code"]) - set(ours["code"])
    return amap[amap["practice"].isin(lost)]


def filed_elsewhere(amap, ours):
    """Practice-months filed under a current area other than the practice's own.

    Months filed under a code that has since been retired are not counted.
    """
    official = amap["practice"].map(dict(zip(ours["code"], ours["area"])))
    return amap[official.notna() & amap["area"].isin(current_codes(amap)) & (amap["area"] != official)]
