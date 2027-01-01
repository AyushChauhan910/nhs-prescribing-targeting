"""National split of a fall in items into its parts.

items = GP practices open x share of them prescribing x items per prescribing practice

Only national totals leave this module. Practice rows are counted in memory and
dropped, so the test year is never looked at practice by practice.
"""

from . import config
from .api import layout, query

DULAGLUTIDE = "0601023AQ"


def split(open0, prescribing0, items0, open1, prescribing1, items1):
    """Midpoint split of the change in items. The parts add up exactly.

    First: items = prescribing practices x items each.
    Then the practice part: prescribing practices = open practices x share prescribing.
    """
    each0, each1 = items0 / prescribing0, items1 / prescribing1
    share0, share1 = prescribing0 / open0, prescribing1 / open1
    middle_each = (each0 + each1) / 2
    fewer_practices = (prescribing1 - prescribing0) * middle_each
    return {
        "change": items1 - items0,
        "from_number_of_practices": fewer_practices,
        "of_which_practices_open": (open1 - open0) * (share0 + share1) / 2 * middle_each,
        "of_which_share_prescribing": (share1 - share0) * (open0 + open1) / 2 * middle_each,
        "from_items_per_practice": (each1 - each0) * (prescribing0 + prescribing1) / 2,
    }


def summarise(rows, gp_codes, substance=DULAGLUTIDE):
    """National figures from one month of rows (practice, diabetes_items, items).

    "Open" means a GP practice that prescribed any diabetes medicine that month.
    """
    all_items = sum(int(r["items"]) for r in rows)
    gp = [r for r in rows if r["practice"] in gp_codes]
    prescribing = {r["practice"] for r in gp if int(r["items"]) > 0}
    figures = {
        "open_practices": len(gp),
        "prescribing_practices": len(prescribing),
        "gp_items": sum(int(r["items"]) for r in gp),
        "all_items": all_items,
    }
    return figures, prescribing, {r["practice"] for r in gp}


def fetch_month(month, substance=DULAGLUTIDE):
    """Every organisation's diabetes items and items of one medicine, for one month."""
    table = f"EPD_SNOMED_{month}"
    code = layout(table)["code"]
    return query(table, (
        f"SELECT PRACTICE_CODE AS practice, SUM(ITEMS) AS diabetes_items, "
        f"SUM(CASE WHEN {code} LIKE '{substance}%' THEN ITEMS ELSE 0 END) AS items "
        f"FROM `{table}` WHERE ({code} LIKE '060101%' OR {code} LIKE '060102%') GROUP BY 1"))


def year_to_oct(month):
    return month // 100 + (month % 100 >= 11)


def october(year):
    return year * 100 + 10


def months():
    return list(config.PRACTICE_MONTHS)
