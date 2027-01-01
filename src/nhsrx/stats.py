"""The two planned tests, with resampling by practice and by local area.

Neighbouring practices share prescribing rules, so they are not independent.
Resampling whole areas gives the wider, more honest range.
"""

import numpy as np
import pandas as pd


def _draws(areas, n, by_area, rng, resamples):
    """Row positions for each resample: practices, or whole areas with their practices."""
    if not by_area:
        for _ in range(resamples):
            yield rng.integers(0, n, n)
        return
    members = [np.flatnonzero(areas == a) for a in np.unique(areas)]
    for _ in range(resamples):
        yield np.concatenate([members[i] for i in rng.integers(0, len(members), len(members))])


def _interval(values):
    return float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))


def proportion_gap(group, outcome, areas, seed, resamples=2000):
    """Share with the outcome inside the group minus outside it, with 95% ranges."""
    group, outcome, areas = np.asarray(group, bool), np.asarray(outcome, float), np.asarray(areas)

    def gap(rows):
        g, y = group[rows], outcome[rows]
        return 100 * (y[g].mean() - y[~g].mean())

    out = {"in_group_pct": 100 * outcome[group].mean(), "others_pct": 100 * outcome[~group].mean(),
           "gap_points": gap(np.arange(len(group))), "in_group": int(group.sum()), "others": int((~group).sum())}
    for name, by_area in (("practice", False), ("area", True)):
        rng = np.random.default_rng(seed)
        out[f"low_{name}"], out[f"high_{name}"] = _interval(
            [gap(rows) for rows in _draws(areas, len(group), by_area, rng, resamples)])
    return out


def strata_and_arms(table, exposure, size, other):
    """Quarters of list size x quarters of other prescribing; top and bottom third of exposure in each.

    Returns the stratum number and the arm: 1 heavy, 0 light, -1 left out.
    """
    stratum = (pd.qcut(table[size].rank(method="first"), 4, labels=False) * 4
               + pd.qcut(table[other].rank(method="first"), 4, labels=False))
    place = table[exposure].groupby(stratum).rank(method="first", pct=True)
    arm = pd.Series(-1, index=table.index)
    arm[place > 2 / 3] = 1
    arm[place <= 1 / 3] = 0
    return stratum.to_numpy(), arm.to_numpy()


def _median_gap(stratum, arm, value):
    """Heavy minus light median within each stratum, averaged by stratum size."""
    total, weight = 0.0, 0
    for s in np.unique(stratum):
        here = stratum == s
        heavy, light = value[here & (arm == 1)], value[here & (arm == 0)]
        if len(heavy) and len(light):
            total += (np.median(heavy) - np.median(light)) * (len(heavy) + len(light))
            weight += len(heavy) + len(light)
    return total / weight


def median_gap(stratum, arm, value, areas, seed, resamples=2000):
    """The gap, its size against the average, a shuffle test and 95% ranges."""
    value, areas = np.asarray(value, float), np.asarray(areas)
    keep = arm >= 0
    observed = _median_gap(stratum[keep], arm[keep], value[keep])
    rng = np.random.default_rng(seed)
    s, a, v = stratum[keep], arm[keep], value[keep]
    places = [np.flatnonzero(s == k) for k in np.unique(s)]
    beyond = 0
    for _ in range(resamples):
        mixed = a.copy()
        for rows in places:
            mixed[rows] = rng.permutation(a[rows])
        beyond += abs(_median_gap(s, mixed, v)) >= abs(observed)
    out = {"heavy": int((a == 1).sum()), "light": int((a == 0).sum()), "gap": float(observed),
           "average": float(value.mean()), "gap_pct_of_average": float(100 * observed / value.mean()),
           "shuffle_p": float((1 + beyond) / (1 + resamples))}
    region = areas[keep]
    for name, by_area in (("practice", False), ("area", True)):
        rng = np.random.default_rng(seed)
        out[f"low_{name}"], out[f"high_{name}"] = _interval(
            [_median_gap(s[rows], a[rows], v[rows]) for rows in _draws(region, len(s), by_area, rng, resamples)])
    return out
