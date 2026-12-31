"""Does a named fit come out the same when it is made again? (PLAN 15, ADR 0045)

Two questions for each fit, both answered from what is already on disk:

1. Are the passes the fit was made from still the passes in today's pass table? The pass
   table is rebuilt from the raw pulls by ``mw refresh``, and by ``mw rebuild`` with no network
   (ADR 0046), so this ties the fit to them.
2. Does a refit of those passes, with the fit's own sampler settings and covariates, give
   every stored figure back, digit for digit?

A fit made before model code was compiled with exact arithmetic (ADR 0043) cannot pass the
second question; that is what the check is for.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from methanewatch.config import InsufficientData, ProjectConfig, load_instruments, load_model
from methanewatch.model import periods
from methanewatch.model.grid import LogRateGrid
from methanewatch.model.sufficiency import under_current_rule
from methanewatch.provenance import new_id, run_manifest

# Every figure a fit stores for a site. Diagnostics are computed from the draws, so they repeat
# when the draws do.
FIGURES = (
    "f_med",
    "f_lo",
    "f_hi",
    "qbar_kg_hr_med",
    "qbar_kg_hr_lo",
    "qbar_kg_hr_hi",
    "E_t_yr_med",
    "E_t_yr_lo",
    "E_t_yr_hi",
    "rhat_max",
    "ess_bulk_min",
    "divergences",
)
COUNTS = ("n_usable_overpasses", "n_detections")
# Library versions a fit's manifest records; a different one can change the draws
VERSIONS = ("pymc", "pytensor", "numpy", "nutpie", "numba")


@dataclass(frozen=True)
class Comparison:
    """A refit's estimates against the stored ones."""

    n_sites: int
    n_figures: int  # figures compared, over all sites
    n_different: int  # of those, how many are not bit-for-bit equal
    largest_gap: float  # largest relative difference; 0.0 when every figure is equal
    counts_same: bool
    status_same: bool

    @property
    def exact(self) -> bool:
        return self.n_different == 0 and self.counts_same and self.status_same


def compare(stored: pd.DataFrame, refit: pd.DataFrame, rule: InsufficientData) -> Comparison:
    """Compare a refit's ``site_estimates`` rows with the stored ones, site by site.

    Figures must be equal bit for bit (two missing values count as equal). Status is compared
    under today's rule on both sides, since a stored row keeps the status of its day
    (ADR 0044).
    """
    a = stored.set_index("site_id").sort_index()
    b = refit.set_index("site_id").sort_index()
    if list(a.index) != list(b.index):
        raise ValueError("the refit does not cover the same sites as the stored estimates")
    figures = [c for c in FIGURES if c in a.columns and c in b.columns]
    x = a[figures].to_numpy(dtype=float)
    y = b[figures].to_numpy(dtype=float)
    same = (x == y) | (np.isnan(x) & np.isnan(y))
    with np.errstate(divide="ignore", invalid="ignore"):
        gap = np.abs(y - x) / np.abs(x)
    gap = np.where(same, 0.0, np.where(np.isfinite(gap), gap, np.inf))
    status = under_current_rule(a.reset_index(), rule)["status"].to_numpy()
    return Comparison(
        n_sites=len(a),
        n_figures=int(same.size),
        n_different=int((~same).sum()),
        largest_gap=float(gap.max()) if gap.size else 0.0,
        counts_same=all(a[c].equals(b[c]) for c in COUNTS if c in a.columns and c in b.columns),
        status_same=bool((status == b["status"].to_numpy()).all()),
    )


@dataclass(frozen=True)
class FitRepeat:
    """One named fit: its passes against today's table, and a refit against its figures."""

    role: str
    run_id: str
    n_passes: int
    passes_changed: dict  # per instrument: added, changed, removed; empty when none
    comparison: Comparison
    diag_ok: bool
    versions_changed: dict  # library: [version at the fit, version now]; empty when none
    exact_arithmetic_then: bool | None  # None: the fit predates the record of it
    period: str = periods.CURRENT.name  # which period's passes the fit is of (ADR 0060)

    @property
    def passes_same(self) -> bool:
        return not self.passes_changed

    @property
    def passed(self) -> bool:
        return self.passes_same and self.comparison.exact

    def manifest(self) -> dict:
        return {
            "passed": self.passed,
            "role": self.role,
            "n_passes": self.n_passes,
            "passes_same": self.passes_same,
            "passes_changed": self.passes_changed,
            "exact": self.comparison.exact,
            "diag_ok": self.diag_ok,
            "versions_changed": self.versions_changed,
            "exact_arithmetic_then": self.exact_arithmetic_then,
            **asdict(self.comparison),
        }


