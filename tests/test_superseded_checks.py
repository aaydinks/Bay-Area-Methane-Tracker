"""A check of a model run that no longer supplies the website's figures is shown as superseded."""

import json

from methanewatch.publish.validation import validation_rows


def _report(root, folder, report_id, manifest, body="**Result: PASS**. Fine."):
    out = root / "validation" / folder
    out.mkdir(parents=True, exist_ok=True)
    text = f"# A check ({report_id})\n\n{body}\n\n## Run manifest\n\n```json\n"
    (out / f"{report_id}.md").write_text(text + json.dumps(manifest, indent=2) + "\n```\n")


def _reports(tmp_path):
    _report(tmp_path, "holdout", "holdout-old", {"kind": "real", "model_run": "fit-old"})
    _report(tmp_path, "holdout", "holdout-new", {"kind": "real", "model_run": "fit-new"})
    _report(tmp_path, "operator", "operator-old", {"model_run": "fit-old", "operator": {}})
    _report(tmp_path, "sensitivity", "sensitivity-screen", {"model_run": "fit-screen"})
    _report(tmp_path, "synthetic", "synthetic-1", {"kind": "synthetic"})  # no model run
    return tmp_path


def test_checks_of_an_earlier_fit_are_marked_and_say_which_fit(tmp_path):
    rows = {
        r["report_id"]: r
        for r in validation_rows(_reports(tmp_path), current_runs=("fit-new", "fit-screen"))
    }
    assert rows["holdout-old"]["superseded"] and rows["operator-old"]["superseded"]
    assert rows["holdout-old"]["note"].endswith("This is a check of an earlier fit, fit-old.")
    assert not rows["holdout-new"]["superseded"]
    assert not rows["sensitivity-screen"]["superseded"]
    assert not rows["synthetic-1"]["superseded"]  # a check on simulated data checks no fit
    assert "earlier fit" not in rows["holdout-new"]["note"]


def test_a_missing_second_fit_is_ignored(tmp_path):
    rows = {
        r["report_id"]: r
        for r in validation_rows(_reports(tmp_path), current_runs=("fit-new", None))
    }
    assert rows["sensitivity-screen"]["superseded"] and not rows["holdout-new"]["superseded"]


def test_nothing_is_marked_when_no_fit_is_named(tmp_path):
    assert not any(r["superseded"] for r in validation_rows(_reports(tmp_path)))


def test_a_gate_5_run_names_its_fit_differently(tmp_path):
    gate5 = {
        "judged": False,
        "passed": False,
        "share_called": 0.0,
        "wilson_lo": 0.0,
        "wilson_hi": 0.2,
        "n_independent": 2,
        "min_independent_units": 35,
    }
    from methanewatch.publish import validation

    gate5.update(dict.fromkeys(validation.GATE5_METRICS, 0))
    _report(tmp_path, "placebo", "placebo-old", {"sites_from_fit": "fit-old", "gate5": gate5})
    (row,) = validation_rows(tmp_path, current_runs=("fit-new",))
    assert row["superseded"] and "earlier fit, fit-old" in row["note"]
