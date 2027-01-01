"""XGBoost on the same inputs and target as the frozen model. Exploratory only."""

import numpy as np
import pandas as pd
import xgboost

from . import model

GRID = [{"max_depth": depth, "n_estimators": trees, "learning_rate": rate}
        for depth in (2, 3, 4) for trees in (100, 300) for rate in (0.03, 0.1)]


def training_rows(data, year):
    """Inputs and outcomes for every year before the one to be predicted."""
    inputs, labels = [], []
    for outcome_year in range(model.FIRST_YEAR + 1, year):
        x = model.transform(model.year_table(data, outcome_year - 1), "plain")
        y, _ = model.outcomes(data, outcome_year)
        inputs.append(x.loc[y.index])
        labels.append(y["label"])
    return pd.concat(inputs), pd.concat(labels)


def scores(data, year, settings, seed):
    """Fit on the past only and score every practice for `year`.

    Returns the scores, the fitted model and the inputs it scored.
    """
    past = model.cut(data, year - 1)
    x, y = training_rows(past, year)
    fitted = xgboost.XGBClassifier(**settings, random_state=seed, n_jobs=1, tree_method="hist").fit(x, y)
    now = model.transform(model.year_table(past, year - 1), "plain")
    return pd.Series(fitted.predict_proba(now)[:, 1], index=now.index, name="xgboost"), fitted, now


def choose(grid, shortlist=3):
    """The frozen model's recipe: best three on the two tuning years, then the best of those on the third.

    grid has one row per setting and columns tune1, tune2, choose. Ties go to the smaller model.
    """
    order = ["max_depth", "n_estimators", "learning_rate"]
    ranked = grid.assign(tuning=(grid["tune1"] + grid["tune2"]) / 2)
    short = ranked.sort_values(["tuning", *order], ascending=[False, True, True, True]).head(shortlist)
    best = short.sort_values(["choose", *order], ascending=[False, True, True, True]).iloc[0]
    return {"max_depth": int(best["max_depth"]), "n_estimators": int(best["n_estimators"]),
            "learning_rate": float(best["learning_rate"])}


def paired_difference(first, second, label, resamples, seed, share=model.MAIN_CAPACITY):
    """95% range of precision(first) minus precision(second), resampling the same practices for both."""
    rng = np.random.default_rng(seed)
    n = len(label)
    k = int(round(share * n))
    label = np.asarray(label, float)
    orders = [model._order(np.asarray(score, float)) for score in (first, second)]
    values = []
    for _ in range(resamples):
        counts = np.bincount(rng.integers(0, n, n), minlength=n)
        values.append((model._weighted(orders[0], counts, label, k) - model._weighted(orders[1], counts, label, k)) / k)
    return [float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))]
