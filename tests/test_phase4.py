import numpy as np
import pandas as pd
import pytest

from nhsrx import analysis, model, results, store


def synthetic(practices=40, years=(2021, 2022, 2023), seed=1):
    """A small made-up world: every practice prescribes every month of every year."""
    rng = np.random.default_rng(seed)
    codes = [f"P{i:03d}" for i in range(practices)]
    monthly, patients = [], []
    for year in years:
        months = [(year - 1) * 100 + 11, (year - 1) * 100 + 12] + [year * 100 + m for m in range(1, 11)]
        for i, code in enumerate(codes):
            level = 10 + i + (year - years[0]) * (i % 4) * 8
            for month in months:
                monthly.append((month, year, code, "Semaglutide", model.CLASS, int(rng.poisson(level))))
                monthly.append((month, year, code, "Dapagliflozin", "SGLT2", 20))
    for snapshot in pd.date_range("2020-10-01", f"{years[-1]}-10-01", freq="MS"):
        if snapshot.month in (4, 10):
            patients += [(snapshot, code, 2000 + 50 * i) for i, code in enumerate(codes)]
    return model.Data(
        pd.DataFrame(monthly, columns=["month", "year_to_oct", "practice", "substance", "class", "items"]),
        pd.DataFrame(patients, columns=["snapshot", "practice", "patients"]),
        pd.Series({code: ("a" if i % 2 else "b") for i, code in enumerate(codes)}))


def test_label_needs_both_the_top_quarter_and_more_than_the_wobble():
    result, noise = model.outcomes(synthetic(), 2022)
    assert noise >= 1
    assert result["top"].mean() <= 0.25
    assert (result.loc[result["label"] == 1, "rise"] > 2 * result.loc[result["label"] == 1, "wobble"]).all()
    assert result.loc[result["label"] == 1, "top"].all()


def test_scores_ignore_anything_after_the_october_before():
    data = synthetic()
    full, _ = model.scores(data, 2023, "rank", 1.0)
    later = data.monthly["year_to_oct"] == 2023
    changed = model.Data(pd.concat([data.monthly[~later], data.monthly[later].assign(items=999)]),
                         data.patients, data.areas)
    again, _ = model.scores(changed, 2023, "rank", 1.0)
    pd.testing.assert_frame_equal(full, again)


def test_training_uses_only_earlier_outcomes():
    _, details = model.scores(synthetic(), 2023, "plain", 1.0)
    assert details["trained_on_outcomes_of"] == [2022]


def test_a_missing_list_removes_the_practice():
    data = synthetic()
    gap = (data.patients["practice"] == "P000") & (data.patients["snapshot"] == pd.Timestamp(2022, 4, 1))
    gone = model.closers(model.Data(data.monthly, data.patients[~gap], data.areas), 2022)
    assert list(gone.index) == ["P000"] and bool(gone["left_the_lists"].iloc[0])


def test_a_single_run_cannot_be_claimed_twice(tmp_path):
    results.claim(tmp_path / "test_run.json", {"n": 1})
    with pytest.raises(FileExistsError):
        results.claim(tmp_path / "test_run.json", {"n": 2})


def test_selection_and_weighted_sum_agree():
    score = np.array([0.9, 0.1, 0.8, 0.8, 0.2])
    label = np.array([1.0, 0, 0, 1, 0])
    chosen = model.selection(score, label, label, 0.4)
    assert chosen["selected"] == 2 and chosen["correct"] == 1          # tie goes to the earlier code
    assert model._weighted(model._order(score), np.ones(5, int), label, 2) == 1
    assert model._weighted(model._order(score), np.array([2, 0, 1, 1, 1]), label, 2) == 2


def test_bootstrap_repeats_with_the_same_seed():
    data = synthetic()
    scored, _ = model.scores(data, 2023, "rank", 1.0)
    _, frame = model.evaluate(scored, model.outcomes(data, 2023)[0])
    assert model.bootstrap(frame, 50, 7) == model.bootstrap(frame, 50, 7)


@pytest.mark.skipif(not store.DB.exists(), reason="database not built")
def test_real_inputs_are_identical_with_later_months_deleted():
    data = model.load(analysis.connect())
    for year in (2023, 2024, 2025):
        past = model.cut(data, year - 1)
        assert past.monthly["month"].max() == (year - 1) * 100 + 10
        pd.testing.assert_frame_equal(model.year_table(data, year - 1), model.year_table(past, year - 1))
        assert model.phi(data, [year - 2, year - 1]) == model.phi(past, [year - 2, year - 1])


@pytest.mark.skipif(not store.DB.exists(), reason="database not built")
def test_list_sizes_match_the_sql_view():
    db = analysis.connect()
    data = model.load(db)
    view = db.execute("SELECT practice, patients FROM list_size WHERE year_to_oct = 2024 AND patients >= 1000 "
                      "ORDER BY 1").df().set_index("practice")["patients"]
    ours = model.list_sizes(data, 2024).sort_index()
    assert list(ours.index) == list(view.index)
    assert np.allclose(ours.to_numpy(), view.to_numpy())
