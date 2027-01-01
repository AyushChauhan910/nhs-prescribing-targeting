import pandas as pd
import pytest

from nhsrx import api, areas, config, download, mapping, mergers


def test_months_roll_over_the_year():
    assert config.months(202011, 202102) == [202011, 202012, 202101, 202102]
    assert len(config.PRACTICE_MONTHS) == 72
    assert len(config.OVERLAP_MONTHS) == 56


@pytest.mark.parametrize("code,name,klass,in_scope", [
    ("0601023AZ", "Tirzepatide", mapping.CLASS_GLP1, True),
    ("0601023AW", "Semaglutide", mapping.CLASS_GLP1, True),
    ("0601023AU", "Insulin degludec/liraglutide", "insulin", True),
    ("0601023AN", "Empagliflozin", "SGLT2", True),
    ("0601023AP", "Metformin hydrochloride/sitagliptin", "DPP-4", True),
    ("0601022B0", "Metformin hydrochloride", "metformin", True),
    ("060106000", "Glucose blood testing reagents", "excluded", False),
    ("060104000", "Glucose", "excluded", False),
])
def test_classification(code, name, klass, in_scope):
    assert mapping.classify(code, name)[:2] == (klass, in_scope)


def test_generic_semaglutide_only_counts_in_wegovy_only_strengths():
    products = pd.DataFrame({
        "code": list("abcde"),
        "name": ["Wegovy 1mg/0.75ml inj", "Wegovy 2.4mg/0.75ml inj", "Ozempic 1mg/0.74ml inj",
                 "Semaglutide 1mg/0.74ml inj", "Semaglutide 2.4mg/0.75ml inj"],
    })
    assert set(mapping.weight_loss_products(products)["code"]) == {"a", "b", "e"}


def candidate(**changes):
    base = {"receiver_code": "B", "list_gain": 900.0, "list_jump": True, "item_step": True,
            "same_postcode": False}
    return {**base, **changes}


def test_merger_strength_rules():
    assert mergers.decide([candidate()])[1] == "strong"
    assert mergers.decide([candidate(item_step=False)])[1] == "weak"
    assert mergers.decide([candidate(), candidate(receiver_code="C")])[1] == "weak"  # dispersal
    assert mergers.decide([candidate(list_jump=False, item_step=False)])[1] == "none"
    only_postcode = candidate(list_jump=False, item_step=False, same_postcode=True)
    assert mergers.decide([only_postcode])[1] == "weak"
    assert mergers.decide([])[1] == "none"


def test_distance_is_about_right():
    # One hundredth of a degree of latitude is about 1.11 km.
    assert mergers.distance_km((53.00, -2.0), (53.01, -2.0)) == pytest.approx(1.112, abs=0.01)


def test_disappearance_uses_the_last_snapshot_listed():
    a, b, c = pd.Timestamp(2021, 4, 1), pd.Timestamp(2021, 10, 1), pd.Timestamp(2022, 4, 1)
    lists = pd.DataFrame({a: [100, 100, 100], b: [None, 100, None], c: [100, 100, None]},
                         index=["back", "stays", "gone"])
    assert mergers.disappearances(lists) == {"gone": (a, b)}


def test_last_active_month_ignores_a_trickle():
    assert mergers.last_active_month(pd.Series([100, 110, 90, 3, 0])) == 2
    assert mergers.last_active_month(pd.Series([0, 0])) is None


def test_test_year_closures_show_no_values():
    table = pd.DataFrame({"closed_code": ["A", "B"], "in_test_year": [False, True],
                          "strength": ["weak", "weak"], "note": ["only list jump"] * 2,
                          "list_gain": [5.0, 6.0], "item_step_value": [1.0, 2.0], "distance_km": [1.0, 2.0]})
    shown = mergers.hide_test_year_values(table)
    assert shown.loc[1, ["list_gain", "item_step_value"]].isna().all()
    assert shown.loc[1, "note"] == "weak match"
    assert shown.loc[1, "distance_km"] == 2.0
    assert shown.loc[0, "list_gain"] == 5.0


def test_closed_practice_that_never_prescribed_gives_no_item_step():
    a, b = pd.Timestamp(2021, 4, 1), pd.Timestamp(2021, 10, 1)
    lists = pd.DataFrame({a: [100.0, 1000.0], b: [None, 1100.0]}, index=["gone", "near"])
    items = pd.DataFrame([[5.0] * 12], index=["near"])
    areas_of = pd.Series({"gone": "QOP", "near": "QOP"})
    found = mergers.signals("gone", "near", lists, items, areas_of, 5, (a, b))
    assert found["item_step"] is False and found["closed_items"] == 0.0


def test_merger_chains_are_followed():
    table = pd.DataFrame({"closed_code": ["A", "B", "C"], "receiver_code": ["B", "D", "A"],
                          "strength": ["strong", "strong", "weak"]})
    assert mergers.crosswalk(table) == {"A": "D", "B": "D"}


def test_only_current_codes_count_as_filed_elsewhere():
    ours = pd.DataFrame({"code": ["A", "B"], "area": ["NEW", "QOP"]})
    amap = pd.DataFrame({"month": [202011, 202011, 202610, 202610], "practice": ["A", "B", "A", "B"],
                         "area": ["OLD", "NEW", "NEW", "QOP"]})
    elsewhere = areas.filed_elsewhere(amap, ours)
    assert list(elsewhere["practice"]) == ["B"]  # A's old code was retired, not a mistake


def test_practice_left_off_the_roster_is_found():
    gp = pd.DataFrame({"code": ["A", "Z"]})
    amap = pd.DataFrame({"month": [202011] * 3, "practice": ["A", "Z", "HOSPITAL"], "area": ["QOP"] * 3})
    assert list(areas.outside_roster(amap, gp, gp[gp["code"] == "A"])["practice"]) == ["Z"]


def test_a_request_over_the_row_limit_is_halved(monkeypatch):
    codes = ["A", "B", "C", "D"]
    seen = []

    def fake_query(table, sql):
        low = sql.split("PRACTICE_CODE >= '")[1][0] if ">=" in sql else None
        high = sql.split("PRACTICE_CODE < '")[1][0] if "PRACTICE_CODE < " in sql else None
        inside = [c for c in codes if (low is None or c >= low) and (high is None or c < high)]
        if len(inside) > 2:
            raise api.TruncatedError("too big")
        seen.extend(inside)
        return [inside]

    monkeypatch.setattr(download, "query", fake_query)
    download._practice_range("T", {"code": "BNF"}, codes, None, None)
    assert seen == codes  # every practice once, none lost
