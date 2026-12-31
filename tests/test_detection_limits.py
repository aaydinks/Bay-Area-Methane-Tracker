"""The assumed detection curves beside Carbon Mapper's per-scene figures (decision record
0047). Every scene record here is made up; the model fits are stubbed."""

import json
import re

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from methanewatch.cli import app
from methanewatch.config import PodCurve, load_instruments, load_project
from methanewatch.publish.validation import validation_rows
from methanewatch.validate import detection_limits as dl
from methanewatch.validate import gates, sensitivity

RUN = "fit-20990101T000000Z"
SITES = ["site-a", "site-b", "site-c", "site-d"]


def _scene(scene_id, code, q50, *, platform=None, mode=None, when="2025-03-01T19:00:00Z"):
    """A scene record as the STAC search returns it, with 10% and 90% rates a fixed ratio
    either side of the 50% rate (so its probit width is 0.4)."""
    spread = float(np.exp(0.4 * dl.Z90))
    props = {
        "datetime": when,
        "cm:scene:instrument": code,
        "platform": platform or code,
        "cm:pod": {"0.1": q50 / spread, "0.5": q50, "0.9": q50 * spread},
    }
    if mode:
        props["cm:sensitivity_mode"] = mode
    return {"id": scene_id, "properties": props}


def _curve(q50, w=0.44):
    return PodCurve(q50_kg_hr=q50, w=w, source="test", confirmed=False)


def test_the_figure_is_read_with_the_instrument_its_platform_code_stands_for():
    items = [
        _scene("tan20250301t190000c00s4001", "tan", 300.0, platform="tan-1", mode="standard"),
        _scene("emi20250301t190000p13003", "emi", 1200.0, platform="iss"),
        _scene("av320250301t190000", "av3", 40.0),
        # a platform code the pass list does not know: counted, never given an instrument
        _scene("tan20250302t190000c00s4001", "tan", 5.0, platform="tan-9"),
        {"id": "tan-old", "properties": {"datetime": "2025-03-01T19:00:00Z", "platform": "tan"}},
        {
            "id": "tan-partial",
            "properties": {
                "datetime": "2025-03-01T19:00:00Z",
                "platform": "tan",
                "cm:pod": {"0.5": 100.0},
            },
        },
    ]
    table = dl.limits_table(items)
    assert table["instrument"].tolist()[:3] == ["tanager1", "emit", "aircraft"]
    assert table["instrument"].isna().tolist() == [False, False, False, True]
    assert table["platform"].tolist() == ["tan-1", "iss", "av3", "tan-9"]
    assert list(table["q50_kg_hr"]) == [300.0, 1200.0, 40.0, 5.0]
    assert (
        table["mode"].tolist()[0] == "standard" and table["mode"].isna().tolist()[1:] == [True] * 3
    )
    assert dl.limits_table([]).empty  # a collection with no scene in the window
    # a scene with no instrument joins no pass, even under the id of a usable one
    over = _overpasses([("site-a", "tanager1", ["tan20250302t190000c00s4001"], True)])
    assert dl.pass_limits(over, table).empty


def _pull(raw, name, files):
    pull = raw / "carbonmapper" / name
    pull.mkdir(parents=True)
    for file, items in files.items():
        (pull / file).write_text(json.dumps(items))
    (pull / "manifest.json").write_text("{}")
    return pull


def test_the_newest_pull_wins_and_an_older_version_of_a_scene_does_not_hide_the_figure(tmp_path):
    bare = {"id": "tan-a", "properties": {"datetime": "2025-03-01T19:00:00Z", "platform": "tan"}}
    old = _pull(tmp_path, "carbonmapper-1", {"scenes_v3e.json": [_scene("tan-a", "tan", 300.0)]})
    new = _pull(
        tmp_path,
        "carbonmapper-2",
        # the same scene sits in an older collection with no figure
        {"scenes_v3.json": [bare], "scenes_v3e.json": [_scene("tan-a", "tan", 250.0)]},
    )
    table = dl.scene_limits([old, new])
    assert len(table) == 1 and table["q50_kg_hr"].item() == 250.0
    with pytest.raises(FileNotFoundError, match="mw ingest carbonmapper"):
        dl.scene_limits([])


def _overpasses(rows):
    return pd.DataFrame(
        [
            {
                "overpass_id": f"{site}:{inst}:{i}",
                "site_id": site,
                "instrument": inst,
                "scene_ids": np.array(scenes, dtype=object),
                "usable": usable,
            }
            for i, (site, inst, scenes, usable) in enumerate(rows)
        ]
    )


