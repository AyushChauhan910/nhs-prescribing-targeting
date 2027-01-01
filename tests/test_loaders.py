"""Made-up data only; these check the loading rules, not real practices."""

import pandas as pd
import pytest

from nhsrx import patients, practices

HEADER = "PUBLICATION,EXTRACT_DATE,CODE,SEX,AGE,NUMBER_OF_PATIENTS\n"


def write(folder, name, date, rows):
    body = "".join(f"GP,{date},{code},{sex},ALL,{n}\n" for code, sex, n in rows)
    (folder / name).write_text(HEADER + body, encoding="utf-8")


def test_date_comes_from_inside_the_file_and_only_all_sexes_are_kept(tmp_path):
    write(tmp_path, "download (3).csv", "01APR2021",
          [("Z00001", "ALL", 5000), ("Z00001", "FEMALE", 2600)])
    table, missing = patients.load(tmp_path)
    assert table.to_dict("records") == [
        {"snapshot": pd.Timestamp(2021, 4, 1), "code": "Z00001", "patients": 5000}]
    assert len(missing) == 12


@pytest.mark.parametrize("text", ["01OCT2025", "01Oct2025", "2025-10-01"])
def test_every_date_style_means_first_of_october(tmp_path, text):
    write(tmp_path, "a.csv", text, [("Z00001", "ALL", 1)])
    table, _ = patients.load(tmp_path)
    assert table["snapshot"].iloc[0] == pd.Timestamp(2025, 10, 1)


@pytest.mark.parametrize("text", ["01/10/2025", "2025-01-10"])
def test_unclear_dates_are_refused(tmp_path, text):
    write(tmp_path, "a.csv", text, [("Z00001", "ALL", 1)])
    with pytest.raises(ValueError, match="date"):
        patients.load(tmp_path)


def test_same_month_twice_is_rejected(tmp_path):
    for name in ("a.csv", "b.csv"):
        write(tmp_path, name, "01OCT2021", [("Z00001", "ALL", 1)])
    with pytest.raises(ValueError, match="same month"):
        patients.load(tmp_path)


def test_unknown_columns_stop_with_a_message(tmp_path):
    (tmp_path / "x.csv").write_text("A,B\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Columns are"):
        patients.load(tmp_path)


def test_test_year_lists_are_split_off():
    table = pd.DataFrame({"snapshot": [pd.Timestamp(2025, 10, 1), pd.Timestamp(2026, 4, 1)]})
    before, held = patients.split_holdout(table)
    assert list(before["snapshot"]) == [pd.Timestamp(2025, 10, 1)]
    assert list(held["snapshot"]) == [pd.Timestamp(2026, 4, 1)]


def test_thirteen_snapshots_are_expected():
    assert len(patients.EXPECTED) == 13


def test_practice_list_keeps_only_gp_practices(tmp_path):
    def row(code, setting, closed=""):
        cells = [""] * 27
        cells[0], cells[3], cells[10], cells[11], cells[12], cells[25] = (
            code, "QOP", "19740401", closed, "ACTIVE", setting)
        return ",".join(cells)

    path = tmp_path / "p.csv"
    rows = [row("Z00001", "RO76", "20220331"), row("Z00002", "RO80"), row("Z00003", "RO76|RO268")]
    path.write_text("\n".join(rows), encoding="utf-8")
    table = practices.load_gp_practices(path)
    assert list(table["code"]) == ["Z00001", "Z00003"]
    assert table["closed"].iloc[0] == pd.Timestamp(2022, 3, 31)
