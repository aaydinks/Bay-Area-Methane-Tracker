"""The assumed detection curves beside Carbon Mapper's own figures (PLAN 6.5, ADR 0047).

``config/instruments.yaml`` gives each instrument one detection curve, taken from published
studies and marked unconfirmed. Carbon Mapper's newest scene records carry a figure of their
own for every scene: ``cm:pod``, the emission rates (kg/h) at which a plume has a 10%, 50% and
90% chance of being detected in that scene. This check sets the two side by side and asks what
the estimates would do under Carbon Mapper's figures. It changes nothing: the config values,
the named model runs and the published figures stay as they are.

1. ``scene_limits`` reads the figure from the cached scene records.
2. ``pass_limits`` joins it to the usable passes of the pass table.
3. ``compare`` gives, per instrument, the assumed curve beside the spread of Carbon Mapper's.
4. ``mapped_curves`` turns Carbon Mapper's figures into one curve per instrument, three ways,
   and ``report`` refits a named model run with each and compares it with a refit as configured.

Carbon Mapper's values are display-only (ADR 0017): a report holds per-instrument figures and
overall results only. The rows per pass and per landfill go under ``processed/validation``.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.stats import norm

from methanewatch.config import PodCurve, ProjectConfig, load_instruments, load_model
from methanewatch.ingest import carbonmapper
from methanewatch.model.grid import LogRateGrid
from methanewatch.provenance import new_id, run_manifest
from methanewatch.validate import sensitivity

Z90 = float(norm.ppf(0.9))  # 1.2816: a probit curve's 90% point is q50 x exp(Z90 x w)
# An instrument keeps its configured curve unless this many usable passes carry a figure
MIN_PASSES = 20
# Carbon Mapper's values are display-only: a group's figures are shown only when it has at
# least this many passes from at least this many scenes, so no figure is one scene's own value
MIN_SHOWN_PASSES = 10
MIN_SHOWN_SCENES = 5
BASELINE = sensitivity.BASELINE

# The three ways Carbon Mapper's figures become one curve per instrument (ADR 0047)
MAPPINGS = {
    "cm-median": "q50 set to the median of Carbon Mapper's 50% rates; width as configured",
    "cm-median-width": "q50 and width both set to the medians of Carbon Mapper's",
    "cm-average": "the curve through the average of Carbon Mapper's per-pass curves",
}

LIMIT_COLUMNS = (
    "scene_id",
    "platform",
    "instrument",
    "acquired_utc",
    "mode",
    "q10_kg_hr",
    "q50_kg_hr",
    "q90_kg_hr",
)


def _rate(value) -> float | None:
    try:
        rate = float(value)
    except (TypeError, ValueError):
        return None
    return rate if np.isfinite(rate) and rate > 0 else None


def limits_table(items: list[dict]) -> pd.DataFrame:
    """Scenes that carry ``cm:pod`` at 10, 50 and 90%, one row each (rates in kg/h).

    The instrument is the key of ``config/instruments.yaml`` that the scene's platform code
    stands for, by the same table the pass list uses (``carbonmapper.INSTRUMENTS``). A scene
    whose platform code is not in that table keeps its row with no instrument: it is counted
    and left out of every figure, since which instrument a new code belongs to is not decided
    here. A scene with no figure is left out.
    """
    rows = []
    for it in items:
        p = it.get("properties") or {}
        pod = p.get("cm:pod") or {}
        rates = [_rate(pod.get(level)) for level in ("0.1", "0.5", "0.9")]
        if None in rates:
            continue
        platform = str(p.get("platform") or "").lower()
        rows.append(
            {
                "scene_id": it["id"],
                "platform": platform or None,
                "instrument": carbonmapper.INSTRUMENTS.get(platform),
                "acquired_utc": p.get("datetime"),
                "mode": p.get("cm:sensitivity_mode"),
                "q10_kg_hr": rates[0],
                "q50_kg_hr": rates[1],
                "q90_kg_hr": rates[2],
            }
        )
    table = pd.DataFrame(rows, columns=list(LIMIT_COLUMNS))
    table["acquired_utc"] = pd.to_datetime(table["acquired_utc"], utc=True, format="ISO8601")
    rates = ["q10_kg_hr", "q50_kg_hr", "q90_kg_hr"]
    table[rates] = table[rates].astype(float)  # an empty collection would leave them untyped
    return table


def scene_limits(pulls: list[Path]) -> pd.DataFrame:
    """Every scene with a figure across the finished pulls; the newest pull's record wins."""
    frames = []
    for pull in pulls:
        for path in sorted(pull.glob("scenes_*.json")):
            frames.append(limits_table(json.loads(path.read_text())).assign(pull_id=pull.name))
    if not frames:
        raise FileNotFoundError("no Carbon Mapper scene pull yet; run `mw ingest carbonmapper`")
    table = pd.concat(frames, ignore_index=True).drop_duplicates("scene_id", keep="last")
    return table.sort_values(["acquired_utc", "scene_id"]).reset_index(drop=True)


