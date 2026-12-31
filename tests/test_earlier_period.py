"""The earlier period's own fit (ADR 0060): its passes, its walls and its review-only rows.

Every pass, plume and rate here is made up.
"""

import json
import math

import geopandas as gpd
import numpy as np
import pandas as pd
import pandera.errors
import pytest
from shapely.geometry import box
from typer.testing import CliRunner

from methanewatch import config, schemas
from methanewatch.cli import app
from methanewatch.config import load_data_terms, load_instruments, load_model
from methanewatch.ingest import carbonmapper_history as hist
from methanewatch.ingest import pipeline
from methanewatch.model import periods, run, simulate
from methanewatch.model.pod import pod
from methanewatch.publish import earlier as rows
from methanewatch.publish import snapshot as snap
from methanewatch.publish.validation import validation_rows
from methanewatch.validate import earlier as check
from methanewatch.validate import gate4
from tests.test_carbonmapper_history import UTM, WIDE, _project, _pull, _some_plumes
from tests.test_publish_snapshot import _write_inputs
from tests.test_searched import _project as _fit_project
from tests.test_searched import _stub_sampling
from tests.test_site_metrics import _build

NG, GAO = hist.PLATFORMS["ang"], hist.PLATFORMS["gao"]


# --- the detection curves ------------------------------------------------------------------


def _conrad(p, height_m, wind=3.0):
    """Rate seen with probability ``p``: Conrad et al. 2023, Table 2, AVIRIS-NG, partial
    detections excluded, turned round to give the rate."""
    a = math.sqrt((1 - p) ** (-2 / 3) - 1)
    return (a * (height_m / 1000) ** 1.91 * math.exp(0.239 * wind) / 0.0311) ** (1 / 1.99)


def test_the_curves_follow_from_the_published_figures_they_cite():
    inst = load_instruments().instruments
    # the function gives the paper's own rounded figures back at 3000 m and 8000 m
    assert [round(_conrad(p, h)) for h in (3000, 8000) for p in (0.5, 0.9)] == [21, 33, 53, 84]

    low = inst["aviris_ng"].pod
    assert (low.q50_kg_hr, low.w) == (21, round(math.log(33 / 21) / 1.2816, 3))
    high = inst["aviris_ng_high"].pod
    assert high.q50_kg_hr == round(_conrad(0.5, 5100))
    assert high.w == round(math.log(_conrad(0.9, 5100) / _conrad(0.5, 5100)) / 1.2816, 3)
    gao = inst["gao_early"].pod
    q90 = 45 * (4.5 / 3) ** (1.91 / 1.99)
    assert gao.q50_kg_hr == round(q90 / math.exp(0.353 * 1.2816)) and gao.w == low.w
    assert pod(66.4, gao.q50_kg_hr, gao.w) == pytest.approx(0.90, abs=0.01)


def test_every_earlier_instrument_is_unconfirmed_and_searched_by_the_older_list_alone():
    inst = load_instruments()
    assert inst.of_period("earlier") == schemas.EARLIER_INSTRUMENTS
    assert inst.of_period("current") == schemas.INSTRUMENTS
    for name in schemas.EARLIER_INSTRUMENTS:
        i = inst.instruments[name]
        assert not (i.pod.confirmed or i.meas_sigma_log.confirmed or i.release_prob.confirmed)
        assert i.plume_sources == [periods.EARLIER_SOURCE] == [hist.SOURCE]
    assert periods.EARLIER.folder == hist.INTERIM


# --- the passes ----------------------------------------------------------------------------


def test_the_flying_height_picks_the_curve():
    scenes = pd.DataFrame({"platform": [NG, NG, NG, GAO, GAO], "gsd_m": [1.9, 3.8, 5.1, 3.5, 4.5]})
    assert hist.instrument_keys(scenes).tolist() == [
        "aviris_ng",
        "aviris_ng",
        "aviris_ng_high",
        "gao_early",
        "gao_early",
    ]
    with pytest.raises(ValueError, match="no pixel size"):
        hist.instrument_keys(scenes.assign(gsd_m=[None, 3.0, 3.0, 3.0, 3.0]))


