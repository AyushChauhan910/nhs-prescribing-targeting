"""Working days per month in England.

GOV.UK publishes bank holidays from 2021 only, so they are worked out by rule and
checked against that list in the tests.
"""

from datetime import date, timedelta

import numpy as np

# One-off changes: VE Day move, Platinum Jubilee, state funeral, coronation.
MOVED = {2020: {"early_may": date(2020, 5, 8)}, 2022: {"spring": date(2022, 6, 2)}}
EXTRA = {2022: [date(2022, 6, 3), date(2022, 9, 19)], 2023: [date(2023, 5, 8)]}


def easter_sunday(year):
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    day = (h + l - 7 * m + 33 * month + 19) % 32
    return date(year, month, day)


def _monday_on_or_after(day):
    return day + timedelta(days=(7 - day.weekday()) % 7)


def bank_holidays(year):
    easter = easter_sunday(year)
    moved = MOVED.get(year, {})
    days = [easter - timedelta(days=2), easter + timedelta(days=1),
            moved.get("early_may", _monday_on_or_after(date(year, 5, 1))),
            moved.get("spring", _monday_on_or_after(date(year, 5, 25))),
            _monday_on_or_after(date(year, 8, 25))]
    # A fixed date on a weekend moves to the next free weekday.
    for fixed in (date(year, 1, 1), date(year, 12, 25), date(year, 12, 26)):
        day = fixed
        while day.weekday() >= 5 or day in days:
            day += timedelta(days=1)
        days.append(day)
    return sorted(days + EXTRA.get(year, []))


def working_days(month):
    """month as an integer, 202011 meaning November 2020."""
    year, number = divmod(month, 100)
    start = date(year, number, 1)
    end = date(year + (number == 12), number % 12 + 1, 1)
    return int(np.busday_count(start, end, holidays=bank_holidays(year)))
