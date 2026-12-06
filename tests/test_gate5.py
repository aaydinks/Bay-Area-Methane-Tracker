"""Gate 5 on the real pass schedules: fake check dates, the window rule and the verdict (ADR 0039).

Made-up sites and passes; the fast tests replace the fit with a stub verifier.
"""

import json
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from methanewatch.cli import app
from methanewatch.config import load_model, load_project
from methanewatch.publish.validation import validation_rows
from methanewatch.repair.model import Repair, RepairResult
from methanewatch.validate import gate5

WINDOWS = load_project().repair
REGISTRY = load_project().resolve(load_project().paths.registry)


def _passes(sites=("a", "b", "c"), months=48, per_month=1, start="2021-01-10") -> pd.DataFrame:
    t0 = pd.Timestamp(start, tz="UTC")
    rows = [
        (f"{s}-{m}-{k}", s, "emit", t0 + pd.DateOffset(months=m) + pd.Timedelta(days=3 * k))
        for s in sites
        for m in range(months)
        for k in range(per_month)
    ]
    det = pd.DataFrame(rows, columns=["overpass_id", "site_id", "instrument", "acquired_utc"])
    return det.assign(detected=False, q_obs_kg_hr=np.nan, q_sigma_log=np.nan)


def _result(rep: Repair, controls: list[str], call: str, reason: str = "") -> RepairResult:
    judged = call != "insufficient_data"
    v = 0.1 if judged else None
    return RepairResult(
        rep.repair_id, rep.site_id, controls, call, v, v, v, v, v, v, v, 6, 6, judged, reason
    )


def _stub(call="inconclusive", seen=None):
    def verify(det, rep, controls, seed):
        if seen is not None:
            seen.append((rep.repair_id, rep.site_id, list(controls), seed))
        c = call(rep) if callable(call) else call
        reason = "fit failed diagnostics" if c == "insufficient_data" else ""
        return _result(rep, controls, c, reason)

    return verify


def test_fake_dates_are_firsts_of_months_whose_windows_fit():
    det = _passes(months=36)
    dates = gate5.fake_dates(det, WINDOWS, 1)
    assert len(dates) and all(d.day == 1 for d in dates)
    w = pd.Timedelta(days=round(12 * 30.4375))
    assert dates.min() - w >= det["acquired_utc"].min()
    assert dates.max() + w + pd.Timedelta(days=WINDOWS.gap_days) <= det["acquired_utc"].max()
    assert len(gate5.fake_dates(det, WINDOWS, 3)) == len(dates[::3])
    assert gate5.fake_dates(_passes(months=20), WINDOWS, 1).empty


def test_units_apply_the_window_rule_per_site():
    # Site a has one pass a month: 12 per window. Site c has a pass every third month: 4.
    det = pd.concat([_passes(("a",)), _passes(("c",), months=48)])
    det = det[(det["site_id"] == "a") | (det["acquired_utc"].dt.month % 3 == 1)]
    table = gate5.units(det, ["a", "c"], [], WINDOWS, 1)
    by_site = table.groupby("site_id")["qualifies"].sum()
    assert by_site["a"] == table["site_id"].eq("a").sum() and by_site["c"] == 0
    assert not table["near_real_check"].any()


def test_fake_dates_near_a_real_check_are_not_used():
    det = _passes(("a", "b"), months=84)
    check = Repair("a", datetime(2023, 1, 15, tzinfo=UTC), repair_id="c1", date_confidence="month")
    table = gate5.units(det, ["a", "b"], [check], WINDOWS, 1)
    near = table[table["near_real_check"]]
    assert set(near["site_id"]) == {"a"}  # only the same site
    span = pd.Timedelta(days=round(12 * 30.4375) + WINDOWS.gap_days + 31)
    assert (near["fake_date"] - pd.Timestamp("2023-01-15", tz="UTC")).abs().max() <= span
    assert not table.loc[table["near_real_check"], "qualifies"].any()
    # A fake date far from the check is still used
    far = table[(table["site_id"] == "a") & ~table["near_real_check"]]
    assert far["qualifies"].any()


