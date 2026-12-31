"""Phase gates and the five validation tests (PLAN section 8).

Each writes reports/validation/<name>/<run_id>.md and returns False on failure.
"""

from __future__ import annotations


def gate1_plume_table() -> bool:
    import pandas as pd

    from methanewatch.config import load_project
    from methanewatch.sites.registry import missing_polygons
    from methanewatch.validate import gate1

    project = load_project()
    interim = project.resolve(project.paths.interim)
    registry_dir = project.resolve(project.paths.registry)
    needed = ["plumes_attributed.parquet", "overpasses.parquet", "unmatched_plumes.parquet"]
    missing = [n for n in needed if not (interim / n).exists()]
    if missing:
        raise FileNotFoundError(f"run `mw coverage build` first; missing {missing}")
    sites = pd.read_csv(registry_dir / "sites.csv", dtype=str)
    pilots = sites.loc[sites["tier"] == "pilot", "site_id"].tolist()
    table = gate1.counts_by_year(
        pd.read_parquet(interim / "plumes_attributed.parquet"),
        pd.read_parquet(interim / "overpasses.parquet"),
        pilots,
    )
    result = gate1.evaluate(table, pilots, missing_polygons(registry_dir))
    out_root = project.resolve(project.paths.reports) / "validation"
    unmatched = len(pd.read_parquet(interim / "unmatched_plumes.parquet"))
    report = gate1.write_report(table, result, out_root, unmatched=unmatched)
    print(f"wrote {report}")
    return result.passed


def gate2_s2_reproduction(
    *, offline: bool = False, workers: int = 4, skip_example: bool = False
) -> bool:
    """Gate 2 (decision record 0048). True when Sentinel-2 reproduces a Carbon Mapper plume,
    or, with no local match, when the plan's fallback on a published plume is met."""
    from methanewatch.validate import gate2

    project, out_root = _out_root()
    return gate2.run(
        project, out_root, offline=offline, workers=workers, skip_example=skip_example
    ).passed


def synthetic_recovery(
    n_replicates: int = 200,
    n_scenario_replicates: int = 20,
    covariates: tuple[str, ...] = (),
    no_rate_share: float | None = None,
) -> bool:
    """A ``no_rate_share`` other than the configured one is a trial: its report goes to
    ``reports/trials``, since everything in ``reports/validation`` is published."""
    from methanewatch.config import load_project
    from methanewatch.validate import synthetic

    project = load_project()
    folder = "validation" if no_rate_share is None else "trials"
    return synthetic.gate(
        n_replicates,
        project.resolve(project.paths.reports) / folder,
        n_scenario_replicates=n_scenario_replicates,
        covariates=covariates,
        no_rate_share=no_rate_share,
    ).passed


def synthetic_recovery_at_scale(
    n_replicates: int = 200, no_rate_share: float | None = None
) -> bool:
    """Gate 3 with the sites, regions and pass counts of a fit of every registry site.

    Reads only the counts from ``interim/detections.parquet``, for the instruments a real fit
    would use. Writes to ``reports/trials``, not ``reports/validation``: everything in that
    folder is published as a method check (ADR 0021).
    """
    import pandas as pd

    from methanewatch.config import load_instruments, load_project
    from methanewatch.model import run, siteselect
    from methanewatch.validate import synthetic

    project = load_project()
    interim = project.resolve(project.paths.interim)
    path = interim / "detections.parquet"
    if not path.exists():
        raise FileNotFoundError(f"missing {path}; run `mw coverage build` first")
    tier_of, region_of = siteselect.site_tiers(interim), siteselect.site_regions(interim)
    if tier_of is None or region_of is None:
        raise FileNotFoundError("run `mw sites build` first: no tiers or regions for the sites")
    tiers = sorted(set(tier_of) - {""})
    chosen = run.select_sites(interim, pd.read_parquet(path), tiers=tiers)
    det = run.select_searched(interim, chosen.detections, load_instruments()).detections
    source = (
        f"usable passes of {', '.join(sorted(det['instrument'].unique()))} over the "
        f"{det['site_id'].nunique()} registry sites with any"
    )
    if "acquired_utc" in det:
        source += f", through {pd.to_datetime(det['acquired_utc']).max().date()}"
    layout = synthetic.layout_from_detections(det, region_of, source)
    out_root = project.resolve(project.paths.reports) / "trials"
    return synthetic.gate(n_replicates, out_root, layout=layout, no_rate_share=no_rate_share).passed


def _out_root():
    from methanewatch.config import load_project

    project = load_project()
    return project, project.resolve(project.paths.reports) / "validation"


