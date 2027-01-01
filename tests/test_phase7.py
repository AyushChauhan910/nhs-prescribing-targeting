import numpy as np
import pandas as pd

from nhsrx import cluster


def made_up(centres, spread=0.3, each=150, seed=0):
    rng = np.random.default_rng(seed)
    rows = np.vstack([rng.normal(c, spread, (each, len(cluster.FEATURES))) for c in centres])
    return pd.DataFrame(rows, columns=cluster.FEATURES)


def test_clearly_separate_groups_are_found_and_stable():
    x = cluster.scale(made_up([0, 5, 10]))
    rows = cluster.compare_group_counts(x, seed=1, counts=(2, 3, 4), resamples=20)
    assert cluster.choose(rows) == 3
    assert rows[1]["stability_mean"] > 0.99


def test_nothing_is_chosen_when_no_count_is_stable():
    rows = [{"k": 3, "silhouette": 0.4, "stable": False}, {"k": 4, "silhouette": 0.2, "stable": False}]
    assert cluster.choose(rows) is None


def test_groups_are_numbered_from_low_to_high():
    labels = np.array([2, 2, 0, 0, 1, 1])
    values = np.array([1.0, 2.0, 30.0, 40.0, 10.0, 12.0])
    assert list(cluster.ordered_labels(labels, values)) == [1, 1, 3, 3, 2, 2]


def test_scaling_limits_extreme_values():
    table = made_up([0], spread=1, each=500)
    table.iloc[0] = 1000
    assert np.abs(cluster.scale(table)).max() < 5
