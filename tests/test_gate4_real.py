"""Gate 4 on a real fit: the hold-out check follows the fit, and public reports keep the
model's per-landfill figures out (decision record 0038)."""

import json

import pandas as pd
import pytest

from methanewatch.config import load_project
from methanewatch.model.run import ConfigNotReadyError
from methanewatch.publish.validation import validation_rows
from methanewatch.validate import gate4, gates, holdout, operator

RUN = "fit-20990101T000000Z"


def _project(tmp_path):
    base = load_project()
    return base.model_copy(
        update={
            "paths": base.paths.model_copy(
                update={
                    "processed": tmp_path / "processed",
                    "interim": tmp_path / "interim",
                    "registry": tmp_path / "registry",
                }
            )
        }
    )


def _fit(tmp_path, *, covariates=None):
    """A model run on two sites; the pass table holds a third the run did not take."""
    runs = tmp_path / "processed" / "runs"
    runs.mkdir(parents=True)
    rows = [
        {"overpass_id": f"o{i}", "site_id": site, "instrument": inst, "detected": i % 2 == 0}
        for i, (site, inst) in enumerate(
            [("site-a", "aircraft"), ("site-a", "emit"), ("site-b", "emit"), ("site-b", "aircraft")]
        )
    ]
    fitted = pd.DataFrame(rows).assign(acquired_utc="2024-05-01T19:00:00Z")
    fitted.to_parquet(runs / f"{RUN}-detections.parquet")
    (runs / f"{RUN}.json").write_text(
        json.dumps(
            {
                "run_id": RUN,
                "kind": "real",
                "covariates": covariates,
                "site_selection": {"tiers": ["pilot"], "sites": []},
                "instruments_left_out": {"sentinel2": {"n_passes": 7}},
                "included_unsearched": [],
            }
        )
    )
    interim = tmp_path / "interim"
    interim.mkdir()
    other = pd.DataFrame(
        [{"overpass_id": "x1", "site_id": "site-c", "instrument": "emit", "detected": True}]
    ).assign(acquired_utc="2024-05-02T19:00:00Z")
    pd.concat([fitted, other]).to_parquet(interim / "detections.parquet")


def _stub_holdout(monkeypatch, seen):
    def fake_run(det, **kwargs):
        seen["sites"] = sorted(det["site_id"].unique())
        seen["curves"] = sorted(kwargs["curves"])
        return pd.DataFrame(
            {"site_id": seen["sites"], "fold": 0, "pred_mean": 1.0, "observed": 1, "diag_ok": True}
        )

    monkeypatch.setattr(holdout, "run", fake_run)
    monkeypatch.setattr(holdout, "evaluate", lambda r: holdout.HoldoutResult(True, 1.0, len(r)))


def test_the_hold_out_check_of_a_run_refits_that_runs_own_passes(tmp_path, monkeypatch):
    _fit(tmp_path)
    seen = {}
    _stub_holdout(monkeypatch, seen)
    reports = tmp_path / "reports"
    gate4.holdout_real(
        _project(tmp_path), reports / "validation", run_id=RUN, allow_unconfirmed=True
    )
    # site-c is in the pass table but was not in the run, so it is not refitted
    assert seen == {"sites": ["site-a", "site-b"], "curves": ["aircraft", "emit"]}
    (report,) = (reports / "validation" / "holdout").glob("*.md")
    text = report.read_text()
    assert f"model run {RUN} was fitted to: 4 usable passes at 2 landfills" in text
    assert "sentinel2 (7 usable passes)" in text
    assert json.loads(text.split("```json\n")[1].split("\n```")[0])["model_run"] == RUN
    (row,) = validation_rows(reports)
    assert row["note"] == (
        f"Hold-out prediction on real detections. It refits the passes of model run {RUN}. "
        "Left out because no plume search has run on their passes: Sentinel-2."
    )


def test_a_real_hold_out_keeps_the_row_per_landfill_out_of_the_public_folder(tmp_path, monkeypatch):
    _fit(tmp_path)
    _stub_holdout(monkeypatch, {})
    reports = tmp_path / "reports"
    gate4.holdout_real(
        _project(tmp_path), reports / "validation", run_id=RUN, allow_unconfirmed=True
    )
    assert not list((reports / "validation" / "holdout").glob("*.csv"))
    (rows,) = (tmp_path / "processed" / "validation" / "holdout").glob("*.csv")
    assert sorted(pd.read_csv(rows)["site_id"]) == ["site-a", "site-b"]
    (report,) = (reports / "validation" / "holdout").glob("*.md")
    body = report.read_text().split("## Run manifest")[0]
    assert "site-a" not in body and "site-b" not in body


def test_a_hold_out_check_of_a_run_refuses_what_it_cannot_reproduce(tmp_path, monkeypatch):
    _fit(tmp_path, covariates={"names": ["north_valley"]})
    _stub_holdout(monkeypatch, {})
    project, out = _project(tmp_path), tmp_path / "reports" / "validation"
    # a run with site covariates needs the site table to rebuild them (test_region_fit_checks)
    with pytest.raises(FileNotFoundError, match="mw features build"):
        gate4.holdout_real(project, out, run_id=RUN, allow_unconfirmed=True)
    with pytest.raises(ConfigNotReadyError, match="--include-unsearched"):
        gate4.holdout_real(project, out, run_id=RUN, include_unsearched=("sentinel2",))
    with pytest.raises(FileNotFoundError, match="no such model run"):
        gate4.holdout_real(project, out, run_id="fit-missing")


