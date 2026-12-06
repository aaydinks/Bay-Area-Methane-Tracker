"""Gate 5: the before/after test at fake check dates on the real pass schedules (ADR 0039).

Every chosen landfill gets a fake check date on the first of each month, wherever both
12-month windows fit inside the span of the passes. Nothing is known to have happened on
those dates, so any "drop" or "rise" the test calls there is a false call of the test, not a
statement about the landfill. The test is the one ``mw repair run`` uses: the same windows,
gap, window rule and call rule, with the other chosen landfills as controls and the one given
the fake date left out of its own controls.

Dates a month apart at one landfill share almost all their passes, so they are not separate
evidence. The share of false calls is judged only when enough fake dates with windows that do
not overlap were judged (``repair.placebo.min_independent_units``); otherwise the result reads
"too few passes to judge", never a pass.

The committed report holds overall figures only. The table with one row per fake date goes to
``data/processed/validation/placebo/``, which is not committed or published (ADR 0017, ADR 0038).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from methanewatch.config import (
    InstrumentsConfig,
    ModelConfig,
    PlaceboSettings,
    ProjectConfig,
    RepairWindows,
)
from methanewatch.repair.model import Repair, RepairResult, assign_periods, to_utc

Verifier = Callable[[pd.DataFrame, Repair, list[str], int], RepairResult]

CALLED = ("drop", "rise")
DIAG_FAILED = "fit failed diagnostics"


def _window(windows: RepairWindows) -> timedelta:
    # The same length assign_periods uses
    return timedelta(days=round(windows.window_months * 30.4375))


def fake_dates(
    detections: pd.DataFrame, windows: RepairWindows, step_months: int
) -> pd.DatetimeIndex:
    """The first of every ``step_months``-th month whose two windows fit inside the passes."""
    if detections.empty:
        return pd.DatetimeIndex([], tz="UTC")
    w = _window(windows)
    t = pd.to_datetime(detections["acquired_utc"], utc=True)
    first = t.min() + w
    last = t.max() - w - timedelta(days=windows.gap_days)
    start = first.normalize() + pd.offsets.MonthBegin(0)  # roll forward to a first of month
    if start > last:
        return pd.DatetimeIndex([], tz="UTC")
    return pd.date_range(start, last, freq=f"{step_months}MS")


def near_real_check(
    site_id: str, date: pd.Timestamp, checks: Sequence[Repair], windows: RepairWindows
) -> bool:
    """True when the fake date sits inside a real check's windows at the same site, or the
    real check's dates sit inside the fake date's windows."""
    w, gap = _window(windows), timedelta(days=windows.gap_days)
    fake_lo, fake_hi = date - w, date + gap + w
    for c in checks:
        if c.site_id != site_id:
            continue
        u = timedelta(days=windows.date_uncertainty_days[c.date_confidence])
        start, end = to_utc(c.date_start), to_utc(c.date_end or c.date_start)
        if start - u - w <= date <= end + gap + u + w:
            return True
        if fake_lo <= start <= fake_hi or fake_lo <= end <= fake_hi:
            return True
    return False


def units(
    detections: pd.DataFrame,
    sites: Sequence[str],
    checks: Sequence[Repair],
    windows: RepairWindows,
    step_months: int,
) -> pd.DataFrame:
    """One row per (site, fake date): passes in each window and whether it may be fitted."""
    dates = fake_dates(detections, windows, step_months)
    rows = []
    for site in sorted(sites):
        own = detections[detections["site_id"] == site]
        for d in dates:
            rep = Repair(site_id=site, date_start=d.to_pydatetime(), repair_id="placebo")
            n = assign_periods(own, rep, windows).groupby("period").size()
            rows.append(
                {
                    "site_id": site,
                    "fake_date": d,
                    "n_before": int(n.get("before", 0)),
                    "n_after": int(n.get("after", 0)),
                    "near_real_check": near_real_check(site, d, checks, windows),
                }
            )
    cols = ["site_id", "fake_date", "n_before", "n_after", "near_real_check"]
    out = pd.DataFrame(rows, columns=cols)
    enough = out[["n_before", "n_after"]].min(axis=1) >= windows.min_overpasses_per_window
    return out.assign(meets_window_rule=enough, qualifies=enough & ~out["near_real_check"])


def independent_count(judged: pd.DataFrame, windows: RepairWindows) -> int:
    """Most fake dates, per site, whose windows do not overlap, summed over sites.

    Taking the earliest date and then the next one at least two windows and the gap later
    gives the largest such set for windows of one length.
    """
    span = 2 * _window(windows) + timedelta(days=windows.gap_days)
    total = 0
    for _, g in judged.groupby("site_id"):
        last = None
        for d in sorted(g["fake_date"]):
            if last is None or d - last >= span:
                total += 1
                last = d
    return total


def fit_units(
    detections: pd.DataFrame,
    table: pd.DataFrame,
    sites: Sequence[str],
    verify: Verifier,
    *,
    seed: int,
    max_fits: int,
    progress: bool = True,
) -> pd.DataFrame:
    """Run the test at every qualifying fake date (a seeded draw of ``max_fits`` if more).

    Each date's sampler seed is drawn in table order before any are dropped, so a cap never
    changes the seed of a date that is fitted.
    """
    rng = np.random.default_rng(seed)
    table = table.reset_index(drop=True)
    seeds = rng.integers(2**31, size=len(table))
    candidates = np.flatnonzero(table["qualifies"].to_numpy())
    if len(candidates) > max_fits:
        candidates = np.sort(rng.choice(candidates, size=max_fits, replace=False))
    out = table.assign(
        fitted=False, call=pd.NA, reason=pd.NA, effect_med=np.nan, effect_lo=np.nan,
        effect_hi=np.nan, p_decrease=np.nan,
    )  # fmt: skip
    for k, i in enumerate(candidates, 1):
        row = table.loc[i]
        rep = Repair(
            site_id=row["site_id"],
            date_start=row["fake_date"].to_pydatetime(),
            repair_id=f"placebo-{row['site_id']}-{row['fake_date']:%Y%m}",
        )
        controls = [s for s in sites if s != row["site_id"]]
        res = verify(detections, rep, controls, int(seeds[i]))
        out.loc[i, ["fitted", "call", "reason"]] = [True, res.call, res.reason]
        out.loc[i, ["effect_med", "effect_lo", "effect_hi", "p_decrease"]] = [
            np.nan if v is None else v
            for v in (res.effect_med, res.effect_lo, res.effect_hi, res.p_decrease)
        ]
        if progress:
            print(f"fake date {k}/{len(candidates)}: {res.call}", flush=True)
    return out


@dataclass(frozen=True)
class Gate5Result:
    """Overall figures only: nothing here names a landfill or gives one its own figure."""

    n_sites: int
    n_tried: int
    n_near_real_check: int
    n_meet_window_rule: int
    n_qualified: int
    n_fitted: int
    n_failed_diagnostics: int
    n_other_insufficient: int
    n_judged: int
    n_called: int
    n_drop: int
    n_rise: int
    share_called: float | None
    wilson_lo: float
    wilson_hi: float
    n_independent: int
    n_sites_judged: int
    min_independent_units: int
    max_false_call_share: float
    call_probability: float
    judged: bool
    passed: bool

    @property
    def status(self) -> str:
        if not self.judged:
            return "not-judged"
        return "pass" if self.passed else "fail"


def evaluate(table: pd.DataFrame, windows: RepairWindows) -> Gate5Result:
    from methanewatch.validate.synthetic import wilson

    p: PlaceboSettings = windows.placebo
    fitted = table[table["fitted"].astype(bool)]
    insufficient = fitted[fitted["call"] == "insufficient_data"]
    judged = fitted[fitted["call"] != "insufficient_data"]
    called = judged["call"].isin(CALLED)
    k, n = int(called.sum()), len(judged)
    lo, hi = wilson(k, n)
    share = k / n if n else None
    n_ind = independent_count(judged, windows)
    is_judged = n_ind >= p.min_independent_units
    n_diag = int((insufficient["reason"] == DIAG_FAILED).sum())
    return Gate5Result(
        n_sites=int(table["site_id"].nunique()),
        n_tried=len(table),
        n_near_real_check=int(table["near_real_check"].sum()),
        n_meet_window_rule=int(table["meets_window_rule"].sum()),
        n_qualified=int(table["qualifies"].sum()),
        n_fitted=len(fitted),
        n_failed_diagnostics=n_diag,
        n_other_insufficient=len(insufficient) - n_diag,
        n_judged=n,
        n_called=k,
        n_drop=int((judged["call"] == "drop").sum()),
        n_rise=int((judged["call"] == "rise").sum()),
        share_called=share,
        wilson_lo=lo,
        wilson_hi=hi,
        n_independent=n_ind,
        n_sites_judged=int(judged["site_id"].nunique()),
        min_independent_units=p.min_independent_units,
        max_false_call_share=p.max_false_call_share,
        call_probability=windows.call_probability,
        judged=is_judged,
        passed=bool(is_judged and share is not None and share <= p.max_false_call_share),
    )


HEADLINE = {
    "pass": "PASS",
    "fail": "FAIL",
    "not-judged": "NOT JUDGED (too few passes to judge)",
}


def report_lines(res: Gate5Result, run_id: str, context: dict) -> list[str]:
    """The public report: overall figures, never one landfill's figure."""
    share = "none judged" if res.share_called is None else f"{res.share_called:.3f}"
    w = context["windows"]
    if res.judged:
        verdict = (
            f"{res.n_called} of {res.n_judged} judged fake dates were called, a share of "
            f"**{share}** against the pass mark of {res.max_false_call_share:.2f}."
        )
    else:
        verdict = (
            f"Only {res.n_independent} judged fake dates have windows that do not overlap; the "
            f"share is judged from {res.min_independent_units}. Below that, even a run with no "
            "false calls could not show the rate is under the pass mark. The figures below are "
            "reported as they came out and are not a verdict."
        )
    left = context["instruments_left_out"]
    left_text = ""
    if left:
        left_text = " Left out: " + "; ".join(
            f"{k} ({v['reason']})" for k, v in sorted(left.items())
        )
        left_text += "."
    lines = [
        f"# Gate 5: placebo checks on the real pass schedules ({run_id})",
        "",
        f"**Result: {HEADLINE[res.status]}**. {verdict}",
        "",
        "Each chosen landfill is given a fake check date on the first of each month. Nothing is "
        'known to have happened on those dates, so a "drop" or "rise" called there is a '
        "false call of the test. It says nothing about the landfill. See ADR 0039.",
        "",
        "## What was run",
        "",
        f"- Landfills: {res.n_sites}, {context['selection_text']}. Each one's fake dates are "
        "tested against the others as controls, leaving it out of its own controls.",
        f"- Instruments used: {', '.join(context['instruments'])}.{left_text}",
        f"- Windows: {w['window_months']} months on each side, a {w['gap_days']}-day gap, at "
        f"least {w['min_overpasses_per_window']} usable passes in each window at the landfill "
        "given the fake date.",
        f"- Call rule: drop if P(decrease) >= {res.call_probability}, rise if P(decrease) <= "
        f"{1 - res.call_probability:.3f}; intervals at 90% (ADR 0006).",
        f"- Real dated checks in the registry: {context['n_real_checks']}. A fake date inside "
        "a real check's windows at the same landfill, or with a real check inside its own "
        "windows, is not used.",
        "",
        "## Counts",
        "",
        "| | Fake dates |",
        "|---|---|",
        f"| Tried (landfills x months) | {res.n_tried} |",
        f"| Too close to a real dated check | {res.n_near_real_check} |",
        f"| Meet the window rule | {res.n_meet_window_rule} |",
        f"| Qualify (window rule, away from real checks) | {res.n_qualified} |",
        f"| Fitted | {res.n_fitted} |",
        f"| Fit failed its sampler checks | {res.n_failed_diagnostics} |",
        f"| Not judged for another reason | {res.n_other_insufficient} |",
        f"| Judged | {res.n_judged} |",
        f"| Called (drop or rise) | {res.n_called} ({res.n_drop} drop, {res.n_rise} rise) |",
        f"| Judged, with windows that do not overlap | {res.n_independent} |",
        "",
        f"Judged fake dates came from {res.n_sites_judged} of the {res.n_sites} landfills.",
        "",
        "## False calls",
        "",
        f"- Share of judged fake dates called (drop or rise): **{share}**",
        f"- 95% Wilson interval: {res.wilson_lo:.3f} to {res.wilson_hi:.3f} (optimistic: "
        "fake dates at one landfill share most of their passes)",
        f"- Gate 5 threshold: {res.max_false_call_share:.2f}",
        f"- Judged from: {res.min_independent_units} judged fake dates with windows that do not "
        "overlap",
        "",
        "The table with one row per fake date is not published. It is written to "
        f"`data/processed/validation/placebo/{run_id}.parquet`.",
    ]
    if context.get("provisional"):
        lines += [
            "",
            "Detection curves not yet confirmed: "
            + ", ".join(context["unconfirmed_pod"])
            + ". PROVISIONAL.",
        ]
    return lines


