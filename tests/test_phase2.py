from datetime import date

import pandas as pd
import pytest

from nhsrx import analysis, config, eda, store, workdays


def test_bank_holidays_match_gov_uk():
    official = pd.read_csv(config.ROOT / "data" / "bank_holidays_gov_uk.csv", parse_dates=["date"])
    for year in range(2021, 2028):
        published = sorted(d.date() for d in official["date"] if d.year == year)
        assert workdays.bank_holidays(year) == published, year


def test_earlier_holidays_and_working_days():
    assert date(2020, 5, 8) in workdays.bank_holidays(2020)      # moved for VE Day
    assert date(2020, 5, 4) not in workdays.bank_holidays(2020)
    assert workdays.working_days(202012) == 21                   # Christmas and Boxing Day substitute


def test_no_query_mentions_the_holdout():
    for file in (config.ROOT / "sql").glob("*.sql"):
        assert "holdout" not in file.read_text(encoding="utf-8").lower()


@pytest.mark.skipif(not store.DB.exists(), reason="database not built")
def test_test_year_database_is_refused():
    with pytest.raises(RuntimeError, match="test-year"):
        analysis.connect(store.HELD_DB)


@pytest.mark.skipif(not store.DB.exists(), reason="database not built")
def test_totals_reconcile():
    totals = analysis.reconcile(analysis.connect())
    assert totals["practice_rows"] == totals["after_merger_folding"] == totals["sum_of_areas"]


def test_quantity_per_item_ignores_a_switch_between_strengths():
    class Fake:
        def execute(self, sql):
            return self

        def df(self):
            return pd.DataFrame({"year_to_oct": [1, 1, 2, 2], "substance": ["x"] * 4,
                                 "product": ["low", "high", "low", "high"],
                                 "items": [90, 10, 10, 90], "quantity": [90, 40, 10, 360]})

    assert eda.quantity_per_item_change(Fake(), {"x": (1, 2)}).iloc[0]["quantity_per_item_change_pct"] == 0.0
