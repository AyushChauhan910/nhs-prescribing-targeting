"""Twelve-month forecasts of items per working day, judged on past periods.

Every forecast is made from the months up to its starting point and nothing later.
"""

import warnings

import numpy as np
from statsmodels.tsa.holtwinters import ExponentialSmoothing

HORIZON = 12
MIN_HISTORY = 60
REGRESSION_MONTHS = 36


def same_month_last_year(history):
    return history[-HORIZON:].copy()


def latest_month(history):
    return np.full(HORIZON, history[-1])


def smoothing(history):
    """Holt-Winters with a trend that flattens out, on logs, so changes are percentages."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # a few short histories converge slowly
        model = ExponentialSmoothing(np.log(history), trend="add", damped_trend=True, seasonal="add",
                                     seasonal_periods=12, initialization_method="estimated").fit()
    return np.exp(model.forecast(HORIZON))


def regression(history):
    """Straight-line percentage trend plus a month-of-year effect, on the last three years."""
    recent = np.log(history[-REGRESSION_MONTHS:])

    def design(t):
        return np.column_stack([t] + [(t % 12 == m).astype(float) for m in range(12)])

    t = np.arange(len(recent))
    coefficients = np.linalg.lstsq(design(t), recent, rcond=None)[0]
    return np.exp(design(np.arange(len(recent), len(recent) + HORIZON)) @ coefficients)


METHODS = {"same month last year": same_month_last_year, "latest month": latest_month,
           "smoothing": smoothing, "regression": regression}


def backtest(values, method):
    """Forecast from every starting point with enough history and a full year to check.

    Returns the starting positions, the forecasts and the actuals (one row each).
    """
    starts = np.arange(MIN_HISTORY, len(values) - HORIZON + 1)
    forecasts = np.array([METHODS[method](values[:s]) for s in starts])
    actuals = np.array([values[s:s + HORIZON] for s in starts])
    return starts, forecasts, actuals


def mean_error_pct(forecasts, actuals):
    return float(100 * np.mean(np.abs(forecasts - actuals) / actuals))


def ratio_range(log_ratios, low=10, high=90):
    """Multipliers covering the middle 80% of past actual-to-forecast ratios."""
    return np.exp(np.percentile(log_ratios, [low, high], axis=0))


def coverage(starts, forecast_totals, actual_totals, least=24):
    """How often the range, built only from periods already finished, held the actual total.

    Returns the share inside and how many periods were checked.
    """
    errors = np.log(actual_totals / forecast_totals)
    inside = []
    for i, start in enumerate(starts):
        finished = starts + HORIZON <= start
        if finished.sum() >= least:
            low, high = ratio_range(errors[finished])
            inside.append(low <= np.exp(errors[i]) <= high)
    return (float(np.mean(inside)) if inside else float("nan")), len(inside)
