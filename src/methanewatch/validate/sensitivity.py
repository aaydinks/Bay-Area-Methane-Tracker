"""Sensitivity runs (docs/PLAN.md section 6.5, decision record 0041).

Two inputs of the model are assumptions taken from published figures, not fitted here: each
instrument's detection curve and the share of real plumes that are released after review. A
sensitivity run refits the same passes with one of them changed and asks how far the answers
move:

- detection limit: every instrument's ``q50`` times 0.5 and times 2,
- release: every instrument's release probability set to 0.85 and to 0.7.

The baseline is a refit with the settings as configured. There is no pass mark (PLAN 6.5 asks
for a report of rank stability); the result is a table of how the order of the sites and the
size of their estimates change.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from methanewatch.config import ModelConfig, PodCurve, Sampler
from methanewatch.features import Covariates
from methanewatch.model import persistence
from methanewatch.model.grid import LogRateGrid
from methanewatch.model.summarize import summarize

BASELINE = "baseline"
# The quantities compared, as columns of ``site_estimates``
QUANTITIES = {"E_t_yr": "annual total", "f": "emitting share", "qbar_kg_hr": "mean rate"}


@dataclass(frozen=True)
class Scenario:
    name: str
    label: str
    q50_factor: float = 1.0
    release: float | None = None  # None: as configured


SCENARIOS = (
    Scenario(BASELINE, "settings as configured"),
    Scenario("q50-half", "detection limit halved (q50 x 0.5)", q50_factor=0.5),
    Scenario("q50-double", "detection limit doubled (q50 x 2)", q50_factor=2.0),
    Scenario("release-085", "85% of real plumes released", release=0.85),
    Scenario("release-070", "70% of real plumes released", release=0.70),
)


def scenario_inputs(
    curves: dict[str, PodCurve], release: dict[str, float], scenario: Scenario
) -> tuple[dict[str, PodCurve], dict[str, float]]:
    """The detection curves and release probabilities one scenario fits with."""
    changed = {
        k: c.model_copy(update={"q50_kg_hr": c.q50_kg_hr * scenario.q50_factor})
        for k, c in curves.items()
    }
    rel = dict(release) if scenario.release is None else dict.fromkeys(release, scenario.release)
    return changed, rel


def fit_once(
    det: pd.DataFrame,
    name: str,
    *,
    grid: LogRateGrid,
    curves: dict[str, PodCurve],
    release: dict[str, float],
    meas_sigma_log: dict[str, float | None],
    cfg: ModelConfig,
    sampler: Sampler,
    allow_unconfirmed: bool = False,
    covariates: Covariates | None = None,
) -> pd.DataFrame:
    """Fit the passes once with the curves and release probabilities given. One
    ``site_estimates`` row per site, with ``scenario`` (``name``) and ``diag_ok`` added."""
    data = persistence.prepare(
        det,
        grid,
        curves,
        release=release,
        meas_sigma_log=meas_sigma_log,
        allow_unconfirmed=allow_unconfirmed,
    )
    model = persistence.build_model(data, cfg.priors, covariates, beta_sd=cfg.covariates.beta_sd)
    idata = persistence.fit(model, sampler)
    diag = persistence.diagnostics(idata, cfg)
    est = summarize(idata, data, diag, cfg, run_id=name, provisional=allow_unconfirmed)
    print(f"{name}: fitted, diagnostics {'ok' if diag.ok else 'FAILED'}")
    return est.assign(scenario=name, diag_ok=diag.ok)


def run(
    det: pd.DataFrame,
    *,
    grid: LogRateGrid,
    curves: dict[str, PodCurve],
    release: dict[str, float],
    meas_sigma_log: dict[str, float | None],
    cfg: ModelConfig,
    sampler: Sampler,
    scenarios: tuple[Scenario, ...] = SCENARIOS,
    allow_unconfirmed: bool = False,
    covariates: Covariates | None = None,
) -> pd.DataFrame:
    """Fit every scenario to the same passes. One ``site_estimates`` row per scenario and
    site, with ``scenario`` and ``diag_ok`` added. ``covariates`` are the checked fit's own."""
    out = []
    for s in scenarios:
        c, r = scenario_inputs(curves, release, s)
        out.append(
            fit_once(
                det,
                s.name,
                grid=grid,
                curves=c,
                release=r,
                meas_sigma_log=meas_sigma_log,
                cfg=cfg,
                sampler=sampler,
                allow_unconfirmed=allow_unconfirmed,
                covariates=covariates,
            )
        )
    return pd.concat(out, ignore_index=True)


def _spearman(a: pd.Series, b: pd.Series) -> float:
    if len(a) < 2:
        return float("nan")
    return float(np.corrcoef(a.rank().to_numpy(), b.rank().to_numpy())[0, 1])


