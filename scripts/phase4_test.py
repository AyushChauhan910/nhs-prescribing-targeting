"""The single test: predict November 2025 to October 2026. Runs once.

    python scripts/phase4_test.py --rehearse   same steps on an earlier year, saves nothing
    python scripts/phase4_test.py              the test

This is the only script, apart from the automatic quality checks, that reads the
test-year practice data. Order of work:

1. Score every practice using only the database that stops at October 2025.
2. Save those predictions and their fingerprint.
3. Write the run-once marker, then open the test year and compare.
"""

import hashlib
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402

from nhsrx import analysis, config, model, store  # noqa: E402
from nhsrx.results import claim, record  # noqa: E402

TEST_YEAR = 2026
REHEARSAL_YEAR = 2025
FROZEN = config.ROOT / "config" / "model_frozen.json"
MARKER = config.ROOT / "results" / "test_run.json"
PREDICTIONS = config.ROOT / "results" / "test"
TABLES = config.ROOT / "results" / "tables"
SOURCE = "scripts/phase4_test.py"
FINGERPRINTED = ["config/model_frozen.json", "src/nhsrx/model.py", "src/nhsrx/analysis.py", "sql/00_views.sql",
                 "scripts/phase4_test.py", "reports/merger_review.csv", "data/drug_class_map.csv",
                 "data/weight_loss_products.csv", "PLAN.md"]
VARIANTS = [("main", False, False), ("main_without_merged", False, True),
            ("no_tirzepatide", True, False), ("no_tirzepatide_without_merged", True, True)]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def frozen_settings():
    """The settings, after checking the code still matches what was frozen."""
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    now = {"features": model.FEATURES, "rules": model.RULES, "top_share": model.TOP_SHARE,
           "wobble_multiple": model.WOBBLE_MULTIPLE, "min_items_for_phi": model.MIN_ITEMS_FOR_PHI,
           "items_floor": model.ITEMS_FLOOR, "min_patients": model.MIN_PATIENTS,
           "capacities": list(model.CAPACITIES), "main_capacity": model.MAIN_CAPACITY, "seed": config.SEED}
    changed = [name for name, value in now.items() if frozen[name] != value]
    if changed:
        raise SystemExit(f"Code no longer matches the frozen settings: {changed}")
    return frozen


def merged_practices():
    """Every practice in a strong or weak merger match, closed or receiving."""
    review = pd.read_csv(analysis.REVIEW, dtype={"closed_code": str, "receiver_code": str})
    review = review[review["strength"].isin(["strong", "weak"])]
    return sorted(set(review["closed_code"].dropna()) | set(review["receiver_code"].dropna()))


def combined(first, second):
    """A connection that sees two databases as one, with the shared views on top."""
    db = duckdb.connect()
    db.execute(f"ATTACH '{first.as_posix()}' AS pre (READ_ONLY)")
    db.execute(f"ATTACH '{second.as_posix()}' AS held (READ_ONLY)")
    db.execute("CREATE SCHEMA base")
    for name in ("practice_items", "patients"):
        db.execute(f"CREATE VIEW base.{name} AS SELECT * FROM pre.{name} UNION ALL BY NAME SELECT * FROM held.{name}")
    for name in ("practices", "drug_map", "weight_loss_products", "national"):
        db.execute(f"CREATE VIEW base.{name} AS SELECT * FROM pre.{name}")
    analysis.build_views(db)
    return db


def preflight(database, year):
    """Pass or fail only: is the year being tested complete? No values are shown."""
    months = config.months((year - 1) * 100 + 11, year * 100 + 10)
    with duckdb.connect(str(database), read_only=True) as db:
        found = {r[0] for r in db.execute("SELECT DISTINCT month FROM practice_items").fetchall()}
        lists = {r[0].strftime("%Y-%m") for r in db.execute("SELECT DISTINCT snapshot FROM patients").fetchall()}
    problems = []
    if not set(months) <= found:
        problems.append("months missing")
    if not {f"{year}-04", f"{year}-10"} <= lists:
        problems.append("patient lists missing")
    if problems:
        raise SystemExit(f"Not ready: {problems}")
    print("pass: twelve months and both patient lists are present")


