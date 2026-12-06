"""Run the before/after test over every dated check (the remediation outcome).

For each row of ``data/registry/checks.csv`` (operator repairs, air district
inspections and notices, CARB plume notices; ADR 0010) this calls ``verify_repair`` with
every other chosen site as a control and adds the minimum detectable drop (MDE) for
that repair's own pass schedule. The controls are the sites the run was asked to use (by
tier or id, like ``mw model fit``), not every site in the registry:

1. Fit the persistence model to every site's "before" window to get typical
   parameters (posterior medians of f, mu, sigma).
2. Re-simulate detections on the real passes (same sites, instruments, times),
   cutting the treated site's emitting share by a factor after the repair date.
3. Run the same repair test on each simulation; the MDE is the mildest drop
   called in at least ``target`` of the fits.

Site covariates chosen in ``config/model.yaml`` (ADR 0008) enter all three
fits, so the MDE comes from the same model as the call.

An "inconclusive" outcome then reads as "a drop smaller than the MDE could not
have been seen", not "nothing changed". The outcomes are screening indications
for investigation; they say whether measured emissions changed after the dated
record, never why. An inspection or a notice is not expected to change emissions
by itself; the same test simply reports what followed it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.stats import truncnorm

from methanewatch import features, schemas
from methanewatch.config import (
    InstrumentsConfig,
    ModelConfig,
    PodCurve,
    ProjectConfig,
    RepairWindows,
    Sampler,
)
from methanewatch.model import persistence
from methanewatch.model.grid import LogRateGrid
from methanewatch.model.pod import pod
from methanewatch.repair.model import Repair, RepairResult, assign_periods, to_utc, verify_repair

POWER_FACTORS = (0.25, 0.5, 0.75)  # emitting share after / before: 75%, 50%, 25% drops
POWER_TARGET = 0.8


@dataclass(frozen=True)
class Settings:
    """Everything ``verify_repair`` needs besides the data."""

    grid: LogRateGrid
    curves: dict[str, PodCurve]
    release: dict[str, float]
    meas_sigma_log: dict[str, float]
    cfg: ModelConfig
    windows: RepairWindows
    sampler: Sampler
    allow_unconfirmed: bool = False
    covariates: features.Covariates | None = None

    def fit_sampler(self) -> Sampler:
        """``sampler``, with the covariate target_accept when covariates are in the fit."""
        active = self.covariates is not None and bool(self.covariates.names)
        return self.cfg.covariates.sampler(self.sampler, active=active)

    def verify(self, det: pd.DataFrame, rep: Repair, controls: list[str], seed: int):
        return verify_repair(
            det,
            rep,
            controls,
            grid=self.grid,
            curves=self.curves,
            release=self.release,
            meas_sigma_log=self.meas_sigma_log,
            cfg=self.cfg,
            windows=self.windows,
            sampler=self.sampler,
            seed=seed,
            allow_unconfirmed=self.allow_unconfirmed,
            covariates=self.covariates,
        )


def load_checks(table: pd.DataFrame) -> list[Repair]:
    """Validated registry rows (``checks.csv``) as ``Repair`` objects."""
    df = schemas.checks.validate(table)
    return [
        Repair(
            site_id=r.site_id,
            date_start=r.date_start.to_pydatetime(),
            date_end=None if pd.isna(r.date_end) else r.date_end.to_pydatetime(),
            repair_id=r.check_id,
            date_confidence=r.date_confidence,
            check_type=r.check_type,
        )
        for r in df.itertuples()
    ]


def baseline_params(labelled: pd.DataFrame, settings: Settings, seed: int) -> pd.DataFrame:
    """Posterior medians of f, mu and sigma per site from the "before" window."""
    before = labelled[labelled["period"] == "before"]
    data = persistence.prepare(
        before,
        settings.grid,
        settings.curves,
        release=settings.release,
        meas_sigma_log=settings.meas_sigma_log,
        allow_unconfirmed=settings.allow_unconfirmed,
    )
    model = persistence.build_model(
        data, settings.cfg.priors, settings.covariates, beta_sd=settings.cfg.covariates.beta_sd
    )
    idata = persistence.fit(model, settings.fit_sampler(), seed=seed)
    f = np.median(persistence.posterior_draws(idata, "f"), axis=0)
    mu = np.median(persistence.posterior_draws(idata, "mu"), axis=0)
    sigma = float(np.median(persistence.posterior_draws(idata, "sigma")))
    return pd.DataFrame({"site_id": data.site_ids, "f": f, "mu": mu, "sigma": sigma})


def simulate_on_schedule(
    passes: pd.DataFrame,
    params: pd.DataFrame,
    settings: Settings,
    rng: np.random.Generator,
    *,
    treated: str | None = None,
    after: pd.Timestamp | None = None,
    factor: float = 1.0,
) -> pd.DataFrame:
    """New detections on the real passes; ``treated``'s f times ``factor`` from ``after``."""
    # Site covariates need no handling here: the per-site f and mu from
    # baseline_params already include each site's covariate shift, and a site's
    # covariates are the same before and after the repair.
    p = params.set_index("site_id").loc[passes["site_id"]]
    f = p["f"].to_numpy().copy()
    if treated is not None:
        cut = (passes["site_id"] == treated).to_numpy() & (
            passes["acquired_utc"] >= after
        ).to_numpy()
        f[cut] *= factor
    mu, sigma = p["mu"].to_numpy(), p["sigma"].to_numpy()
    lo, hi = settings.grid.x[0], settings.grid.x[-1]
    log_q = truncnorm.rvs(
        (lo - mu) / sigma, (hi - mu) / sigma, loc=mu, scale=sigma, random_state=rng
    )
    q = np.exp(log_q)
    inst = passes["instrument"]
    q50 = inst.map(lambda j: settings.curves[j].q50_kg_hr).to_numpy(float)
    w = inst.map(lambda j: settings.curves[j].w).to_numpy(float)
    rel = inst.map(settings.release).to_numpy(float)
    tau = inst.map(settings.meas_sigma_log).to_numpy(float)
    emitting = rng.random(len(passes)) < f
    detected = emitting & (rng.random(len(passes)) < rel * pod(q, q50, w))
    q_obs = np.where(detected, q * np.exp(rng.normal(0, tau)), np.nan)
    return passes[["overpass_id", "site_id", "instrument", "acquired_utc"]].assign(
        detected=detected,
        q_obs_kg_hr=q_obs,
        q_sigma_log=np.where(detected, tau, np.nan),
    )