def _max(values: pd.Series, mask: pd.Series | None) -> float | None:
    """The largest of ``values`` where ``mask`` holds; None with no mask or nothing in it."""
    if mask is None or not mask.any():
        return None
    return float(values[mask].max())


@dataclass(frozen=True)
class ScenarioResult:
    """How one scenario differs from the baseline, over all sites. No site is named."""

    scenario: str
    diag_ok: bool
    n_sites: int
    rank_correlation: float  # Spearman, sites ordered by median annual total
    same_order: bool
    same_top: bool
    inside_baseline_range: int  # sites whose median annual total is inside the baseline range
    status_changes: int  # sites that move between an estimate and "insufficient data"
    ratio_min: dict[str, float]  # scenario median / baseline median, smallest over sites
    ratio_max: dict[str, float]
    # The largest factor, up or down, by which a median annual total moved: over the sites
    # with at least one detection, and over those with none (None when there is no such site).
    # A site with no detection is where the detection limit matters most: its estimate rests
    # on what the passes could have seen.
    largest_change_detected: float | None = None
    largest_change_undetected: float | None = None


@dataclass(frozen=True)
class SensitivityResult:
    baseline_ok: bool
    n_sites: int
    scenarios: list[ScenarioResult]

    @property
    def usable(self) -> list[ScenarioResult]:
        return [s for s in self.scenarios if s.diag_ok]

    @property
    def order_held(self) -> int:
        return sum(s.same_order for s in self.usable)

    @property
    def lowest_rank_correlation(self) -> float:
        return min((s.rank_correlation for s in self.usable), default=float("nan"))

    @property
    def status_changes(self) -> int:
        """The most sites any one scenario moves between an estimate and insufficient data."""
        return max((s.status_changes for s in self.usable), default=0)

    def _largest(self, attr: str) -> float | None:
        values = [getattr(s, attr) for s in self.usable if getattr(s, attr) is not None]
        return max(values, default=None)

    @property
    def largest_change_detected(self) -> float | None:
        return self._largest("largest_change_detected")

    @property
    def largest_change_undetected(self) -> float | None:
        return self._largest("largest_change_undetected")

    @property
    def largest_change(self) -> float:
        """The largest factor, up or down, by which any site's median annual total moved."""
        factors = [max(s.ratio_max["E_t_yr"], 1 / s.ratio_min["E_t_yr"]) for s in self.usable]
        return max(factors, default=float("nan"))

    def manifest(self) -> dict:
        return {
            "baseline_ok": self.baseline_ok,
            "n_sites": self.n_sites,
            "n_scenarios": len(self.scenarios),
            "n_usable": len(self.usable),
            "order_held": self.order_held,
            "largest_change": self.largest_change,
            "largest_change_detected": self.largest_change_detected,
            "largest_change_undetected": self.largest_change_undetected,
            "lowest_rank_correlation": self.lowest_rank_correlation,
            "status_changes": self.status_changes,
            "scenarios": [asdict(s) for s in self.scenarios],
        }


def evaluate(table: pd.DataFrame) -> SensitivityResult:
    """Compare every scenario in ``table`` (from ``run``) with the baseline."""
    base = table[table["scenario"] == BASELINE].set_index("site_id").sort_index()
    if base.empty:
        raise ValueError("no baseline scenario to compare with")
    results = []
    for name, rows in table[table["scenario"] != BASELINE].groupby("scenario", sort=False):
        s = rows.set_index("site_id").reindex(base.index)
        e, e0 = s["E_t_yr_med"], base["E_t_yr_med"]
        order, order0 = list(e.sort_values().index), list(e0.sort_values().index)
        ratios = {q: s[f"{q}_med"] / base[f"{q}_med"] for q in QUANTITIES}
        factor = np.maximum(ratios["E_t_yr"], 1 / ratios["E_t_yr"])
        detected = base["n_detections"] > 0 if "n_detections" in base else None
        results.append(
            ScenarioResult(
                scenario=str(name),
                diag_ok=bool(rows["diag_ok"].all()),
                n_sites=len(base),
                rank_correlation=_spearman(e, e0),
                same_order=order == order0,
                same_top=order[-1] == order0[-1],
                inside_baseline_range=int(
                    ((e >= base["E_t_yr_lo"]) & (e <= base["E_t_yr_hi"])).sum()
                ),
                status_changes=int(
                    (
                        (s["status"] == "insufficient_data")
                        != (base["status"] == "insufficient_data")
                    ).sum()
                ),
                ratio_min={q: float(r.min()) for q, r in ratios.items()},
                ratio_max={q: float(r.max()) for q, r in ratios.items()},
                largest_change_detected=_max(factor, detected),
                largest_change_undetected=_max(factor, None if detected is None else ~detected),
            )
        )
    return SensitivityResult(
        baseline_ok=bool(base["diag_ok"].all()), n_sites=len(base), scenarios=results
    )
