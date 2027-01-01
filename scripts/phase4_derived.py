"""Figures worked out from the saved test results. Reads no practice data."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from nhsrx import config  # noqa: E402
from nhsrx.results import record  # noqa: E402

SOURCE = "scripts/phase4_derived.py from results/tables/17_test_results.csv"
PLANNED = ["biggest_list", "grew_most", "highest_rate"]


def main():
    rows = pd.read_csv(config.ROOT / "results" / "tables" / "17_test_results.csv")
    rows = rows[(rows["case"] == "measured") & (rows["capacity"] == 0.10)]
    for variant, table in rows.groupby("variant"):
        table = table.set_index("scorer")
        gap = 100 * (table.at["model", "precision"] - table.loc[PLANNED, "precision"].max())
        record(f"test_{variant}_model_minus_best_of_three_planned_rules_points", round(float(gap), 1), SOURCE,
               "top 10%; the three rules in the approved plan")
        for scorer in table.index:
            record(f"test_{variant}_{scorer}_items_gained_per_chosen_practice",
                   round(float(table.at[scorer, "items_gained"] / table.at[scorer, "selected"]), 1), SOURCE, "top 10%")
    main_rows = rows[rows["variant"] == "main"].set_index("scorer")
    base = main_rows.at["model", "clear_increases"] / main_rows.at["model", "practices"]
    record("test_main_half_year_rise_times_base_rate",
           round(float(main_rows.at["half_year_rise", "precision"] / base), 1), SOURCE, "top 10%")


if __name__ == "__main__":
    main()
