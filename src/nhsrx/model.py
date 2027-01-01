"""Which practices will clearly increase items per 1,000 patients next year?

A "year" runs November to October and is named by the October that ends it. To
predict year Y, inputs come from year Y-1 and training uses outcomes before Y.
Nothing here reads files: it works on the frames in Data.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler

CLASS = "GLP-1 and tirzepatide"
TIRZEPATIDE = "Tirzepatide"
FIRST_YEAR = 2021                  # W1, November 2020 to October 2021

# Target. Frozen in PLAN.md before any model was fitted.
TOP_SHARE = 0.25                   # rise is in the top quarter
WOBBLE_MULTIPLE = 2                # and more than 2 x the normal wobble
MIN_ITEMS_FOR_PHI = 120
ITEMS_FLOOR = 12
MIN_PATIENTS = 1000

FEATURES = ["rate", "half_change", "class_share", "semaglutide_rate", "sglt2_share", "list_size", "area_trend"]
# The fourth rule was added before the test, after pre-test years showed it nearly matched the model.
RULES = {"biggest_list": "list_size", "grew_most": "growth", "highest_rate": "rate",
         "half_year_rise": "half_change"}
TRANSFORMS = ("plain", "log", "rank")
STRENGTHS = (0.01, 0.1, 1.0, 10.0)  # inverse regularisation of the logistic regression
CAPACITIES = (0.05, 0.10, 0.20)
MAIN_CAPACITY = 0.10


@dataclass
class Data:
    monthly: pd.DataFrame   # month, year_to_oct, practice, substance, class, items
    patients: pd.DataFrame  # snapshot, practice, patients
    areas: pd.Series        # practice -> area
    cache: dict = field(default_factory=dict)  # repeated work


def load(db):
    """Read the merger-folded views built by sql/00_views.sql."""
    monthly = db.execute("SELECT month, year_to_oct, practice, substance, class, CAST(SUM(items) AS BIGINT) AS items "
                         "FROM monthly GROUP BY ALL ORDER BY ALL").df()
    patients = db.execute("SELECT snapshot, practice, patients FROM patients ORDER BY ALL").df()
    areas = db.execute("SELECT practice, area FROM practices ORDER BY 1").df().set_index("practice")["area"]
    return Data(monthly, patients, areas)


def without_tirzepatide(data):
    return Data(data.monthly[data.monthly["substance"] != TIRZEPATIDE], data.patients, data.areas)


def cut(data, year):
    """The data as it stood at the end of October of one year."""
    if ("cut", year) not in data.cache:
        data.cache["cut", year] = Data(data.monthly[data.monthly["month"] <= year * 100 + 10],
                                       data.patients[data.patients["snapshot"] <= pd.Timestamp(year, 10, 1)],
                                       data.areas)
    return data.cache["cut", year]


def list_sizes(data, year):
    """Mean of the October, April and October lists spanning a year; all three needed."""
    wanted = [pd.Timestamp(year - 1, 10, 1), pd.Timestamp(year, 4, 1), pd.Timestamp(year, 10, 1)]
    rows = data.patients[data.patients["snapshot"].isin(wanted) & (data.patients["patients"] > 0)]
    stats = rows.groupby("practice")["patients"].agg(["count", "mean"])
    return stats.loc[(stats["count"] == 3) & (stats["mean"] >= MIN_PATIENTS), "mean"].astype(float)


def year_table(data, year):
    """One row per practice that can be measured in this year, with its inputs."""
    if ("table", year) not in data.cache:
        data.cache["table", year] = _year_table(data, year)
    return data.cache["table", year].copy()


def _year_table(data, year):
    sizes = list_sizes(data, year)
    rows = data.monthly[data.monthly["year_to_oct"] == year]
    in_class = rows["class"] == CLASS
    first_half = (rows["month"] % 100 >= 11) | (rows["month"] % 100 <= 4)

    def total(mask):
        return rows[mask].groupby("practice")["items"].sum().reindex(sizes.index, fill_value=0).astype(float)

    table = pd.DataFrame({"L": sizes, "area": data.areas.reindex(sizes.index)})
    table["C"] = total(in_class)
    first, second = total(in_class & first_half), total(in_class & ~first_half)
    diabetes = total(rows["class"].notna())
    table["rate"] = 1000 * table["C"] / table["L"]
    table["half_change"] = 1000 * (second - first) / table["L"]
    table["class_share"] = (table["C"] / diabetes).where(diabetes > 0, 0.0)
    table["semaglutide_rate"] = 1000 * total(rows["substance"] == "Semaglutide") / table["L"]
    table["sglt2_share"] = (total(rows["class"] == "SGLT2") / diabetes).where(diabetes > 0, 0.0)
    table["list_size"] = table["L"]
    change = (second - first).groupby(table["area"]).sum()
    table["area_trend"] = table["area"].map(1000 * change / table["L"].groupby(table["area"]).sum())
    return table.sort_index()


def phi(data, years):
    """How much noisier monthly counts are than chance, from the years given."""
    key = ("phi", tuple(years))
    if key not in data.cache:
        data.cache[key] = _phi(data, years)
    return data.cache[key]


def _phi(data, years):
    values = []
    for year in years:
        sizes = list_sizes(data, year)
        rows = data.monthly[(data.monthly["year_to_oct"] == year) & (data.monthly["class"] == CLASS)]
        counts = rows.pivot_table(index="practice", columns="month", values="items", aggfunc="sum").fillna(0)
        months = sorted(data.monthly.loc[data.monthly["year_to_oct"] == year, "month"].unique())
        counts = counts.reindex(columns=months, fill_value=0)
        area = counts.groupby(data.areas.reindex(counts.index)).sum()
        totals = counts.sum(axis=1)
        keep = counts.index[(totals >= MIN_ITEMS_FOR_PHI) & counts.index.isin(sizes.index)]
        shares = area.div(area.sum(axis=1), axis=0).reindex(data.areas.reindex(keep)).to_numpy()
        expected = totals.loc[keep].to_numpy()[:, None] * shares
        observed = counts.loc[keep].to_numpy()
        # An area with no class items in a month expects none, and sees none.
        terms = np.divide((observed - expected) ** 2, expected, out=np.zeros_like(expected), where=expected > 0)
        values.append(terms.sum(axis=1) / (len(months) - 1))
    return max(1.0, float(np.median(np.concatenate(values))))


def outcomes(data, year, exclude=()):
    """What happened in a year, for practices measurable in it and the year before."""
    before, after = year_table(data, year - 1), year_table(data, year)
    both = before.index.intersection(after.index).difference(list(exclude))
    before, after = before.loc[both], after.loc[both]
    noise = phi(data, [y for y in (year - 2, year - 1) if y >= FIRST_YEAR])
    rise = after["rate"] - before["rate"]
    wobble = (1000 / before["L"]) * np.sqrt(2 * noise * np.maximum(before["C"], ITEMS_FLOOR))
    top = rise > rise.quantile(1 - TOP_SHARE)
    clear = rise > WOBBLE_MULTIPLE * wobble
    return pd.DataFrame({"rise": rise, "wobble": wobble, "top": top, "label": (top & clear).astype(int),
                         "rise_items": after["C"] - before["C"]}, index=both), noise


def transform(table, how):
    """Inputs for one year. Ranks and logs use that year's practices only."""
    x = table[FEATURES].copy()
    if how == "rank":
        return x.rank(pct=True)
    if how == "log":
        for name in ("rate", "semaglutide_rate", "list_size"):
            x[name] = np.log1p(x[name])
        for name in ("half_change", "area_trend"):
            x[name] = np.sign(x[name]) * np.log1p(np.abs(x[name]))
    elif how != "plain":
        raise ValueError(how)
    return x


