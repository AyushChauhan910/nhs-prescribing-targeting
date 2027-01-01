"""Is the half-year rise rule only arithmetic? Exploratory, run after the test.

A practice that holds its May to October level for the whole of the next year
rises by exactly its half-year change. This asks how much of the rule's result
comes from that carry-over. It reads only files in results/.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nhsrx import model  # noqa: E402
from nhsrx.results import record  # noqa: E402

SOURCE = "scripts/carry_over_check.py"
NOTE = "exploratory, run after the test"


def main():
    results = ROOT / "results"
    # Inputs to October 2025, as saved before the test, and what each practice did to October 2026.
    before = pd.read_csv(results / "test" / "predictions_main.csv", index_col="practice")
    after = pd.read_csv(results / "tables" / "23_ranking_2026_27.csv", index_col="practice")
    summary = json.loads((results / "tables" / "20_test_summary.json").read_text(encoding="utf-8"))["main"]
    both = before.join(after[["rate"]], how="inner").sort_index()
    if len(both) != summary["practices"]:
        raise SystemExit(f"Expected {summary['practices']} practices, found {len(both)}")

    size, carry = both["biggest_list"], both["half_year_rise"]
    items = both["highest_rate"] * size / 1000
    rise = both["rate"] - both["highest_rate"]
    wobble = (1000 / size) * np.sqrt(2 * summary["phi"] * np.maximum(items, model.ITEMS_FLOOR))

    def clear(values):
        top = values > values.quantile(1 - model.TOP_SHARE)
        return top & (values > model.WOBBLE_MULTIPLE * wobble)

    label, beyond = clear(rise), clear(rise - carry)
    # Would the carry-over alone have passed the bar that the real rises set?
    alone = (carry > rise.quantile(1 - model.TOP_SHARE)) & (carry > model.WOBBLE_MULTIPLE * wobble)
    k = int(round(model.MAIN_CAPACITY * len(both)))
    picks = {name: model._order(both[name].to_numpy())[:k] for name in ("half_year_rise", "model")}

    figures = {
        "rule_precision_pct": label.to_numpy()[picks["half_year_rise"]].mean(),
        "rule_picks_clear_on_carry_over_alone_pct": alone.to_numpy()[picks["half_year_rise"]].mean(),
        "beyond_carry_over_base_rate_pct": beyond.mean(),
        "beyond_carry_over_rule_precision_pct": beyond.to_numpy()[picks["half_year_rise"]].mean(),
        "beyond_carry_over_model_precision_pct": beyond.to_numpy()[picks["model"]].mean(),
    }
    figures = {name: round(100 * float(value), 1) for name, value in figures.items()}

    tested = pd.read_csv(results / "tables" / "17_test_results.csv")
    tested = tested[(tested["variant"] == "main") & (tested["case"] == "measured")
                    & (tested["scorer"] == "half_year_rise") & (tested["capacity"] == model.MAIN_CAPACITY)]
    if figures["rule_precision_pct"] != round(100 * float(tested["precision"].iloc[0]), 1):
        raise SystemExit("The rebuilt outcomes do not reproduce the test result")

    pd.DataFrame([figures]).to_csv(results / "tables" / "43_carry_over_check.csv", index=False)
    for name, value in figures.items():
        record(f"carry_over_{name}", value, SOURCE, NOTE)
    print(json.dumps(figures, indent=2))


if __name__ == "__main__":
    main()
