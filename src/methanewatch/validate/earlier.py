"""What the fit of the earlier aircraft passes rests on (decision record 0060).

Aircraft campaigns flew over a landfill on a few days in a few years, so most landfills have too
few passes for a number. This report says how many, how the passes are spread, and how much
rests on the passes whose only plumes have no listed rate. They enter the model as detections of
unknown size, as in the current period (decision record 0064); in a fit made before that rule,
as passes that saw nothing. A refit without those passes shows what they change. There is no
pass mark.

The report under ``reports/validation`` is public, so it holds overall figures only (ADR 0038).
Its manifest names the period, which keeps it off the website (``publish.validation``).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from methanewatch.config import ProjectConfig, load_instruments, load_model
from methanewatch.model import periods
from methanewatch.model.grid import LogRateGrid
from methanewatch.model.sufficiency import under_current_rule
from methanewatch.provenance import new_id
from methanewatch.validate import sensitivity
from methanewatch.validate.gate4 import _fit_passes, _fit_settings, _write

WITHOUT_UNRATED = "without-unrated"


def unrated_only(det: pd.DataFrame) -> pd.Series:
    """Passes whose only plumes have no rate, however the fit's table marks them."""
    return (det["n_unrated"] > 0) & det["q_obs_kg_hr"].isna()


def spread(det: pd.DataFrame) -> pd.DataFrame:
    """Per landfill: passes, passes with a plume, and how many calendar months they fall in."""
    t = pd.to_datetime(det["acquired_utc"], utc=True)
    d = det.assign(month=t.dt.strftime("%Y-%m"), year=t.dt.year)
    d["unrated_only"] = unrated_only(d)
    return d.groupby("site_id").agg(
        passes=("detected", "size"),
        with_plume=("detected", "sum"),
        unrated_only=("unrated_only", "sum"),
        months=("month", "nunique"),
        years=("year", "nunique"),
    )


def why_insufficient(est: pd.DataFrame, rule) -> dict[str, int]:
    """Landfills each part of the insufficient-data rule applies to. One can count twice."""
    width = np.log10(est["E_t_yr_hi"] / est["E_t_yr_lo"].clip(lower=1e-12))
    seen = est["n_detections"] >= rule.min_detections
    return {
        "too few passes": int((est["n_usable_overpasses"] < rule.min_usable_overpasses).sum()),
        "no pass with a plume": int((~seen).sum()),
        "range too wide": int((seen & (width > rule.max_interval_orders_of_magnitude)).sum()),
    }