def test_passes_are_matched_by_scene_id_and_emit_by_the_second_of_acquisition():
    limits = dl.limits_table(
        [
            _scene("tan-a", "tan", 300.0),
            _scene("av3-a", "av3", 60.0),
            _scene("av3-b", "av3", 40.0),
            _scene("emi20250301t190000p13003", "emi", 1200.0, platform="iss"),
        ]
    )
    passes = dl.pass_limits(
        _overpasses(
            [
                ("site-a", "tanager1", ["tan-a"], True),
                ("site-b", "tanager1", ["tan-a"], False),  # not a usable pass
                ("site-a", "aircraft", ["av3-a", "av3-b", "GAO-old"], True),
                ("site-a", "aircraft", ["GAO-old"], True),  # no scene with a figure
                ("site-a", "emit", ["EMIT_L2B_CH4ENH_002_20250301T190000_2506013_003"], True),
                ("site-b", "emit", ["EMIT_L2B_CH4ENH_002_20250301T190012_2506013_004"], True),
                # an aircraft id is never matched on its time alone
                ("site-c", "aircraft", ["GAO20250301t190000p0000"], True),
            ]
        ),
        limits,
    )
    got = passes.set_index("overpass_id")
    assert sorted(got.index) == ["site-a:aircraft:2", "site-a:emit:4", "site-a:tanager1:0"]
    # several scenes: the lowest 50% rate, and a count of the scenes with a figure
    assert got.loc["site-a:aircraft:2", ["q50_kg_hr", "n_scenes"]].tolist() == [40.0, 2]
    assert got.loc["site-a:emit:4", "q50_kg_hr"] == 1200.0
    assert got["w"].to_numpy() == pytest.approx(0.4)


def _many(inst, code, q50s, n_sites=4, prefix=None):
    """Scene records and usable passes: every scene covers ``n_sites`` landfills."""
    prefix = prefix or code
    scenes = [_scene(f"{prefix}-{i}", code, q) for i, q in enumerate(q50s)]
    rows = [(site, inst, [s["id"]], True) for s in scenes for site in SITES[:n_sites]]
    return scenes, rows


def test_the_comparison_gives_the_spread_beside_the_assumed_curve():
    scenes, rows = _many("tanager1", "tan", [100.0, 200.0, 300.0, 400.0, 500.0])
    rows += [("site-a", "tanager1", ["tan-none"], True), ("site-a", "emit", ["x"], True)]
    over = _overpasses(rows)
    passes = dl.pass_limits(over, dl.limits_table(scenes))
    tan, emit = dl.compare(over, passes, {"tanager1": _curve(150.0), "emit": _curve(600.0)})[::-1]
    assert (tan.n_usable, tan.n_with_limit, tan.n_scenes) == (21, 20, 5)
    assert tan.cm_q50_median == 300.0 and tan.ratio_of_medians == pytest.approx(2.0)
    assert (tan.share_above, tan.share_below) == (0.8, 0.2)
    assert tan.assumed_q90 == pytest.approx(150.0 * np.exp(0.44 * dl.Z90))
    assert tan.cm_w_median == pytest.approx(0.4)
    assert (emit.n_usable, emit.n_with_limit, emit.cm_q50_median) == (1, 0, None)


def test_a_group_too_small_to_be_an_aggregate_shows_counts_only():
    # four scenes: a percentile of so few would be one scene's own value
    scenes, rows = _many("aircraft", "av3", [30.0, 40.0, 50.0, 60.0])
    over = _overpasses(rows)
    passes = dl.pass_limits(over, dl.limits_table(scenes))
    (air,) = dl.compare(over, passes, {"aircraft": _curve(28.6)})
    assert (air.n_with_limit, air.n_scenes) == (16, 4)
    assert air.cm_q50_median is None and air.ratio_of_medians is None
    assert "not shown" in dl.comparison_table([air]).iloc[0].tolist()
    # and it keeps its configured curve when the model is refitted
    mapped = dl.mapped_curves({"aircraft": _curve(28.6)}, passes, min_passes=1)
    assert all(curves["aircraft"].q50_kg_hr == 28.6 for curves in mapped.values())


def test_figures_by_imaging_mode_are_given_only_for_modes_with_enough_scenes():
    scenes = [
        _scene(f"tan-{i}", "tan", 100.0 * (i + 1), mode="standard" if i < 5 else "high")
        for i in range(6)
    ]
    rows = [(site, "tanager1", [s["id"]], True) for s in scenes for site in SITES]
    modes = dl.by_mode(dl.pass_limits(_overpasses(rows), dl.limits_table(scenes)))
    high, standard = modes.to_dict("records")
    assert (standard["passes"], standard["scenes"], standard["median"]) == (20, 5, 300.0)
    assert (high["passes"], high["scenes"]) == (4, 1)
    assert all(pd.isna(high[c]) for c in ("median", "p05", "p95"))