@dataclass(frozen=True)
class ReproduceResult:
    fits: tuple[FitRepeat, ...]

    @property
    def passed(self) -> bool:
        return bool(self.fits) and all(f.passed for f in self.fits)


def versions_changed(then: dict, now: dict) -> dict:
    """Libraries whose version differs from the one the fit recorded."""
    return {
        k: [then.get(k), now.get(k)]
        for k in VERSIONS
        if then.get(k) is not None and then.get(k) != now.get(k)
    }


def repeat(
    project: ProjectConfig, role: str, run_id: str, *, allow_unconfirmed: bool = False
) -> FitRepeat:
    """Check one fit: its passes against the pass table, then a refit against its figures."""
    from methanewatch.model.run import ConfigNotReadyError
    from methanewatch.scheduled import detections_drift
    from methanewatch.validate import sensitivity
    from methanewatch.validate.gate4 import _fit_passes, _fit_settings

    cfg, instruments = load_model(), load_instruments()
    if cfg.grid.q_min_kg_hr is None:
        raise ConfigNotReadyError("set model.grid.q_min_kg_hr (the emission floor) first")
    det, fit = _fit_passes(project, run_id, any_period=True)
    period = periods.of_run(fit)
    processed = project.resolve(project.paths.processed)
    stored_path = processed / "site_estimates" / f"{run_id}.parquet"
    now_path = period.detections(project.resolve(project.paths.interim))
    rebuild = "mw refresh" if period == periods.CURRENT else period.build_step
    for path, fix in ((stored_path, "no such model run here"), (now_path, f"run `{rebuild}`")):
        if not path.exists():
            raise FileNotFoundError(f"missing {path}; {fix}")
    used = sorted(fit.get("instruments") or det["instrument"].unique())
    sites = sorted(fit.get("sites") or det["site_id"].unique())
    drift = detections_drift(det, pd.read_parquet(now_path), used, sites)

    sampler, cov = _fit_settings(project, cfg, fit, sorted(det["site_id"].unique()))
    inst = {k: instruments.instruments[k] for k in sorted(det["instrument"].unique())}
    refit = sensitivity.run(
        det,
        grid=LogRateGrid.build(cfg.grid.q_min_kg_hr, cfg.grid.q_max_kg_hr, cfg.grid.n_points),
        curves={k: v.pod for k, v in inst.items()},
        release={k: v.release_prob.value for k, v in inst.items()},
        meas_sigma_log={k: v.meas_sigma_log.value for k, v in inst.items()},
        cfg=cfg,
        sampler=sampler,
        scenarios=tuple(s for s in sensitivity.SCENARIOS if s.name == sensitivity.BASELINE),
        allow_unconfirmed=allow_unconfirmed,
        covariates=cov,
    )
    now = run_manifest("versions-only")
    return FitRepeat(
        role=role,
        run_id=run_id,
        n_passes=len(det),
        passes_changed={
            k: {n: v[n] for n in ("added", "changed", "removed")} for k, v in drift.items()
        },
        comparison=compare(pd.read_parquet(stored_path), refit, cfg.insufficient_data),
        diag_ok=bool(refit["diag_ok"].all()),
        versions_changed=versions_changed(fit.get("versions") or {}, now["versions"]),
        exact_arithmetic_then=(
            None if "numba_fastmath" not in fit else fit["numba_fastmath"] is False
        ),
        period=period.name,
    )


def _gap(c: Comparison) -> str:
    if c.n_different == 0:
        return "none"
    if not np.isfinite(c.largest_gap):
        return "a figure is missing on one side"
    return f"{c.largest_gap:.2%}" if c.largest_gap >= 1e-4 else f"{c.largest_gap:.1e}"