def predict(past, year, frozen):
    """Scores for every variant, from data ending the October before."""
    out = {}
    for name, drop_tirzepatide, drop_merged in VARIANTS:
        data = model.without_tirzepatide(past) if drop_tirzepatide else past
        exclude = merged_practices() if drop_merged else ()
        out[name] = model.scores(data, year, frozen["transform"], frozen["strength"], exclude)
    return out


def compare(full, predictions, year, frozen):
    """Set each variant's predictions against what happened."""
    results, intervals, calibrations = [], [], []
    summary = {}
    for name, drop_tirzepatide, drop_merged in VARIANTS:
        data = model.without_tirzepatide(full) if drop_tirzepatide else full
        exclude = merged_practices() if drop_merged else ()
        scored, details = predictions[name]
        outcome, noise = model.outcomes(data, year, exclude)
        gone = model.closers(data, year)
        gone = gone.loc[gone.index.intersection(scored.index)]
        _, frame = model.evaluate(scored, outcome)
        cases = {"measured": frame, "closers_as_no": model.with_closers_as_no(
            frame, scored, gone.index[gone["left_the_lists"]])}
        for case, rows in cases.items():
            label, gain = rows["label"].to_numpy(), rows["rise_items"].to_numpy()
            figures = {}
            for scorer in ["model", *model.RULES]:
                score = rows[scorer].replace(float("-inf"), -1e18).to_numpy()
                auc = float(model.roc_auc_score(label, score))
                for share in model.CAPACITIES:
                    chosen = model.selection(score, label, gain, share)
                    figures[scorer, share] = chosen
                    results.append({"variant": name, "case": case, "scorer": scorer, "capacity": share,
                                    "practices": len(rows), "clear_increases": int(label.sum()),
                                    "auc": auc, **chosen})
            for share in model.CAPACITIES:
                best = max(model.RULES, key=lambda rule: figures[rule, share]["precision"])
                ranges = model.bootstrap(rows, frozen["resamples"], frozen["seed"], share)
                values = {"model": figures["model", share]["precision"],
                          "best_rule": figures[best, share]["precision"],
                          "difference": figures["model", share]["precision"] - figures[best, share]["precision"],
                          "items_difference": figures["model", share]["items_gained"]
                          - figures[best, share]["items_gained"]}
                for measure, value in values.items():
                    intervals.append({"variant": name, "case": case, "capacity": share, "best_rule": best,
                                      "measure": measure, "value": value, "low": ranges[measure][0],
                                      "high": ranges[measure][1]})
        table, brier = model.calibration(frame)
        calibrations.append(table.assign(variant=name, group=table.index))
        summary[name] = {"practices": len(frame), "base_rate": float(frame["label"].mean()), "phi": noise,
                         "brier": brier, "closers": int(gone["left_the_lists"].sum()),
                         "fell_below_minimum": int((~gone["left_the_lists"]).sum()),
                         "excluded_merged": len(exclude), "top_quarter": int(outcome["top"].sum()),
                         "removed_by_wobble": int((outcome["top"] & (outcome["label"] == 0)).sum()),
                         "coefficients": details["coefficients"], "trained_on": details["trained_on_outcomes_of"]}
    return pd.DataFrame(results), pd.DataFrame(intervals), pd.concat(calibrations), summary


def save_predictions(predictions, folder):
    folder.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for name, (scored, _) in predictions.items():
        file = folder / f"predictions_{name}.csv"
        scored.rename_axis("practice").to_csv(file)
        hashes[file.name] = sha256(file)
    return hashes


def same_predictions(a, b):
    for name in a:
        pd.testing.assert_frame_equal(a[name][0], b[name][0], check_exact=False, atol=1e-9, rtol=1e-9)