def test_the_average_of_equal_curves_is_that_curve_and_unequal_ones_widen_it():
    q50, w = dl.average_curve(np.full(10, 250.0), np.full(10, 0.4))
    assert (q50, w) == (pytest.approx(250.0), pytest.approx(0.4))
    q50, w = dl.average_curve(np.array([100.0] * 5 + [900.0] * 5), np.full(10, 0.4))
    assert q50 == pytest.approx(300.0)  # the geometric middle of two equal groups
    assert w > 0.8


def test_the_three_mappings_and_the_instruments_they_leave_alone():
    scenes, rows = _many("tanager1", "tan", [100.0, 200.0, 300.0, 400.0, 2000.0])
    few, few_rows = _many("emit", "emi", [1000.0] * 5, n_sites=1, prefix="emi2025030119000")
    passes = dl.pass_limits(_overpasses(rows + few_rows), dl.limits_table(scenes + few))
    passes = passes[passes["instrument"] == "tanager1"]  # the EMIT ids here match on nothing
    curves = {"tanager1": _curve(114.0), "emit": _curve(603.0)}
    mapped = dl.mapped_curves(curves, passes)
    assert set(mapped) == set(dl.MAPPINGS)
    median, both, average = (mapped[m]["tanager1"] for m in dl.MAPPINGS)
    assert (median.q50_kg_hr, median.w) == (300.0, 0.44)  # width as configured
    assert (both.q50_kg_hr, both.w) == (300.0, pytest.approx(0.4))
    assert average.w > both.w  # passes that differ make the one curve wider
    assert not median.confirmed  # a curve stays as unconfirmed as the one it replaces
    for m in dl.MAPPINGS:  # too few passes with a figure: the configured curve stays
        assert mapped[m]["emit"] == curves["emit"]
    assert curves["tanager1"].q50_kg_hr == 114.0  # the configured curves are not touched


def _project(tmp_path):
    base = load_project()
    paths = {k: tmp_path / k for k in ("raw", "interim", "processed")}
    return base.model_copy(update={"paths": base.paths.model_copy(update=paths)})


def _estimates(scenario, medians, *, diag_ok=True, status="provisional"):
    med = pd.Series(medians, dtype=float)
    return pd.DataFrame(
        {
            "site_id": SITES[:3],
            "scenario": scenario,
            "diag_ok": diag_ok,
            "status": status,
            "E_t_yr_med": med,
            "E_t_yr_lo": med / 2,
            "E_t_yr_hi": med * 2,
            "n_detections": [0, 3, 5],
            "f_med": [0.2, 0.4, 0.6],
            "qbar_kg_hr_med": med / 10,
        }
    )


FITS = {
    "baseline": _estimates("baseline", [100.0, 400.0, 900.0]),
    "cm-median": _estimates("cm-median", [300.0, 500.0, 1100.0]),
    "cm-median-width": _estimates("cm-median-width", [450.0, 440.0, 1000.0]),  # a and b swap
    "cm-average": _estimates("cm-average", [1.0, 2.0, 3.0], diag_ok=False),
}


def _setup(tmp_path, monkeypatch, seen=None):
    """A pass table, one pull of made-up scenes, a stored fit, and stubbed model fits."""
    scenes, rows = _many("tanager1", "tan", [200.0, 300.0, 400.0, 500.0, 713.25, 950.0])
    extra = [_scene(f"new-{i}", "tan", 50.0, platform="tan-9") for i in range(2)]
    _pull(tmp_path / "raw", "carbonmapper-1", {"scenes_l2b-ch4-mfa-v3e.json": scenes + extra})
    (tmp_path / "interim").mkdir()
    over = _overpasses([*rows, ("site-a", "emit", ["EMIT_x_20250301T190000_y"], True)])
    over.to_parquet(tmp_path / "interim" / "overpasses.parquet")
    runs = tmp_path / "processed" / "runs"
    runs.mkdir(parents=True)
    det = over.loc[over["site_id"].isin(SITES[:3]), ["overpass_id", "site_id", "instrument"]]
    det.assign(detected=False, acquired_utc="2025-03-01T19:00:00Z").to_parquet(
        runs / f"{RUN}-detections.parquet"
    )
    (runs / f"{RUN}.json").write_text(json.dumps({"run_id": RUN, "kind": "real"}))
    est = tmp_path / "processed" / "site_estimates"
    est.mkdir()
    _estimates("baseline", [101.0, 400.0, 900.0]).to_parquet(est / f"{RUN}.parquet")

    def fake_fit(det, name, **kwargs):
        if seen is not None:
            seen[name] = {k: (c.q50_kg_hr, c.w) for k, c in kwargs["curves"].items()}
        return FITS[name]

    monkeypatch.setattr(sensitivity, "fit_once", fake_fit)
    return _project(tmp_path)