def _stamp(scene_id: str) -> str | None:
    """The acquisition second in a scene id, as YYYYMMDDHHMMSS."""
    m = re.search(r"(\d{8})[tT](\d{6})", str(scene_id))
    return m.group(1) + m.group(2) if m else None


def _key(table: pd.DataFrame) -> pd.Series:
    """What a pass's scene and a Carbon Mapper scene are matched on.

    Aircraft and Tanager passes are built from Carbon Mapper's own scenes, so the scene id is
    the same on both sides. EMIT passes come from NASA's scene list, whose ids differ; the
    acquisition second in the id is the same.
    """
    stamps = table["scene_id"].map(_stamp)
    return table["scene_id"].where(table["instrument"] != "emit", stamps)


def pass_limits(overpasses: pd.DataFrame, limits: pd.DataFrame) -> pd.DataFrame:
    """Carbon Mapper's figure for each usable pass that has one, one row per pass.

    A pass built from several scenes takes the scene with the lowest 50% rate: the best look
    of the day. ``n_scenes`` counts the pass's scenes that carry a figure.
    """
    usable = overpasses.loc[overpasses["usable"]]
    long = usable[["overpass_id", "site_id", "instrument", "scene_ids"]].explode("scene_ids")
    long = long.rename(columns={"scene_ids": "scene_id"}).dropna(subset="scene_id")
    long["key"] = _key(long)
    right = limits.assign(key=_key(limits)).dropna(subset=["key", "instrument"])
    right = right.sort_values("q50_kg_hr").drop_duplicates(["instrument", "key"])
    right = right.rename(columns={"scene_id": "cm_scene_id"})
    cols = ["instrument", "key", "cm_scene_id", "mode", "q10_kg_hr", "q50_kg_hr", "q90_kg_hr"]
    joined = long.merge(right[cols], on=["instrument", "key"], how="inner")
    joined = joined.sort_values(["overpass_id", "q50_kg_hr", "cm_scene_id"])
    n_scenes = joined.groupby("overpass_id")["cm_scene_id"].nunique().rename("n_scenes")
    best = joined.drop_duplicates("overpass_id").drop(columns=["scene_id", "key"])
    best = best.merge(n_scenes, on="overpass_id")
    best["w"] = (np.log(best["q90_kg_hr"]) - np.log(best["q10_kg_hr"])) / (2 * Z90)
    return best.sort_values(["instrument", "overpass_id"]).reset_index(drop=True)


@dataclass(frozen=True)
class InstrumentComparison:
    """One instrument: the assumed curve beside Carbon Mapper's figures over its passes."""

    instrument: str
    n_usable: int  # usable passes in the pass table
    n_with_limit: int  # of those, passes with a Carbon Mapper figure
    n_scenes: int  # distinct Carbon Mapper scenes behind them
    assumed_q50: float
    assumed_w: float
    cm_q50_median: float | None = None
    cm_q50_p05: float | None = None
    cm_q50_p95: float | None = None
    ratio_of_medians: float | None = None  # Carbon Mapper's median / the assumed q50
    share_above: float | None = None  # passes whose 50% rate is above the assumed q50
    share_below: float | None = None
    assumed_q90: float | None = None
    cm_q90_median: float | None = None
    cm_w_median: float | None = None