def report(
    project: ProjectConfig, out_root: Path, run_id: str, *, allow_unconfirmed: bool = False
) -> Path:
    from methanewatch.model.run import ConfigNotReadyError

    cfg, instruments = load_model(), load_instruments()
    det, fit = _fit_passes(project, run_id, any_period=True)
    if periods.of_run(fit) != periods.EARLIER:
        raise ConfigNotReadyError(f"{run_id} is not a fit of the earlier period")
    processed = project.resolve(project.paths.processed)
    stored = pd.read_parquet(processed / "site_estimates" / f"{run_id}.parquet")
    est = under_current_rule(stored, cfg.insufficient_data)
    sites = spread(det)
    given = est["status"] != "insufficient_data"
    why = why_insufficient(est, cfg.insufficient_data)

    unrated = unrated_only(det)
    as_detections = bool(det.loc[unrated, "detected"].all())
    kept = det[~unrated].reset_index(drop=True)
    refit = None
    if unrated.any() and set(kept["site_id"]) == set(det["site_id"]):
        sampler, cov = _fit_settings(project, cfg, fit, sorted(det["site_id"].unique()))
        inst = {k: instruments.instruments[k] for k in sorted(kept["instrument"].unique())}
        refit = sensitivity.fit_once(
            kept,
            WITHOUT_UNRATED,
            grid=LogRateGrid.build(cfg.grid.q_min_kg_hr, cfg.grid.q_max_kg_hr, cfg.grid.n_points),
            curves={k: v.pod for k, v in inst.items()},
            release={k: v.release_prob.value for k, v in inst.items()},
            meas_sigma_log={k: v.meas_sigma_log.value for k, v in inst.items()},
            cfg=cfg,
            sampler=sampler,
            allow_unconfirmed=allow_unconfirmed,
            covariates=cov,
        )

    report_id = new_id("earlier-period")
    rows_dir = processed / "validation" / "earlier-period"
    rows_dir.mkdir(parents=True, exist_ok=True)
    table = est.merge(sites, left_on="site_id", right_index=True)
    changes: dict = {}
    if refit is not None:
        table = table.merge(
            refit[["site_id", "f_med", "E_t_yr_med", "E_t_yr_lo", "E_t_yr_hi", "status"]],
            on="site_id",
            suffixes=("", "_without_unrated"),
        )
        ratio = table["E_t_yr_med_without_unrated"] / table["E_t_yr_med"]
        shown = (table["status"] != "insufficient_data").to_numpy()
        changes = {
            "diag_ok": bool(refit["diag_ok"].all()),
            "status_changes": int((table["status_without_unrated"] != table["status"]).sum()),
            "ratio_min": float(ratio[shown].min()) if shown.any() else None,
            "ratio_max": float(ratio[shown].max()) if shown.any() else None,
        }
    table.to_csv(rows_dir / f"{report_id}.csv", index=False)

    by_inst = (
        det.groupby("instrument")
        .agg(passes=("detected", "size"), seen=("q_obs_kg_hr", "count"))
        .assign(
            q50=lambda d: [f"{instruments.instruments[k].pod.q50_kg_hr:g}" for k in d.index],
            landfills=det.groupby("instrument")["site_id"].nunique(),
        )
        .reset_index()[["instrument", "q50", "landfills", "passes", "seen"]]
        .rename(
            columns={
                "q50": "half of plumes seen at, kg/hr (unconfirmed)",
                "seen": "passes with a rated plume",
            }
        )
    )
    t = pd.to_datetime(det["acquired_utc"], utc=True)
    diag = fit["diagnostics"]
    lines = [
        f"# The earlier period's fit ({report_id}, model run {run_id})",
        "",
        "No pass mark. This report says what the fit of Carbon Mapper's aircraft passes from "
        "before August 2022 rests on (decision record 0060). It is a separate fit of a separate "
        "period and changes nothing in the current estimates.",
        "",
        f"**{int(given.sum())} of {len(est)} landfills end with an estimate; "
        f"{int((~given).sum())} are marked insufficient data.** The fit holds {len(det)} usable "
        f"passes from {t.min():%Y-%m-%d} to {t.max():%Y-%m-%d}, "
        f"{int(det['q_obs_kg_hr'].count())} of them with a plume that has a rate.",
        "",
        f"- Passes for each landfill: {sites['passes'].min()} to {sites['passes'].max()}, "
        f"middle value {sites['passes'].median():g}.",
        f"- Calendar months those passes fall in: {sites['months'].min()} to "
        f"{sites['months'].max()} for each landfill, {t.dt.strftime('%Y-%m').nunique()} in all, "
        f"over a span of {(t.max() - t.min()).days / 365.25:.1f} years.",
        "- Why landfills have no estimate (one landfill can count under several): "
        + "; ".join(f"{k}, {n}" for k, n in why.items())
        + ".",
        f"- Sampler checks: {'ok' if diag['ok'] else 'FAILED'} (largest r-hat "
        f"{diag['rhat_max']:.4f}, smallest effective sample {diag['ess_bulk_min']:.0f}, "
        f"{diag['divergences']} divergences).",
        "",
        by_inst.to_markdown(index=False, disable_numparse=True),
        "",
        "## Passes whose plumes have no rate",
        "",
        f"On {int(unrated.sum())} passes at {det.loc[unrated, 'site_id'].nunique()} landfills "
        "Carbon Mapper lists a plume but gives none of them a rate. "
        + (
            "Such a pass counts as a detection of unknown size, by the rule the current period "
            "uses (decision record 0064)."
            if as_detections
            else "This fit was made before decision record 0064 and counts such a pass as one "
            "that saw nothing. That pulls the emitting share down."
        ),
    ]
    if changes:
        lines += [
            "",
            f"A refit without those passes (sampler checks "
            f"{'ok' if changes['diag_ok'] else 'FAILED'}) moved {changes['status_changes']} "
            "landfills to or from insufficient data"
            + (
                ". Among the landfills with an estimate, the median annual total became "
                f"x{changes['ratio_min']:.2f} to x{changes['ratio_max']:.2f} of the fit's."
                if changes["ratio_min"] is not None
                else "."
            ),
        ]
    lines += [
        "",
        "## How to read it",
        "",
        "The model takes one emitting share and one typical rate for each landfill over the "
        "whole span, and treats each pass as a separate look. The flights came in a few campaign "
        "weeks, some of them planned return visits, with sensors, heights and processing that "
        "changed between years. The ranges do not cover that. The detection curves are taken "
        "from published tests, two of them stretched beyond the heights tested, and none is "
        "confirmed. An estimate of this period and the current one are not comparable digit for "
        "digit.",
        "",
        "The figures for each landfill are not part of this report. They are written to "
        f"`{project.paths.processed}/validation/earlier-period/{report_id}.csv`, which is not "
        "committed.",
    ]
    path = _write(
        out_root,
        "earlier-period",
        report_id,
        lines,
        {
            "kind": "real",
            "model_run": run_id,
            "period": periods.EARLIER.name,
            "provisional": allow_unconfirmed,
            "n_passes": len(det),
            "n_sites": len(est),
            "n_estimates": int(given.sum()),
            "passes_per_site": [int(sites["passes"].min()), int(sites["passes"].max())],
            "why_insufficient": why,
            "n_unrated_passes": int(unrated.sum()),
            "without_unrated": changes or None,
        },
    )
    print(f"wrote {path}")
    return path
