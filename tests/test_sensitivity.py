"""Sensitivity runs: a model run's passes refitted with an assumed input changed (decision
record 0041). The fits themselves are stubbed; the real ones are slow."""

import json
import re

import pandas as pd
import pytest
from typer.testing import CliRunner

from methanewatch.cli import app
from methanewatch.config import PodCurve, load_project
from methanewatch.publish.validation import validation_rows
from methanewatch.validate import gate4, gates, sensitivity

RUN = "fit-20990101T000000Z"
SITES = ["site-a", "site-b", "site-c"]


def _estimates(scenario, medians, *, diag_ok=True, status="provisional"):
    """Rows as ``sensitivity.run`` returns them; every interval is median / 2 to median x 2."""
    med = pd.Series(medians, dtype=float)
    return pd.DataFrame(
        {
            "site_id": SITES,
            "scenario": scenario,
            "diag_ok": diag_ok,
            "status": status,
            "E_t_yr_med": med,
            "E_t_yr_lo": med / 2,
            "E_t_yr_hi": med * 2,
            "n_detections": [0, 3, 5],  # site-a has none
            "f_med": [0.2, 0.4, 0.6],
            "qbar_kg_hr_med": med / 10,
        }
    )


def _table():
    return pd.concat(
        [
            _estimates("baseline", [100.0, 400.0, 900.0]),
            _estimates("q50-half", [80.0, 300.0, 600.0]),  # same order, all inside
            _estimates("q50-double", [500.0, 450.0, 1000.0]),  # a and b swap; a leaves its range
            _estimates("release-070", [1.0, 2.0, 3.0], diag_ok=False, status="insufficient_data"),
        ],
        ignore_index=True,
    )


def test_a_scenario_changes_one_input_and_leaves_the_other_alone():
    curves = {
        "emit": PodCurve(q50_kg_hr=600.0, w=0.44, source="test", confirmed=True),
        "aircraft": PodCurve(q50_kg_hr=30.0, w=0.35, source="test", confirmed=True),
    }
    release = {"emit": 1.0, "aircraft": 0.9}
    by_name = {s.name: s for s in sensitivity.SCENARIOS}

    c, r = sensitivity.scenario_inputs(curves, release, by_name["baseline"])
    assert c == curves and r == release

    c, r = sensitivity.scenario_inputs(curves, release, by_name["q50-double"])
    assert {k: v.q50_kg_hr for k, v in c.items()} == {"emit": 1200.0, "aircraft": 60.0}
    assert {k: v.w for k, v in c.items()} == {"emit": 0.44, "aircraft": 0.35}
    assert r == release
    assert curves["emit"].q50_kg_hr == 600.0  # the configured curve is not touched

    c, r = sensitivity.scenario_inputs(curves, release, by_name["release-070"])
    assert c == curves and r == {"emit": 0.7, "aircraft": 0.7}


def test_the_scenarios_are_the_plans():
    by_name = {s.name: s for s in sensitivity.SCENARIOS}
    assert sorted(s.q50_factor for s in sensitivity.SCENARIOS if s.q50_factor != 1) == [0.5, 2.0]
    assert sorted(s.release for s in sensitivity.SCENARIOS if s.release) == [0.7, 0.85]
    assert by_name["baseline"].q50_factor == 1 and by_name["baseline"].release is None


def test_each_scenario_is_compared_with_the_baseline():
    res = sensitivity.evaluate(_table())
    by_name = {s.scenario: s for s in res.scenarios}
    assert res.baseline_ok and res.n_sites == 3

    half = by_name["q50-half"]
    assert half.same_order and half.same_top and half.rank_correlation == pytest.approx(1.0)
    assert half.inside_baseline_range == 3 and half.status_changes == 0
    assert half.ratio_min["E_t_yr"] == pytest.approx(600 / 900)
    assert half.ratio_max["E_t_yr"] == pytest.approx(0.8)
    assert half.ratio_min["f"] == pytest.approx(1.0)

    double = by_name["q50-double"]
    assert not double.same_order and double.same_top
    assert double.rank_correlation == pytest.approx(0.5)
    assert double.inside_baseline_range == 2  # site-a moved from 100 to 500, above 200
    assert double.ratio_max["E_t_yr"] == pytest.approx(5.0)
    # site-a, with no detection, moved most; the two with detections moved far less
    assert double.largest_change_undetected == pytest.approx(5.0)
    assert double.largest_change_detected == pytest.approx(450 / 400)
    assert half.largest_change_detected == pytest.approx(1.5)
    assert res.largest_change_detected == pytest.approx(1.5)
    assert res.lowest_rank_correlation == pytest.approx(0.5)


