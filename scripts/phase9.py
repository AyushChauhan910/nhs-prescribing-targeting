"""Phase 9: XGBoost and SHAP. EXPLORATORY: the single test has already been used.

Rules, written down before XGBoost was run:

- Same seven inputs, target, years and practices as the frozen model.
- Settings are chosen on 2023, 2024 and 2025 only, by the frozen model's
  recipe. November 2025 to October 2026 plays no part in the choice.
- XGBoost is worth its extra complexity only if, on 2025-26, its top 10% beats
  the half-year rule by at least 2 points with a 95% range above zero. Even
  then it would need a new, unseen year before replacing the rule.
- SHAP shows which inputs move the model's scores. It is association, not
  cause, and inputs that move together share the credit.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import shap  # noqa: E402

from nhsrx import after_test, boost, config, model  # noqa: E402
from nhsrx.results import record  # noqa: E402

TABLES = config.ROOT / "results" / "tables"
SOURCE = "scripts/phase9.py"
STAGES = {"tune1": 2023, "tune2": 2024, "choose": 2025}
TEST_YEAR = 2026
FROZEN = ("plain", 0.1)
MARGIN = 0.02
RESAMPLES = 1000
TOP = f"top_{int(100 * model.MAIN_CAPACITY)}"


def main():
    data = model.load(after_test.connect_all())
    truth = {year: model.outcomes(data, year)[0] for year in [*STAGES.values(), TEST_YEAR]}

    rows = []
    for settings in boost.GRID:
        row = dict(settings)
        for stage, year in STAGES.items():
            score, _, _ = boost.scores(data, year, settings, config.SEED)
            joined = truth[year].join(score, how="inner").sort_index()
            row[stage] = model.selection(joined["xgboost"].to_numpy(), joined["label"].to_numpy(),
                                         joined["rise_items"].to_numpy(), model.MAIN_CAPACITY)["precision"]
        rows.append(row)
    grid = pd.DataFrame(rows)
    grid.round(4).to_csv(TABLES / "39_xgboost_tuning.csv", index=False)
    best = boost.choose(grid)
    for name, value in best.items():
        record(f"xgb_{name}", value, SOURCE, "chosen on 2023 to 2025")

    results = []
    for year in [*STAGES.values(), TEST_YEAR]:
        scored, details = model.scores(data, year, *FROZEN)
        score, fitted, inputs = boost.scores(data, year, best, config.SEED)
        scored = scored.join(score)
        evaluation, frame = model.evaluate(scored, truth[year])
        label, gain = frame["label"].to_numpy(), frame["rise_items"].to_numpy()
        for name, column in (("XGBoost", "xgboost"), ("logistic regression", "model"),
                             ("half-year rise rule", "half_year_rise")):
            chosen = model.selection(frame[column].to_numpy(), label, gain, model.MAIN_CAPACITY)
            results.append({"year_to_oct": year, "method": name, "precision_pct": 100 * chosen["precision"],
                            "selected": chosen["selected"], "extra_items": chosen["items_gained"]})

    # the last loop pass is the test year: frame, fitted, inputs, details and scored all refer to it
    precision = {r["method"]: r["precision_pct"] / 100 for r in results if r["year_to_oct"] == TEST_YEAR}
    published = {"logistic regression": "test_main_measured_model_top10_precision",
                 "half-year rise rule": "test_main_measured_half_year_rise_top10_precision"}
    recorded = json.loads((config.ROOT / "results" / "results.json").read_text(encoding="utf-8"))
    for method, name in published.items():
        if abs(precision[method] - recorded[name]["value"]) > 1e-3:
            raise SystemExit(f"{method} no longer reproduces the test figure: {precision[method]}")

    table = pd.DataFrame(results)
    table.round(3).to_csv(TABLES / "40_xgboost_results.csv", index=False)
    for row in table.to_dict("records"):
        key = f"xgb_{row['year_to_oct']}_{row['method'].split()[0].lower().replace('-', '_')}"
        record(f"{key}_precision_pct", round(row["precision_pct"], 1), SOURCE, "top 10%, exploratory")
    for other, column in (("rule", "half_year_rise"), ("logistic", "model")):
        low, high = boost.paired_difference(frame["xgboost"], frame[column], frame["label"], RESAMPLES, config.SEED)
        name = "half-year rise rule" if other == "rule" else "logistic regression"
        difference = precision["XGBoost"] - precision[name]
        record(f"xgb_minus_{other}_points", round(100 * difference, 1), SOURCE)
        record(f"xgb_minus_{other}_low_points", round(100 * low, 1), SOURCE)
        record(f"xgb_minus_{other}_high_points", round(100 * high, 1), SOURCE)
        print(f"XGBoost minus {name}: {100 * difference:.1f} points (95% {100 * low:.1f} to {100 * high:.1f})")
        if other == "rule":
            record("xgb_worth_the_complexity", bool(difference >= MARGIN and low > 0), SOURCE)

    k = int(round(model.MAIN_CAPACITY * len(frame)))
    picks = {name: set(frame.index[model._order(frame[name].to_numpy())[:k]]) for name in ("xgboost", "half_year_rise")}
    shared = 100 * len(picks["xgboost"] & picks["half_year_rise"]) / k
    record("xgb_picks_shared_with_rule_pct", round(shared, 1), SOURCE)

    measured = inputs.loc[frame.index]
    values = shap.TreeExplainer(fitted).shap_values(measured)
    importance = pd.DataFrame({
        "input": model.FEATURES, "xgboost_mean_abs_shap": np.abs(values).mean(axis=0),
        # the logistic regression works on standardised inputs, so its weights compare with each other
        "logistic_weight": [details["coefficients"][f] for f in model.FEATURES]})
    importance["shap_share_pct"] = 100 * importance["xgboost_mean_abs_shap"] / importance["xgboost_mean_abs_shap"].sum()
    # A push that is the same for everyone changes no ranking, so also measure how much it differs between practices.
    differs = np.abs(values - values.mean(axis=0)).mean(axis=0)
    importance["ranking_share_pct"] = 100 * differs / differs.sum()
    importance.sort_values("shap_share_pct", ascending=False).round(4).to_csv(TABLES / "41_shap_importance.csv",
                                                                               index=False)
    for row in importance.to_dict("records"):
        record(f"shap_{row['input']}_share_pct", round(float(row["shap_share_pct"]), 1), SOURCE)
        record(f"shap_{row['input']}_ranking_share_pct", round(float(row["ranking_share_pct"]), 1), SOURCE,
               "share of the differences between practices")
    # one row per practice, without codes, for the charts
    pd.concat([measured.reset_index(drop=True),
               pd.DataFrame(values, columns=[f"shap_{f}" for f in model.FEATURES])], axis=1
              ).round(4).to_csv(TABLES / "42_shap_values.csv", index=False)

    print("settings", best)
    print(table.round(1).to_string(index=False))
    print(importance.sort_values("shap_share_pct", ascending=False).round(3).to_string(index=False))
    print("picks shared with the rule", round(shared, 1))


if __name__ == "__main__":
    main()