def _older(plumes):
    """Passes and detections for one landfill, two scenes on one day and one on another."""
    when = pd.to_datetime(
        ["2017-06-18T18:00Z", "2017-06-18T18:20Z", "2018-09-20T18:00Z"], utc=True, format="ISO8601"
    )
    scenes = gpd.GeoDataFrame(
        {"scene_id": ["l1", "l2", "l3"], "acquired_utc": when, "platform": NG, "gsd_m": 3.0},
        geometry=[box(*WIDE)] * 3,
        crs=UTM,
    )
    sites = gpd.GeoDataFrame(
        {"site_id": ["a"]}, geometry=[box(590000, 4146000, 591000, 4147000)], crs=UTM
    )
    pl = pd.DataFrame(plumes, columns=["plume_id", "flight_line", "attribution", "q", "s"])
    time = dict(zip(scenes["scene_id"], when, strict=True))
    pl = pl.assign(site_id="a", acquired_utc=pl["flight_line"].map(time).fillna(when[0]))
    rates = pl[["plume_id", "q", "s"]].rename(columns={"q": "q_kg_hr", "s": "q_sigma_kg_hr"})
    project = config.load_project()
    return hist.earlier_passes(
        scenes, sites, pl.drop(columns=["q", "s"]), rates, project.coverage, UTM
    )


def test_a_pass_total_follows_the_current_rule():
    overpasses, det, counts = _older(
        [
            ("l1-A", "l1", "inside", 100.0, 30.0),
            ("l1-B", "l1", "buffer", 200.0, 40.0),  # same scene: added
            ("l2-A", "l2", "inside", 500.0, 50.0),  # another scene that day: averaged
            ("l1-C", "l1", "ambiguous", 900.0, 90.0),  # never assigned
            ("lx-A", "lx", "inside", 700.0, 70.0),  # its flight line is not in the scene list
        ]
    )
    assert len(overpasses) == len(det) == 2
    first, second = det.sort_values("acquired_utc").itertuples()
    assert first.overpass_id == "a:aviris_ng:2017-06-18"
    assert first.detected and first.q_obs_kg_hr == pytest.approx((300 + 500) / 2)
    assert not second.detected and second.n_unrated == 0
    assert (counts["fit_passes"], counts["fit_detections"]) == (2, 1)


def test_a_pass_whose_plumes_have_no_rate_is_a_detection_with_no_rate():
    _, det, counts = _older(
        [
            ("l1-A", "l1", "inside", 100.0, 30.0),
            ("l1-B", "l1", "inside", np.nan, np.nan),
            ("l3-A", "l3", "inside", np.nan, np.nan),
        ]
    )
    first, second = det.sort_values("acquired_utc").itertuples()
    assert first.detected and first.q_obs_kg_hr == 100 and first.n_unrated == 1
    assert second.detected and np.isnan(second.q_obs_kg_hr) and second.n_unrated == 1
    assert counts["fit_passes_whose_only_plumes_have_no_rate"] == 1


def test_the_step_writes_the_passes_of_its_own_period(tmp_path, monkeypatch):
    project, interim = _project(tmp_path)
    _pull(tmp_path, monkeypatch, _some_plumes())
    counts = pipeline.write_carbonmapper_history(project)
    det = pd.read_parquet(interim / "carbonmapper_history" / "detections.parquet")
    # the same landfill-days as the yearly count of days flown over
    assert len(det) == counts["fit_passes"] == counts["site_days_flown"] == 4
    assert set(det["instrument"]) == {"aviris_ng", "gao_early"}
    # both plumes in landfill a on one flight line, at the placeholder rate of 1.0 each
    assert det.loc[det["detected"], "q_obs_kg_hr"].tolist() == [2.0]
    schemas.earlier_detections.validate(det)
    for schema in (schemas.detections, schemas.earlier_detections):
        other = "aviris_ng" if schema is schemas.detections else "aircraft"
        with pytest.raises(pandera.errors.SchemaError):
            schema.validate(det.assign(instrument=other))


# --- the fit -------------------------------------------------------------------------------


def _earlier_detections(n=10):
    t = pd.date_range("2017-06-01", periods=n, freq="180D", tz="UTC").as_unit("ns")
    seen = np.arange(n) % 2 == 0
    out = pd.DataFrame(
        {
            "overpass_id": [f"s:aviris_ng:{d:%Y-%m-%d}" for d in t],
            "site_id": "s",
            "instrument": "aviris_ng",
            "acquired_utc": t,
            "detected": seen,
            "q_obs_kg_hr": np.where(seen, 300.0, np.nan),
            "q_sigma_log": np.where(seen, 0.3, np.nan),
            "n_unrated": 0,
        }
    )
    return schemas.earlier_detections.validate(out)


