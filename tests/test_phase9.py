import numpy as np
import pandas as pd

from nhsrx import boost, model
from test_phase4 import synthetic

SMALL = {"max_depth": 2, "n_estimators": 20, "learning_rate": 0.1}


def test_boosted_scores_never_see_the_year_being_predicted():
    data = synthetic()
    first, _, _ = boost.scores(data, 2023, SMALL, seed=1)
    later = data.monthly["year_to_oct"] == 2023
    changed = model.Data(pd.concat([data.monthly[~later], data.monthly[later].assign(items=999)]),
                         data.patients, data.areas)
    again, _, _ = boost.scores(changed, 2023, SMALL, seed=1)
    pd.testing.assert_series_equal(first, again)


def test_choice_follows_the_frozen_recipe():
    grid = pd.DataFrame({"max_depth": [2, 3, 4, 2], "n_estimators": [100, 100, 100, 300],
                         "learning_rate": [0.1, 0.1, 0.1, 0.1], "tune1": [0.6, 0.7, 0.7, 0.1],
                         "tune2": [0.6, 0.7, 0.7, 0.1], "choose": [0.5, 0.8, 0.8, 0.9]})
    # the fourth wins the third year but not the shortlist; the tie goes to the shallower trees
    assert boost.choose(grid)["max_depth"] == 3


def test_paired_difference_is_zero_for_identical_methods_and_positive_for_a_better_one():
    label = np.array([1] * 50 + [0] * 450)
    good, bad = label + np.linspace(0, 0.1, 500), np.linspace(0, 1, 500)
    assert boost.paired_difference(good, good, label, 100, 1) == [0, 0]
    low, high = boost.paired_difference(good, bad, label, 100, 1)
    assert 0 < low <= high
