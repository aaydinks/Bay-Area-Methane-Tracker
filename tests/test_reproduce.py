"""The repeat check: a refit of a named fit must give its stored figures back (ADR 0045)."""

import json

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from methanewatch.cli import app
from methanewatch.config import load_model
from methanewatch.publish.validation import validation_rows
from methanewatch.validate import reproduce


def _stored() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "site_id": ["seen", "unseen"],
            "n_usable_overpasses": [28, 18],
            "n_detections": [24, 0],
            "f_med": [0.86, 0.03],
            "f_lo": [0.71, 0.002],
            "f_hi": [0.95, 0.17],
            "qbar_kg_hr_med": [1900.0, 610.0],
            "qbar_kg_hr_lo": [1500.0, 240.0],
            "qbar_kg_hr_hi": [2400.0, 1700.0],
            "E_t_yr_med": [14500.0, 160.0],
            "E_t_yr_lo": [11400.0, 10.1],
            "E_t_yr_hi": [18100.0, 1001.0],
            # the stored row keeps the status of its day; today's rule gives it no number
            "status": ["provisional", "provisional"],
            "rhat_max": 1.004,
            "ess_bulk_min": 709.0,
            "divergences": 0,
        }
    )


def _refit(**changes) -> pd.DataFrame:
    out = _stored().assign(status=["provisional", "insufficient_data"])
    for col, value in changes.items():
        out[col] = value
    return out.iloc[::-1].reset_index(drop=True)  # row order does not count


RULE = load_model().insufficient_data


def test_an_equal_refit_is_exact_whatever_its_row_order():
    c = reproduce.compare(_stored(), _refit(), RULE)
    assert c.exact and c.n_different == 0 and c.largest_gap == 0.0
    assert (c.n_sites, c.n_figures) == (2, 24)
    # status is compared under today's rule on both sides (ADR 0044)
    assert c.status_same


def test_a_difference_in_the_last_digit_is_a_difference():
    nudged = np.nextafter(14500.0, np.inf)
    c = reproduce.compare(_stored(), _refit(E_t_yr_med=[nudged, 160.0]), RULE)
    assert not c.exact and c.n_different == 1
    assert 0 < c.largest_gap < 1e-12


def test_a_larger_difference_reports_its_size():
    c = reproduce.compare(_stored(), _refit(f_med=[0.86, 0.033]), RULE)
    assert c.n_different == 1 and c.largest_gap == pytest.approx(0.1)
    assert reproduce._gap(c) == "10.00%"


def test_a_figure_missing_on_one_side_is_a_difference_and_two_missing_are_not():
    both = _stored().assign(f_med=[0.86, np.nan])
    assert reproduce.compare(both, _refit(f_med=[0.86, np.nan]), RULE).exact
    c = reproduce.compare(_stored(), _refit(f_med=[0.86, np.nan]), RULE)
    assert c.n_different == 1 and not np.isfinite(c.largest_gap)
    assert reproduce._gap(c) == "a figure is missing on one side"


def test_counts_and_status_must_match_too():
    assert not reproduce.compare(_stored(), _refit(n_detections=[24, 1]), RULE).counts_same
    c = reproduce.compare(_stored(), _refit(status=["provisional", "provisional"]), RULE)
    assert c.n_different == 0 and not c.status_same and not c.exact


def test_a_refit_of_other_sites_is_refused():
    with pytest.raises(ValueError, match="same sites"):
        reproduce.compare(_stored(), _refit(site_id=["seen", "other"]), RULE)


def test_only_recorded_versions_that_differ_are_listed():
    then = {"pymc": "6.3.2", "nutpie": "0.16.11", "numpy": "2.5.3"}
    now = {"pymc": "6.3.2", "nutpie": "0.17.0", "numpy": "2.5.3", "numba": "0.70.0"}
    assert reproduce.versions_changed(then, now) == {"nutpie": ["0.16.11", "0.17.0"]}


def _fit(passed: bool, **over) -> reproduce.FitRepeat:
    comparison = reproduce.compare(
        _stored(), _refit() if passed else _refit(f_med=[0.86, 0.033]), RULE
    )
    base = {
        "role": "official",
        "run_id": "fit-a",
        "n_passes": 46,
        "passes_changed": {},
        "comparison": comparison,
        "diag_ok": True,
        "versions_changed": {},
        "exact_arithmetic_then": True,
    }
    return reproduce.FitRepeat(**(base | over))


def test_a_fit_passes_only_with_the_same_passes_and_an_exact_refit():
    assert _fit(True).passed
    assert not _fit(False).passed
    moved = {"tanager1": {"added": 0, "changed": 0, "removed": 8}}
    assert not _fit(True, passes_changed=moved).passed
    assert reproduce.ReproduceResult((_fit(True), _fit(True, role="screening"))).passed
    assert not reproduce.ReproduceResult((_fit(True), _fit(False))).passed
    assert not reproduce.ReproduceResult(()).passed  # nothing checked is not a pass


def test_each_fit_gets_a_report_and_a_row_for_the_methods_page(tmp_path, monkeypatch):
    # A report holds overall figures only; its row says what was checked in plain words.
    monkeypatch.setattr(
        reproduce,
        "repeat",
        lambda project, role, run_id, **kw: _fit(run_id != "fit-b", role=role, run_id=run_id),
    )
    monkeypatch.setattr(reproduce, "new_id", lambda kind: f"{kind}-{len(seen)}")
    seen: list[str] = []
    real_lines = reproduce._lines
    monkeypatch.setattr(
        reproduce, "_lines", lambda f, rid, prov: seen.append(rid) or real_lines(f, rid, prov)
    )
    res = reproduce.report(
        None, tmp_path / "reports" / "validation", {"official": "fit-a", "screening": "fit-b"}
    )
    assert not res.passed and [f.passed for f in res.fits] == [True, False]
    first, second = sorted((tmp_path / "reports" / "validation" / "reproduce").glob("*.md"))
    text = first.read_text()
    assert "**Result: PASS**" in text and "the official fit, fit-a" in text
    assert "**Result: FAIL**" in second.read_text()
    assert "a refit did not give its stored figures back" in second.read_text()
    for figure in ("14500", "1.45e+04", "0.86", "1001"):  # no landfill's own figure
        assert figure not in text
    manifest = json.loads(text.split("```json\n")[1].split("\n```")[0])
    assert manifest["model_run"] == "fit-a" and manifest["reproduce"]["passed"]

    a, b = validation_rows(tmp_path / "reports", current_runs=("fit-a", "fit-b"))
    assert (a["gate"], a["result"], a["superseded"]) == ("reproduce", "pass", False)
    assert a["metrics"] == {"landfills": 2, "figures_compared": 24, "figures_that_differ": 0}
    assert a["note"].startswith("The passes of model run fit-a were fitted again")
    assert (b["result"], b["metrics"]["figures_that_differ"]) == ("fail", 1)

    # once another fit supplies the figures, the row is a check of an earlier fit
    old, _ = validation_rows(tmp_path / "reports", current_runs=("fit-c", "fit-b"))
    assert old["superseded"] and old["note"].endswith("This is a check of an earlier fit, fit-a.")


def test_the_command_exits_2_without_a_named_fit(tmp_path, monkeypatch):
    from methanewatch.validate import gates

    def missing(*a, **k):
        raise FileNotFoundError("missing runs/fit-a.json; no such model run here")

    monkeypatch.setattr(gates, "reproduce", missing)
    result = CliRunner().invoke(app, ["validate", "reproduce"])
    assert result.exit_code == 2