def compare(
    overpasses: pd.DataFrame, passes: pd.DataFrame, curves: dict[str, PodCurve]
) -> list[InstrumentComparison]:
    """Per instrument with a configured curve: counts, and the spread of Carbon Mapper's 50%
    rate over the usable passes that carry one (``passes`` is from ``pass_limits``)."""
    usable = overpasses.loc[overpasses["usable"]].groupby("instrument").size()
    out = []
    for name in sorted(curves):
        c, rows = curves[name], passes[passes["instrument"] == name]
        base = {
            "instrument": name,
            "n_usable": int(usable.get(name, 0)),
            "n_with_limit": len(rows),
            "n_scenes": int(rows["cm_scene_id"].nunique()),
            "assumed_q50": c.q50_kg_hr,
            "assumed_w": c.w,
            "assumed_q90": c.q50_kg_hr * float(np.exp(Z90 * c.w)),
        }
        if _shown(rows):
            q50 = rows["q50_kg_hr"]
            base |= {
                "cm_q50_median": float(q50.median()),
                "cm_q50_p05": float(q50.quantile(0.05)),
                "cm_q50_p95": float(q50.quantile(0.95)),
                "ratio_of_medians": float(q50.median() / c.q50_kg_hr),
                "share_above": float((q50 > c.q50_kg_hr).mean()),
                "share_below": float((q50 < c.q50_kg_hr).mean()),
                "cm_q90_median": float(rows["q90_kg_hr"].median()),
                "cm_w_median": float(rows["w"].median()),
            }
        out.append(InstrumentComparison(**base))
    return out


def _shown(rows: pd.DataFrame) -> bool:
    """Whether a group of passes is large enough for its figures to be given."""
    return len(rows) >= MIN_SHOWN_PASSES and rows["cm_scene_id"].nunique() >= MIN_SHOWN_SCENES


def by_mode(passes: pd.DataFrame) -> pd.DataFrame:
    """Carbon Mapper's 50% rate by imaging mode, for instruments whose scenes name one.

    A mode with too few passes or scenes to show keeps its counts and has no figures.
    """
    out = []
    for (inst, mode), rows in passes.dropna(subset="mode").groupby(["instrument", "mode"]):
        q50, shown = rows["q50_kg_hr"], _shown(rows)
        out.append(
            {
                "instrument": inst,
                "mode": mode,
                "passes": len(rows),
                "scenes": int(rows["cm_scene_id"].nunique()),
                "median": float(q50.median()) if shown else None,
                "p05": float(q50.quantile(0.05)) if shown else None,
                "p95": float(q50.quantile(0.95)) if shown else None,
            }
        )
    columns = ["instrument", "mode", "passes", "scenes", "median", "p05", "p95"]
    return pd.DataFrame(out, columns=columns)


def average_curve(q50: np.ndarray, w: np.ndarray) -> tuple[float, float]:
    """One curve of the model's shape for passes whose own curves differ.

    Each pass has the curve ``Phi((ln q - ln q50_i) / w_i)``. Their average is the chance that
    a pass picked at random detects a rate q. The curve returned has the average's 50% point as
    its q50 and spans the average's 10% and 90% points, so it is wider than any one pass's
    when the passes differ.
    """
    q50, w = np.asarray(q50, dtype=float), np.asarray(w, dtype=float)
    x_i = np.log(q50)

    def gap(x: float, p: float) -> float:
        return float(norm.cdf((x - x_i) / w).mean()) - p

    lo, hi = float(x_i.min() - 8 * w.max()), float(x_i.max() + 8 * w.max())
    x10, x50, x90 = (brentq(gap, lo, hi, args=(p,)) for p in (0.1, 0.5, 0.9))
    return float(np.exp(x50)), float((x90 - x10) / (2 * Z90))


def mapped_curves(
    curves: dict[str, PodCurve], passes: pd.DataFrame, *, min_passes: int = MIN_PASSES
) -> dict[str, dict[str, PodCurve]]:
    """The curves each mapping fits with: ``{mapping: {instrument: curve}}``.

    An instrument with fewer than ``min_passes`` passes carrying a figure keeps its configured
    curve in every mapping. A curve stays as unconfirmed as the one it replaces.
    """
    out = {name: dict(curves) for name in MAPPINGS}
    for inst, c in curves.items():
        rows = passes[passes["instrument"] == inst]
        if len(rows) < min_passes or not _shown(rows):
            continue
        q50, w = float(rows["q50_kg_hr"].median()), float(rows["w"].median())
        avg_q50, avg_w = average_curve(rows["q50_kg_hr"].to_numpy(), rows["w"].to_numpy())
        for name, (new_q50, new_w) in {
            "cm-median": (q50, c.w),
            "cm-median-width": (q50, w),
            "cm-average": (avg_q50, avg_w),
        }.items():
            out[name][inst] = c.model_copy(update={"q50_kg_hr": new_q50, "w": new_w})
    return out