def _lines(f: FitRepeat, report_id: str, allow_unconfirmed: bool) -> list[str]:
    c = f.comparison
    shown = pd.DataFrame(
        [
            {
                "landfills": c.n_sites,
                "usable passes": f.n_passes,
                "passes still in the pass table": "yes" if f.passes_same else "no",
                "figures compared": c.n_figures,
                "figures that differ": c.n_different,
                "largest difference": _gap(c),
                "counts and status the same": "yes" if c.counts_same and c.status_same else "no",
            }
        ]
    )
    if f.passed:
        verdict = (
            "The fit's passes are still the ones in the pass table, and a refit of them gave "
            "every stored figure back exactly."
        )
    else:
        parts = []
        if not f.passes_same:
            parts.append("its passes are no longer the ones in the pass table")
        if not c.exact:
            parts.append("a refit did not give its stored figures back")
        verdict = "For this fit, " + " and ".join(parts) + "."
    lines = [
        f"# Repeat check ({report_id}, model run {f.run_id})",
        "",
        f"**Result: {'PASS' if f.passed else 'FAIL'}**. {verdict}",
        "",
        f"The check takes the {f.role} fit, {f.run_id}. It compares the passes the fit was made "
        "from with today's pass table, then fits those passes again with the fit's own sampler "
        "settings and covariates and compares the result with the stored estimates. A figure "
        "counts as the same only if it is equal to the last digit (PLAN 15, decision record "
        "0045).",
        "",
        shown.to_markdown(index=False, disable_numparse=True),
        "",
        "The figures compared for each landfill are the middle value and both ends of the 90% "
        "range for the emitting share, the mean rate and the annual total, and the fit's three "
        "sampler diagnostics. Status is compared under today's insufficient-data rule on both "
        "sides (decision record 0044).",
    ]
    notes = []
    if f.period != periods.CURRENT.name:
        notes.append(
            f"This is a fit of the {f.period} period. Its pass table is that period's own "
            "(decision record 0060)."
        )
    if f.passes_changed:
        notes.append(
            "Passes changed since the fit: "
            + "; ".join(
                f"{inst}: {v['added']} added, {v['changed']} changed, {v['removed']} removed"
                for inst, v in sorted(f.passes_changed.items())
            )
            + "."
        )
    if f.versions_changed:
        notes.append(
            "Library versions differ from the fit's: "
            + ", ".join(f"{k} {a} then, {b} now" for k, (a, b) in f.versions_changed.items())
            + "."
        )
    if f.exact_arithmetic_then is not True:
        notes.append(
            "The fit was made before model code was compiled with exact arithmetic (decision "
            "record 0043), so it is not expected to repeat."
        )
    if not f.diag_ok:
        notes.append("The refit failed its sampler checks.")
    if allow_unconfirmed:
        notes.append("Provisional: detection curves not yet confirmed.")
    for note in notes:
        lines += ["", note]
    return lines


def report(
    project: ProjectConfig,
    out_root: Path,
    run_ids: dict[str, str],
    *,
    allow_unconfirmed: bool = False,
) -> ReproduceResult:
    """Run the check for each ``role: run_id`` and write one report per fit, with overall
    figures only."""
    fits = []
    out = out_root / "reproduce"
    for role, run_id in run_ids.items():
        print(f"{role} fit {run_id}: refitting its own passes")
        f = repeat(project, role, run_id, allow_unconfirmed=allow_unconfirmed)
        fits.append(f)
        report_id = new_id("reproduce")
        extra = {
            "kind": "real",
            "model_run": f.run_id,
            "period": f.period,
            "provisional": allow_unconfirmed,
            "reproduce": f.manifest(),
        }
        manifest = json.dumps(run_manifest(report_id, extra=extra), indent=2, default=str)
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{report_id}.md"
        body = _lines(f, report_id, allow_unconfirmed)
        path.write_text(
            "\n".join([*body, "", "## Run manifest", "", "```json", manifest, "```", ""])
        )
        print(f"{'repeats exactly' if f.passed else 'DOES NOT REPEAT'}; wrote {path}")
    return ReproduceResult(tuple(fits))
