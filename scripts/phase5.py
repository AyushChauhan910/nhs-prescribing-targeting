"""After the test: practice groups for November 2026 to October 2027, and refreshed figures.

The recommended method is the half-year rise rule, because the model did not beat
it. The model is refitted on every year only to see how far the two lists agree.
Groups were defined after the test, so their test-year figures are exploratory.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nhsrx import after_test, analysis, config, eda, model  # noqa: E402
from nhsrx.results import record  # noqa: E402

TABLES = config.ROOT / "results" / "tables"
SOURCE = "scripts/phase5.py"
NEXT_YEAR = 2027
GROUPS = ["large and climbing", "smaller and climbing", "large, not climbing fast", "everyone else"]


def assign(inputs, share):
    """Group practices from one year's inputs (needs L and half_change)."""
    ordered = inputs.sort_index()
    k = int(round(share * len(ordered)))
    climbing = ordered.index[model._order(ordered["half_change"].to_numpy())[:k]]
    biggest = ordered.index[model._order(ordered["L"].to_numpy())[:k]]
    large = ordered["L"] >= ordered["L"].median()
    group = pd.Series("everyone else", index=ordered.index)
    group.loc[biggest] = "large, not climbing fast"
    group.loc[climbing] = np.where(large.loc[climbing], "large and climbing", "smaller and climbing")
    return group


def test_year_evidence(full, share):
    """How the same groups, drawn from 2024-25, did in 2025-26."""
    outcome, _ = model.outcomes(full, 2026)
    inputs = model.year_table(full, 2025).loc[outcome.index]
    rows = outcome.assign(group=assign(inputs, share), before=inputs["rate"])
    rng = np.random.default_rng(config.SEED)
    out = {}
    for name in GROUPS:
        mine = rows[rows["group"] == name]
        draws = rng.choice(mine["label"].to_numpy(), (1000, len(mine))).mean(axis=1)
        out[name] = {"test_practices": len(mine), "test_clear_pct": 100 * mine["label"].mean(),
                     "test_clear_low": 100 * np.percentile(draws, 2.5),
                     "test_clear_high": 100 * np.percentile(draws, 97.5),
                     "test_extra_items_each": mine["rise_items"].mean(),
                     "test_rise_per_1000": mine["rise"].mean(), "test_rise_sd": mine["rise"].std()}
    return pd.DataFrame(out).T


def ranking(full, db):
    """This year's inputs for practices still open, with the rule and model ranks."""
    inputs = model.year_table(full, NEXT_YEAR - 1)
    closed = {r[0] for r in db.execute("SELECT code FROM base.practices WHERE closed <= '2026-12-31'").fetchall()}
    inputs = inputs.loc[inputs.index.difference(list(closed))]
    frozen = json.loads((config.ROOT / "config" / "model_frozen.json").read_text(encoding="utf-8"))
    scored, _ = model.scores(full, NEXT_YEAR, frozen["transform"], frozen["strength"], sorted(closed))
    inputs["model_score"] = scored["model"].reindex(inputs.index)
    return inputs, len(closed & set(model.year_table(full, NEXT_YEAR - 1).index))


def profile(full, inputs, group):
    rows = full.monthly[(full.monthly["year_to_oct"] == NEXT_YEAR - 1) & (full.monthly["class"] == model.CLASS)]
    tirzepatide = rows[rows["substance"] == model.TIRZEPATIDE].groupby("practice")["items"].sum()
    share = 100 * tirzepatide.reindex(inputs.index, fill_value=0) / inputs["C"].where(inputs["C"] > 0)
    table = inputs.assign(group=group, tirzepatide_share=share)
    return table.groupby("group").agg(
        practices=("L", "size"), median_patients=("L", "median"), median_rate=("rate", "median"),
        median_half_year_rise=("half_change", "median"), median_tirzepatide_share=("tirzepatide_share", "median"),
        class_items=("C", "sum")).reindex(GROUPS)


