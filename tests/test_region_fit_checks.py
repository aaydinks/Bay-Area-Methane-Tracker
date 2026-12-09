"""The hold-out and sensitivity checks of a fit that carries site covariates, such as the
region term of a fit over two regions (decision record 0042). Fits are stubbed."""

import json

import numpy as np
import pandas as pd
import pytest

from methanewatch.config import PodCurve, Sampler, load_model, load_project
from methanewatch.features import Covariates
from methanewatch.model import persistence
from methanewatch.model.grid import LogRateGrid
from methanewatch.model.run import ConfigNotReadyError
from methanewatch.publish.validation import validation_rows
from methanewatch.validate import gate4, holdout, sensitivity

RUN = "fit-20990101T000000Z"
REGION = {"site-a": "bay-area", "site-b": "bay-area", "site-c": "north-valley"}
SAMPLER = {"chains": 2, "draws": 300, "tune": 200, "target_accept": 0.97, "seed": 7}


def _project(tmp_path):
    base = load_project()
    return base.model_copy(
        update={
            "paths": base.paths.model_copy(
                update={"processed": tmp_path / "processed", "interim": tmp_path / "interim"}
            )
        }
    )


def _fit(tmp_path, *, center=1 / 3, region=REGION, site_table=True):
    """A run over three sites in two regions, fitted with the region term."""
    runs = tmp_path / "processed" / "runs"
    runs.mkdir(parents=True)
    rows = [
        {"overpass_id": f"o{i}", "site_id": site, "instrument": "emit", "detected": i % 2 == 0}
        for i, site in enumerate(["site-a", "site-a", "site-b", "site-c", "site-c"])
    ]
    pd.DataFrame(rows).assign(acquired_utc="2024-05-01T19:00:00Z").to_parquet(
        runs / f"{RUN}-detections.parquet"
    )
    manifest = {
        "run_id": RUN,
        "kind": "real",
        "sampler": SAMPLER,
        "covariates": {
            "names": ["north_valley"],
            "center": {"north_valley": center},
            "scale": {"north_valley": 1.0},
        },
    }
    (runs / f"{RUN}.json").write_text(json.dumps(manifest))
    interim = tmp_path / "interim"
    interim.mkdir()
    sites = pd.DataFrame({"site_id": list(region), "region": list(region.values())})
    sites.assign(tier="screening").to_parquet(interim / "sites.parquet")
    if site_table:
        sites[["site_id"]].assign(closed=False).to_parquet(interim / "site_features.parquet")


def _stub_holdout(monkeypatch, seen):
    def fake_run(det, **kwargs):
        seen.update(kwargs)
        return pd.DataFrame(
            {
                "site_id": ["site-a", "site-b", "site-c", "site-c"],
                "fold": [0, 0, 0, 1],
                "n_heldout": [1, 1, 1, 1],
                "pred_mean": 1.0,
                "observed": 1,
                "inside": [True, True, True, False],
                "diag_ok": True,
            }
        )

    monkeypatch.setattr(holdout, "run", fake_run)


def test_the_hold_out_check_refits_with_the_runs_covariates_and_sampler(tmp_path, monkeypatch):
    _fit(tmp_path)
    seen = {}
    _stub_holdout(monkeypatch, seen)
    reports = tmp_path / "reports"
    gate4.holdout_real(
        _project(tmp_path), reports / "validation", run_id=RUN, allow_unconfirmed=True
    )
    cov = seen["covariates"]
    assert cov.names == ("north_valley",)
    assert dict(zip(cov.site_ids, cov.X[:, 0].round(3), strict=True)) == {
        "site-a": -0.333,
        "site-b": -0.333,
        "site-c": 0.667,
    }
    assert seen["sampler"] == Sampler(**SAMPLER)  # the run's, not config/model.yaml's
    (report,) = (reports / "validation" / "holdout").glob("*.md")
    text = report.read_text()
    assert "Every fold is fitted with the run's site covariates: north_valley." in text
    assert "By region: Bay Area 100.0% of 2 site-folds; North Valley 50.0% of 2 site-folds." in text
    manifest = json.loads(text.split("```json\n")[1].split("\n```")[0])
    assert manifest["covariates"] == ["north_valley"]
    assert manifest["by_region"]["North Valley"] == {"share_inside": 0.5, "n_site_folds": 2}
    (row,) = validation_rows(reports)
    assert "Refitted with the run's site covariates (north_valley)." in row["note"]
    assert "By region: Bay Area 100% of 2 site-folds, North Valley 50% of 2." in row["note"]