def fit(data, year, how, strength, exclude=()):
    """Train on every outcome year before the one to be predicted."""
    inputs, labels, used = [], [], []
    for outcome_year in range(FIRST_YEAR + 1, year):
        x = transform(year_table(data, outcome_year - 1), how)
        y, _ = outcomes(data, outcome_year, exclude)
        inputs.append(x.loc[y.index])
        labels.append(y["label"])
        used.append(outcome_year)
    x, y = pd.concat(inputs), pd.concat(labels)
    scaler = StandardScaler().fit(x.to_numpy())
    model = LogisticRegression(alpha=1 / strength, max_iter=5000).fit(scaler.transform(x.to_numpy()), y.to_numpy())
    return scaler, model, used


def scores(data, year, how, strength, exclude=()):
    """Model and rule scores for a year, using nothing after the October before it."""
    past = cut(data, year - 1)
    scaler, model, used = fit(past, year, how, strength, exclude)
    inputs = year_table(past, year - 1)
    inputs = inputs.loc[inputs.index.difference(list(exclude))]
    everyone = transform(year_table(past, year - 1), how).loc[inputs.index]
    out = pd.DataFrame(index=inputs.index)
    out["model"] = model.predict_proba(scaler.transform(everyone.to_numpy()))[:, 1]
    earlier = year_table(past, year - 2)["rate"] if year - 2 >= FIRST_YEAR else pd.Series(dtype=float)
    inputs["growth"] = (inputs["rate"] - earlier.reindex(inputs.index)).fillna(-np.inf)
    for name, column in RULES.items():
        out[name] = inputs[column]
    details = {"trained_on_outcomes_of": used,
               "coefficients": dict(zip(FEATURES, model.coef_[0].tolist())),
               "intercept": float(model.intercept_[0])}
    return out, details