def _earlier_inputs(tmp_path, det=None, plumes=True):
    folder = tmp_path / "interim" / "carbonmapper_history"
    folder.mkdir(parents=True)
    (det if det is not None else _earlier_detections()).to_parquet(folder / "detections.parquet")
    if plumes:
        pd.DataFrame({"plume_id": ["x"]}).to_parquet(folder / "plumes.parquet")


def _fit(tmp_path, period=periods.EARLIER):
    return run.fit_real(
        _fit_project(tmp_path),
        load_model(),
        load_instruments(),
        allow_unconfirmed=True,
        period=period,
    )


def test_an_earlier_fit_reads_only_its_own_tables_and_says_so(tmp_path, monkeypatch):
    _earlier_inputs(tmp_path)
    _stub_sampling(monkeypatch, {})
    run_id = _fit(tmp_path)
    processed = tmp_path / "processed"
    manifest = json.loads((processed / "runs" / f"{run_id}.json").read_text())
    assert manifest["period"] == "earlier" and manifest["period_label"] == "2017 to 2021"
    assert manifest["plume_tables"] == {"carbonmapper-history": 1}
    est = pd.read_parquet(processed / "site_estimates" / f"{run_id}.parquet")
    assert est["period"].tolist() == ["2017 to 2021"]
    # the current period has no table here, and the earlier one does not stand in for it
    with pytest.raises(FileNotFoundError, match="mw coverage build"):
        _fit(tmp_path, periods.CURRENT)


def test_an_earlier_fit_needs_the_older_plume_list(tmp_path, monkeypatch):
    _earlier_inputs(tmp_path, plumes=False)
    # the current period's Carbon Mapper table is not a search of the older scenes
    (tmp_path / "interim" / "plumes").mkdir()
    pd.DataFrame({"plume_id": ["y"]}).to_parquet(
        tmp_path / "interim" / "plumes" / "carbonmapper.parquet"
    )
    _stub_sampling(monkeypatch, {})
    with pytest.raises(run.ConfigNotReadyError, match="searched for plumes"):
        _fit(tmp_path)


def test_neither_period_takes_the_others_instruments(tmp_path, monkeypatch):
    det = _earlier_detections()
    _earlier_inputs(tmp_path, det.assign(instrument="aircraft"))
    det.to_parquet(tmp_path / "interim" / "detections.parquet")
    _stub_sampling(monkeypatch, {})
    with pytest.raises(run.ConfigNotReadyError, match="not instruments of the earlier period"):
        _fit(tmp_path)
    with pytest.raises(run.ConfigNotReadyError, match="not instruments of the current period"):
        _fit(tmp_path, periods.CURRENT)


def test_a_run_with_no_period_is_of_the_current_one():
    assert periods.of_run({}) == periods.CURRENT
    assert periods.of_run({"period": "earlier"}) == periods.EARLIER
    with pytest.raises(ValueError, match="no period named"):
        periods.get("later")
    result = CliRunner().invoke(app, ["model", "fit", "--allow-unconfirmed", "--period", "later"])
    assert result.exit_code == 2


# --- the walls -----------------------------------------------------------------------------


def test_an_earlier_fit_can_never_be_a_landfills_estimate(tmp_path):
    _write_inputs(tmp_path)
    path = tmp_path / "processed" / "runs" / "model-1.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"period": "earlier"}))
    with pytest.raises(snap.WrongPeriodError, match="earlier period"):
        _build(tmp_path)


def test_checks_against_the_current_tables_refuse_an_earlier_fit(tmp_path):
    runs = tmp_path / "processed" / "runs"
    runs.mkdir(parents=True)
    (runs / "fit-e.json").write_text(json.dumps({"period": "earlier"}))
    _earlier_detections().to_parquet(runs / "fit-e-detections.parquet")
    project = _fit_project(tmp_path)
    with pytest.raises(run.ConfigNotReadyError, match="for the current one"):
        gate4._fit_passes(project, "fit-e")
    with pytest.raises(run.ConfigNotReadyError, match="for the current one"):
        gate4.operator_report(project, tmp_path / "out", "fit-e")
    assert len(gate4._fit_passes(project, "fit-e", any_period=True)[0]) == 10