def load_comparison(project: ProjectConfig) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """The pass table, the scene figures and their join, from what is on disk."""
    table = project.resolve(project.paths.interim) / "overpasses.parquet"
    if not table.exists():
        raise FileNotFoundError(f"missing {table}; run `mw coverage build` first")
    pulls = carbonmapper.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no Carbon Mapper pull yet; run `mw ingest carbonmapper`")
    overpasses, limits = pd.read_parquet(table), scene_limits(pulls)
    return overpasses, limits, pass_limits(overpasses, limits)


def refit(
    project: ProjectConfig,
    run_id: str,
    passes: pd.DataFrame,
    *,
    allow_unconfirmed: bool = False,
) -> tuple[pd.DataFrame, dict[str, dict[str, PodCurve]], dict]:
    """Fit a model run's own passes as configured and once per mapping.

    Returns the estimates (one row per scenario and site), the curves each mapping used, and
    the facts about the run a report needs. The sampler settings and covariates are the run's.
    """
    from methanewatch.model.run import ConfigNotReadyError
    from methanewatch.validate.gate4 import _fit_passes, _fit_settings

    cfg, instruments = load_model(), load_instruments()
    if cfg.grid.q_min_kg_hr is None:
        raise ConfigNotReadyError("set model.grid.q_min_kg_hr (the emission floor) first")
    det, fit = _fit_passes(project, run_id)
    sampler, cov = _fit_settings(project, cfg, fit, sorted(det["site_id"].unique()))
    used = sorted(det["instrument"].unique())
    inst = {k: instruments.instruments[k] for k in used}
    configured = {k: v.pod for k, v in inst.items()}
    mapped = mapped_curves(configured, passes[passes["instrument"].isin(used)])
    common = {
        "grid": LogRateGrid.build(cfg.grid.q_min_kg_hr, cfg.grid.q_max_kg_hr, cfg.grid.n_points),
        "release": {k: v.release_prob.value for k, v in inst.items()},
        "meas_sigma_log": {k: v.meas_sigma_log.value for k, v in inst.items()},
        "cfg": cfg,
        "sampler": sampler,
        "allow_unconfirmed": allow_unconfirmed,
        "covariates": cov,
    }
    fits = [sensitivity.fit_once(det, BASELINE, curves=configured, **common)]
    fits += [sensitivity.fit_once(det, name, curves=c, **common) for name, c in mapped.items()]
    with_limit = det["overpass_id"].isin(passes["overpass_id"])
    facts = {
        "instruments": used,
        "n_passes": len(det),
        "n_sites": int(det["site_id"].nunique()),
        "n_passes_with_limit": int(with_limit.sum()),
        "covariates": list(cov.names) if cov is not None else [],
        "configured": {k: {"q50_kg_hr": c.q50_kg_hr, "w": c.w} for k, c in configured.items()},
        "mapped": {
            name: {k: {"q50_kg_hr": c.q50_kg_hr, "w": c.w} for k, c in curves.items()}
            for name, curves in mapped.items()
        },
        "kept_configured": sorted(
            k for k in used if mapped["cm-median"][k].q50_kg_hr == configured[k].q50_kg_hr
        ),
    }
    return pd.concat(fits, ignore_index=True), mapped, facts


def _rate_text(value: float | None, missing: str = "none") -> str:
    if value is None or pd.isna(value):
        return missing
    return f"{value:,.0f}" if value >= 100 else f"{value:.1f}"


def _missing(r: InstrumentComparison) -> str:
    """Why an instrument has no figures: no pass carries one, or too few to show."""
    return "none" if r.n_with_limit == 0 else "not shown"