def _report(tmp_path, monkeypatch, seen=None, runs=None):
    project = _setup(tmp_path, monkeypatch, seen)
    reports = tmp_path / "reports"
    runs = {"official": RUN} if runs is None else runs
    (path,) = dl.report(project, reports / "validation", runs, allow_unconfirmed=True)
    return reports, path.read_text()


def test_the_report_refits_with_curves_from_carbon_mappers_figures(tmp_path, monkeypatch):
    seen = {}
    _, text = _report(tmp_path, monkeypatch, seen)
    configured = load_instruments().instruments
    tan, emit = configured["tanager1"].pod, configured["emit"].pod
    assert list(seen) == ["baseline", *dl.MAPPINGS]
    assert seen["baseline"] == {
        "emit": (emit.q50_kg_hr, emit.w),
        "tanager1": (tan.q50_kg_hr, tan.w),
    }
    assert seen["cm-median"]["tanager1"] == (450.0, tan.w)  # the median of the 24 passes
    assert seen["cm-median-width"]["tanager1"] == (450.0, pytest.approx(0.4))
    # EMIT has no pass with a figure here, so it keeps its configured curve throughout
    assert all(seen[m]["emit"] == (emit.q50_kg_hr, emit.w) for m in dl.MAPPINGS)
    assert "No pass mark, and nothing is changed by this report." in text
    assert "6 cached Carbon Mapper scenes carry the figure; 2 more under the platform code" in text
    assert "`tan-9`, which the project has not assigned to an instrument, are left out." in text
    assert "**Result:" not in text
    assert f"tanager1 x{450.0 / tan.q50_kg_hr:.2f}" in text
    assert f"the official fit, {RUN}, was fitted to: 19 usable passes at 3 landfills" in text
    assert "of which 18 carry a Carbon Mapper figure" in text
    assert "keeps its configured curve (here: emit)" in text
    assert "stayed the same in 1 of 2 refits; the rank correlation with the baseline" in text
    assert "was at least 0.50.**" in text
    assert "At most 0 landfill(s) moved between an estimate and insufficient data" in text
    assert "Every landfill's median annual total went up in every refit counted." in text
    # the same comparison over the landfills that carry an estimate in the baseline
    assert "| 3                            | 0.50" in text and "x1.10 to x4.50" in text
    assert "within 1.0% of the stored estimates" in text
    manifest = json.loads(text.split("```json\n")[1].split("\n```")[0])
    assert manifest["model_run"] == RUN and manifest["sensitivity"]["order_held"] == 1
    assert manifest["mapped"]["cm-median"]["tanager1"]["q50_kg_hr"] == 450.0
    assert manifest["kept_configured"] == ["emit"]
    assert manifest["comparison"]["scenes_left_out_unmapped_platform"] == {"tan-9": 2}
    assert manifest["among_estimated"]["cm-median"] == {
        "n_sites": 3,
        "rank_correlation": 1.0,
        "same_order": True,
        "ratio_min": pytest.approx(1100 / 900),
        "ratio_max": 3.0,
    }


def test_the_published_comparison_leaves_out_landfills_with_no_estimate():
    base = FITS["baseline"].assign(status=["insufficient_data", "provisional", "provisional"])
    table = pd.concat([base, FITS["cm-median"], FITS["cm-median-width"]], ignore_index=True)
    got = dl.among_estimated(table)
    # site-a has no published figure, so its swap with site-b does not count
    assert got["cm-median-width"]["n_sites"] == 2 and got["cm-median-width"]["same_order"]
    assert got["cm-median-width"]["ratio_max"] == pytest.approx(1000 / 900)
    none = dl.among_estimated(
        pd.concat([base.assign(status="insufficient_data"), FITS["cm-median"]])
    )
    assert none["cm-median"]["n_sites"] == 0 and none["cm-median"]["ratio_max"] is None
    assert dl._estimated_cells(none["cm-median"]) == {"landfills with an estimate": "0"}


