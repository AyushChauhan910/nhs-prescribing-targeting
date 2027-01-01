import pandas as pd
import pytest

from nhsrx import config, rootcause


def test_split_adds_up_exactly():
    parts = rootcause.split(100, 80, 800, 90, 45, 270)
    assert parts["from_number_of_practices"] + parts["from_items_per_practice"] == pytest.approx(parts["change"])
    assert (parts["of_which_practices_open"] + parts["of_which_share_prescribing"]
            == pytest.approx(parts["from_number_of_practices"]))


def test_split_puts_a_pure_change_in_the_right_place():
    fewer = rootcause.split(100, 80, 800, 100, 40, 400)
    assert fewer["from_items_per_practice"] == 0 and fewer["of_which_practices_open"] == 0
    smaller = rootcause.split(100, 80, 800, 100, 80, 400)
    assert smaller["from_number_of_practices"] == 0 and smaller["from_items_per_practice"] == -400


def test_summary_counts_gp_practices_only():
    rows = [{"practice": "A", "diabetes_items": 9, "items": 5},
            {"practice": "B", "diabetes_items": 3, "items": 0},
            {"practice": "HOSPITAL", "diabetes_items": 7, "items": 7}]
    figures, prescribing, opened = rootcause.summarise(rows, {"A", "B"})
    assert figures == {"open_practices": 2, "prescribing_practices": 1, "gp_items": 5, "all_items": 12}
    assert prescribing == {"A"} and opened == {"A", "B"}


def test_saved_tables_are_national_only():
    files = list((config.ROOT / "results" / "tables").glob("1[1-3]_dulaglutide*.csv"))
    for file in files:
        columns = set(pd.read_csv(file, nrows=0).columns)
        assert not columns & {"practice", "code", "area", "area_name"}, file.name