def power_curve(
    passes: pd.DataFrame,
    repair: Repair,
    controls: list[str],
    params: pd.DataFrame,
    settings: Settings,
    rng: np.random.Generator,
    *,
    factors: Sequence[float] = POWER_FACTORS,
    n_fits: int = 15,
) -> pd.DataFrame:
    """Share of simulated fits called "drop" for each injected factor."""
    after = to_utc(repair.date_end or repair.date_start)
    rows = []
    for factor in factors:
        calls = []
        for _ in range(n_fits):
            sim = simulate_on_schedule(
                passes, params, settings, rng, treated=repair.site_id, after=after, factor=factor
            )
            res = settings.verify(sim, repair, controls, int(rng.integers(2**31)))
            calls.append(res.call)
        rows.append(
            {
                "factor": factor,
                "n_fits": n_fits,
                "p_drop": float(np.mean([c == "drop" for c in calls])),
                "n_insufficient": int(sum(c == "insufficient_data" for c in calls)),
            }
        )
    return pd.DataFrame(rows)


def mde_pct(power: pd.DataFrame, target: float = POWER_TARGET) -> float | None:
    """Mildest tested drop (in %) called in at least ``target`` of fits; None if none was."""
    ok = power[power["p_drop"] >= target]
    if ok.empty:
        return None
    return float(round((1 - ok["factor"].max()) * 100, 1))


def outcome_row(rep: Repair, res: RepairResult, mde: float | None, run_id: str) -> dict:
    d = asdict(res)
    d["controls"] = ";".join(d["controls"])
    return {
        **d,
        "check_type": rep.check_type,
        "date_start": pd.Timestamp(rep.date_start),
        "date_confidence": rep.date_confidence,
        "mde_pct": mde,
        "run_id": run_id,
    }