def test_independent_count_takes_dates_whose_windows_do_not_overlap():
    d = pd.date_range("2022-01-01", "2025-12-01", freq="MS", tz="UTC")
    judged = pd.DataFrame({"site_id": "a", "fake_date": d})
    # 25 months of windows and gap: Jan 2022, then Mar 2024 (about 26 months later)
    assert gate5.independent_count(judged, WINDOWS) == 2
    two = pd.concat([judged, judged.assign(site_id="b")])
    assert gate5.independent_count(two, WINDOWS) == 4


def test_each_site_is_left_out_of_its_own_controls_and_seeds_are_fixed():
    det = _passes()
    table = gate5.units(det, ["a", "b", "c"], [], WINDOWS, 1)
    seen = []
    gate5.fit_units(det, table, ["a", "b", "c"], _stub(seen=seen), seed=7, max_fits=500,
                    progress=False)  # fmt: skip
    assert len(seen) == table["qualifies"].sum()
    for _, site, controls, _ in seen:
        assert site not in controls and len(controls) == 2
    again = []
    gate5.fit_units(det, table, ["a", "b", "c"], _stub(seen=again), seed=7, max_fits=5,
                    progress=False)  # fmt: skip
    # A cap draws a subset; the dates it keeps get the same seeds as in the full run
    full = {rid: s for rid, _, _, s in seen}
    assert len(again) == 5 and all(full[rid] == s for rid, _, _, s in again)


def _evaluated(call, min_units=35, months=48, sites=("a", "b", "c")):
    det = _passes(sites, months=months)
    windows = WINDOWS.model_copy(
        update={"placebo": WINDOWS.placebo.model_copy(update={"min_independent_units": min_units})}
    )
    table = gate5.units(det, list(sites), [], windows, 1)
    table = gate5.fit_units(det, table, list(sites), _stub(call), seed=1, max_fits=500,
                            progress=False)  # fmt: skip
    return gate5.evaluate(table, windows), table


def test_too_few_independent_dates_are_not_judged_even_with_no_false_calls():
    res, _ = _evaluated("inconclusive")
    assert res.n_called == 0 and res.share_called == 0.0
    assert res.n_independent < 35 and not res.judged and not res.passed
    assert res.status == "not-judged"


def test_pass_and_fail_once_enough_dates_are_judged():
    res, _ = _evaluated("inconclusive", min_units=3)
    assert res.judged and res.passed and res.status == "pass"
    hits = {"a"}
    res, table = _evaluated(lambda rep: "drop" if rep.site_id in hits else "inconclusive", 3)
    assert res.n_called == table["site_id"].eq("a").sum() and res.n_drop == res.n_called
    assert res.status == "fail"
    lo, hi = res.wilson_lo, res.wilson_hi
    assert lo < res.share_called < hi


def test_diagnostic_failures_are_counted_apart_and_not_judged():
    res, table = _evaluated(lambda rep: "insufficient_data" if rep.site_id == "b" else "rise", 1)
    assert res.n_failed_diagnostics == table["site_id"].eq("b").sum()
    assert res.n_judged == res.n_fitted - res.n_failed_diagnostics
    assert res.n_rise == res.n_called == res.n_judged
    assert res.n_sites_judged == 2


def _project(tmp_path, sites=("acme-fill", "newby-island", "shoreline"), region="bay-area"):
    base = load_project()
    paths = {k: tmp_path / k for k in ("registry", "interim", "processed")}
    for p in paths.values():
        p.mkdir()
    project = base.model_copy(update={"paths": base.paths.model_copy(update=paths)})
    (paths["interim"] / "plumes").mkdir()
    pd.DataFrame({"plume_id": ["cm1"]}).to_parquet(
        paths["interim"] / "plumes" / "carbonmapper.parquet"
    )
    _passes(sites).to_parquet(paths["interim"] / "detections.parquet")
    regions = [region] * len(sites) if isinstance(region, str) else list(region)
    pd.DataFrame({"site_id": list(sites), "tier": "pilot", "region": regions}).to_parquet(
        paths["interim"] / "sites.parquet"
    )
    # The registry's own header, with no rows
    header = (REGISTRY / "checks.csv").read_text().splitlines()[0]
    (paths["registry"] / "checks.csv").write_text(header + "\n")
    runs = paths["processed"] / "runs"
    runs.mkdir()
    (runs / "fit-x.json").write_text(json.dumps({"sites": list(sites)}))
    return project.model_copy(
        update={"publish": project.publish.model_copy(update={"official_model_run": "fit-x"})}
    )