def _order(score):
    """Highest first; ties go by practice code, so a run can be repeated."""
    return np.lexsort((np.arange(len(score)), -score))


def _weighted(order, counts, values, k):
    """Sum of values over the top k, when practice i appears counts[i] times."""
    c = counts[order]
    take = np.clip(k - (np.cumsum(c) - c), 0, c)
    return float((take * values[order]).sum())


def selection(score, label, rise_items, share):
    """Precision, recall and extra items for the top share of practices."""
    k = int(round(share * len(score)))
    chosen = _order(score)[:k]
    return {"selected": k, "correct": int(label[chosen].sum()), "precision": float(label[chosen].mean()),
            "recall": float(label[chosen].sum() / label.sum()), "items_gained": float(rise_items[chosen].sum())}


def evaluate(scored, result):
    """scored: output of scores(). result: output of outcomes(). Measurable practices only."""
    frame = scored.join(result, how="inner").sort_index()
    label, gain = frame["label"].to_numpy(), frame["rise_items"].to_numpy()
    out = {"practices": len(frame), "clear_increases": int(label.sum()), "base_rate": float(label.mean())}
    for name in ["model", *RULES]:
        score = frame[name].replace(-np.inf, -1e18).to_numpy()
        out[name] = {"auc": float(roc_auc_score(label, score)),
                     **{f"top_{int(100 * s)}": selection(score, label, gain, s) for s in CAPACITIES}}
    top = f"top_{int(100 * MAIN_CAPACITY)}"
    out["best_rule"] = max(RULES, key=lambda name: out[name][top]["precision"])
    return out, frame


def bootstrap(frame, resamples, seed, share=MAIN_CAPACITY):
    """95% ranges from resampling practices, re-picking the best rule each time."""
    rng = np.random.default_rng(seed)
    n = len(frame)
    k = int(round(share * n))
    label, gain = frame["label"].to_numpy(float), frame["rise_items"].to_numpy(float)
    orders = {name: _order(frame[name].replace(-np.inf, -1e18).to_numpy()) for name in ["model", *RULES]}
    draws = {key: [] for key in ("model", "best_rule", "difference", "items_difference")}
    for _ in range(resamples):
        counts = np.bincount(rng.integers(0, n, n), minlength=n)
        precision = {name: _weighted(order, counts, label, k) / k for name, order in orders.items()}
        best = max(RULES, key=precision.get)
        draws["model"].append(precision["model"])
        draws["best_rule"].append(precision[best])
        draws["difference"].append(precision["model"] - precision[best])
        draws["items_difference"].append(_weighted(orders["model"], counts, gain, k)
                                         - _weighted(orders[best], counts, gain, k))
    return {key: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for key, v in draws.items()}


def calibration(frame, bins=10):
    """Predicted against observed share, in equal-sized groups of predicted probability."""
    group = pd.qcut(frame["model"].rank(method="first"), bins, labels=False)
    table = frame.groupby(group).agg(practices=("label", "size"), predicted=("model", "mean"),
                                     observed=("label", "mean"))
    return table, float(brier_score_loss(frame["label"], frame["model"]))


def closers(data, year):
    """Practices measurable the year before but not in this one, and why."""
    before, after = year_table(data, year - 1), year_table(data, year)
    gone = before.index.difference(after.index)
    wanted = [pd.Timestamp(year - 1, 10, 1), pd.Timestamp(year, 4, 1), pd.Timestamp(year, 10, 1)]
    rows = data.patients[data.patients["snapshot"].isin(wanted) & (data.patients["patients"] > 0)]
    on_all = rows.groupby("practice")["snapshot"].nunique().reindex(gone).fillna(0) == 3
    return pd.DataFrame({"left_the_lists": ~on_all}, index=gone)


def with_closers_as_no(frame, scored, gone):
    """The closure check: practices that closed count as "did not increase"."""
    extra = scored.loc[gone].assign(label=0, rise_items=0.0)
    return pd.concat([frame, extra]).sort_index()