def test_the_sensitivity_runs_refit_with_the_runs_covariates(tmp_path, monkeypatch):
    _fit(tmp_path)
    seen = {}

    def fake_run(det, **kwargs):
        seen.update(kwargs)
        med = pd.Series([100.0, 400.0, 900.0])
        one = pd.DataFrame(
            {
                "site_id": ["site-a", "site-b", "site-c"],
                "diag_ok": True,
                "status": "provisional",
                "E_t_yr_med": med,
                "E_t_yr_lo": med / 2,
                "E_t_yr_hi": med * 2,
                "f_med": 0.5,
                "qbar_kg_hr_med": med / 10,
            }
        )
        return pd.concat([one.assign(scenario="baseline"), one.assign(scenario="q50-half")])

    monkeypatch.setattr(sensitivity, "run", fake_run)
    reports = tmp_path / "reports"
    gate4.sensitivity_report(
        _project(tmp_path), reports / "validation", RUN, allow_unconfirmed=True
    )
    assert seen["covariates"].names == ("north_valley",)
    assert seen["sampler"] == Sampler(**SAMPLER)
    (report,) = (reports / "validation" / "sensitivity").glob("*.md")
    text = report.read_text()
    assert "Every refit carries the run's site covariates: north_valley." in text
    manifest = json.loads(text.split("```json\n")[1].split("\n```")[0])
    assert manifest["covariates"] == ["north_valley"] and manifest["n_sites"] == 3
    (row,) = validation_rows(reports)
    assert "Refitted with the run's site covariates (north_valley)." in row["note"]


def test_a_site_table_that_changed_since_the_fit_stops_the_check(tmp_path, monkeypatch):
    # the run recorded two of its three sites in the North Valley; the table now says one
    _fit(tmp_path, center=2 / 3)
    _stub_holdout(monkeypatch, {})
    project, out = _project(tmp_path), tmp_path / "reports" / "validation"
    with pytest.raises(ConfigNotReadyError, match="site table has changed since " + RUN):
        gate4.holdout_real(project, out, run_id=RUN, allow_unconfirmed=True)
    with pytest.raises(ConfigNotReadyError, match="site table has changed"):
        gate4.sensitivity_report(project, out, RUN, allow_unconfirmed=True)
    assert not out.exists()


def test_a_fit_whose_region_term_cannot_be_rebuilt_is_refused(tmp_path, monkeypatch):
    _fit(tmp_path, region={**REGION, "site-c": ""})
    _stub_holdout(monkeypatch, {})
    with pytest.raises(ConfigNotReadyError, match="no region for"):
        gate4.holdout_real(
            _project(tmp_path), tmp_path / "reports", run_id=RUN, allow_unconfirmed=True
        )


def test_a_fit_in_one_region_gets_no_split_by_region(tmp_path):
    results = pd.DataFrame(
        {"site_id": ["site-a", "site-b"], "n_heldout": [1, 1], "inside": [True, False]}
    )
    _fit(tmp_path)
    assert gate4._by_region(_project(tmp_path), results) == {}


def _passes():
    return pd.DataFrame(
        {
            "overpass_id": [f"o{i}" for i in range(8)],
            "site_id": ["site-a"] * 4 + ["site-c"] * 4,
            "instrument": "emit",
            "detected": False,
            "q_obs_kg_hr": np.nan,
            "q_sigma_log": np.nan,
        }
    )


class _Stop(Exception):
    pass


@pytest.mark.parametrize("check", ["holdout", "sensitivity"])
def test_every_refit_is_built_with_the_covariates_it_is_given(monkeypatch, check):
    cfg = load_model()
    cov = Covariates(
        ("north_valley",), ("site-a", "site-c"), np.array([[-0.5], [0.5]]), (0.5,), (1.0,)
    )
    seen = {}

    def fake_build(data, priors, covariates=None, *, beta_sd=0.5):
        seen.update(covariates=covariates, beta_sd=beta_sd)
        raise _Stop

    monkeypatch.setattr(persistence, "build_model", fake_build)
    kwargs = {
        "grid": LogRateGrid.build(10.0, 1e5, 24),
        "curves": {"emit": PodCurve(q50_kg_hr=600.0, w=0.44, source="test", confirmed=True)},
        "release": {"emit": 1.0},
        "meas_sigma_log": {"emit": 0.5},
        "cfg": cfg,
        "sampler": Sampler(**SAMPLER),
        "covariates": cov,
    }
    with pytest.raises(_Stop):
        if check == "holdout":
            holdout.run(_passes(), n_folds=2, rng=np.random.default_rng(1), **kwargs)
        else:
            sensitivity.run(_passes(), **kwargs)
    assert seen == {"covariates": cov, "beta_sd": cfg.covariates.beta_sd}