def test_without_detection_counts_the_split_is_left_out():
    res = sensitivity.evaluate(_table().drop(columns="n_detections"))
    assert res.largest_change_detected is None and res.largest_change_undetected is None
    assert res.largest_change == pytest.approx(5.0)


def test_with_a_detection_everywhere_there_is_no_second_group():
    res = sensitivity.evaluate(_table().assign(n_detections=2))
    assert res.largest_change_undetected is None
    assert res.largest_change_detected == pytest.approx(5.0)


def test_a_scenario_that_failed_the_sampler_checks_is_listed_but_not_counted():
    res = sensitivity.evaluate(_table())
    failed = next(s for s in res.scenarios if s.scenario == "release-070")
    assert not failed.diag_ok and failed.status_changes == 3
    assert [s.scenario for s in res.usable] == ["q50-half", "q50-double"]
    assert res.order_held == 1
    assert res.largest_change == pytest.approx(5.0)  # not the failed fit's factor of 300
    assert res.manifest()["n_scenarios"] == 3 and res.manifest()["n_usable"] == 2


def test_a_drop_counts_as_much_as_a_rise():
    table = pd.concat(
        [
            _estimates("baseline", [100.0, 400.0, 900.0]),
            _estimates("q50-half", [10.0, 400.0, 900.0]),
        ]
    )
    assert sensitivity.evaluate(table).largest_change == pytest.approx(10.0)


def test_there_must_be_a_baseline():
    with pytest.raises(ValueError, match="baseline"):
        sensitivity.evaluate(_estimates("q50-half", [1.0, 2.0, 3.0]))


def _project(tmp_path):
    base = load_project()
    return base.model_copy(
        update={
            "paths": base.paths.model_copy(
                update={"processed": tmp_path / "processed", "interim": tmp_path / "interim"}
            )
        }
    )


def _fit(tmp_path, *, covariates=None):
    runs = tmp_path / "processed" / "runs"
    runs.mkdir(parents=True)
    rows = [
        {"overpass_id": f"o{i}", "site_id": site, "instrument": inst, "detected": i % 2 == 0}
        for i, (site, inst) in enumerate(
            [("site-a", "aircraft"), ("site-b", "emit"), ("site-c", "emit"), ("site-c", "aircraft")]
        )
    ]
    pd.DataFrame(rows).assign(acquired_utc="2024-05-01T19:00:00Z").to_parquet(
        runs / f"{RUN}-detections.parquet"
    )
    (runs / f"{RUN}.json").write_text(
        json.dumps({"run_id": RUN, "kind": "real", "covariates": covariates})
    )
    est = tmp_path / "processed" / "site_estimates"
    est.mkdir()
    _estimates("baseline", [101.0, 400.0, 900.0]).to_parquet(est / f"{RUN}.parquet")


def _stub_fits(monkeypatch, seen):
    def fake_run(det, **kwargs):
        seen["sites"] = sorted(det["site_id"].unique())
        seen["curves"] = sorted(kwargs["curves"])
        seen["scenarios"] = [s.name for s in kwargs["scenarios"]]
        return _table()

    monkeypatch.setattr(sensitivity, "run", fake_run)


def _report(tmp_path, monkeypatch, seen=None):
    _fit(tmp_path)
    _stub_fits(monkeypatch, {} if seen is None else seen)
    reports = tmp_path / "reports"
    gate4.sensitivity_report(
        _project(tmp_path), reports / "validation", RUN, allow_unconfirmed=True
    )
    (report,) = (reports / "validation" / "sensitivity").glob("*.md")
    return reports, report.read_text()


