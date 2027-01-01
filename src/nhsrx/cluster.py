"""K-means grouping of practices by how they prescribe, with a stability check."""

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

FEATURES = ["class_rate", "rise", "tirzepatide_share", "semaglutide_share", "sglt2_share", "other_rate"]
MIN_DIABETES_ITEMS = 500


def scale(table):
    """Clip each input at its 1st and 99th percentile, then centre and divide by the spread."""
    clipped = table[FEATURES].clip(table[FEATURES].quantile(0.01), table[FEATURES].quantile(0.99), axis=1)
    return ((clipped - clipped.mean()) / clipped.std()).to_numpy()


def fit(x, k, seed):
    return KMeans(n_clusters=k, n_init=10, random_state=seed).fit(x)


def stability(x, k, seed, resamples=100):
    """Refit on resampled practices, regroup everyone, and compare with the full fit (1 = identical)."""
    full = fit(x, k, seed).labels_
    rng = np.random.default_rng(seed)
    scores = [adjusted_rand_score(full, fit(x[rng.integers(0, len(x), len(x))], k, seed).predict(x))
              for _ in range(resamples)]
    return float(np.mean(scores)), float(np.min(scores))


def compare_group_counts(x, seed, counts=(3, 4, 5, 6), target=0.75, resamples=100):
    rows = []
    for k in counts:
        mean, worst = stability(x, k, seed, resamples)
        rows.append({"k": k, "silhouette": float(silhouette_score(x, fit(x, k, seed).labels_)),
                     "stability_mean": mean, "stability_worst": worst, "stable": mean >= target})
    return rows


def choose(rows):
    """The stable count with the best-separated groups, or None if no count is stable."""
    stable = [r for r in rows if r["stable"]]
    return max(stable, key=lambda r: r["silhouette"])["k"] if stable else None


def ordered_labels(labels, values):
    """Number the groups 1..k from the lowest to the highest median of `values`."""
    medians = {g: np.median(values[labels == g]) for g in np.unique(labels)}
    rank = {g: i for i, g in enumerate(sorted(medians, key=medians.get), 1)}
    return np.array([rank[g] for g in labels])