def rehearse(frozen):
    """Split the pre-test database at October 2024 and run every step on 2025."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        early, late = folder / "early.duckdb", folder / "late.duckdb"
        cut_month, cut_date = (REHEARSAL_YEAR - 1) * 100 + 10, f"{REHEARSAL_YEAR - 1}-10-01"
        for path, item_test, list_test in ((early, f"month <= {cut_month}", f"snapshot <= DATE '{cut_date}'"),
                                           (late, f"month > {cut_month}", f"snapshot > DATE '{cut_date}'")):
            with duckdb.connect(str(path)) as db:
                db.execute(f"ATTACH '{store.DB.as_posix()}' AS source (READ_ONLY)")
                db.execute(f"CREATE TABLE practice_items AS SELECT * FROM source.practice_items WHERE {item_test}")
                db.execute(f"CREATE TABLE patients AS SELECT * FROM source.patients WHERE {list_test}")
                for name in ("practices", "drug_map", "weight_loss_products", "national"):
                    db.execute(f"CREATE TABLE {name} AS SELECT * FROM source.{name}")
        preflight(late, REHEARSAL_YEAR)
        db = analysis.connect(early)
        past = model.load(db)
        predictions = predict(past, REHEARSAL_YEAR, frozen)
        save_predictions(predictions, folder / "predictions")
        both = combined(early, late)
        full = model.load(both)
        same_predictions(predictions, predict(full, REHEARSAL_YEAR, frozen))
        results, intervals, calibration, summary = compare(full, predictions, REHEARSAL_YEAR, frozen)
        db.close()
        both.close()
    shown = results[(results["case"] == "measured") & (results["capacity"] == model.MAIN_CAPACITY)]
    print(shown[["variant", "scorer", "precision", "auc"]].to_string(index=False))
    print(intervals[(intervals["case"] == "measured") & (intervals["capacity"] == model.MAIN_CAPACITY)]
          .to_string(index=False))
    print(json.dumps({k: {n: v[n] for n in ("practices", "closers", "excluded_merged")}
                      for k, v in summary.items()}))
    print("Rehearsal finished. Nothing was saved.")


def test(frozen):
    if MARKER.exists():
        raise SystemExit(f"The test has already run ({MARKER}). It does not run twice.")
    preflight(store.HELD_DB, TEST_YEAR)
    past = model.load(analysis.connect())
    predictions = predict(past, TEST_YEAR, frozen)
    prediction_hashes = save_predictions(predictions, PREDICTIONS)
    marker = {"started": datetime.now().isoformat(timespec="seconds"), "frozen": frozen,
              "predictions_sha256": prediction_hashes,
              "files_sha256": {name: sha256(config.ROOT / name) for name in FINGERPRINTED}}
    claim(MARKER, marker)

    full = model.load(combined(store.DB, store.HELD_DB))
    same_predictions(predictions, predict(full, TEST_YEAR, frozen))
    print("pass: predictions are identical with the test year present and absent")
    results, intervals, calibration, summary = compare(full, predictions, TEST_YEAR, frozen)
    results.to_csv(TABLES / "17_test_results.csv", index=False)
    intervals.to_csv(TABLES / "18_test_intervals.csv", index=False)
    calibration.to_csv(TABLES / "19_test_calibration.csv", index=False)
    (TABLES / "20_test_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    save_record(results, intervals, summary)
    marker["finished"] = datetime.now().isoformat(timespec="seconds")
    MARKER.write_text(json.dumps(marker, indent=2), encoding="utf-8")
    show(results, intervals, summary)


def save_record(results, intervals, summary):
    for name, figures in summary.items():
        for key, value in figures.items():
            if key not in ("coefficients", "trained_on"):
                record(f"test_{name}_{key}", value, SOURCE)
    for row in results.to_dict("records"):
        key = f"test_{row['variant']}_{row['case']}_{row['scorer']}_top{int(100 * row['capacity'])}"
        for measure in ("precision", "recall", "items_gained", "correct", "selected", "auc"):
            record(f"{key}_{measure}", row[measure], SOURCE)
    for row in intervals.to_dict("records"):
        key = f"test_{row['variant']}_{row['case']}_top{int(100 * row['capacity'])}_{row['measure']}"
        record(f"{key}_range", [row["value"], row["low"], row["high"]], SOURCE,
               f"value, 95% low, 95% high; best rule: {row['best_rule']}")


def show(results, intervals, summary):
    pd.set_option("display.width", 200)
    main = results[results["capacity"] == model.MAIN_CAPACITY]
    print(main.drop(columns="capacity").to_string(index=False))
    print(intervals.to_string(index=False))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    settings = frozen_settings()
    if "--rehearse" in sys.argv:
        rehearse(settings)
    else:
        test(settings)