def test_a_report_on_the_earlier_fit_never_reaches_the_method_checks(tmp_path):
    folder = tmp_path / "reports" / "validation" / "reproduce"
    folder.mkdir(parents=True)
    for name, period in (("reproduce-1", "current"), ("reproduce-2", "earlier")):
        manifest = {"model_run": f"fit-{period}", "period": period, "reproduce": {"passed": True}}
        title = f"# Repeat check ({name}, model run fit-{period})"
        (folder / f"{name}.md").write_text(
            f"{title}\n\n```json\n{json.dumps(manifest, indent=2)}\n```\n"
        )
    got = validation_rows(tmp_path / "reports", current_runs=("fit-current",))
    assert [r["run_id"] for r in got] == ["reproduce-1"]


# --- the rows for the page -----------------------------------------------------------------


def _estimates():
    return pd.DataFrame(
        {
            "site_id": ["newby-island", "sonoma-central"],
            "period": "2017 to 2022",
            "run_id": "fit-e",
            "n_usable_overpasses": [12, 4],
            "n_detections": [5, 0],
            "f_med": [0.9, 0.1],
            "f_lo": [0.7, 0.01],
            "f_hi": [0.98, 0.4],
            "qbar_kg_hr_med": [1000.0, 300.0],
            "qbar_kg_hr_lo": [700.0, 90.0],
            "qbar_kg_hr_hi": [1500.0, 1500.0],
            "E_t_yr_med": [8000.0, 200.0],
            "E_t_yr_lo": [5000.0, 5.0],
            "E_t_yr_hi": [12000.0, 2000.0],
            "status": ["provisional", "insufficient_data"],
            "rhat_max": 1.0,
            "ess_bulk_min": 900.0,
            "divergences": 0,
        }
    )


def _earlier_run(tmp_path, **manifest):
    processed = tmp_path / "processed"
    for d in ("runs", "site_estimates"):
        (processed / d).mkdir(parents=True, exist_ok=True)
    _estimates().to_parquet(processed / "site_estimates" / "fit-e.parquet")
    _earlier_detections().to_parquet(processed / "runs" / "fit-e-detections.parquet")
    (processed / "runs" / "fit-e.json").write_text(
        json.dumps({"kind": "real", "period": "earlier", "instruments": ["aviris_ng"]} | manifest)
    )
    return _fit_project(tmp_path)


def test_the_rows_give_the_range_or_the_reason_and_stay_in_review(tmp_path):
    _write_inputs(tmp_path)
    before = _build(tmp_path)
    _earlier_inputs(tmp_path)
    counts = rows.write(_earlier_run(tmp_path), "fit-e")
    assert (counts["sites"], counts["with_an_estimate"], counts["rows"]) == (2, 1, 8)

    after = _build(tmp_path)
    got = after.tables["site_metrics"]
    assert got["restricted"].all() and not got["display_only"].any()
    assert not got["confirmed"].any()
    cell = {(r.site_id, r.metric_id): (r.value, r.value_text) for r in got.itertuples()}
    assert cell["newby-island", rows.TOTAL] == (8000.0, "5,000 to 12,000")
    assert cell["newby-island", rows.SHARE] == (90.0, "70 to 98")
    value, reason = cell["sonoma-central", rows.TOTAL]
    assert np.isnan(value) and reason.startswith("insufficient data: too few usable passes (4;")
    assert ("sonoma-central", rows.SHARE) not in cell
    assert cell["sonoma-central", rows.PASSES][0] == 4
    # nothing else in the copy moves: no estimate, no run
    pd.testing.assert_frame_equal(after.tables["site_estimates"], before.tables["site_estimates"])
    assert after.runs == before.runs


def test_the_rows_stop_when_the_run_is_not_the_right_one(tmp_path):
    _earlier_inputs(tmp_path)
    project = _earlier_run(tmp_path, period="current")
    with pytest.raises(rows.EarlierRunError, match="not a real fit of the earlier period"):
        rows.write(project, "fit-e")
    project = _earlier_run(tmp_path)
    _earlier_detections(9).to_parquet(periods.EARLIER.detections(tmp_path / "interim"))
    with pytest.raises(rows.EarlierRunError, match="1 pass removed"):
        rows.write(project, "fit-e")
    unnamed = project.publish.model_copy(update={"earlier_model_run": None})
    with pytest.raises(rows.EarlierRunError, match="no fit is named"):
        rows.write(project.model_copy(update={"publish": unnamed}))