def write(
    res: Gate5Result,
    table: pd.DataFrame,
    run_id: str,
    context: dict,
    extra: dict,
    out_root: Path,
    processed: Path,
) -> Path:
    """The public report under ``out_root/placebo``; the per-date table and the full run
    manifest under ``processed/validation/placebo``."""
    from methanewatch.provenance import run_manifest

    private = processed / "validation" / "placebo"
    private.mkdir(parents=True, exist_ok=True)
    table.to_parquet(private / f"{run_id}.parquet")
    public = run_manifest(run_id, extra={"kind": "real", "gate5": asdict(res), **context})
    full = {**public, **extra}
    (private / f"{run_id}.json").write_text(json.dumps(full, indent=2, default=str))
    out = out_root / "placebo"
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.dumps(public, indent=2, default=str)
    path = out / f"{run_id}.md"
    lines = report_lines(res, run_id, context)
    path.write_text("\n".join([*lines, "", "## Run manifest", "", "```json", manifest, "```", ""]))
    return path


def run_real(
    project: ProjectConfig,
    cfg: ModelConfig,
    instruments: InstrumentsConfig,
    out_root: Path,
    *,
    allow_unconfirmed: bool = False,
    include_unsearched: Iterable[str] = (),
    sites: Iterable[str] = (),
    tiers: Iterable[str] = (),
    fit_run_id: str | None = None,
    max_fits: int | None = None,
    verify: Verifier | None = None,
) -> Gate5Result:
    """Gate 5 on ``interim/detections.parquet``.

    The landfills are chosen as ``mw repair run`` chooses its controls: by ``fit_run_id``
    (the sites a model run recorded), or by ``sites`` and ``tiers``. With no choice it takes
    the official fit's sites (``publish.official_model_run``), the fit whose figures the
    repair test would be read against. A choice spanning several regions stops: the repair
    test has no region term (ADR 0023).
    """
    from methanewatch.model import siteselect
    from methanewatch.model.run import ConfigNotReadyError, select_searched, select_sites
    from methanewatch.provenance import new_id
    from methanewatch.repair import run as repair_run

    sites, tiers = tuple(sites), tuple(tiers)
    if not (fit_run_id or sites or tiers):
        fit_run_id = project.publish.official_model_run
    interim = project.resolve(project.paths.interim)
    det_path = interim / "detections.parquet"
    if not det_path.exists():
        raise FileNotFoundError(f"missing {det_path}; run `mw coverage build` first")
    if cfg.grid.q_min_kg_hr is None:
        raise ConfigNotReadyError("set model.grid.q_min_kg_hr (the emission floor) first")
    det = pd.read_parquet(det_path)
    if fit_run_id:
        sites = tuple(repair_run.fit_sites(project, fit_run_id, bool(sites or tiers)))
    chosen = select_sites(interim, det, sites, tiers)
    region_of = siteselect.site_regions(interim)
    if region_of is not None:
        regions = sorted({r for r in region_of.reindex(chosen.site_ids).dropna() if r})
        if len(regions) > 1:
            raise ConfigNotReadyError(
                f"the chosen sites lie in several regions ({', '.join(regions)}); the repair "
                "test has no region term yet (ADR 0023), so choose sites of one region"
            )
    sel = select_searched(interim, chosen.detections, instruments, include_unsearched)
    det = sel.detections
    chosen_sites = sorted(set(chosen.site_ids) & set(det["site_id"]))
    cov = repair_run.site_covariates(project, cfg, chosen_sites)
    if verify is None:
        settings = repair_run.real_settings(
            project, cfg, instruments, sel.used, cov, allow_unconfirmed
        )
        verify = settings.verify

    registry = project.resolve(project.paths.registry)
    checks = repair_run.load_checks(pd.read_csv(registry / "checks.csv"))
    windows = project.repair
    table = units(det, chosen_sites, checks, windows, windows.placebo.step_months)
    cap = max_fits or windows.placebo.max_fits
    table = fit_units(det, table, chosen_sites, verify, seed=cfg.sampler.seed, max_fits=cap)
    res = evaluate(table, windows)

    run_id = new_id("placebo")
    if fit_run_id:
        selection_text = f"the sites of model run {fit_run_id}"
    else:
        asked = [f"tier {t}" for t in chosen.tiers] + [f"site {s}" for s in chosen.sites]
        selection_text = "chosen by " + (", ".join(asked) or "default (one tier)")
    unconfirmed = instruments.unconfirmed(sel.used)
    context = {
        "selection_text": selection_text,
        "sites_from_fit": fit_run_id,
        "sites": chosen_sites,
        "site_selection": chosen.manifest()["site_selection"],
        "instruments": sel.used,
        "instruments_left_out": sel.left_out,
        "included_unsearched": sel.included_unsearched,
        "covariates": cov.manifest() if cov is not None else None,
        "n_real_checks": len(checks),
        "windows": windows.model_dump(),
        "max_fits": cap,
        "seed": cfg.sampler.seed,
        "provisional": bool(unconfirmed),
        "unconfirmed_pod": unconfirmed,
    }
    # Kept out of the public report: the sites left out by name, and the plume table sizes
    private = {**sel.manifest(), "sites_not_selected": chosen.not_selected}
    processed = project.resolve(project.paths.processed)
    path = write(res, table, run_id, context, private, out_root, processed)
    print(f"wrote {path}")
    return res