def refreshed(db):
    """Phase 2's main measures again, now to October 2026."""
    figures = {f"without_tirzepatide_{k}": v for k, v in eda.without_tirzepatide(db, 2026).items()}
    _, limit = eda.practice_spread(db, 2026)
    rates = db.execute("SELECT MEDIAN(1000.0 * class_items / patients), QUANTILE_CONT(1000.0 * class_items / patients, 0.9), "
                       "COUNT(*) FROM practice_year WHERE year_to_oct = 2026").fetchall()[0]
    figures.update(median_rate=round(float(rates[0]), 1), p90_rate=round(float(rates[1]), 1), practices=int(rates[2]),
                   outlier_limit=round(limit, 1))
    areas = db.execute("SELECT area_name, ROUND(1000.0 * SUM(class_items) / SUM(patients), 1) AS rate "
                       "FROM practice_year WHERE year_to_oct = 2026 GROUP BY 1 ORDER BY 2 DESC, 1").df()
    areas.to_csv(TABLES / "24_area_rates_2026.csv", index=False)
    figures.update(highest_area=areas.iloc[0]["area_name"], highest_area_rate=float(areas.iloc[0]["rate"]),
                   lowest_area=areas.iloc[-1]["area_name"], lowest_area_rate=float(areas.iloc[-1]["rate"]))
    concentration = analysis.run(db, "05_concentration")
    concentration.to_csv(TABLES / "25_concentration_to_2026.csv", index=False)
    for name, value in figures.items():
        record(f"refreshed_2026_{name}", value, SOURCE, "year to October 2026")
    return figures


def main():
    db = after_test.connect_all()
    full = model.load(db)
    inputs, closed = ranking(full, db)
    record("ranking_2027_practices", len(inputs), SOURCE)
    record("ranking_2027_closed_and_left_out", closed, SOURCE)

    share = model.MAIN_CAPACITY
    group = assign(inputs, share)
    table = profile(full, inputs, group).join(test_year_evidence(full, share))
    table.index.name = "group"
    table.round(1).to_csv(TABLES / "21_groups_2026_27.csv")
    for name, row in table.iterrows():
        key = "group_" + name.replace(",", "").replace(" ", "_")
        for column, value in row.items():
            record(f"{key}_{column}", round(float(value), 1), SOURCE,
                   "exploratory: groups defined after the test" if column.startswith("test_") else "2026-27 groups")

    # How many of the rule's picks does the refitted model also pick, at each capacity?
    for capacity in model.CAPACITIES:
        k = int(round(capacity * len(inputs)))
        ordered = inputs.sort_index()
        rule = set(ordered.index[model._order(ordered["half_change"].to_numpy())[:k]])
        fitted = set(ordered.index[model._order(ordered["model_score"].to_numpy())[:k]])
        record(f"ranking_2027_rule_picks_top{int(100 * capacity)}", k, SOURCE)
        record(f"ranking_2027_model_agrees_top{int(100 * capacity)}_pct", round(100 * len(rule & fitted) / k, 1), SOURCE)

    areas = db.execute("SELECT practice, area_name FROM practices").df().set_index("practice")["area_name"]
    by_area = pd.DataFrame({"area": areas.reindex(inputs.index), "climbing": group.str.endswith("and climbing")})
    by_area = by_area.groupby("area")["climbing"].agg(practices="size", climbing="sum")
    by_area["climbing_pct"] = (100 * by_area["climbing"] / by_area["practices"]).round(1)
    by_area.sort_values(["climbing_pct", "practices"], ascending=False).to_csv(TABLES / "22_group_areas_2026_27.csv")

    out = inputs[["area", "L", "C", "rate", "half_change", "model_score"]].assign(group=group)
    out = out.iloc[model._order(out["half_change"].to_numpy())]
    out.insert(0, "rule_rank", range(1, len(out) + 1))
    out.rename_axis("practice").round(4).to_csv(TABLES / "23_ranking_2026_27.csv")

    # Smallest difference a one-year pilot could see, splitting "large and climbing" in half.
    row = table.loc["large and climbing"]
    each_arm = int(row["practices"]) // 2
    detectable = (1.96 + 0.8416) * row["test_rise_sd"] * np.sqrt(2 / each_arm)
    record("pilot_practices_per_arm", each_arm, SOURCE)
    record("pilot_detectable_difference_per_1000", round(float(detectable), 1), SOURCE,
           "80% power, 5% two-sided, spread of rises taken from the test year")
    record("pilot_mean_rise_per_1000", round(float(row["test_rise_per_1000"]), 1), SOURCE)

    print(table.round(1).T.to_string())
    print(by_area.sort_values("climbing_pct", ascending=False).head(6).to_string())
    print(refreshed(db))


if __name__ == "__main__":
    main()