def run_all(
    repairs: list[Repair],
    detections: pd.DataFrame,
    settings: Settings,
    *,
    run_id: str,
    seed: int = 0,
    n_power_fits: int = 15,
    progress: bool = True,
    control_sites: Sequence[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Outcomes (one row per repair) and the power curves behind each MDE.

    Each repair's controls are the other sites of ``control_sites``, or of ``detections``
    when it is None.
    """
    rng = np.random.default_rng(seed)
    sites = (
        sorted(detections["site_id"].unique()) if control_sites is None else sorted(control_sites)
    )
    rows, curves = [], []
    for rep in repairs:
        controls = [s for s in sites if s != rep.site_id]
        res = settings.verify(detections, rep, controls, int(rng.integers(2**31)))
        mde = None
        if res.call != "insufficient_data":
            passes = assign_periods(
                detections[detections["site_id"].isin([rep.site_id, *controls])],
                rep,
                settings.windows,
            )
            params = baseline_params(passes, settings, int(rng.integers(2**31)))
            passes = passes[passes["site_id"].isin(params["site_id"])]
            curve = power_curve(passes, rep, controls, params, settings, rng, n_fits=n_power_fits)
            curves.append(curve.assign(repair_id=rep.repair_id))
            mde = mde_pct(curve)
        rows.append(outcome_row(rep, res, mde, run_id))
        if progress:
            print(f"{rep.repair_id}: {res.call}, MDE {mde}", flush=True)
    outcomes = schemas.repair_outcomes.validate(pd.DataFrame(rows))
    power = pd.concat(curves, ignore_index=True) if curves else pd.DataFrame()
    return outcomes, power


def site_covariates(
    project: ProjectConfig, cfg: ModelConfig, sites: Sequence[str]
) -> features.Covariates | None:
    """The configured covariates over ``sites``, or None when the list is empty."""
    if not cfg.covariates.names:
        return None
    path = project.resolve(project.paths.interim) / "site_features.parquet"
    if not path.exists():
        raise FileNotFoundError(f"missing {path}; run `mw features build` first")
    table = pd.read_parquet(path)
    return features.design(table[table["site_id"].isin(sites)], cfg.covariates.names)


def real_settings(
    project: ProjectConfig,
    cfg: ModelConfig,
    instruments: InstrumentsConfig,
    used: Sequence[str],
    covariates: features.Covariates | None,
    allow_unconfirmed: bool,
) -> Settings:
    """``Settings`` from the real instrument settings of the instruments in ``used``."""
    from methanewatch.model.run import ConfigNotReadyError

    inst = {k: instruments.instruments[k] for k in used}
    unset = [k for k, v in inst.items() if not v.pod.is_set or v.meas_sigma_log.value is None]
    if unset:
        raise ConfigNotReadyError(f"instrument settings missing for: {unset}")
    return Settings(
        grid=LogRateGrid.build(cfg.grid.q_min_kg_hr, cfg.grid.q_max_kg_hr, cfg.grid.n_points),
        curves={k: v.pod for k, v in inst.items()},
        release={k: v.release_prob.value for k, v in inst.items()},
        meas_sigma_log={k: v.meas_sigma_log.value for k, v in inst.items()},
        cfg=cfg,
        windows=project.repair,
        sampler=cfg.sampler,
        allow_unconfirmed=allow_unconfirmed,
        covariates=covariates,
    )


def fit_sites(project: ProjectConfig, run_id: str, other_choice: bool) -> list[str]:
    """The sites the model run ``run_id`` recorded in its manifest."""
    import json

    from methanewatch.model.run import ConfigNotReadyError

    if other_choice:
        raise ConfigNotReadyError(
            "choose the sites with --fit, or with --tier and --site, not both"
        )
    path = project.resolve(project.paths.processed) / "runs" / f"{run_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"missing {path}; --fit takes a model run id")
    recorded = json.loads(path.read_text()).get("sites") or []
    if not recorded:
        raise ConfigNotReadyError(f"model run {run_id} does not record its sites")
    return sorted(recorded)


def run_real(
    project: ProjectConfig,
    cfg: ModelConfig,
    instruments: InstrumentsConfig,
    *,
    allow_unconfirmed: bool = False,
    include_unsearched: Iterable[str] = (),
    sites: Iterable[str] = (),
    tiers: Iterable[str] = (),
    fit_run_id: str | None = None,
    n_power_fits: int = 15,
    seed: int = 0,
) -> str:
    """Outcomes for ``data/registry/checks.csv`` on ``interim/detections.parquet``.

    Like ``mw model fit``, it leaves out instruments whose plume search has not run, unless
    named in ``include_unsearched``, and the manifest says so (ADR 0016). ``sites`` and
    ``tiers`` choose the control sites the same way that command chooses the sites to fit
    (``model.siteselect``), and ``fit_run_id`` chooses the sites a model run recorded, so the
    controls are those of the fit being tested (ADR 0021). A check at a site outside the choice
    is still tested, against those controls.
    """
    import json

    from methanewatch.model.run import ConfigNotReadyError, select_searched, select_sites
    from methanewatch.provenance import new_id, run_manifest

    registry = project.resolve(project.paths.registry)
    repairs = load_checks(pd.read_csv(registry / "checks.csv"))
    if not repairs:
        raise FileNotFoundError(f"no checks in {registry / 'checks.csv'}; every row needs a source")
    interim = project.resolve(project.paths.interim)
    det_path = interim / "detections.parquet"
    if not det_path.exists():
        raise FileNotFoundError(f"missing {det_path}; run `mw coverage build` first")
    det = pd.read_parquet(det_path)
    if cfg.grid.q_min_kg_hr is None:
        raise ConfigNotReadyError("set model.grid.q_min_kg_hr (the emission floor) first")
    if fit_run_id:
        sites = fit_sites(project, fit_run_id, bool(tuple(sites) or tuple(tiers)))
    chosen = select_sites(interim, det, sites, tiers)
    if chosen.explicit:
        # The checked sites keep their own passes; only the controls are limited
        checked = {r.site_id for r in repairs}
        det = det[det["site_id"].isin(set(chosen.site_ids) | checked)].reset_index(drop=True)
    sel = select_searched(interim, det, instruments, include_unsearched)
    det = sel.detections
    used = sel.used
    cov = site_covariates(project, cfg, sorted(det["site_id"].unique()))
    settings = real_settings(project, cfg, instruments, used, cov, allow_unconfirmed)
    run_id = new_id("repairs")
    # Controls come from the chosen sites that still have passes after the instrument selection
    controls = sorted(set(chosen.site_ids) & set(det["site_id"])) if chosen.explicit else None
    outcomes, power = run_all(
        repairs,
        det,
        settings,
        run_id=run_id,
        seed=seed,
        n_power_fits=n_power_fits,
        control_sites=controls,
    )
    out = project.resolve(project.paths.processed) / "repair_outcomes"
    out.mkdir(parents=True, exist_ok=True)
    outcomes.to_parquet(out / f"{run_id}.parquet")
    if len(power):
        power.to_parquet(out / f"{run_id}-power.parquet")
    provisional = bool(instruments.unconfirmed(used))
    manifest = run_manifest(
        run_id,
        extra={
            "kind": "repair_outcomes",
            "provisional": provisional,
            "unconfirmed_pod": instruments.unconfirmed(used),
            "n_checks": len(repairs),
            "check_types": sorted({r.check_type for r in repairs}),
            "n_power_fits": n_power_fits,
            "power_factors": list(POWER_FACTORS),
            "power_target": POWER_TARGET,
            "covariates": cov.manifest() if cov is not None else None,
            "instruments": used,
            "controls_from_fit": fit_run_id,
            **chosen.manifest(),
            **sel.manifest(),
        },
    )
    (out / f"{run_id}.json").write_text(json.dumps(manifest, indent=2, default=str))
    return run_id


def latest_outcomes(project: ProjectConfig) -> pd.DataFrame | None:
    """The newest outcome table, or None when no repair run exists yet."""
    out = project.resolve(project.paths.processed) / "repair_outcomes"
    runs = sorted(p for p in out.glob("repairs-*.parquet") if not p.stem.endswith("-power"))
    return pd.read_parquet(runs[-1]) if runs else None
