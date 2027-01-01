"""Phase 7: group similar practices. Run after the test.

Rules, written down before any grouping was looked at:

- Year: November 2025 to October 2026. Practices with at least 1,000 patients,
  at least 500 diabetes items that year, and a figure for the year before.
- Inputs: class items per 1,000; the rise in that figure on the year before;
  tirzepatide and semaglutide as shares of class items; SGLT2 as a share of
  diabetes items; other diabetes items per 1,000. List size is left out on
  purpose, so the groups can be compared fairly with size bands.
- K-means with 3 to 6 groups. Stability: refit on 100 resamples and compare
  (adjusted Rand index, target 0.75). Among stable counts take the best
  separated (silhouette). If none is stable, say so.
- A silhouette under 0.25 means the groups are convenient slices of a smooth
  spread, not separate kinds of practice.
- Against size: same number of equal-sized list-size bands. Groups made from
  2024-25 data are followed into 2025-26, and the share that "clearly
  increased" is compared between groups and between size bands.
- Extra check, not in the plan: do practices stay grouped together if the
  grouping is redone a year earlier?
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
from scipy.optimize import linear_sum_assignment  # noqa: E402
from sklearn.metrics import adjusted_rand_score  # noqa: E402

from nhsrx import after_test, cluster, config, model  # noqa: E402
from nhsrx.results import record  # noqa: E402

TABLES = config.ROOT / "results" / "tables"
SOURCE = "scripts/phase7.py"
LATEST = 2026


def features(db, year):
    """One row per practice for one year, with the six inputs and its list size."""
    rows = db.execute(f"""
        WITH other AS (
            SELECT practice,
                   SUM(items) FILTER (WHERE substance = 'Semaglutide') AS semaglutide,
                   SUM(items) FILTER (WHERE class = 'SGLT2') AS sglt2
            FROM monthly WHERE year_to_oct = {year} GROUP BY 1)
        SELECT y.practice, y.patients, y.diabetes_items, y.class_items, y.tirzepatide_items,
               COALESCE(o.semaglutide, 0) AS semaglutide, COALESCE(o.sglt2, 0) AS sglt2,
               1000.0 * p.class_items / p.patients AS rate_before
        FROM practice_year y
        JOIN practice_year p ON p.practice = y.practice AND p.year_to_oct = y.year_to_oct - 1
        LEFT JOIN other o ON o.practice = y.practice
        WHERE y.year_to_oct = {year} AND y.diabetes_items >= {cluster.MIN_DIABETES_ITEMS}
        ORDER BY y.practice""").df().set_index("practice").astype(float)
    share = lambda part, whole: (rows[part] / rows[whole]).where(rows[whole] > 0, 0.0)
    rows["class_rate"] = 1000 * rows["class_items"] / rows["patients"]
    rows["rise"] = rows["class_rate"] - rows["rate_before"]
    rows["tirzepatide_share"] = share("tirzepatide_items", "class_items")
    rows["semaglutide_share"] = share("semaglutide", "class_items")
    rows["sglt2_share"] = share("sglt2", "diabetes_items")
    rows["other_rate"] = 1000 * (rows["diabetes_items"] - rows["class_items"]) / rows["patients"]
    return rows


def size_bands(table, k):
    return pd.qcut(table["patients"].rank(method="first"), k, labels=False).to_numpy() + 1


def grouped(table, k):
    x = cluster.scale(table)
    return cluster.ordered_labels(cluster.fit(x, k, config.SEED).labels_, table["class_rate"].to_numpy())


def main():
    db = after_test.connect_all()
    now = features(db, LATEST)
    before = features(db, LATEST - 1)

    choice = cluster.compare_group_counts(cluster.scale(now), config.SEED)
    pd.DataFrame(choice).round(4).to_csv(TABLES / "30_cluster_choice.csv", index=False)
    print(pd.DataFrame(choice).round(3).to_string(index=False))
    for row in choice:
        for name in ("silhouette", "stability_mean", "stability_worst"):
            record(f"cluster_k{row['k']}_{name}", round(row[name], 4), SOURCE)
    record("cluster_practices", len(now), SOURCE)
    k = cluster.choose(choice)
    if k is None:
        record("cluster_chosen_k", 0, SOURCE, "no count of groups was stable")
        print("No stable grouping")
        return
    record("cluster_chosen_k", k, SOURCE)

    now["group"] = grouped(now, k)
    profile = now.groupby("group")[cluster.FEATURES + ["patients"]].median()
    profile.insert(0, "practices", now.groupby("group").size())
    # where the practices from the recommendation ended up
    ranking = pd.read_csv(TABLES / "23_ranking_2026_27.csv").set_index("practice")["group"]
    in_both = now.join(ranking.rename("target"), how="left")
    for name, column in (("large and climbing", "large_climbing"), ("smaller and climbing", "smaller_climbing")):
        profile[column] = in_both[in_both["target"] == name].groupby("group").size().reindex(profile.index, fill_value=0)
    profile.round(4).to_csv(TABLES / "31_cluster_profiles.csv")
    print(profile.round(2).T.to_string())
    for group, row in profile.iterrows():
        for name, value in row.items():
            record(f"cluster_group{group}_{name}", round(float(value), 4), SOURCE)

    # against size bands: same practices, groups from 2024-25, outcome in 2025-26
    data = model.load(db)
    outcome, _ = model.outcomes(data, LATEST)
    earlier = before.loc[before.index.intersection(outcome.index)].copy()
    # saved so the names given to this year's groups can be checked against the earlier ones
    (before.assign(group=grouped(before, k)).groupby("group")[cluster.FEATURES].median()
     .round(4).to_csv(TABLES / "33_cluster_profiles_year_before.csv"))
    rows = []
    for grouping, labels in (("cluster", grouped(before, k)), ("size band", size_bands(before, k))):
        table = pd.Series(labels, index=before.index).loc[earlier.index]
        for group, members in outcome.loc[earlier.index, "label"].groupby(table):
            rows.append({"grouping": grouping, "group": int(group), "practices": len(members),
                         "clear_pct": 100 * members.mean(),
                         "median_rate_before": earlier.loc[members.index, "class_rate"].median(),
                         "median_patients": earlier.loc[members.index, "patients"].median()})
    forward = pd.DataFrame(rows)
    forward.round(3).to_csv(TABLES / "32_cluster_vs_size.csv", index=False)
    print(forward.round(1).to_string(index=False))
    for grouping, part in forward.groupby("grouping"):
        key = grouping.replace(" ", "_")
        record(f"cluster_forward_{key}_highest_pct", round(float(part["clear_pct"].max()), 1), SOURCE)
        record(f"cluster_forward_{key}_lowest_pct", round(float(part["clear_pct"].min()), 1), SOURCE)
    record("cluster_forward_practices", len(earlier), SOURCE)

    with_size = adjusted_rand_score(now["group"], size_bands(now, k))
    common = now.index.intersection(before.index)
    earlier_group = pd.Series(grouped(before, k), index=before.index).loc[common]
    year_on_year = adjusted_rand_score(earlier_group, now.loc[common, "group"])
    # pair each earlier group with the latest group it overlaps most, one to one
    moves = pd.crosstab(earlier_group, now.loc[common, "group"])
    pairs = linear_sum_assignment(moves.to_numpy(), maximize=True)
    stayed = 100 * moves.to_numpy()[pairs].sum() / len(common)
    record("cluster_same_group_as_year_before_pct", round(float(stayed), 1), SOURCE)
    record("cluster_agreement_with_size_bands", round(float(with_size), 4), SOURCE)
    record("cluster_agreement_year_before", round(float(year_on_year), 4), SOURCE)
    record("cluster_common_practices", len(common), SOURCE)
    print("agreement with size bands", round(with_size, 3), "| with grouping a year earlier", round(year_on_year, 3),
          "| practices", len(now), "| same group as a year earlier", round(float(stayed), 1))


if __name__ == "__main__":
    main()