def test_the_catalogue_describes_the_rows_as_they_are_written():
    measures = config.load_metrics().measures
    for metric_id, unit in rows.UNITS.items():
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == (unit, "observed", hist.SOURCE)
        assert "earlier period" in entry.label
    assert load_data_terms().sources[hist.SOURCE].restricted


# --- the report ----------------------------------------------------------------------------


@pytest.mark.parametrize("since_0064", [True, False], ids=["current-rule", "older-fit"])
def test_the_report_gives_overall_figures_and_names_no_landfill(tmp_path, monkeypatch, since_0064):
    project = _earlier_run(
        tmp_path,
        diagnostics={"ok": True, "rhat_max": 1.0, "ess_bulk_min": 900.0, "divergences": 0},
    )
    a = _earlier_detections(12).assign(site_id="newby-island")
    b = _earlier_detections(4).assign(site_id="sonoma-central")
    b = b.assign(
        detected=[since_0064, False, False, False],
        q_obs_kg_hr=np.nan,
        q_sigma_log=np.nan,
        n_unrated=[1, 0, 0, 0],
    )
    det = pd.concat([a, b.assign(overpass_id=b["overpass_id"] + "b")], ignore_index=True)
    det.to_parquet(tmp_path / "processed" / "runs" / "fit-e-detections.parquet")
    kept = {}

    def refit(d, name, **kwargs):
        kept["n"] = len(d)
        return _estimates().assign(E_t_yr_med=[8800.0, 200.0], scenario=name, diag_ok=True)

    monkeypatch.setattr(check.sensitivity, "fit_once", refit)
    path = check.report(project, tmp_path / "out", "fit-e", allow_unconfirmed=True)
    assert kept["n"] == 15  # the one pass whose plume has no rate is left out
    text = path.read_text()
    assert "**1 of 2 landfills end with an estimate; 1 are marked" in text
    assert "Passes for each landfill: 4 to 12" in text
    assert "x1.10 to x1.10" in text
    assert (
        "On 1 passes at 1 landfills" in text and ", 6 of them with a plume that has a rate" in text
    )
    assert ("counts as a detection of unknown size" in text) == since_0064
    assert ("as one that saw nothing" in text) != since_0064
    for private in ("newby", "sonoma", "8000", "8,000", "12000", "12,000"):
        assert private not in text.lower()
    written = tmp_path / "processed" / "validation" / "earlier-period"
    assert len(pd.read_csv(next(written.glob("*.csv")))) == 2


@pytest.mark.slow
def test_simulated_older_passes_are_recovered_by_their_own_fit(tmp_path):
    """SYNTHETIC landfills seen on the earlier period's own few passes: the ranges cover the
    truth about as often as they should."""
    inst = load_instruments()
    curves = {k: inst.instruments[k] for k in inst.of_period("earlier")}
    syn = config.load_synthetic()
    fake = {
        k: config.SyntheticInstrument(
            q50_kg_hr=v.pod.q50_kg_hr,
            w=v.pod.w,
            meas_sigma_log=0.3,
            release_prob=1.0,
            overpasses_per_year=1.0,
        )
        for k, v in curves.items()
    }
    cfg = load_model()
    syn = syn.model_copy(
        update={"instruments": fake, "q_min_kg_hr": cfg.grid.q_min_kg_hr, "years": 5.0}
    )
    rng = np.random.default_rng(5)
    sites, _ = simulate.sites_from_prior(20, cfg.priors, syn, rng)
    schedule = simulate.poisson_schedule(sites["site_id"].tolist(), syn, rng)
    det = simulate.simulate_detections(sites, schedule, syn, rng).assign(n_unrated=0)
    det = det.assign(acquired_utc=pd.Timestamp("2018-01-01", tz="UTC"))
    _earlier_inputs(tmp_path, det)
    run_id = _fit(tmp_path)
    est = pd.read_parquet(tmp_path / "processed" / "site_estimates" / f"{run_id}.parquet")
    both = est.merge(sites[["site_id", "E_t_yr"]], on="site_id")
    inside = both["E_t_yr"].between(both["E_t_yr_lo"], both["E_t_yr_hi"])
    assert inside.mean() >= 0.7
