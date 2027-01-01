"""Phase 8: forecast national monthly items per working day, by class. Run after the test.

Rules, written down before any forecast was compared:

- Series: items per working day in each class, January 2014 to October 2026.
- Forecast the next 12 months from every month that has at least 60 months of
  history behind it and 12 months after it. Each forecast sees only its past.
- Methods: "same month last year" (the plan's bar to beat), exponential
  smoothing, and trend-plus-month regression on the last 36 months.
  Extra, not in the plan: carrying the latest month forward, because a
  year-old figure is an easy bar when a series is growing.
- Error: average absolute percentage error over the 12 months and all starting
  points. Also shown for starting points from October 2023.
- For each class use the method with the lowest error over all starting points.
- Range: the middle 80% of that method's past errors. Extra check: how often
  such a range, built only from periods already finished, held the truth.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nhsrx import after_test, config, forecast, workdays  # noqa: E402
from nhsrx.results import record  # noqa: E402

TABLES = config.ROOT / "results" / "tables"
SOURCE = "scripts/phase8.py"
RECENT_FROM = 202310          # last month of history for the "recent" starting points
AHEAD = [202611, 202612] + [202700 + m for m in range(1, 11)]


def series(db):
    """Items per working day: one column per class, one row per month."""
    rows = db.execute("SELECT class, month, SUM(items) AS items FROM national_monthly GROUP BY 1, 2").df()
    table = rows.pivot(index="month", columns="class", values="items").sort_index().astype(float)
    if table.isna().any().any():
        raise SystemExit("A class has a month with no figure")
    days = np.array([workdays.working_days(int(m)) for m in table.index])
    return table.div(days, axis=0)


def key(text):
    return text.lower().replace(" ", "_").replace("-", "")


def main():
    per_day = series(after_test.connect_all())
    months = per_day.index.to_numpy()
    days_ahead = np.array([workdays.working_days(m) for m in AHEAD])
    errors, yearly, monthly, totals = [], [], [], []

    for name in per_day.columns:
        values = per_day[name].to_numpy()
        tested = {}
        for method in forecast.METHODS:
            starts, forecasts, actuals = forecast.backtest(values, method)
            last_seen = months[starts - 1]
            recent = last_seen >= RECENT_FROM
            tested[method] = (starts, forecasts, actuals)
            errors.append({"class": name, "method": method,
                           "error_pct": forecast.mean_error_pct(forecasts, actuals),
                           "recent_error_pct": forecast.mean_error_pct(forecasts[recent], actuals[recent]),
                           "starting_points": len(starts), "recent_starting_points": int(recent.sum())})
            # the November-to-October years, each forecast from the October before
            for row in np.flatnonzero(last_seen % 100 == 10):
                weight = np.array([workdays.working_days(int(m)) for m in months[starts[row]:starts[row] + 12]])
                made, happened = forecasts[row] @ weight, actuals[row] @ weight
                yearly.append({"class": name, "method": method, "year_to_oct": int(last_seen[row] // 100 + 1),
                               "forecast_items": made, "actual_items": happened,
                               "error_pct": 100 * (made / happened - 1)})

        best = min(forecast.METHODS, key=lambda m: next(e["error_pct"] for e in errors
                                                        if e["class"] == name and e["method"] == m))
        starts, forecasts, actuals = tested[best]
        point = forecast.METHODS[best](values)
        low, high = forecast.ratio_range(np.log(actuals / forecasts))
        for month, day_count, p, lo, hi in zip(AHEAD, days_ahead, point, point * low, point * high):
            monthly.append({"class": name, "month": month, "working_days": int(day_count), "method": best,
                            "per_day": p, "low": lo, "high": hi, "items": p * day_count})

        made_total, actual_total = forecasts.sum(axis=1), actuals.sum(axis=1)
        low_total, high_total = forecast.ratio_range(np.log(actual_total / made_total))
        held, checked = forecast.coverage(starts, made_total, actual_total)
        total = point @ days_ahead
        last_year = (values[-12:] * [workdays.working_days(int(m)) for m in months[-12:]]).sum()
        totals.append({"class": name, "method": best, "last_year_items": last_year, "forecast_items": total,
                       "low_items": total * low_total, "high_items": total * high_total,
                       "change_pct": 100 * (total / last_year - 1), "range_held_pct": 100 * held,
                       "range_checks": checked})

    errors, yearly = pd.DataFrame(errors), pd.DataFrame(yearly)
    monthly, totals = pd.DataFrame(monthly), pd.DataFrame(totals)
    errors.round(3).to_csv(TABLES / "34_forecast_errors.csv", index=False)
    yearly.round(3).to_csv(TABLES / "35_forecast_by_year.csv", index=False)
    monthly.round(3).to_csv(TABLES / "36_forecast_2026_27.csv", index=False)
    totals.round(3).to_csv(TABLES / "37_forecast_totals.csv", index=False)
    per_day.round(3).to_csv(TABLES / "38_items_per_working_day.csv")

    for row in errors.to_dict("records"):
        for column in ("error_pct", "recent_error_pct"):
            record(f"forecast_{key(row['class'])}_{key(row['method'])}_{column}", round(row[column], 2), SOURCE)
    for row in totals.to_dict("records"):
        prefix = f"forecast_{key(row['class'])}_next_year"
        record(f"{prefix}_method", row["method"], SOURCE)
        for column in ("last_year_items", "forecast_items", "low_items", "high_items"):
            record(f"{prefix}_{column}", int(round(row[column])), SOURCE)
        for column in ("change_pct", "range_held_pct", "range_checks"):
            record(f"{prefix}_{column}", round(float(row[column]), 1), SOURCE)

    print(errors.round(1).to_string(index=False))
    print(totals.round(1).to_string(index=False))
    print(yearly[yearly["class"] == "GLP-1 and tirzepatide"].round(1).to_string(index=False))


if __name__ == "__main__":
    main()