def comparison_table(rows: list[InstrumentComparison]) -> pd.DataFrame:
    def cell(r: InstrumentComparison, value: float | None, text) -> str:
        return _missing(r) if value is None else text(value)

    return pd.DataFrame(
        [
            {
                "instrument": r.instrument,
                "usable passes": r.n_usable,
                "with a Carbon Mapper figure": r.n_with_limit,
                "scenes behind them": r.n_scenes,
                "assumed q50, kg/h": _rate_text(r.assumed_q50),
                "Carbon Mapper 50% rate, median": cell(r, r.cm_q50_median, _rate_text),
                "5th to 95th percentile": cell(
                    r,
                    r.cm_q50_p05,
                    lambda lo, r=r: f"{_rate_text(lo)} to {_rate_text(r.cm_q50_p95)}",
                ),
                "median / assumed": cell(r, r.ratio_of_medians, lambda v: f"x{v:.2f}"),
                "passes above the assumed q50": cell(r, r.share_above, lambda v: f"{v:.0%}"),
                "passes below": cell(r, r.share_below, lambda v: f"{v:.0%}"),
                "assumed 90% rate": _rate_text(r.assumed_q90),
                "Carbon Mapper 90% rate, median": cell(r, r.cm_q90_median, _rate_text),
                "assumed width w": f"{r.assumed_w:.2f}",
                "Carbon Mapper width, median": cell(r, r.cm_w_median, lambda v: f"{v:.2f}"),
            }
            for r in rows
        ]
    )


SAME_KIND = [
    "## Are the two figures the same kind of thing?",
    "",
    "Mostly yes, with differences that matter.",
    "",
    "- **Same:** both are points on a detection-probability curve, in kg of methane per hour. "
    "Carbon Mapper's API specification defines `cm:pod` as the emission rates that go with "
    "given probabilities of detection, in kg/h; its value at 0.5 is the rate detected half the "
    "time, which is what the model calls q50. It is not a stated minimum.",
    "- **Conditions:** each assumed curve is one curve for the instrument, taken from a "
    "published study elsewhere at a wind of about 3 m/s. Carbon Mapper's figure is worked out "
    "for each scene from that scene's background noise, a wind speed and, for Tanager, the "
    "pixel size, so it moves from scene to scene. The scene record does not say which wind "
    "was used: check with Carbon Mapper.",
    "- **Shape:** the model's curve is a probit in the logarithm of the rate. Carbon Mapper's "
    "is a different curve, a little lopsided. The widths above are the probit widths that "
    "span its 10% and 90% rates.",
    "- **Where it comes from:** the scene records do not say which measurements Carbon "
    "Mapper's curve was fitted to, or whether it stands for a plume being found by the "
    "retrieval or for a plume being published after review: check with Carbon Mapper.",
    "- **Scope:** the figure is for the scene as a whole, not for the surface of a landfill.",
    "- **Coverage:** only scene records of the newest processing version carry the figure, so "
    "many passes have none (the table gives the counts). Sentinel-2 is not a Carbon Mapper "
    "instrument and has no figure.",
    "",
    "So the comparison is fair as a size check, and the per-scene spread is real information "
    "the model does not use: it has one curve per instrument and no wind term (PLAN 6.2).",
]


def _mapping_table(facts: dict) -> pd.DataFrame:
    rows = []
    for inst in facts["instruments"]:
        row = {
            "instrument": inst,
            "as configured": _curve_text(facts["configured"][inst]),
        }
        for name in MAPPINGS:
            row[name] = _curve_text(facts["mapped"][name][inst])
        rows.append(row)
    return pd.DataFrame(rows)


def _curve_text(c: dict) -> str:
    return f"q50 {_rate_text(c['q50_kg_hr'])}, w {c['w']:.2f}"


def among_estimated(table: pd.DataFrame) -> dict[str, dict]:
    """Each refit against the baseline over the landfills that carry an estimate.

    A landfill marked insufficient data in the baseline has no published figure (ADR 0044), so
    the figures that matter to a reader are the ones over the rest. Per refit: how many such
    landfills, the rank correlation of their median annual totals, whether their order holds,
    and the smallest and largest change.
    """
    base = table[table["scenario"] == BASELINE].set_index("site_id").sort_index()
    keep = base.index[base["status"] != "insufficient_data"]
    out = {}
    for name, rows in table[table["scenario"] != BASELINE].groupby("scenario", sort=False):
        e = rows.set_index("site_id")["E_t_yr_med"].reindex(keep)
        e0 = base.loc[keep, "E_t_yr_med"]
        ratio = e / e0
        out[str(name)] = {
            "n_sites": len(keep),
            "rank_correlation": sensitivity._spearman(e, e0),
            "same_order": list(e.sort_values().index) == list(e0.sort_values().index),
            "ratio_min": float(ratio.min()) if len(keep) else None,
            "ratio_max": float(ratio.max()) if len(keep) else None,
        }
    return out