def test_run_real_writes_overall_figures_only_and_a_private_table(tmp_path):
    from methanewatch.config import load_instruments

    project = _project(tmp_path)
    reports = tmp_path / "reports"
    res = gate5.run_real(
        project, load_model(), load_instruments(), reports / "validation",
        allow_unconfirmed=True, verify=_stub(),
    )  # fmt: skip
    assert res.status == "not-judged" and res.n_sites == 3
    (md,) = (reports / "validation" / "placebo").glob("*.md")
    text = md.read_text()
    assert "**Result: NOT JUDGED (too few passes to judge)**" in text
    assert "false call of the test" in text
    # No per-date or per-landfill figures in the public report
    for word in ("n_before", "n_after", "effect_med", "p_decrease", "plume_tables", "not_selected"):
        assert word not in text
    private = tmp_path / "processed" / "validation" / "placebo" / f"{md.stem}.parquet"
    table = pd.read_parquet(private)
    assert {"site_id", "fake_date", "n_before", "call"} <= set(table.columns)
    manifest = json.loads(
        (tmp_path / "processed" / "validation" / "placebo" / f"{md.stem}.json").read_text()
    )
    assert manifest["sites_from_fit"] == "fit-x" and "plume_tables" in manifest

    # The website row reads the manifest; "not judged" is shown as dry-run with a note
    (row,) = validation_rows(reports)
    assert row["gate"] == "placebo" and row["result"] == "dry-run"
    assert row["note"].startswith("Not judged: too few passes.")
    assert row["metrics"]["n_judged"] == res.n_judged
    assert row["metrics"]["instruments"] == ["NASA EMIT"]


def test_a_judged_run_becomes_a_pass_or_fail_row(tmp_path):
    from methanewatch.config import load_instruments

    project = _project(tmp_path)
    p = project.repair.placebo.model_copy(update={"min_independent_units": 2})
    project = project.model_copy(
        update={"repair": project.repair.model_copy(update={"placebo": p})}
    )
    reports = tmp_path / "reports"
    gate5.run_real(project, load_model(), load_instruments(), reports / "validation",
                   allow_unconfirmed=True, verify=_stub())  # fmt: skip
    (row,) = validation_rows(reports)
    assert row["result"] == "pass" and row["note"].startswith("Gate 5 on the real pass")


def test_sites_in_several_regions_stop(tmp_path):
    from methanewatch.config import load_instruments
    from methanewatch.model.run import ConfigNotReadyError

    project = _project(tmp_path, region=("bay-area", "bay-area", "north-valley"))
    with pytest.raises(ConfigNotReadyError, match="region term"):
        gate5.run_real(project, load_model(), load_instruments(), tmp_path / "out",
                       allow_unconfirmed=True, verify=_stub())  # fmt: skip


def test_command_exits_2_when_too_few_passes(tmp_path, monkeypatch):
    project = _project(tmp_path)
    monkeypatch.setattr("methanewatch.config.load_project", lambda: project)
    original = gate5.run_real

    def stubbed(*args, **kwargs):
        return original(*args, **kwargs, verify=_stub())

    monkeypatch.setattr(gate5, "run_real", stubbed)
    monkeypatch.setattr(
        "methanewatch.validate.gates._out_root", lambda: (project, tmp_path / "validation")
    )
    result = CliRunner().invoke(app, ["validate", "placebo", "--allow-unconfirmed"])
    assert result.exit_code == 2, result.output
    assert "too few passes to judge" in result.output


@pytest.mark.slow
def test_one_real_fit_at_a_fake_date():
    """The real verifier on simulated passes: one fit, judged or not, never an error."""
    from tests.test_repair_outcomes import _repair_data, _settings

    _, det, _ = _repair_data()
    sites = sorted(det["site_id"].unique())
    table = gate5.units(det, sites, [], WINDOWS, 6)
    table = gate5.fit_units(det, table, sites, _settings().verify, seed=1, max_fits=1,
                            progress=False)  # fmt: skip
    res = gate5.evaluate(table, WINDOWS)
    assert res.n_fitted == 1
    assert (
        table.loc[table["fitted"], "call"]
        .isin(["drop", "rise", "inconclusive", "insufficient_data"])
        .all()
    )