def matched_pairs(max_days: float = 1.0) -> bool:
    """Writes the matched-pairs report. There is no pass threshold."""
    from methanewatch.validate import gate4

    project, out_root = _out_root()
    gate4.matched_pairs_report(project, out_root, max_days=max_days)
    return True


def holdout(
    n_folds: int = 5,
    *,
    synthetic: bool = False,
    allow_unconfirmed: bool = False,
    include_unsearched: tuple[str, ...] = (),
    run_id: str | None = None,
) -> bool:
    """On real passes this checks a model run: the named one, else the official fit in
    ``config/project.yaml``. ``include_unsearched`` with no run named keeps the older path,
    which builds its own selection from ``interim/detections.parquet``."""
    from methanewatch.validate import gate4

    project, out_root = _out_root()
    if synthetic:
        return gate4.holdout_synthetic(out_root, n_folds).passed
    if run_id is None and not include_unsearched:
        run_id = project.publish.official_model_run
    return gate4.holdout_real(
        project,
        out_root,
        n_folds,
        run_id=run_id,
        allow_unconfirmed=allow_unconfirmed,
        include_unsearched=include_unsearched,
    ).passed


def operator_comparison(run_id: str) -> bool:
    from methanewatch.validate import gate4

    project, out_root = _out_root()
    return gate4.operator_report(project, out_root, run_id).passed


def sensitivity(run_id: str | None = None, *, allow_unconfirmed: bool = False) -> bool:
    """Sensitivity runs for a model run: the named one, else the official fit in
    ``config/project.yaml``. Writes a report; there is no pass mark (ADR 0041)."""
    from methanewatch.validate import gate4

    project, out_root = _out_root()
    run_id = run_id or project.publish.official_model_run
    gate4.sensitivity_report(project, out_root, run_id, allow_unconfirmed=allow_unconfirmed)
    return True


def reproduce(run_id: str | None = None, *, allow_unconfirmed: bool = False) -> bool:
    """The repeat check (ADR 0045) for one model run, else for the official and screening fits
    named in ``config/project.yaml``. Writes a report per fit; True when every fit repeats."""
    from methanewatch.validate import reproduce as check

    project, out_root = _out_root()
    if run_id:
        runs = {"named": run_id}
    else:
        named = {
            "official": project.publish.official_model_run,
            "screening": project.publish.screening_model_run,
        }
        runs = {role: run for role, run in named.items() if run}
        if not runs:
            raise FileNotFoundError(
                "no model run to check: config/project.yaml names no official or screening fit; "
                "pass --run-id"
            )
    return check.report(project, out_root, runs, allow_unconfirmed=allow_unconfirmed).passed


def earlier_period(run_id: str | None = None, *, allow_unconfirmed: bool = False) -> None:
    """What the fit of the earlier aircraft passes rests on (ADR 0060): the named run, else
    ``publish.earlier_model_run``. No pass mark."""
    from methanewatch.validate import earlier

    project, out_root = _out_root()
    run_id = run_id or project.publish.earlier_model_run
    if not run_id:
        raise FileNotFoundError(
            "no fit to check: config/project.yaml names no earlier_model_run; pass --run-id"
        )
    earlier.report(project, out_root, run_id, allow_unconfirmed=allow_unconfirmed)


def detection_limits(
    run_id: str | None = None, *, allow_unconfirmed: bool = False, refit: bool = True
) -> bool:
    """The assumed detection curves beside Carbon Mapper's per-scene figures (ADR 0047), with
    a refit of one model run, else of the official and screening fits named in
    ``config/project.yaml``; ``refit=False`` writes the comparison alone. No pass mark."""
    from methanewatch.validate import detection_limits as check

    project, out_root = _out_root()
    runs: dict[str, str] = {}
    if refit and run_id:
        runs = {"named": run_id}
    elif refit:
        named = {
            "official": project.publish.official_model_run,
            "screening": project.publish.screening_model_run,
        }
        runs = {role: run for role, run in named.items() if run}
    check.report(project, out_root, runs, allow_unconfirmed=allow_unconfirmed)
    return True


def placebo(**kwargs) -> str:
    """Gate 5 on the real pass schedules: "pass", "fail" or "not-judged" (ADR 0039).

    Keyword arguments go to ``gate5.run_real`` (site choice, instruments, ``max_fits``).
    """
    from methanewatch.config import load_instruments, load_model
    from methanewatch.validate import gate5

    project, out_root = _out_root()
    return gate5.run_real(project, load_model(), load_instruments(), out_root, **kwargs).status