def _direction(res: sensitivity.SensitivityResult) -> str:
    """Whether every counted refit moved every median annual total the same way."""
    lows = [s.ratio_min["E_t_yr"] for s in res.usable]
    highs = [s.ratio_max["E_t_yr"] for s in res.usable]
    if lows and min(lows) > 1:
        return " Every landfill's median annual total went up in every refit counted."
    if highs and max(highs) < 1:
        return " Every landfill's median annual total went down in every refit counted."
    return ""


def _estimated_cells(e: dict | None) -> dict:
    if not e or not e["n_sites"]:
        return {"landfills with an estimate": "0"}
    corr = e["rank_correlation"]
    return {
        "landfills with an estimate": str(e["n_sites"]),
        "their rank correlation": "n/a" if np.isnan(corr) else f"{corr:.2f}",
        "their order the same": "yes" if e["same_order"] else "no",
        "their annual total, change": f"x{e['ratio_min']:.2f} to x{e['ratio_max']:.2f}",
    }


def _results_table(res: sensitivity.SensitivityResult, estimated: dict[str, dict]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "curves": s.scenario,
                "sampler checks": "ok" if s.diag_ok else "failed",
                "rank correlation": f"{s.rank_correlation:.2f}",
                "same order": "yes" if s.same_order else "no",
                "same top landfill": "yes" if s.same_top else "no",
                "medians inside the baseline range": f"{s.inside_baseline_range} of {s.n_sites}",
                "estimate to or from insufficient data": str(s.status_changes),
                "annual total, change": (
                    f"x{s.ratio_min['E_t_yr']:.2f} to x{s.ratio_max['E_t_yr']:.2f}"
                ),
                "largest change, with a detection": _factor(s.largest_change_detected),
                "largest change, no detection": _factor(s.largest_change_undetected),
                **_estimated_cells(estimated.get(s.scenario)),
            }
            for s in res.scenarios
        ]
    )


def _factor(value: float | None) -> str:
    return "none such" if value is None else f"x{value:.2f}"


def _headline(rows: list[InstrumentComparison]) -> str:
    parts = [
        f"{r.instrument} x{r.ratio_of_medians:.2f}" for r in rows if r.ratio_of_medians is not None
    ]
    if not parts:
        return "**No usable pass carries a Carbon Mapper figure, so nothing is compared.**"
    return (
        "**Carbon Mapper's median 50% rate, as a multiple of the assumed q50: "
        + ", ".join(parts)
        + ".** A multiple above 1 means Carbon Mapper rates its scenes as less sensitive than "
        "the project assumed."
    )