def test_rows_per_pass_and_per_landfill_stay_out_of_the_public_folder(tmp_path, monkeypatch):
    reports, text = _report(tmp_path, monkeypatch)
    assert [p.suffix for p in (reports / "validation" / "detection-limits").iterdir()] == [".md"]
    rows = tmp_path / "processed" / "validation" / "detection-limits"
    per_pass, per_site = sorted(rows.glob("*.csv"), key=lambda p: "passes" not in p.name)
    assert len(pd.read_csv(per_pass)) == 24
    assert set(pd.read_csv(per_site)["site_id"]) == set(SITES[:3])
    assert not any(site in text for site in SITES)
    assert "713.25" not in text  # one scene's own value
    assert "tan-4" not in text  # nor a scene id
    # no landfill's own estimate; ids are taken out first, since a report made at 01:19:00
    # carries "011900" in its own name
    body = re.sub(r"\d{8}T\d{6}Z", "", text.split("## Run manifest")[0])
    assert "900" not in body


def test_the_website_row_is_a_report_with_no_pass_mark(tmp_path, monkeypatch):
    reports, _ = _report(tmp_path, monkeypatch)
    (row,) = validation_rows(reports, current_runs=(RUN,))
    assert (row["gate"], row["result"], row["superseded"]) == ("detection-limits", "dry-run", False)
    tan = load_instruments().instruments["tanager1"].pod
    assert row["metrics"] == {
        "carbon_mapper_median_over_assumed": {"Tanager-1": round(450.0 / tan.q50_kg_hr, 2)},
        "refits": 2,
        "same_order": 1,
        "largest_change_factor": 4.5,
        "to_or_from_insufficient_data": 0,
        "lowest_rank_correlation": 0.5,
        "largest_change_factor_with_detection": 1.25,
    }
    assert row["note"].startswith("Report only, no pass mark, and nothing is changed by it.")
    assert f"The passes of model run {RUN} are then refitted" in row["note"]
    assert "1 refit(s) failed the sampler checks and are not counted." in row["note"]
    assert "The assumed limits stay in use and stay unconfirmed." in row["note"]
    (old,) = validation_rows(reports, current_runs=("fit-other",))
    assert old["superseded"]


def test_with_no_model_run_the_report_holds_the_comparison_alone(tmp_path, monkeypatch):
    seen = {}
    reports, text = _report(tmp_path, monkeypatch, seen, runs={})
    assert not seen  # nothing was fitted
    assert "No model run was refitted for this report" in text
    assert "## Per instrument" in text and "| tanager1" in text
    (row,) = validation_rows(reports)
    assert list(row["metrics"]) == ["carbon_mapper_median_over_assumed"]
    assert "refitted" not in row["note"]


def test_missing_inputs_are_named(tmp_path, monkeypatch):
    project = _project(tmp_path)
    with pytest.raises(FileNotFoundError, match="mw coverage build"):
        dl.report(project, tmp_path / "reports", {})
    project = _setup(tmp_path, monkeypatch)
    with pytest.raises(FileNotFoundError, match="no such model run"):
        dl.report(project, tmp_path / "reports", {"named": "fit-missing"})


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ({}, {"official": "the-official-fit", "screening": "the-screening-fit"}),
        ({"run_id": "fit-x"}, {"named": "fit-x"}),
        ({"refit": False}, {}),
    ],
)
def test_the_command_refits_both_named_fits_unless_told_otherwise(
    tmp_path, monkeypatch, args, expected
):
    base = _project(tmp_path)
    named = {"official_model_run": "the-official-fit", "screening_model_run": "the-screening-fit"}
    project = base.model_copy(update={"publish": base.publish.model_copy(update=named)})
    seen = {}

    def fake_report(project, out_root, run_ids, **kwargs):
        seen["run_ids"] = run_ids
        return []

    monkeypatch.setattr(gates, "_out_root", lambda: (project, tmp_path))
    monkeypatch.setattr(dl, "report", fake_report)
    assert gates.detection_limits(**args)
    assert seen["run_ids"] == expected


def test_the_command_exits_2_when_an_input_is_missing(monkeypatch):
    def missing(*a, **k):
        raise FileNotFoundError("no Carbon Mapper pull yet; run `mw ingest carbonmapper`")

    monkeypatch.setattr(gates, "detection_limits", missing)
    assert CliRunner().invoke(app, ["validate", "detection-limits"]).exit_code == 2
    assert CliRunner().invoke(app, ["validate", "detection-limits", "--help"]).exit_code == 0
