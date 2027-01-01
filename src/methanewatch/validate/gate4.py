"""Gate 4 and the matched-pairs report: wiring the tests to data and writing reports.

- Hold-out prediction: real detections (``interim/detections.parquet``) or a
  SYNTHETIC dry run.
- Operator comparison: one model run's estimates against GHGRP figures.
- Sensitivity runs: one model run's passes refitted with an assumed input changed.
- Matched pairs: Sentinel-2 against the reference instruments.

Every report goes to ``reports/validation/<name>/<run_id>.md`` with a run manifest.

Everything under ``reports/validation`` is public. A check on real passes therefore writes
only overall figures there. Its table with a row per landfill goes under
``processed/validation/<name>/``, which is not committed (ADR 0038).
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from methanewatch.config import (
    ProjectConfig,
    load_instruments,
    load_model,
    load_synthetic,
)
from methanewatch.model import periods, simulate
from methanewatch.model.grid import LogRateGrid
from methanewatch.model.sufficiency import under_current_rule
from methanewatch.provenance import new_id, run_manifest
from methanewatch.validate import holdout, matched_pairs, operator, sensitivity


def _write(out_root: Path, name: str, run_id: str, lines: list[str], extra: dict) -> Path:
    out = out_root / name
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.dumps(run_manifest(run_id, extra=extra), indent=2, default=str)
    path = out / f"{run_id}.md"
    path.write_text("\n".join([*lines, "", "## Run manifest", "", "```json", manifest, "```", ""]))
    return path


def _holdout_report(
    results: pd.DataFrame,
    res: holdout.HoldoutResult,
    title: str,
    note: str,
    out_root: Path,
    run_id: str,
    extra: dict,
    rows_dir: Path | None = None,
) -> Path:
    """``rows_dir`` is where the row per site and fold is written; by default beside the report."""
    rows_dir = rows_dir or out_root / "holdout"
    rows_dir.mkdir(parents=True, exist_ok=True)
    results.to_csv(rows_dir / f"{run_id}.csv", index=False)
    calib = (
        results.assign(
            bin=pd.cut(
                results["pred_mean"],
                [-0.01, 0.5, 2, 5, 10, np.inf],
                labels=["<0.5", "0.5-2", "2-5", "5-10", "10+"],
            )
        )
        .groupby("bin", observed=True)
        .agg(
            site_folds=("site_id", "size"),
            predicted=("pred_mean", "sum"),
            observed=("observed", "sum"),
        )
    )
    lines = [
        f"# {title} ({run_id})",
        "",
        f"**Result: {'PASS' if res.passed else 'FAIL'}**. Observed held-out detections fall inside "
        f"the 90% predictive interval for **{res.share_inside:.1%}** of {res.n_site_folds} "
        f"site-folds (target at least {res.target:.0%}).",
        "",
        note,
        "",
        "## Calibration: predicted vs observed detections",
        "",
        calib.to_markdown(floatfmt=".1f"),
        "",
        f"Fits failing diagnostics: {(~results.drop_duplicates('fold')['diag_ok']).sum()} "
        f"of {results['fold'].nunique()}.",
    ]
    return _write(out_root, "holdout", run_id, lines, {"holdout": asdict(res), **extra})


def holdout_synthetic(out_root: Path, n_folds: int = 5, seed: int = 21) -> holdout.HoldoutResult:
    """Dry run on SYNTHETIC sites drawn from the priors."""
    cfg, syn = load_model(), load_synthetic()
    rng = np.random.default_rng(seed)
    sites, _ = simulate.sites_from_prior(syn.n_sites, cfg.priors, syn, rng)
    det = simulate.simulate_detections(
        sites, simulate.poisson_schedule(sites["site_id"].tolist(), syn, rng), syn, rng
    )
    results = holdout.run(
        det,
        grid=LogRateGrid.build(syn.q_min_kg_hr, syn.q_max_kg_hr, cfg.grid.n_points),
        curves={k: v.pod for k, v in syn.instruments.items()},
        release={k: v.release_prob for k, v in syn.instruments.items()},
        meas_sigma_log={k: v.meas_sigma_log for k, v in syn.instruments.items()},
        cfg=cfg,
        sampler=syn.sampler,
        n_folds=n_folds,
        rng=rng,
    )
    res = holdout.evaluate(results)
    run_id = new_id("holdout-synthetic")
    path = _holdout_report(
        results,
        res,
        "Hold-out prediction, SYNTHETIC dry run",
        "Dry run, not Gate 4: simulated sites drawn from the priors, instrument settings from "
        "`config/synthetic.yaml`. Gate 4 runs on real detections.",
        out_root,
        run_id,
        {"kind": "synthetic", "n_folds": n_folds},
    )
    print(f"wrote {path}")
    return res


def _fit_passes(
    project: ProjectConfig, run_id: str, *, any_period: bool = False
) -> tuple[pd.DataFrame, dict]:
    """The passes a model run was fitted to, and its run manifest.

    A check that reads the current period's tables beside the run refuses a run of another
    period (ADR 0060); one that does not passes ``any_period``.
    """
    runs = project.resolve(project.paths.processed) / "runs"
    manifest_path, det_path = runs / f"{run_id}.json", runs / f"{run_id}-detections.parquet"
    if not manifest_path.exists() or not det_path.exists():
        raise FileNotFoundError(f"missing {manifest_path} or {det_path}; no such model run here")
    manifest = json.loads(manifest_path.read_text())
    if not any_period:
        _current_only(manifest, run_id)
    return pd.read_parquet(det_path), manifest


def _current_only(manifest: dict, run_id: str) -> None:
    from methanewatch.model.run import ConfigNotReadyError

    period = periods.of_run(manifest)
    if period != periods.CURRENT:
        raise ConfigNotReadyError(
            f"{run_id} is a fit of the {period.name} period; this check is for the current one"
        )


def _fit_settings(project: ProjectConfig, cfg, fit: dict, site_ids: list[str]):
    """The sampler settings and site covariates a model run was fitted with.

    A check that refits a run must fit the same model. The run manifest names the covariates
    and how each was centred and scaled; they are rebuilt here from the site table and must
    come out the same, or the site table has changed since the fit and the check stops.
    """
    from methanewatch import features
    from methanewatch.config import Sampler
    from methanewatch.model import siteselect
    from methanewatch.model.run import ConfigNotReadyError

    sampler = Sampler(**fit["sampler"]) if fit.get("sampler") else cfg.sampler
    recorded = fit.get("covariates")
    if not recorded:
        return sampler, None
    interim = project.resolve(project.paths.interim)
    feat_path = interim / "site_features.parquet"
    if not feat_path.exists():
        raise FileNotFoundError(f"missing {feat_path}; run `mw features build` first")
    table = features.with_regions(pd.read_parquet(feat_path), siteselect.site_regions(interim))
    names = recorded["names"]
    try:
        cov = features.design(table[table["site_id"].isin(site_ids)], names)
        cov.rows(site_ids)  # every fitted site needs its row
    except ValueError as exc:
        raise ConfigNotReadyError(str(exc)) from exc
    now = cov.manifest()
    if not all(
        np.isclose(now[key][n], recorded[key][n], rtol=1e-6)
        for key in ("center", "scale")
        for n in names
    ):
        raise ConfigNotReadyError(
            f"the site table has changed since {fit.get('run_id', 'the run')} was fitted: its "
            f"covariates ({', '.join(names)}) no longer come out as the run recorded them, so "
            "a refit would not be the same model"
        )
    return sampler, cov


def _by_region(project: ProjectConfig, results: pd.DataFrame) -> dict[str, dict]:
    """Share of site-folds inside the range for each region, by its label, when the sites span
    several."""
    from methanewatch.model import siteselect

    region_of = siteselect.site_regions(project.resolve(project.paths.interim))
    if region_of is None:
        return {}
    usable = results[results["n_heldout"] > 0]
    usable = usable.assign(region=usable["site_id"].map(region_of)).dropna(subset=["region"])
    if usable["region"].nunique() < 2:
        return {}
    label = {r.id: r.label for r in project.regions}
    return {
        label.get(region, str(region)): {
            "share_inside": float(g.mean()),
            "n_site_folds": int(g.size),
        }
        for region, g in usable.groupby("region")["inside"]
    }


def holdout_real(
    project: ProjectConfig,
    out_root: Path,
    n_folds: int = 5,
    *,
    run_id: str | None = None,
    allow_unconfirmed: bool = False,
    include_unsearched: Iterable[str] = (),
) -> holdout.HoldoutResult:
    """Hold-out prediction on real detections.

    With ``run_id`` it checks that model run: it refits the passes the run was fitted to, so
    the sites and instruments are the run's own (ADR 0038). Without one it takes
    ``interim/detections.parquet`` and, like ``mw model fit``, leaves out instruments whose
    plume search has not run, unless named in ``include_unsearched`` (ADR 0016). That path
    stops when the registry holds sites of several tiers, because it has no way to choose.
    """
    from methanewatch.model.run import ConfigNotReadyError, select_searched, select_sites

    cfg, instruments = load_model(), load_instruments()
    if cfg.grid.q_min_kg_hr is None:
        raise ConfigNotReadyError("set model.grid.q_min_kg_hr (the emission floor) first")
    if run_id is not None:
        if tuple(include_unsearched):
            raise ConfigNotReadyError(
                "a hold-out check of a model run uses that run's instruments; "
                "drop --include-unsearched or drop --run-id"
            )
        det, fit = _fit_passes(project, run_id)
        sampler, cov = _fit_settings(project, cfg, fit, sorted(det["site_id"].unique()))
        used = sorted(det["instrument"].unique())
        selection = {
            "model_run": run_id,
            "sites": sorted(det["site_id"].unique()),
            "site_selection": fit.get("site_selection"),
            "instruments_left_out": fit.get("instruments_left_out") or {},
            "included_unsearched": fit.get("included_unsearched") or [],
        }
        left_out = selection["instruments_left_out"]
        kept = selection["included_unsearched"]
    else:
        interim = project.resolve(project.paths.interim)
        path = interim / "detections.parquet"
        if not path.exists():
            raise FileNotFoundError(f"missing {path}; run `mw coverage build` first")
        chosen = select_sites(interim, pd.read_parquet(path))
        sel = select_searched(interim, chosen.detections, instruments, include_unsearched)
        det, used = sel.detections, sel.used
        selection = sel.manifest()
        left_out, kept = sel.left_out, sel.included_unsearched
        sampler, cov = cfg.sampler, None
    inst = {k: instruments.instruments[k] for k in used}
    results = holdout.run(
        det,
        grid=LogRateGrid.build(cfg.grid.q_min_kg_hr, cfg.grid.q_max_kg_hr, cfg.grid.n_points),
        curves={k: v.pod for k, v in inst.items()},
        release={k: v.release_prob.value for k, v in inst.items()},
        meas_sigma_log={k: v.meas_sigma_log.value for k, v in inst.items()},
        cfg=cfg,
        sampler=sampler,
        n_folds=n_folds,
        rng=np.random.default_rng(sampler.seed),
        allow_unconfirmed=allow_unconfirmed,
        covariates=cov,
    )
    res = holdout.evaluate(results)
    by_region = _by_region(project, results) if cov is not None else {}
    report_id = new_id("holdout")
    note = "Real detections." + (
        " Unconfirmed detection curves: PROVISIONAL." if allow_unconfirmed else ""
    )
    if run_id is not None:
        note += (
            f" The passes are those model run {run_id} was fitted to: "
            f"{len(det)} usable passes at {det['site_id'].nunique()} landfills."
        )
    if cov is not None:
        note += f" Every fold is fitted with the run's site covariates: {', '.join(cov.names)}."
    if by_region:
        note += (
            " By region: "
            + "; ".join(
                f"{region} {r['share_inside']:.1%} of {r['n_site_folds']} site-folds"
                for region, r in by_region.items()
            )
            + "."
        )
    if left_out:
        note += (
            " Left out because no plume search has run on their passes: "
            + ", ".join(f"{k} ({v['n_passes']} usable passes)" for k, v in left_out.items())
            + "."
        )
    if kept:
        note += (
            " Kept on purpose although no plume search has run on their passes: "
            + ", ".join(kept)
            + "."
        )
    rows_dir = project.resolve(project.paths.processed) / "validation" / "holdout"
    note += (
        " The row for each landfill and fold is not part of this report; it is written to "
        f"`{project.paths.processed}/validation/holdout/{report_id}.csv`, which is not committed."
    )
    path = _holdout_report(
        results,
        res,
        "Hold-out prediction",
        note,
        out_root,
        report_id,
        {
            "kind": "real",
            "instruments": used,
            "covariates": list(cov.names) if cov is not None else [],
            "by_region": by_region,
            **selection,
        },
        rows_dir=rows_dir,
    )
    print(f"wrote {path}")
    return res


# What the public report shows for each compared year: the operator's own figure and how the
# model's range sits against it. The model's figures stay out (ADR 0038).
_OPERATOR_PUBLIC = ["site_id", "year", "reported_ch4_t", "direction", "status"]


def operator_report(project: ProjectConfig, out_root: Path, run_id: str) -> operator.OperatorResult:
    processed = project.resolve(project.paths.processed)
    run_path = processed / "runs" / f"{run_id}.json"
    if run_path.exists():
        _current_only(json.loads(run_path.read_text()), run_id)
    est = pd.read_parquet(processed / "site_estimates" / f"{run_id}.parquet")
    est = under_current_rule(est, load_model().insufficient_data)
    det = pd.read_parquet(processed / "runs" / f"{run_id}-detections.parquet")
    rep_path = project.resolve(project.paths.interim) / "operator_reports.parquet"
    if not rep_path.exists():
        raise FileNotFoundError(f"missing {rep_path}; run `mw ingest ghgrp` first")
    t = pd.to_datetime(det["acquired_utc"], utc=True)
    table = operator.compare(est, pd.read_parquet(rep_path), (t.min().year, t.max().year))
    notes_path = project.resolve(project.paths.registry) / operator.GAP_NOTES
    notes = pd.read_csv(notes_path) if notes_path.exists() else None
    res = operator.evaluate(table, notes)

    report_id = new_id("operator")
    rows_dir = processed / "validation" / "operator"
    rows_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(rows_dir / f"{report_id}.csv", index=False)
    shown = table[_OPERATOR_PUBLIC].rename(columns={"direction": "model range"})
    explained = operator.explanations(table, notes)
    waiting = operator.not_yet_explained(res.undocumented)
    lines = [
        f"# Operator comparison ({report_id}, model run {run_id})",
        "",
        f"**Result: {'PASS' if res.passed else 'FAIL'}**. {res.n_compared} site-years compared, "
        f"{res.n_gaps} outside the model's 90% interval; every gap needs a written explanation "
        f"in `data/registry/{operator.GAP_NOTES}`. "
        f"Gaps with none yet: {len(res.undocumented)}.",
        "",
        "Standing caveats for every row:",
        *[f"- {c}" for c in operator.STANDING_CAVEATS],
        "",
        "A gap is a question to explain. It is not proof that either figure is wrong.",
        "",
        shown.to_markdown(index=False, floatfmt=".3g")
        if len(table)
        else "_No overlapping site-years._",
        "",
        "The model's own figures are not part of this report. The full table is written to "
        f"`{project.paths.processed}/validation/operator/{report_id}.csv`, which is not committed.",
    ]
    if waiting:
        lines += [
            "",
            "## Not yet explained",
            "",
            "The model's range and the operator's figure differ in these years, and nobody has "
            "written down why yet. The check fails until each one has an explanation that can be "
            "supported.",
            "",
            *[f"- {w}" for w in waiting],
        ]
    if explained:
        lines += ["", "## Written explanations", ""]
        lines += [f"- **{site} {year}:** {text}" for (site, year), text in explained.items()]
    path = _write(
        out_root, "operator", report_id, lines, {"model_run": run_id, "operator": asdict(res)}
    )
    print(f"wrote {path}")
    if waiting:
        print("not yet explained: " + "; ".join(waiting))
    return res


def _change(lo: float, hi: float) -> str:
    return f"x{lo:.2f} to x{hi:.2f}"


def _factor(value: float | None) -> str:
    return "none such" if value is None else f"x{value:.2f}"


def sensitivity_report(
    project: ProjectConfig,
    out_root: Path,
    run_id: str,
    *,
    allow_unconfirmed: bool = False,
    scenarios: tuple[sensitivity.Scenario, ...] = sensitivity.SCENARIOS,
) -> sensitivity.SensitivityResult:
    """Sensitivity runs for one model run (PLAN 6.5, ADR 0041): its own passes, refitted with
    the detection limits and then the release probability changed. No pass mark."""
    from methanewatch.model.run import ConfigNotReadyError

    cfg, instruments = load_model(), load_instruments()
    if cfg.grid.q_min_kg_hr is None:
        raise ConfigNotReadyError("set model.grid.q_min_kg_hr (the emission floor) first")
    det, fit = _fit_passes(project, run_id, any_period=True)
    sampler, cov = _fit_settings(project, cfg, fit, sorted(det["site_id"].unique()))
    used = sorted(det["instrument"].unique())
    inst = {k: instruments.instruments[k] for k in used}
    table = sensitivity.run(
        det,
        grid=LogRateGrid.build(cfg.grid.q_min_kg_hr, cfg.grid.q_max_kg_hr, cfg.grid.n_points),
        curves={k: v.pod for k, v in inst.items()},
        release={k: v.release_prob.value for k, v in inst.items()},
        meas_sigma_log={k: v.meas_sigma_log.value for k, v in inst.items()},
        cfg=cfg,
        sampler=sampler,
        scenarios=scenarios,
        allow_unconfirmed=allow_unconfirmed,
        covariates=cov,
    )
    res = sensitivity.evaluate(table)

    processed = project.resolve(project.paths.processed)
    report_id = new_id("sensitivity")
    rows_dir = processed / "validation" / "sensitivity"
    rows_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(rows_dir / f"{report_id}.csv", index=False)

    # The baseline is a refit; it should give the run's own stored medians back.
    refit_gap = None
    stored_path = processed / "site_estimates" / f"{run_id}.parquet"
    if stored_path.exists():
        stored = pd.read_parquet(stored_path).set_index("site_id")["E_t_yr_med"]
        base = table[table["scenario"] == sensitivity.BASELINE].set_index("site_id")["E_t_yr_med"]
        refit_gap = float((base / stored.reindex(base.index) - 1).abs().max())

    label = {s.name: s.label for s in scenarios}
    shown = pd.DataFrame(
        [
            {
                "scenario": label.get(s.scenario, s.scenario),
                "sampler checks": "ok" if s.diag_ok else "failed",
                "rank correlation": f"{s.rank_correlation:.2f}",
                "same order": "yes" if s.same_order else "no",
                "same top landfill": "yes" if s.same_top else "no",
                "medians inside the baseline range": f"{s.inside_baseline_range} of {s.n_sites}",
                "estimate to or from insufficient data": str(s.status_changes),
                **{
                    f"{name}, change": _change(s.ratio_min[q], s.ratio_max[q])
                    for q, name in sensitivity.QUANTITIES.items()
                },
                "largest change, with a detection": _factor(s.largest_change_detected),
                "largest change, no detection": _factor(s.largest_change_undetected),
            }
            for s in res.scenarios
        ]
    )
    usable = res.usable
    lines = [
        f"# Sensitivity runs ({report_id}, model run {run_id})",
        "",
        "No pass mark. This report shows how far the estimates move when an assumed input "
        "changes (PLAN 6.5): every instrument's detection limit halved and doubled, and the "
        "share of real plumes that are released after review set to 85% and to 70%.",
        "",
        f"The passes are those model run {run_id} was fitted to: {len(det)} usable passes at "
        f"{det['site_id'].nunique()} landfills. Each scenario refits them with one input changed "
        "and is compared with a refit that uses the settings as configured (the baseline)."
        + (
            f" Every refit carries the run's site covariates: {', '.join(cov.names)}."
            if cov is not None
            else ""
        )
        + (" Unconfirmed detection curves: PROVISIONAL." if allow_unconfirmed else ""),
        "",
        f"**The order of the landfills by annual total stayed the same in {res.order_held} of "
        f"{len(usable)} scenarios; the rank correlation with the baseline was at least "
        f"{res.lowest_rank_correlation:.2f}.** The largest change in any landfill's median "
        f"annual total was a factor of {res.largest_change:.2f}"
        + (
            f"; among landfills with at least one detection it was "
            f"{res.largest_change_detected:.2f}."
            if res.largest_change_detected is not None
            else "."
        )
        if usable
        else "**No scenario passed the sampler checks, so nothing is compared.**",
        "",
        shown.to_markdown(index=False, disable_numparse=True),
        "",
        "A change is the scenario's median divided by the baseline's, as the smallest and "
        "largest value over the landfills. The rank correlation is Spearman's, on the median "
        "annual totals. The two largest-change columns give the largest factor, up or down, in "
        "a median annual total: over the landfills where at least one pass detected a plume, "
        "and over those where none did. A landfill with no detection has an estimate that "
        "rests on what the passes could have seen, so the detection limit moves it most. A "
        "scenario whose fit failed the sampler checks is listed but not counted.",
        "",
        "Baseline fit: sampler checks "
        + ("ok" if res.baseline_ok else "FAILED")
        + "."
        + (
            f" Its median annual totals are within {refit_gap:.1%} of the stored estimates of "
            f"{run_id}."
            if refit_gap is not None
            else ""
        ),
        "",
        "The figures for each landfill are not part of this report. They are written to "
        f"`{project.paths.processed}/validation/sensitivity/{report_id}.csv`, which is not "
        "committed.",
    ]
    path = _write(
        out_root,
        "sensitivity",
        report_id,
        lines,
        {
            "kind": "real",
            "model_run": run_id,
            "period": periods.of_run(fit).name,
            "instruments": used,
            "n_passes": len(det),
            "n_sites": int(det["site_id"].nunique()),
            "covariates": list(cov.names) if cov is not None else [],
            "provisional": allow_unconfirmed,
            "baseline_refit_gap": refit_gap,
            "sensitivity": res.manifest(),
        },
    )
    print(f"wrote {path}")
    return res


def matched_pairs_report(project: ProjectConfig, out_root: Path, max_days: float = 1.0) -> Path:
    path = project.resolve(project.paths.interim) / "detections.parquet"
    if not path.exists():
        raise FileNotFoundError(f"missing {path}; run `mw coverage build` first")
    pairs = matched_pairs.pair(pd.read_parquet(path), max_days=max_days)
    summary = matched_pairs.summarize(pairs)
    report_id = new_id("matched-pairs")
    lines = [
        f"# Sentinel-2 matched pairs ({report_id})",
        "",
        f"{len(pairs)} Sentinel-2 overpasses paired with a reference overpass within "
        f"{max_days:g} day(s). No pass threshold; this measures what Sentinel-2 can see.",
        "",
        summary.to_markdown(index=False, floatfmt=".3f"),
    ]
    out = _write(
        out_root, "matched-pairs", report_id, lines, {"n_pairs": len(pairs), "max_days": max_days}
    )
    print(f"wrote {out}")
    return out
