"""Choose the settings on years before the test, then freeze them.

Stages: Tune 1 predicts 2023, Tune 2 predicts 2024, Choose predicts 2025. The
three best settings on the two tuning stages go forward; the best of those on
Choose is frozen. Ties go to the stronger regularisation, then the simpler inputs.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from nhsrx import analysis, config, model  # noqa: E402
from nhsrx.results import record  # noqa: E402

TABLES = config.ROOT / "results" / "tables"
FROZEN = config.ROOT / "config" / "model_frozen.json"
STAGES = {"tune1": 2023, "tune2": 2024, "choose": 2025}
SHORTLIST = 3
RESAMPLES = 1000
SOURCE = "scripts/phase4_tune.py"


def main():
    if (config.ROOT / "results" / "test_run.json").exists():
        raise SystemExit("The test has run. Settings can no longer change.")
    data = model.load(analysis.connect())
    truth = {name: model.outcomes(data, year) for name, year in STAGES.items()}
    rows, rules, top = [], [], f"top_{int(100 * model.MAIN_CAPACITY)}"
    for how in model.TRANSFORMS:
        for strength in model.STRENGTHS:
            for stage, year in STAGES.items():
                scored, _ = model.scores(data, year, how, strength)
                result, _ = model.evaluate(scored, truth[stage][0])
                rows.append({"stage": stage, "predicts": year, "transform": how, "strength": strength,
                             "precision": result["model"][top]["precision"], "auc": result["model"]["auc"]})
                if not any(r["stage"] == stage for r in rules):
                    rules += [{"stage": stage, "predicts": year, "rule": name, "precision": result[name][top]["precision"],
                               "auc": result[name]["auc"]} for name in model.RULES]
                print(rows[-1])
    grid = pd.DataFrame(rows)
    grid.to_csv(TABLES / "15_tuning.csv", index=False)
    pd.DataFrame(rules).to_csv(TABLES / "16_rules_before_test.csv", index=False)

    wide = grid.pivot_table(index=["transform", "strength"], columns="stage", values="precision").reset_index()
    wide["tuning"] = (wide["tune1"] + wide["tune2"]) / 2
    wide["simplicity"] = wide["transform"].map({name: i for i, name in enumerate(model.TRANSFORMS)})
    order = ["strength", "simplicity"]
    short = wide.sort_values(["tuning", *order], ascending=[False, True, True]).head(SHORTLIST)
    best = short.sort_values(["choose", *order], ascending=[False, True, True]).iloc[0]

    FROZEN.write_text(json.dumps({
        "transform": best["transform"], "strength": float(best["strength"]), "features": model.FEATURES,
        "rules": model.RULES, "top_share": model.TOP_SHARE, "wobble_multiple": model.WOBBLE_MULTIPLE,
        "min_items_for_phi": model.MIN_ITEMS_FOR_PHI, "items_floor": model.ITEMS_FLOOR,
        "min_patients": model.MIN_PATIENTS, "capacities": list(model.CAPACITIES),
        "main_capacity": model.MAIN_CAPACITY, "resamples": RESAMPLES, "seed": config.SEED,
    }, indent=2) + "\n", encoding="utf-8")
    print(short.to_string(index=False))
    print("frozen:", best["transform"], best["strength"])

    # How the frozen settings did on each earlier year.
    for stage, year in STAGES.items():
        scored, details = model.scores(data, year, best["transform"], float(best["strength"]))
        outcome, noise = truth[stage]
        result, frame = model.evaluate(scored, outcome)
        rule = result["best_rule"]
        key = f"phase4_{stage}_{year}"
        record(f"{key}_practices", result["practices"], SOURCE)
        record(f"{key}_base_rate_pct", round(100 * result["base_rate"], 1), SOURCE, "share clearly increasing")
        record(f"{key}_phi", round(noise, 3), SOURCE)
        record(f"{key}_top_quarter_removed_by_wobble", int((outcome["top"] & (outcome["label"] == 0)).sum()), SOURCE)
        record(f"{key}_top_quarter", int(outcome["top"].sum()), SOURCE)
        record(f"{key}_model_precision_pct", round(100 * result["model"][top]["precision"], 1), SOURCE, "top 10%")
        record(f"{key}_best_rule", rule, SOURCE)
        record(f"{key}_best_rule_precision_pct", round(100 * result[rule][top]["precision"], 1), SOURCE, "top 10%")
        print(stage, year, {k: result[k] for k in ("practices", "base_rate", "best_rule")}, "phi", round(noise, 3))
        for name in ["model", *model.RULES]:
            print(f"   {name:13s} precision {result[name][top]['precision']:.3f}  auc {result[name]['auc']:.3f}")
        for name in model.RULES:
            record(f"{key}_rule_{name}_precision_pct", round(100 * result[name][top]["precision"], 1), SOURCE, "top 10%")


if __name__ == "__main__":
    main()
