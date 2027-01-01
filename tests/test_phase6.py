import numpy as np
import pandas as pd
import pytest

from nhsrx import stats


def test_proportion_gap_finds_a_planted_difference():
    group = np.array([True] * 100 + [False] * 300)
    outcome = np.array([1] * 60 + [0] * 40 + [1] * 60 + [0] * 240)
    areas = np.arange(400) % 10
    found = stats.proportion_gap(group, outcome, areas, seed=1, resamples=200)
    assert found["gap_points"] == pytest.approx(40)
    assert found["low_practice"] < 40 < found["high_practice"]


def table_with(effect, seed=0, n=1600):
    rng = np.random.default_rng(seed)
    table = pd.DataFrame({"size": rng.uniform(1000, 20000, n), "other": rng.uniform(100, 900, n),
                          "drug": rng.uniform(0, 100, n)})
    # the outcome follows "other" strongly, so only a fair comparison isolates the drug
    value = table["other"] * 0.1 + effect * (table["drug"] > 50) + rng.normal(0, 3, n)
    stratum, arm = stats.strata_and_arms(table, "drug", "size", "other")
    return stats.median_gap(stratum, arm, value, np.arange(n) % 20, seed=1, resamples=200)


def test_median_gap_finds_a_planted_effect_and_not_a_missing_one():
    assert table_with(10)["gap"] == pytest.approx(10, abs=2)
    assert table_with(10)["shuffle_p"] < 0.01
    # a 95% range misses zero now and then by chance, so look at several made-up datasets
    nothing = [table_with(0, seed=s) for s in range(10)]
    assert all(abs(r["gap"]) < 2 for r in nothing)
    assert sum(r["low_practice"] < 0 < r["high_practice"] for r in nothing) >= 8


def test_arms_are_thirds_within_each_stratum():
    table = pd.DataFrame({"size": np.arange(160.0), "other": np.tile(np.arange(10.0), 16), "drug": np.arange(160.0)})
    stratum, arm = stats.strata_and_arms(table, "drug", "size", "other")
    assert len(np.unique(stratum)) == 16
    assert abs((arm == 1).sum() - (arm == 0).sum()) <= 16