def test_the_report_refits_the_runs_own_passes_and_gives_overall_figures(tmp_path, monkeypatch):
    seen = {}
    _, text = _report(tmp_path, monkeypatch, seen)
    assert seen["sites"] == SITES and seen["curves"] == ["aircraft", "emit"]
    assert seen["scenarios"][0] == "baseline" and len(seen["scenarios"]) == 5
    assert f"model run {RUN} was fitted to: 4 usable passes at 3 landfills" in text
    assert "No pass mark." in text and "**Result:" not in text
    assert "stayed the same in 1 of 2 scenarios; the rank correlation with the baseline" in text
    assert "was at least 0.50.**" in text
    assert "was a factor of 5.00; among landfills with at least one detection it was 1.50." in text
    assert "| x1.12" in text and "| x5.00" in text  # the doubled limit, with and without
    assert "| detection limit doubled (q50 x 2)" in text
    assert "x1.11 to x5.00" in text  # annual total under the doubled limit
    assert "within 1.0% of the stored estimates" in text  # 100 refitted against 101 stored
    manifest = json.loads(text.split("```json\n")[1].split("\n```")[0])
    assert manifest["model_run"] == RUN and manifest["sensitivity"]["order_held"] == 1


def test_the_figures_for_each_landfill_stay_out_of_the_public_folder(tmp_path, monkeypatch):
    reports, text = _report(tmp_path, monkeypatch)
    assert not list((reports / "validation" / "sensitivity").glob("*.csv"))
    (rows,) = (tmp_path / "processed" / "validation" / "sensitivity").glob("*.csv")
    assert set(pd.read_csv(rows)["site_id"]) == set(SITES)
    assert not any(site in text for site in SITES)
    # no landfill's own estimate; ids are taken out first, since a report made at 01:19:00
    # carries "011900" in its own name
    body = re.sub(r"\d{8}T\d{6}Z", "", text.split("## Run manifest")[0])
    assert "900" not in body


def test_the_website_row_is_a_report_with_no_pass_mark(tmp_path, monkeypatch):
    reports, _ = _report(tmp_path, monkeypatch)
    (row,) = validation_rows(reports)
    assert row["gate"] == "sensitivity" and row["result"] == "dry-run"
    assert row["metrics"] == {
        "scenarios": 2,
        "same_order": 1,
        "largest_change_factor": 5.0,
        "lowest_rank_correlation": 0.5,
        "largest_change_factor_with_detection": 1.5,
    }
    assert "The second factor is for landfills where at least one pass detected" in row["note"]
    assert row["note"].startswith(f"Report only, no pass mark. The passes of model run {RUN} are")
    assert "1 scenario(s) failed the sampler checks and are not counted." in row["note"]
    assert row["note"].endswith("Provisional: detection curves not yet confirmed.")


def test_a_run_that_cannot_be_refitted_is_refused(tmp_path, monkeypatch):
    _fit(tmp_path, covariates={"names": ["north_valley"]})
    _stub_fits(monkeypatch, {})
    project, out = _project(tmp_path), tmp_path / "reports" / "validation"
    # a run with site covariates needs the site table to rebuild them (test_region_fit_checks)
    with pytest.raises(FileNotFoundError, match="mw features build"):
        gate4.sensitivity_report(project, out, RUN, allow_unconfirmed=True)
    with pytest.raises(FileNotFoundError, match="no such model run"):
        gate4.sensitivity_report(project, out, "fit-missing")


@pytest.mark.parametrize(("asked", "expected"), [(None, "the-official-fit"), ("fit-x", "fit-x")])
def test_the_command_checks_the_official_fit_unless_told_otherwise(
    tmp_path, monkeypatch, asked, expected
):
    base = _project(tmp_path)
    project = base.model_copy(
        update={
            "publish": base.publish.model_copy(update={"official_model_run": "the-official-fit"})
        }
    )
    seen = {}

    def fake_report(project, out_root, run_id, **kwargs):
        seen["run_id"] = run_id

    monkeypatch.setattr(gates, "_out_root", lambda: (project, tmp_path / "reports"))
    monkeypatch.setattr(gate4, "sensitivity_report", fake_report)
    assert gates.sensitivity(asked)
    assert seen["run_id"] == expected


def test_the_command_is_listed():
    # exit code only: the help text is styled, which splits option names in CI
    assert CliRunner().invoke(app, ["validate", "sensitivity", "--help"]).exit_code == 0
    assert CliRunner().invoke(app, ["validate", "no-such-check", "--help"]).exit_code != 0