@pytest.mark.parametrize(
    ("asked", "unsearched", "expected"),
    [(None, (), "the-official-fit"), ("fit-x", (), "fit-x"), (None, ("sentinel2",), None)],
)
def test_the_hold_out_command_checks_the_official_fit_unless_told_otherwise(
    tmp_path, monkeypatch, asked, unsearched, expected
):
    base = _project(tmp_path)
    project = base.model_copy(
        update={
            "publish": base.publish.model_copy(update={"official_model_run": "the-official-fit"})
        }
    )
    seen = {}

    def fake_real(project, out_root, n_folds, **kwargs):
        seen.update(kwargs)
        return holdout.HoldoutResult(True, 1.0, 1)

    monkeypatch.setattr(gates, "_out_root", lambda: (project, tmp_path / "reports"))
    monkeypatch.setattr(gate4, "holdout_real", fake_real)
    assert gates.holdout(run_id=asked, include_unsearched=unsearched)
    assert seen["run_id"] == expected


def _operator_inputs(tmp_path, notes=None):
    _fit(tmp_path)
    est = tmp_path / "processed" / "site_estimates"
    est.mkdir()
    pd.DataFrame(
        {
            "site_id": ["site-a", "site-b"],
            "n_usable_overpasses": [20, 20],
            "n_detections": [6, 2],
            "E_t_yr_med": [9876.5, 120.0],
            "E_t_yr_lo": [8765.4, 80.0],
            "E_t_yr_hi": [11234.5, 160.0],
            "status": ["provisional", "provisional"],
        }
    ).to_parquet(est / f"{RUN}.parquet")
    pd.DataFrame(
        {"site_id": ["site-a", "site-b"], "year": [2024, 2024], "reported_ch4_t": [5000.0, 100.0]}
    ).to_parquet(tmp_path / "interim" / "operator_reports.parquet")
    if notes is not None:
        (tmp_path / "registry").mkdir()
        notes.to_csv(tmp_path / "registry" / operator.GAP_NOTES, index=False)


def test_the_public_operator_report_leaves_the_models_figures_out(tmp_path):
    notes = pd.DataFrame(
        {"site_id": ["site-a"], "year": [2024], "explanation": ["Most passes fell in one spring."]}
    )
    _operator_inputs(tmp_path, notes)
    reports = tmp_path / "reports" / "validation"
    res = gate4.operator_report(_project(tmp_path), reports, RUN)
    assert res.passed and res.n_compared == 2 and res.n_gaps == 1
    assert not list((reports / "operator").glob("*.csv"))
    (report,) = (reports / "operator").glob("*.md")
    text = report.read_text()
    for figure in ("9876", "9.88e+03", "8765", "8.77e+03", "11234", "1.12e+04", "ratio_med"):
        assert figure not in text
    assert "| site-a    |   2024 |            5e+03 | model above   |" in text
    assert "- **site-a 2024:** Most passes fell in one spring." in text
    (rows,) = (tmp_path / "processed" / "validation" / "operator").glob("*.csv")
    assert list(pd.read_csv(rows)["E_t_yr_med"]) == [9876.5, 120.0]
    (row,) = validation_rows(tmp_path / "reports")
    assert row["gate"] == "operator" and row["result"] == "pass"
    assert row["metrics"] == {"years_compared": 2, "outside_range": 1, "unexplained": 0}
    assert row["note"].startswith(
        f"Comparison with the methane operators reported to EPA, for model run {RUN}. "
    )


def test_an_operator_gap_with_no_written_explanation_fails_the_check(tmp_path, capsys):
    _operator_inputs(tmp_path)
    reports = tmp_path / "reports" / "validation"
    res = gate4.operator_report(_project(tmp_path), reports, RUN)
    assert not res.passed and res.undocumented == ["site-a 2024"]
    (report,) = (reports / "operator").glob("*.md")
    text = report.read_text()
    assert "**Result: FAIL**" in text and "Gaps with none yet: 1." in text
    assert "## Not yet explained" in text and "- site-a: 2024" in text
    assert "## Written explanations" not in text
    assert "not yet explained: site-a: 2024" in capsys.readouterr().out
    (row,) = validation_rows(tmp_path / "reports")
    assert row["result"] == "fail" and row["metrics"]["unexplained"] == 1
    assert row["note"].endswith("1 not yet explained.")


def test_gaps_without_an_explanation_are_listed_by_landfill():
    gaps = ["altamont 2022", "altamont 2023", "kiefer 2023"]
    assert operator.not_yet_explained(gaps) == ["altamont: 2022, 2023", "kiefer: 2023"]
    assert operator.not_yet_explained([]) == []


def test_explanations_cover_only_gaps_that_have_text():
    table = pd.DataFrame(
        {
            "site_id": ["a", "a", "b"],
            "year": [2022, 2023, 2022],
            "direction": ["model above", "model below", "consistent"],
        }
    )
    notes = pd.DataFrame(
        {
            "site_id": ["a", "a", "b"],
            "year": [2022, 2023, 2022],
            "explanation": ["because", "  ", "not a gap"],
        }
    )
    assert operator.explanations(table, notes) == {("a", 2022): "because"}
    assert operator.explanations(table, None) == {}