def _lines(
    report_id: str,
    rows: list[InstrumentComparison],
    modes: pd.DataFrame,
    n_scenes_with_figure: int,
    unmapped: dict[str, int],
    *,
    run_id: str | None,
    role: str | None,
    facts: dict | None,
    res: sensitivity.SensitivityResult | None,
    estimated: dict[str, dict] | None,
    refit_gap: float | None,
    allow_unconfirmed: bool,
    processed: str,
) -> list[str]:
    title = f"# Detection limits beside Carbon Mapper's own ({report_id}"
    title += f", model run {run_id})" if run_id else ")"
    lines = [
        title,
        "",
        "No pass mark, and nothing is changed by this report. The detection curves in "
        "`config/instruments.yaml` are assumed from published studies and stay unconfirmed. "
        "Carbon Mapper's scene records carry their own figure for each scene (`cm:pod`: the "
        "emission rates, in kg/h, detected 10%, 50% and 90% of the time). This report sets the "
        "two side by side over the usable passes of the pass table (PLAN 6.5, decision record "
        "0047)." + (" Unconfirmed detection curves: PROVISIONAL." if allow_unconfirmed else ""),
        "",
        _headline(rows),
        "",
        "## Per instrument",
        "",
        comparison_table(rows).to_markdown(index=False, disable_numparse=True),
        "",
        f"{n_scenes_with_figure} cached Carbon Mapper scenes carry the figure"
        + (
            "; "
            + ", ".join(
                f"{n} more under the platform code `{code}`" for code, n in unmapped.items()
            )
            + ", which the project has not assigned to an instrument, are left out"
            if unmapped
            else ""
        )
        + ". A pass is one "
        "landfill on one day for one instrument, so a scene that covers several landfills "
        "counts once for each. An instrument's figures are given only when at least "
        f"{MIN_SHOWN_PASSES} of its passes from at least {MIN_SHOWN_SCENES} scenes carry one. A "
        "pass built from several scenes takes the scene with the lowest 50% rate. Aircraft and "
        "Tanager passes are matched to scenes by scene id; EMIT passes come from NASA's scene "
        "list and are matched by the second of acquisition. The assumed 90% rate is "
        "q50 x exp(1.2816 x w).",
    ]
    if len(modes):
        shown = modes.assign(
            **{
                c: modes[c].map(lambda v: _rate_text(v, "not shown"))
                for c in ("median", "p05", "p95")
            }
        ).rename(
            columns={
                "mode": "imaging mode",
                "median": "50% rate, median",
                "p05": "5th percentile",
                "p95": "95th percentile",
            }
        )
        lines += [
            "",
            "By imaging mode, where the scene record names one (figures are given only for a "
            f"mode with at least {MIN_SHOWN_PASSES} passes from at least {MIN_SHOWN_SCENES} "
            "scenes):",
            "",
            shown.to_markdown(index=False, disable_numparse=True),
        ]
    lines += ["", *SAME_KIND]
    if res is None or facts is None:
        lines += [
            "",
            "No model run was refitted for this report (comparison only).",
        ]
        return lines
    usable = res.usable
    lines += [
        "",
        "## What the estimates do under Carbon Mapper's figures",
        "",
        f"The passes are those the {role} fit, {run_id}, was fitted to: {facts['n_passes']} "
        f"usable passes at {facts['n_sites']} landfills, of which {facts['n_passes_with_limit']} "
        "carry a Carbon Mapper figure. They are refitted with the fit's own sampler settings"
        + (
            f" and site covariates ({', '.join(facts['covariates'])})"
            if facts["covariates"]
            else ""
        )
        + ", once as configured (the baseline) and once with each set of curves below. The "
        "model takes one curve per instrument, so Carbon Mapper's per-scene figures are turned "
        "into one curve in three ways, each from the usable passes in the table above:",
        "",
        *[f"- `{name}`: {label}." for name, label in MAPPINGS.items()],
        "",
        "In `cm-average` each pass has the model's curve shape through its own 50% rate, with "
        "the width that spans its 10% and 90% rates; the curve used is the one through the "
        "10%, 50% and 90% points of their average, which is wider when passes differ. An "
        f"instrument with fewer than {MIN_PASSES} passes carrying a figure keeps its configured "
        "curve"
        + (
            f" (here: {', '.join(facts['kept_configured'])})."
            if facts["kept_configured"]
            else " (here: none)."
        )
        + " The aircraft figure comes from AVIRIS-3 scenes only and is applied to every "
        "aircraft pass.",
        "",
        _mapping_table(facts).to_markdown(index=False, disable_numparse=True),
        "",
        (
            f"**The order of the landfills by annual total stayed the same in {res.order_held} "
            f"of {len(usable)} refits; the rank correlation with the baseline was at least "
            f"{res.lowest_rank_correlation:.2f}.** The largest change in any landfill's median "
            f"annual total was a factor of {res.largest_change:.2f}"
            + (
                f"; among landfills with at least one detection it was "
                f"{res.largest_change_detected:.2f}."
                if res.largest_change_detected is not None
                else "."
            )
            + f" At most {res.status_changes} landfill(s) moved between an estimate and "
            "insufficient data in any one refit." + _direction(res)
        )
        if usable
        else "**No refit passed the sampler checks, so nothing is compared.**",
        "",
        _results_table(res, estimated or {}).to_markdown(index=False, disable_numparse=True),
        "",
        "A change is the refit's median divided by the baseline's, as the smallest and largest "
        "value over the landfills. The rank correlation is Spearman's, on the median annual "
        "totals. The two largest-change columns give the largest factor, up or down: over the "
        "landfills where at least one pass detected a plume, and over those where none did. "
        "The last columns repeat the comparison over the landfills that carry an estimate in "
        "the baseline: a landfill marked insufficient data has no published figure (decision "
        "record 0044). A refit that failed the sampler checks is listed but not counted.",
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
        "The figures for each pass and each landfill are not part of this report. They are "
        f"written to `{processed}/validation/detection-limits/`, which is not committed.",
    ]
    return lines


