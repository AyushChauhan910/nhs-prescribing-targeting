import numpy as np
import pytest

from nhsrx import forecast


def seasonal(months, growth=0.0):
    t = np.arange(months)
    return 100 * np.exp(growth * t) * (1 + 0.1 * np.sin(2 * np.pi * t / 12))


def test_repeating_series_is_forecast_exactly():
    values = seasonal(96)
    for method in ("same month last year", "regression"):
        _, made, actual = forecast.backtest(values, method)
        assert forecast.mean_error_pct(made, actual) < 1e-8


def test_steady_growth_is_caught_by_regression_but_not_by_last_year():
    values = seasonal(96, growth=0.02)
    _, made, actual = forecast.backtest(values, "regression")
    assert forecast.mean_error_pct(made, actual) < 1e-8
    _, made, actual = forecast.backtest(values, "same month last year")
    assert forecast.mean_error_pct(made, actual) == pytest.approx(100 * (1 - np.exp(-0.24)))


@pytest.mark.parametrize("method", list(forecast.METHODS))
def test_forecasts_never_see_the_future(method):
    values = seasonal(90, growth=0.01)
    changed = values.copy()
    changed[70:] *= 5
    starts, made, _ = forecast.backtest(values, method)
    _, made_changed, _ = forecast.backtest(changed, method)
    before = starts <= 70
    assert np.allclose(made[before], made_changed[before])


def test_coverage_uses_only_finished_periods():
    starts = np.arange(60, 120)
    actual = np.where(starts < 96, 100.0, 200.0)  # everything changes late on
    held, checked = forecast.coverage(starts, np.full(60, 100.0), actual)
    assert checked == 60 - 35          # the first 24 finished periods exist from start 95
    assert held < 1