def report(
    project: ProjectConfig,
    out_root: Path,
    run_ids: dict[str, str],
    *,
    allow_unconfirmed: bool = False,
) -> list[Path]:
    """Write the comparison, with one report per ``role: run_id`` refitted; with no run, one
    report that holds the comparison alone. Reports carry per-instrument and overall figures
    only."""
    overpasses, limits, passes = load_comparison(project)
    no_instrument = limits["instrument"].isna()
    unmapped = {
        str(code): int(n)
        for code, n in limits.loc[no_instrument, "platform"].fillna("(none)").value_counts().items()
    }
    limits = limits.loc[~no_instrument]
    instruments = load_instruments()
    current = instruments.of_period("current")  # the scenes compared are the current period's
    configured = {
        k: v.pod for k, v in instruments.instruments.items() if k in current and v.pod.is_set
    }
    rows, modes = compare(overpasses, passes, configured), by_mode(passes)
    processed = project.resolve(project.paths.processed)
    rows_dir = processed / "validation" / "detection-limits"
    rows_dir.mkdir(parents=True, exist_ok=True)
    comparison = {
        "n_scenes_with_figure": len(limits),
        "scenes_left_out_unmapped_platform": unmapped,
        "instruments": [asdict(r) for r in rows],
        "by_mode": json.loads(modes.to_json(orient="records")),
        "min_passes": MIN_PASSES,
        "min_shown": {"passes": MIN_SHOWN_PASSES, "scenes": MIN_SHOWN_SCENES},
    }
    written = []
    for role, run_id in list(run_ids.items()) or [(None, None)]:
        facts = res = refit_gap = estimated = None
        report_id = new_id("detection-limits")
        if run_id:
            print(f"{role} fit {run_id}: refitting its own passes")
            table, _, facts = refit(project, run_id, passes, allow_unconfirmed=allow_unconfirmed)
            res, estimated = sensitivity.evaluate(table), among_estimated(table)
            table.to_csv(rows_dir / f"{report_id}.csv", index=False)
            stored_path = processed / "site_estimates" / f"{run_id}.parquet"
            if stored_path.exists():
                stored = pd.read_parquet(stored_path).set_index("site_id")["E_t_yr_med"]
                base = table[table["scenario"] == BASELINE].set_index("site_id")["E_t_yr_med"]
                refit_gap = float((base / stored.reindex(base.index) - 1).abs().max())
        passes.to_csv(rows_dir / f"{report_id}-passes.csv", index=False)
        lines = _lines(
            report_id,
            rows,
            modes,
            len(limits),
            unmapped,
            run_id=run_id,
            role=role,
            facts=facts,
            res=res,
            estimated=estimated,
            refit_gap=refit_gap,
            allow_unconfirmed=allow_unconfirmed,
            processed=project.paths.processed,
        )
        extra = {
            "kind": "real",
            "provisional": allow_unconfirmed,
            "comparison": comparison,
        }
        if run_id:
            extra |= {
                "model_run": run_id,
                "role": role,
                **facts,
                "baseline_refit_gap": refit_gap,
                "sensitivity": res.manifest(),
                "among_estimated": estimated,
            }
        manifest = json.dumps(run_manifest(report_id, extra=extra), indent=2, default=str)
        out = out_root / "detection-limits"
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{report_id}.md"
        path.write_text(
            "\n".join([*lines, "", "## Run manifest", "", "```json", manifest, "```", ""])
        )
        print(f"wrote {path}")
        written.append(path)
    return written
