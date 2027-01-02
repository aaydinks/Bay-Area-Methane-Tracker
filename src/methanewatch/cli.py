"""Command-line entry point: ``mw <group> <command>``.

The Makefile and the end-to-end notebook call the same package functions.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any

import typer
from dotenv import load_dotenv

from methanewatch import __version__, config
from methanewatch.sentinel2.cloud_cli import cloud_app

# API keys (Carbon Mapper, Census) live in the git-ignored .env at the repo root.
load_dotenv(config.REPO_ROOT / ".env")

app = typer.Typer(no_args_is_help=True, help="Bay Area Landfill Methane Watch pipeline.")
config_app = typer.Typer(no_args_is_help=True, help="Inspect configuration.")
sites_app = typer.Typer(no_args_is_help=True, help="Site registry (phase 1).")
ingest_app = typer.Typer(no_args_is_help=True, help="Raw data pulls (phase 2).")
coverage_app = typer.Typer(no_args_is_help=True, help="Overpasses table (phase 2c).")
s2_app = typer.Typer(no_args_is_help=True, help="Sentinel-2 retrieval (phase 3).")
model_app = typer.Typer(no_args_is_help=True, help="Persistence model (phase 5).")
repair_app = typer.Typer(no_args_is_help=True, help="Repair verification (phase 6).")
validate_app = typer.Typer(no_args_is_help=True, help="Validation tests and phase gates.")
report_app = typer.Typer(no_args_is_help=True, help="Dashboard and publications (phase 7).")
wind_app = typer.Typer(no_args_is_help=True, help="10 m wind for plume quantification (phase 4).")
population_app = typer.Typer(no_args_is_help=True, help="Residents near each site (context only).")
datasets_app = typer.Typer(no_args_is_help=True, help="Committed copy of each source dataset.")
features_app = typer.Typer(no_args_is_help=True, help="Site traits for model covariates.")
publish_app = typer.Typer(no_args_is_help=True, help="Publish one run to the website's database.")
context_app = typer.Typer(no_args_is_help=True, help="Map layers about the region's air (context).")

for name, sub in [
    ("config", config_app),
    ("sites", sites_app),
    ("ingest", ingest_app),
    ("coverage", coverage_app),
    ("s2", s2_app),
    ("model", model_app),
    ("repair", repair_app),
    ("validate", validate_app),
    ("report", report_app),
    ("wind", wind_app),
    ("population", population_app),
    ("datasets", datasets_app),
    ("features", features_app),
    ("publish", publish_app),
    ("context", context_app),
]:
    app.add_typer(sub, name=name)
s2_app.add_typer(cloud_app, name="cloud")

Site = Annotated[str, typer.Option(help="site_id from the registry, e.g. newby-island")]
FitSites = Annotated[
    list[str] | None,
    typer.Option(
        "--site",
        help="Use this site (site_id). Repeat for several; adds to --tier. Recorded in the "
        "run manifest.",
    ),
]
FitTiers = Annotated[
    list[str] | None,
    typer.Option(
        "--tier",
        help="Use the sites of this registry tier, e.g. pilot. Repeat for several. Needed "
        "once the registry has sites of more than one tier. Recorded in the run manifest.",
    ),
]


def _run(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Call a pipeline step; report unbuilt steps instead of printing a traceback."""
    try:
        return fn(*args, **kwargs)
    except NotImplementedError as exc:
        typer.secho(f"not implemented yet: {exc}", fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(code=2) from exc


def _run_or_exit(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Like _run, but missing inputs exit with a message instead of a traceback."""
    try:
        return _run(fn, *args, **kwargs)
    except FileNotFoundError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc


def _warn_missing_scenes(counts: dict[str, Any]) -> None:
    from methanewatch.coverage import plume_gaps

    message = plume_gaps.warning(counts)
    if message:
        typer.secho(f"WARNING: {message}", fg=typer.colors.YELLOW, err=True)


def _gate(passed: bool) -> None:
    raise typer.Exit(code=0 if passed else 1)


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command()
def refresh(
    end: Annotated[str | None, typer.Option(help="YYYY-MM-DD, default today")] = None,
    skip: Annotated[
        list[str] | None, typer.Option(help="Source to leave out: emit, sentinel2, carbonmapper")
    ] = None,
    csv: Annotated[bool, typer.Option(help="Also write CSV copies to data/interim/csv")] = True,
) -> None:
    """Pull every source again and rebuild the interim tables. Safe to repeat on a schedule.

    Exits 1 if any step failed; the tables then come from the earlier pulls on disk.
    """
    from methanewatch import refresh as refresh_mod

    project = config.load_project()
    try:
        manifest = refresh_mod.run(
            project,
            end=date.fromisoformat(end) if end else None,
            skip=skip or (),
            csv=csv,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    for name, result in manifest["steps"].items():
        if not result["ok"]:
            typer.secho(f"{name}: FAILED {result['error']}", fg=typer.colors.RED, err=True)
            continue
        detail = {k: v for k, v in result.items() if k != "ok"}
        typer.echo(f"{name}: ok " + ", ".join(f"{k}={v}" for k, v in detail.items()))
    _warn_missing_scenes(manifest["steps"].get("coverage", {}))
    typer.echo(f"manifest: data/interim/refresh/{manifest['run_id']}.json")
    raise typer.Exit(code=0 if manifest["ok"] else 1)


@config_app.command("check")
def config_check() -> None:
    """Validate every config file and list constants that are still unconfirmed."""
    project = config.load_project()
    instruments = config.load_instruments()
    model = config.load_model()
    impact = config.load_impact()
    typer.echo(f"project:     ok (metric CRS {project.crs_metric})")
    typer.echo(f"instruments: ok ({', '.join(instruments.instruments)})")
    typer.echo(f"model:       ok (grid {model.grid.n_points} points)")
    typer.echo("impact:      ok")
    scope = config.load_public_scope()
    unknown = scope.unknown_regions(project)
    if unknown:
        typer.secho(
            f"public scope names regions that project.yaml does not have: {unknown}",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    typer.echo(
        f"public scope: ok (regions {', '.join(scope.regions) or 'none'}; "
        f"tiers {', '.join(scope.tiers) or 'none'})"
    )

    metrics = config.load_metrics()
    unknown = metrics.unknown_sources(config.load_data_terms())
    if unknown:
        typer.secho(
            f"metrics.yaml names sources that data_terms.yaml does not have: {unknown}",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    typer.echo(f"metrics:     ok ({len(metrics.measures)} measures)")

    pending = [f"instruments.{n}.pod" for n in instruments.unconfirmed()]
    pending += [
        f"impact.{k}"
        for k in ("gwp20", "gwp100", "usd_per_t_co2e")
        if not getattr(impact, k).confirmed
    ]
    if model.grid.q_min_kg_hr is None:
        pending.append("model.grid.q_min_kg_hr (unset)")
    elif not model.grid.q_min_confirmed:
        pending.append("model.grid.q_min_kg_hr")
    s2 = config.load_sentinel2()
    if s2.column is not None and not s2.column.confirmed:
        pending.append("sentinel2.column")
    if s2.crosscheck is not None and not s2.crosscheck.limit_kg_hr.confirmed:
        pending.append("sentinel2.crosscheck.limit_kg_hr")
    if not config.load_aviris3().rate.confirmed:
        pending.append("aviris3.rate")
    if pending:
        typer.secho("unconfirmed (outputs will be provisional):", fg=typer.colors.YELLOW)
        for p in pending:
            typer.echo(f"  - {p}")


def _through(text: str | None) -> datetime | None:
    """``--through`` as a UTC time; a bare date means the end of that day."""
    if not text:
        return None
    try:
        if len(text) == 10:
            day = date.fromisoformat(text)
            return datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=UTC)
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise typer.BadParameter(f"not a date or a time: {text!r}") from exc
    return when.replace(tzinfo=UTC) if when.tzinfo is None else when.astimezone(UTC)


@app.command()
def rebuild(
    through: Annotated[
        str | None,
        typer.Option(
            help="Read only downloads started by this UTC date (YYYY-MM-DD, to the end of "
            "that day) or time (YYYY-MM-DDTHH:MM:SSZ). Default: every finished download."
        ),
    ] = None,
) -> None:
    """Rebuild the pass table from the downloads saved under data/raw. Never uses the network.

    Builds the site table, each source's scene footprints, Sen2Cor's clear shares, the pass
    table and the detections (decision record 0046). Exit 2 when a source's downloads are not
    on disk, 1 when a step fails or tries to connect; the pass table is then not written.
    """
    from methanewatch import rebuild as rebuild_mod

    manifest = rebuild_mod.run(config.load_project(), through=_through(through))
    for name, result in manifest["steps"].items():
        outcome = result["outcome"]
        if outcome != rebuild_mod.OK:
            label = {
                rebuild_mod.MISSING: "MISSING",
                rebuild_mod.NETWORK: "FAILED (network use is forbidden)",
                rebuild_mod.NOT_RUN: "not run:",
            }.get(outcome, "FAILED")
            colour = typer.colors.YELLOW if outcome == rebuild_mod.NOT_RUN else typer.colors.RED
            typer.secho(f"{name}: {label} {result['error']}", fg=colour, err=True)
            continue
        detail = {k: v for k, v in result.items() if k != "outcome"}
        typer.echo(f"{name}: ok " + ", ".join(f"{k}={v}" for k, v in detail.items()))
    _warn_missing_scenes(manifest["steps"]["coverage"])
    typer.echo(f"manifest: data/interim/rebuild/{manifest['run_id']}.json")
    raise typer.Exit(code=rebuild_mod.exit_code(manifest))


@sites_app.command("screen")
def sites_screen() -> None:
    """Propose screening-tier sites and outlines from CalRecycle's records (ADR 0018).

    Writes a proposal and a review table to data/interim/screening/ for a person to check.
    It never changes data/registry.
    """
    import geopandas as gpd
    import pandas as pd

    from methanewatch.ingest import calrecycle_boundaries
    from methanewatch.sites import registry, screening

    project = config.load_project()
    datasets_dir = project.resolve(project.paths.datasets) / "calrecycle"
    registry_dir = project.resolve(project.paths.registry)
    boundary_file = calrecycle_boundaries.latest(project.resolve(project.paths.raw))
    for path, hint in [
        (datasets_dir / "swis_landfills.csv", "run `mw ingest calrecycle` and `mw datasets build`"),
        (boundary_file, "run `mw ingest calrecycle-boundaries`"),
    ]:
        if path is None or not path.exists():
            typer.secho(f"missing input; {hint}", fg=typer.colors.YELLOW, err=True)
            raise typer.Exit(code=2)
    built = registry.build_project_registry(project)
    existing = gpd.GeoDataFrame(built[["site_id", "geometry"]], crs="EPSG:4326")
    numbered = built[built["swis_number"] != ""]
    overrides_path = registry_dir / "screening_overrides.csv"
    proposal = screening.propose(
        pd.read_csv(datasets_dir / "swis_landfills.csv"),
        calrecycle_boundaries.outlines(boundary_file),
        county_region=project.county_region,
        existing=existing,
        existing_swis=dict(zip(numbered["swis_number"], numbered["site_id"], strict=True)),
        boundaries_as_of=calrecycle_boundaries.DATA_AS_OF,
        overrides=pd.read_csv(overrides_path, dtype=str) if overrides_path.exists() else None,
        metric_crs=project.crs_metric,
    )
    out = project.resolve(project.paths.interim) / "screening"
    out.mkdir(parents=True, exist_ok=True)
    proposal.sites.to_csv(out / "sites_proposed.csv", index=False)
    proposal.outlines.to_file(out / "sites_proposed.geojson", driver="GeoJSON")
    proposal.review.to_csv(out / "review.csv", index=False)
    review = proposal.review
    drawn = (~proposal.outlines["source"].str.startswith("provisional")).sum()
    typer.echo(
        f"{len(review)} landfills considered; {int(review['included'].sum())} selected, "
        f"{int(review['in_registry'].sum())} already in the registry; "
        f"{len(proposal.sites)} proposed ({int(drawn)} with a drawn outline, "
        f"{len(proposal.sites) - int(drawn)} with a provisional buffer)"
    )
    for problem in proposal.problems:
        typer.secho(f"to settle by hand: {problem}", fg=typer.colors.YELLOW)
    typer.echo(f"wrote {out}; nothing in data/registry was changed")


@sites_app.command("build")
def sites_build() -> None:
    """Build data/interim/sites.parquet from data/registry and run QA checks."""
    from methanewatch.sites import registry

    project = config.load_project()
    registry_dir = project.resolve(project.paths.registry)
    missing = registry.missing_polygons(registry_dir)
    if missing:
        typer.secho(f"no boundary polygon yet: {', '.join(missing)}", fg=typer.colors.YELLOW)
    try:
        sites = registry.build_project_registry(project)
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"wrote {len(sites)} sites to data/interim/sites.parquet")
    for note in registry.district_notes(sites):
        typer.secho(note, fg=typer.colors.YELLOW)


BBoxOpt = Annotated[
    str | None,
    typer.Option(help="minlon,minlat,maxlon,maxlat; defaults to site polygons plus search radius"),
]


@ingest_app.command("carbonmapper")
def ingest_carbonmapper(
    start: Annotated[str, typer.Option(help="YYYY-MM-DD")] = "2022-08-01",
    end: Annotated[str | None, typer.Option(help="YYYY-MM-DD, default today")] = None,
    bbox: BBoxOpt = None,
    offline: Annotated[
        bool, typer.Option(help="Rebuild the interim tables from the newest pull, no download")
    ] = False,
) -> None:
    """Carbon Mapper CH4 plumes (solid-waste and all sectors) and scene footprints."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    if offline:
        counts = pipeline.write_carbonmapper(project)
    else:
        stop = date.fromisoformat(end) if end else date.today()
        counts = pipeline.ingest_carbonmapper(
            project, _bbox(project, bbox), date.fromisoformat(start), stop
        )
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("carbonmapper-co2")
def ingest_carbonmapper_co2(
    start: Annotated[str | None, typer.Option(help="YYYY-MM-DD, default the project start")] = None,
    end: Annotated[str | None, typer.Option(help="YYYY-MM-DD, default today")] = None,
    bbox: BBoxOpt = None,
    offline: Annotated[
        bool, typer.Option(help="Recount from the pulls on disk, no download")
    ] = False,
) -> None:
    """Carbon Mapper CO2 plumes and CO2 scenes, as counts per landfill and year
    (-> data/interim/site_metrics/carbonmapper-co2.parquet). Kept apart from the methane pulls;
    CO2 is counted, never modelled."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    if offline:
        counts = _run_or_exit(pipeline.write_carbonmapper_co2, project)
    else:
        first = date.fromisoformat(start) if start else project.ingest.start
        stop = date.fromisoformat(end) if end else date.today()
        counts = _run_or_exit(
            pipeline.ingest_carbonmapper_co2, project, _bbox(project, bbox), first, stop
        )
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("carbonmapper-history")
def ingest_carbonmapper_history(
    start: Annotated[str, typer.Option(help="YYYY-MM-DD")] = "2014-01-01",
    end: Annotated[
        str | None, typer.Option(help="YYYY-MM-DD, default the day before the project start")
    ] = None,
    bbox: BBoxOpt = None,
    offline: Annotated[
        bool, typer.Option(help="Recount from the pulls on disk, no download")
    ] = False,
) -> None:
    """Carbon Mapper's aircraft passes from before the project's window (2016 to July 2022), as
    yearly counts of days flown over and days with a plume per landfill
    (-> data/interim/site_metrics/carbonmapper-history.parquet), and the passes and detections
    of the earlier period's own fit (-> data/interim/carbonmapper_history/). Kept apart from the
    methane pulls and never part of the current estimate."""
    from methanewatch.ingest import carbonmapper_history, pipeline

    project = config.load_project()
    if offline:
        counts = _run_or_exit(pipeline.write_carbonmapper_history, project)
    else:
        last = carbonmapper_history.window_end(project.ingest.start)
        stop = date.fromisoformat(end) if end else last
        try:
            counts = _run_or_exit(
                pipeline.ingest_carbonmapper_history,
                project,
                _bbox(project, bbox),
                date.fromisoformat(start),
                stop,
            )
        except ValueError as exc:
            typer.secho(str(exc), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from exc
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("lmop")
def ingest_lmop(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest file on disk, no download")
    ] = False,
) -> None:
    """EPA's landfill gas program file for California: waste in place, gas collected and flared,
    and energy projects, for each landfill matched in data/registry/lmop_crosswalk.csv
    (-> data/interim/site_metrics/epa-lmop.parquet)."""
    from methanewatch.ingest import pipeline

    step = pipeline.write_lmop if offline else pipeline.ingest_lmop
    counts = _run_or_exit(step, config.load_project())
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("geotracker")
def ingest_geotracker(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest pull on disk, no download")
    ] = False,
) -> None:
    """Water-monitoring records from the State Water Board's open files: the land disposal
    record, its status, sampling points and PFAS tests on file for each landfill matched by
    address in data/registry/geotracker_crosswalk.csv; counts only, no test result
    (-> data/interim/geotracker/, data/interim/site_metrics/geotracker.parquet)."""
    from methanewatch.ingest import pipeline

    step = pipeline.write_geotracker if offline else pipeline.ingest_geotracker
    counts = _run_or_exit(step, config.load_project())
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("calenviroscreen")
def ingest_calenviroscreen(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest file on disk, no download")
    ] = False,
) -> None:
    """The state's CalEnviroScreen 5.0 file: the score of the census tract each landfill sits in
    and of the tracts within 1 km of its outline, as context only
    (-> data/interim/site_metrics/calenviroscreen.parquet)."""
    from methanewatch.ingest import pipeline

    step = pipeline.write_calenviroscreen if offline else pipeline.ingest_calenviroscreen
    counts = _run_or_exit(step, config.load_project())
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("aqs")
def ingest_aqs(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest files on disk, no download")
    ] = False,
    year: Annotated[
        int | None,
        typer.Option(help="Newest year to read (default: the newest year EPA holds in full)"),
    ] = None,
) -> None:
    """EPA's annual air monitor files: the nearest fine-particle and NO2 monitor within 25 km of
    each landfill's outline, at its newest certified full year, as context only
    (-> data/interim/site_metrics/epa-aqs.parquet)."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    if offline:
        counts = _run_or_exit(pipeline.write_aqs, project)
    else:
        counts = _run_or_exit(pipeline.ingest_aqs, project, year)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("aqi")
def ingest_aqi(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest files on disk, no download")
    ] = False,
    year: Annotated[
        int | None,
        typer.Option(help="Newest year to read (default: the newest year EPA holds in full)"),
    ] = None,
) -> None:
    """EPA's yearly Air Quality Index by county: the county each landfill sits in, at the
    county's newest year with a row, as context only
    (-> data/interim/site_metrics/epa-aqi.parquet)."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    if offline:
        counts = _run_or_exit(pipeline.write_aqi, project)
    else:
        counts = _run_or_exit(pipeline.ingest_aqi, project, year)
    typer.echo("\n".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("climate-trace")
def ingest_climate_trace(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest pull on disk, no download")
    ] = False,
) -> None:
    """Climate TRACE's modelled methane, NMVOC and fine particles for each landfill confirmed in
    data/registry/climate_trace_crosswalk.csv, for the newest full year of the current release:
    another group's model, shown as context only (-> data/interim/climate_trace/,
    data/interim/site_metrics/climate-trace.parquet). Decision record 0053."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    if offline:
        counts = _run_or_exit(pipeline.write_climate_trace, project)
    else:
        counts = _run_or_exit(pipeline.ingest_climate_trace, project)
    typer.echo("\n".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("webfire")
def ingest_webfire(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest reports on disk, no download")
    ] = False,
) -> None:
    """The reports matched landfills file with EPA twice a year under the federal landfill air
    rule: reporting periods, readings listed as over a limit, wells listed as added
    (-> data/interim/webfire/), and a count of each per report for the landfill's page
    (-> data/interim/site_metrics/epa-webfire.parquet)."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    step = pipeline.write_webfire if offline else pipeline.ingest_webfire
    counts = _run_or_exit(step, project)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("notices")
def ingest_notices(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest pulls on disk, no download")
    ] = False,
) -> None:
    """Agency records at the landfills: the air district's public table of the notices it has
    issued, and EPA's ECHO file of Clean Air Act inspections and actions (-> data/interim/notices/),
    and yearly counts of the air district's notices for the landfill's page
    (-> data/interim/site_metrics/baaqmd-notices.parquet). Decision record 0032."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    step = pipeline.write_notices if offline else pipeline.ingest_notices
    counts = _run_or_exit(step, project)
    for key, value in counts.items():
        typer.echo(f"{key}: {value}")


@ingest_app.command("swis-records")
def ingest_swis_records(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest finished pull on disk, no download")
    ] = False,
) -> None:
    """CalRecycle SWIS records at each landfill: its inspection list, the items inspectors
    noted, and its landfill details (-> data/interim/swis_records/), yearly inspection counts
    (-> data/interim/site_metrics/calrecycle-inspections.parquet) and the details as of the pull
    (-> data/interim/site_metrics/calrecycle-site-details.parquet). SWIS is slow (about 20
    seconds a call), so a full pull takes hours; a pull that stops is picked up where it
    stopped. Decision record 0051."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    if offline:
        counts = _run_or_exit(pipeline.write_swis_records, project)
    else:
        counts = _run_or_exit(pipeline.ingest_swis_records, project, log=typer.echo)
    for key, value in counts.items():
        typer.echo(f"{key}: {value}")


@ingest_app.command("plume-notices")
def ingest_plume_notices(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest pull on disk, no download")
    ] = False,
) -> None:
    """CARB's satellite methane programme: each plume CARB told an operator about and what the
    operator reported, from the dashboard's own file (-> data/interim/calsmp/), and yearly counts
    for the landfill's page (-> data/interim/site_metrics/carb-calsmp.parquet). The provider's
    rates are never read. Decision record 0034."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    step = pipeline.write_calsmp if offline else pipeline.ingest_calsmp
    counts = _run_or_exit(step, project)
    for key, value in counts.items():
        typer.echo(f"{key}: {value}")


@ingest_app.command("unep-plumes")
def ingest_unep_plumes(
    offline: Annotated[
        bool, typer.Option(help="Recount from the newest pull on disk, no download")
    ] = False,
) -> None:
    """The methane plumes UNEP's Eye on Methane lists at the landfills, from satellites with a
    fine enough pixel, and yearly counts of days with one (-> data/interim/unep_plumes/,
    data/interim/site_metrics/unep-plumes.parquet). A list of detections only: never a pass and
    never part of the estimate. Decision record 0059."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    step = pipeline.write_unep_plumes if offline else pipeline.ingest_unep_plumes
    counts = _run_or_exit(step, project)
    typer.echo("\n".join(f"{k}: {v}" for k, v in counts.items()))


def _bbox(project: config.ProjectConfig, bbox: str | None) -> tuple[float, float, float, float]:
    from methanewatch.ingest.pipeline import registry_bbox

    if bbox:
        parts = tuple(float(x) for x in bbox.split(","))
        if len(parts) != 4:
            raise typer.BadParameter("bbox needs four comma-separated numbers")
        return parts  # type: ignore[return-value]
    found = registry_bbox(project)
    if found is None:
        typer.secho("no site polygons yet; pass --bbox", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    return found


@ingest_app.command("emit")
def ingest_emit(
    start: Annotated[str, typer.Option(help="YYYY-MM-DD")] = "2022-08-01",
    end: Annotated[str | None, typer.Option(help="YYYY-MM-DD, default today")] = None,
    bbox: BBoxOpt = None,
) -> None:
    """EMIT scene footprints and plume-complex outlines (CMR metadata, no login).

    Scenes after the last day a plume search covers are recorded apart and are not passes.
    """
    from methanewatch.ingest import pipeline

    project = config.load_project()
    stop = date.fromisoformat(end) if end else date.today()
    counts = pipeline.ingest_emit(project, _bbox(project, bbox), date.fromisoformat(start), stop)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("emit-plumes")
def ingest_emit_plumes() -> None:
    """NASA's own file for each reviewed EMIT plume complex: emission rate and uncertainty.

    Needs an Earthdata login (EARTHDATA_TOKEN in .env, or ~/.netrc). Run it after
    `mw ingest emit`, and `mw coverage build` after it. A refused login saves nothing.
    Decision record 0061.
    """
    from methanewatch.ingest import pipeline

    try:
        counts = _run_or_exit(pipeline.ingest_emit_plumes, config.load_project())
    except PermissionError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("emit-clear")
def ingest_emit_clear(
    offline: Annotated[
        bool, typer.Option(help="Rebuild the table from the saved windows; read nothing new.")
    ] = False,
    trial: Annotated[
        bool,
        typer.Option(
            help="Only show what the rule changes on the windows in datasets/emit; write nothing."
        ),
    ] = False,
    workers: Annotated[int, typer.Option(help="Scenes read at once")] = 4,
) -> None:
    """The clear share over each landfill on each EMIT pass (ADR 0062). Needs EARTHDATA_TOKEN.

    Once this has finished, `mw coverage build`, `mw refresh` and `mw rebuild` judge EMIT passes
    by the cloud over the landfill instead of over the whole scene.
    """
    import pandas as pd

    from methanewatch.ingest import emit_clear

    project = config.load_project()
    interim = project.resolve(project.paths.interim)
    if trial:
        windows = project.resolve(project.paths.datasets) / "emit" / "windows"
        table = _run_or_exit(emit_clear.trial, project, windows)
    else:
        try:
            if offline:
                counts = _run_or_exit(emit_clear.build, project)
            else:
                counts = _run_or_exit(emit_clear.pull, project, workers=workers)
        except (PermissionError, emit_clear.ScenesNotRead) as exc:
            typer.secho(str(exc), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2 if isinstance(exc, PermissionError) else 1) from exc
        typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))
        if not (interim / emit_clear.TABLE).exists():
            return
        table = pd.read_parquet(interim / emit_clear.TABLE)
    change = emit_clear.compare(
        table,
        project.coverage.min_valid_frac,
        emit_clear.plume_passes(project),
        project.coverage.emit_max_scene_cloud,
    )
    typer.echo(change.pop("sites").to_string())
    typer.echo("\n".join(f"{k}: {v}" for k, v in change.items()))


@ingest_app.command("calrecycle")
def ingest_calrecycle() -> None:
    """CalRecycle SWIS sites with a landfill activity in the project's counties (about 5 minutes
    for fourteen counties)."""
    from methanewatch.ingest import calrecycle

    project = config.load_project()
    counties = [c.name for c in project.counties]
    typer.echo(f"wrote {calrecycle.pull(project.resolve(project.paths.raw), counties)}")


@ingest_app.command("calrecycle-boundaries")
def ingest_calrecycle_boundaries() -> None:
    """CalRecycle's landfill boundary polygons, statewide, keyed by SWIS number (data as of
    2021; terms of reuse still to check)."""
    from methanewatch.ingest import calrecycle_boundaries

    project = config.load_project()
    typer.echo(f"wrote {calrecycle_boundaries.pull(project.resolve(project.paths.raw))}")


@ingest_app.command("air-districts")
def ingest_air_districts() -> None:
    """CARB's outlines of every air district that touches the project's regions (as of 2004;
    a district read from them stays unconfirmed until checked)."""
    from methanewatch.ingest import air_districts

    project = config.load_project()
    typer.echo(f"wrote {air_districts.pull(project.resolve(project.paths.raw), project.bbox)}")


@ingest_app.command("boundaries")
def ingest_boundaries() -> None:
    """Census 2025 counties, places, tracts, roads and water, and CARB's Bay Area district
    outline (as of 2004; check against current BAAQMD)."""
    from methanewatch.ingest import boundaries

    project = config.load_project()
    pull_dir = boundaries.pull(
        project.resolve(project.paths.raw), list(project.county_fips), project.carb_districts
    )
    typer.echo(f"wrote {pull_dir}")
    typer.secho(
        f"air district outline is CARB's as of {boundaries.DISTRICT_AS_OF}: "
        f"{boundaries.DISTRICT_CAVEAT}",
        fg=typer.colors.YELLOW,
    )


@ingest_app.command("ghgrp")
def ingest_ghgrp(year: Annotated[int, typer.Option(help="Facility-list year")] = 2023) -> None:
    """EPA GHGRP subpart HH facilities, and for crosswalked sites the operator-reported methane
    and every gas they reported (-> data/interim/site_metrics/ghgrp.parquet)."""
    from methanewatch.ingest import pipeline

    counts = pipeline.ingest_ghgrp(config.load_project(), year)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("ghgrp-detail")
def ingest_ghgrp_detail(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest pull on disk, no download")
    ] = False,
) -> None:
    """The figures behind each crosswalked landfill's reported methane under EPA subpart HH:
    modelled generation, gas collected, collection efficiency, emissions by each of EPA's two
    equations (-> data/interim/ghgrp_detail/, data/interim/site_metrics/ghgrp-detail.parquet)."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    step = pipeline.write_ghgrp_detail if offline else pipeline.ingest_ghgrp_detail
    counts = _run_or_exit(step, project)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("pollutants")
def ingest_pollutants(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest pulls on disk, no download")
    ] = False,
) -> None:
    """The air pollutants each crosswalked landfill's facility record lists in CARB's emission
    inventory, newest year, checked against the Bay Area Air District's toxic inventory
    (-> data/interim/pollutants/, data/interim/site_metrics/carb-criteria.parquet and
    carb-toxics.parquet)."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    step = pipeline.write_pollutants if offline else pipeline.ingest_pollutants
    counts = _run_or_exit(step, project)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("nei")
def ingest_nei(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest pull on disk, no download")
    ] = False,
) -> None:
    """The air pollutants in EPA's National Emissions Inventory, newest year, for each
    crosswalked landfill's record, as the state submitted them; figures EPA estimated are left
    out (-> data/interim/nei/, data/interim/site_metrics/epa-nei-criteria.parquet and
    epa-nei-toxics.parquet)."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    step = pipeline.write_nei if offline else pipeline.ingest_nei
    counts = _run_or_exit(step, project)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("whole-site-flights")
def ingest_whole_site_flights(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest pull on disk, no download")
    ] = False,
) -> None:
    """Published aircraft flights that measured a landfill's whole methane emission on one day,
    2016 to 2021 (-> data/interim/whole_site_flights/, data/interim/site_metrics/
    guha-2020-flights.parquet and carb-flights.parquet). Shown beside the estimate; never a
    pass, a detection or an input of the model. Decision record 0058."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    step = pipeline.write_whole_site_flights if offline else pipeline.ingest_whole_site_flights
    counts = _run_or_exit(step, project)
    typer.echo("\n".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("published-flights")
def ingest_published_flights(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest pull on disk, no download")
    ] = False,
) -> None:
    """The published table of aircraft plume flights over landfills, 2016 to 2022 (Cusworth et
    al. 2024): days flown, days with a plume and the average rate (-> data/interim/
    published_flights/, data/interim/site_metrics/cusworth-2024-flights.parquet). The same
    flights as the older Carbon Mapper passes, so never a pass or an input of the model. Review
    copies only. Decision record 0066."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    step = pipeline.write_published_flights if offline else pipeline.ingest_published_flights
    counts = _run_or_exit(step, project)
    typer.echo("\n".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("aviris3")
def ingest_aviris3(
    bbox: BBoxOpt = None,
    offline: Annotated[
        bool, typer.Option(help="Rebuild the tables from the newest saved list, no download")
    ] = False,
) -> None:
    """NASA's list of AVIRIS-3 methane images over the landfills, and which of their flight lines
    Carbon Mapper has searched (no login). Makes no passes: decision record 0063."""
    from methanewatch.ingest import aviris3

    project = config.load_project()
    if not offline:
        aviris3.pull(_bbox(project, bbox), project.resolve(project.paths.raw))
    counts = _run_or_exit(aviris3.write_tables, project)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@ingest_app.command("aviris3-windows")
def ingest_aviris3_windows(
    probe: Annotated[
        bool, typer.Option(help="Only read a corner of one image far from every landfill")
    ] = False,
    winds_only: Annotated[bool, typer.Option(help="Only save the winds (no login)")] = False,
    workers: Annotated[int, typer.Option(help="Parallel reads")] = 4,
) -> None:
    """Wind, then small windows of each AVIRIS-3 image over the landfills and their control
    places. The images need EARTHDATA_TOKEN; exits 2 when it is missing or refused."""
    from methanewatch.ingest import aviris3

    project = config.load_project()
    if probe:
        for key, value in _run_or_exit(aviris3.probe, project).items():
            typer.echo(f"{key}: {value}")
        return
    lines = _run_or_exit(aviris3.read_lines, project)
    lines = lines[lines["role"].isin([aviris3.TEST, aviris3.UNSEARCHED])]
    typer.echo(f"winds saved: {aviris3.fetch_winds(project, lines)}")
    if winds_only:
        return
    counts = _run_or_exit(aviris3.fetch_windows, project, lines, workers=workers)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))
    if counts["failed"]:
        raise typer.Exit(code=1)


@coverage_app.command("build")
def coverage_build() -> None:
    """Build overpasses, attributed plumes and detections from interim footprints and plumes."""
    from methanewatch.coverage import build

    counts = _run_or_exit(build.build, config.load_project())
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))
    _warn_missing_scenes(counts)


@s2_app.command("search")
def s2_search(
    start: Annotated[str, typer.Option(help="YYYY-MM-DD")],
    end: Annotated[str, typer.Option(help="YYYY-MM-DD")],
    bbox: BBoxOpt = None,
    max_cloud: Annotated[float, typer.Option(help="Tile cloud cover limit, percent")] = 100.0,
) -> None:
    """Sentinel-2 L1C scene footprints from the public Earth Search catalog."""
    from methanewatch.ingest import pipeline

    project = config.load_project()
    counts = pipeline.ingest_sentinel2(
        project,
        _bbox(project, bbox),
        date.fromisoformat(start),
        date.fromisoformat(end),
        max_cloud=max_cloud,
    )
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@s2_app.command("site-clear")
def s2_site_clear(
    workers: Annotated[int, typer.Option(help="Parallel reads")] = 8,
) -> None:
    """Sen2Cor's clear share over each site on each Sentinel-2 pass (ADR 0014).

    Reads Sen2Cor's scene classification for passes not yet cached and writes
    data/interim/s2_site_clear.parquet; `mw coverage build` then uses it. `mw refresh` runs
    this step itself.
    """
    from methanewatch.sentinel2 import siteclear

    project = config.load_project()
    counts = _run_or_exit(siteclear.pull, project, workers=workers)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@model_app.command("fit")
def model_fit(
    allow_unconfirmed: Annotated[
        bool, typer.Option(help="Fit with unconfirmed POD curves; stamps outputs provisional.")
    ] = False,
    include_unsearched: Annotated[
        list[str] | None,
        typer.Option(
            help="Keep this instrument's passes although its plume search has not run, so "
            "each one counts as a pass that saw nothing. Repeat for several. Recorded in the "
            "run manifest."
        ),
    ] = None,
    site: FitSites = None,
    tier: FitTiers = None,
    covariate: Annotated[
        list[str] | None,
        typer.Option(
            help="Site covariate for this fit, in place of the list in config/model.yaml. "
            "Repeat for several. A fit of sites in several regions needs the region term "
            "(north_valley). Recorded in the run manifest."
        ),
    ] = None,
    period: Annotated[
        str,
        typer.Option(
            help="current (passes since the project's window opened) or earlier (Carbon Mapper's "
            "aircraft passes before it, from data/interim/carbonmapper_history; decision record "
            "0060). Recorded in the run manifest."
        ),
    ] = "current",
) -> None:
    """Fit the persistence model to data/interim/detections.parquet.

    An instrument whose plume search has not run (no plume table from any of its sources in
    data/interim/plumes) is left out, and the run manifest says so (decision record 0016).

    --tier and --site choose the sites to fit. With neither, every site with detections is
    fit while they are all of one tier; a registry with several tiers needs a choice, so that
    sites added later do not join a fit, and move the other sites' estimates, unnoticed.
    """
    from methanewatch.model import periods, run

    try:
        chosen = periods.get(period)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--period") from exc
    instruments = config.load_instruments()
    if instruments.unconfirmed() and not allow_unconfirmed:
        typer.secho(
            "unconfirmed POD curves: "
            + ", ".join(instruments.unconfirmed())
            + " (rerun with --allow-unconfirmed for provisional output)",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    try:
        run_id = _run_or_exit(
            run.fit_real,
            config.load_project(),
            config.load_model(),
            instruments,
            allow_unconfirmed=allow_unconfirmed,
            include_unsearched=tuple(include_unsearched or ()),
            sites=tuple(site or ()),
            tiers=tuple(tier or ()),
            covariates=tuple(covariate) if covariate else None,
            period=chosen,
        )
    except run.ConfigNotReadyError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"run {run_id}")


@model_app.command("earlier-rows")
def model_earlier_rows(
    run_id: Annotated[
        str | None,
        typer.Option(help="A fit of the earlier period. Default: publish.earlier_model_run."),
    ] = None,
) -> None:
    """Write the earlier period's estimates as review-only rows for the landfill pages
    (-> data/interim/site_metrics/carbonmapper-history-estimate.parquet).

    Stops when the earlier passes have changed since the fit (decision record 0060).
    """
    from methanewatch.publish import earlier

    try:
        counts = _run_or_exit(earlier.write, config.load_project(), run_id)
    except earlier.EarlierRunError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@model_app.command("demo")
def model_demo(seed: Annotated[int, typer.Option()] = 11) -> None:
    """Fit SYNTHETIC sites so the dashboard can be previewed (never real data)."""
    from methanewatch.model import run

    run_id = run.fit_synthetic_demo(config.load_project(), config.load_model(), seed=seed)
    typer.echo(f"run {run_id}")


@repair_app.command("run")
def repair_run(
    allow_unconfirmed: Annotated[
        bool, typer.Option(help="Use unconfirmed POD curves; stamps outputs provisional.")
    ] = False,
    power_fits: Annotated[int, typer.Option(help="Simulated fits per tested drop.")] = 15,
    include_unsearched: Annotated[
        list[str] | None,
        typer.Option(
            help="Keep this instrument's passes although its plume search has not run, so "
            "each one counts as a pass that saw nothing. Repeat for several. Recorded in the "
            "run manifest."
        ),
    ] = None,
    site: FitSites = None,
    tier: FitTiers = None,
    fit: Annotated[
        str | None,
        typer.Option(
            "--fit",
            help="Use the sites of this model run (processed/runs), for example the official "
            "fit, in place of --tier and --site.",
        ),
    ] = None,
) -> None:
    """Outcome of every dated check in the registry, with its minimum detectable drop.

    Like `mw model fit`, it leaves out an instrument whose plume search has not run (decision
    record 0016), and --tier and --site choose the control sites the way that command chooses
    the sites to fit. --fit takes them from a model run, so the controls are the sites of the
    fit being tested (decision record 0021). A check at a site outside the choice is still
    tested, against them.
    """
    from methanewatch.model.run import ConfigNotReadyError
    from methanewatch.repair import run

    instruments = config.load_instruments()
    if instruments.unconfirmed() and not allow_unconfirmed:
        typer.secho(
            "unconfirmed POD curves: "
            + ", ".join(instruments.unconfirmed())
            + " (rerun with --allow-unconfirmed for provisional output)",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    try:
        run_id = _run_or_exit(
            run.run_real,
            config.load_project(),
            config.load_model(),
            instruments,
            allow_unconfirmed=allow_unconfirmed,
            include_unsearched=tuple(include_unsearched or ()),
            sites=tuple(site or ()),
            tiers=tuple(tier or ()),
            fit_run_id=fit,
            n_power_fits=power_fits,
        )
    except ConfigNotReadyError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"run {run_id}")


@repair_app.command("propose")
def repair_propose() -> None:
    """Proposed dated records for a person to check. From the landfills' reports to EPA
    (-> data/interim/webfire/proposed_checks.csv): well installation campaigns and surveys whose
    readings carry an end date (decision record 0030). From agency records
    (-> data/interim/notices/proposed_checks.csv): the air district's notices and the
    inspections EPA's ECHO lists (decision record 0032). From CARB's satellite methane programme
    (-> data/interim/calsmp/proposed_checks.csv): the plumes CARB told operators about
    (decision record 0034). Nothing is written to the registry. Compare each with its source
    before pasting it into data/registry/checks.csv. A source whose tables are missing is
    skipped; with none, the command exits with code 2.
    """
    from methanewatch.repair import propose, propose_agency, propose_calsmp

    project = config.load_project()
    missing = []
    steps = (
        ("reports to EPA", propose.write_proposals),
        ("agency records", propose_agency.write_proposals),
        ("CARB plume notices", propose_calsmp.write_proposals),
    )
    for title, step in steps:
        try:
            counts = _run(step, project)
        except FileNotFoundError as exc:
            missing.append(str(exc))
            typer.echo(f"{title}: skipped, {exc}")
            continue
        typer.echo(f"{title}:")
        for key, value in counts.items():
            typer.echo(f"{key}: {value}")
    if len(missing) == len(steps):
        typer.secho("nothing to propose from", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)


@repair_app.command("count")
def repair_count(
    site: Site,
    date_: Annotated[str, typer.Option("--date", help="Repair start, YYYY-MM-DD")],
    end: Annotated[str | None, typer.Option(help="Repair end, YYYY-MM-DD")] = None,
) -> None:
    """Count usable overpasses per instrument in the before/after windows."""
    from datetime import datetime

    import pandas as pd

    from methanewatch.repair.model import Repair, assign_periods, window_counts

    project = config.load_project()
    path = project.resolve(project.paths.interim) / "overpasses.parquet"
    if not path.exists():
        typer.secho(f"missing {path}; run `mw coverage build` first", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    ov = pd.read_parquet(path)
    ov = ov[ov["usable"] & (ov["site_id"] == site)]
    rep = Repair(
        site_id=site,
        date_start=datetime.fromisoformat(date_),
        date_end=datetime.fromisoformat(end) if end else None,
    )
    counts = window_counts(assign_periods(ov, rep, project.repair))
    typer.echo(counts.to_string() if len(counts) else "no usable overpasses in either window")
    short = [
        p
        for p in ("before", "after")
        if counts.get("total", pd.Series()).get((site, p), 0)
        < project.repair.min_overpasses_per_window
    ]
    if short:
        typer.secho(f"too few overpasses: {', '.join(short)}", fg=typer.colors.YELLOW)


@validate_app.command("gate1")
def validate_gate1() -> None:
    """Plume and overpass counts per instrument per year for the pilot sites."""
    from methanewatch.validate import gates

    _gate(_run_or_exit(gates.gate1_plume_table))


@validate_app.command("gate2")
def validate_gate2(
    offline: Annotated[
        bool, typer.Option(help="Use only the scenes, windows and winds already saved")
    ] = False,
    workers: Annotated[int, typer.Option(help="Parallel reads")] = 4,
    skip_example: Annotated[
        bool, typer.Option(help="Do not run the published example when no local plume matches")
    ] = False,
) -> None:
    """Sentinel-2 reproduces a plume Carbon Mapper also shows, with a rate in range.

    For each Carbon Mapper plume at a landfill: is there a Sentinel-2 scene within a day, is
    it clear, is the plume large enough, does the plume test recover it, and do the rates
    agree. With no local match it runs the plan's fallback on a published plume. Exits 0 on a
    pass or a met fallback, 1 otherwise, and 2 when an input is missing. Writes
    reports/validation/gate2/ (overall counts) and data/processed/validation/gate2/
    (per-plume rows, never committed).
    """
    from methanewatch.validate import gates

    _gate(
        _run_or_exit(
            gates.gate2_s2_reproduction, offline=offline, workers=workers, skip_example=skip_example
        )
    )


@validate_app.command("aviris3")
def validate_aviris3() -> None:
    """The project's plume search on NASA's AVIRIS-3 images, against Carbon Mapper's list for the
    same flight lines (decision record 0063). Reads saved windows only. Exits 0 when the rule is
    met, 1 when it is not or cannot be judged, 2 when no image has been read. Writes
    reports/trials/aviris3/ (overall counts)."""
    from methanewatch.validate import aviris3

    project = config.load_project()
    out_root = project.resolve(project.paths.reports) / "trials"
    _gate(_run_or_exit(aviris3.run, project, out_root).status == aviris3.PASS)


@validate_app.command("matched-pairs")
def validate_matched_pairs(
    max_days: Annotated[float, typer.Option(help="Pairing window in days.")] = 1.0,
) -> None:
    """Sentinel-2 hit and false-positive rates by reference rate bin (no threshold)."""
    from methanewatch.validate import gates

    _gate(_run_or_exit(gates.matched_pairs, max_days))


@validate_app.command("operator")
def validate_operator(run_id: Annotated[str, typer.Option(help="Model run to compare.")]) -> None:
    """Compare a run's annual totals with GHGRP figures; every gap needs a written note."""
    from methanewatch.validate import gates

    _gate(_run_or_exit(gates.operator_comparison, run_id))


@validate_app.command("synthetic")
def validate_synthetic(
    quick: Annotated[bool, typer.Option(help="20 replicates instead of 200.")] = False,
    replicates: Annotated[int | None, typer.Option(help="Override the replicate count.")] = None,
    scenario_replicates: Annotated[int, typer.Option(help="Fixed-truth scenario fits.")] = 20,
    covariates: Annotated[
        str | None,
        typer.Option(help="Comma-separated site covariates to simulate and fit (ADR 0008)."),
    ] = None,
    at_scale: Annotated[
        bool,
        typer.Option(
            help="Simulate as many sites as the registry has, in their regions and with their "
            "real pass counts, and fit with the region term (200 replicates unless told "
            "otherwise). The report goes to reports/trials, which is not published."
        ),
    ] = False,
    no_rate_share: Annotated[
        float | None,
        typer.Option(
            min=0,
            max=0.99,
            help="Share of simulated detections that lose their rate (ADR 0064), in place of the "
            "one in config/synthetic.yaml. The report then goes to reports/trials.",
        ),
    ] = None,
) -> None:
    """Gate 3: 90% intervals cover the truth 85-95% of the time on simulated data."""
    from methanewatch.validate import gates

    if at_scale:
        if covariates:
            typer.secho("--at-scale brings its own region term; drop --covariates", err=True)
            raise typer.Exit(code=1)
        n = replicates or (5 if quick else 200)
        _gate(_run_or_exit(gates.synthetic_recovery_at_scale, n, no_rate_share))
        return
    n = replicates or (20 if quick else 200)
    names = tuple(c.strip() for c in covariates.split(",") if c.strip()) if covariates else ()
    scenarios = 0 if quick else scenario_replicates
    _gate(_run(gates.synthetic_recovery, n, scenarios, names, no_rate_share))


@validate_app.command("holdout")
def validate_holdout(
    folds: Annotated[int, typer.Option()] = 5,
    synthetic: Annotated[bool, typer.Option(help="Dry run on SYNTHETIC sites.")] = False,
    allow_unconfirmed: Annotated[bool, typer.Option()] = False,
    include_unsearched: Annotated[
        list[str] | None,
        typer.Option(
            help="Keep this instrument's passes although its plume search has not run, so "
            "each one counts as a pass that saw nothing. Repeat for several. Recorded in the "
            "run manifest. Not with --run-id."
        ),
    ] = None,
    run_id: Annotated[
        str | None,
        typer.Option(
            help="Model run to check: its own passes are refitted, so the sites and "
            "instruments are the run's. Default: the official fit in config/project.yaml."
        ),
    ] = None,
) -> None:
    """Fit on 80% of overpasses, predict detections in the held-out 20%.

    On real data this checks one model run (decision record 0038): the passes that run was
    fitted to are split, refitted and predicted. With --include-unsearched and no --run-id
    it builds its own selection from the pass table instead, as `mw model fit` does
    (decision record 0016).
    """
    from methanewatch.model.run import ConfigNotReadyError
    from methanewatch.validate import gates

    try:
        passed = _run_or_exit(
            gates.holdout,
            folds,
            synthetic=synthetic,
            allow_unconfirmed=allow_unconfirmed,
            include_unsearched=tuple(include_unsearched or ()),
            run_id=run_id,
        )
    except ConfigNotReadyError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    _gate(passed)


@validate_app.command("sensitivity")
def validate_sensitivity(
    run_id: Annotated[
        str | None,
        typer.Option(
            help="Model run to check: its own passes are refitted. Default: the official "
            "fit in config/project.yaml."
        ),
    ] = None,
    allow_unconfirmed: Annotated[bool, typer.Option()] = False,
) -> None:
    """Refit a model run with each detection limit halved and doubled, then with fewer
    plumes released, and report how far the estimates move (no threshold).

    Five fits of the run's own passes (decision record 0041). The public report gives
    overall figures only; the table for each landfill stays in data/processed.
    """
    from methanewatch.model.run import ConfigNotReadyError
    from methanewatch.validate import gates

    try:
        _gate(_run_or_exit(gates.sensitivity, run_id, allow_unconfirmed=allow_unconfirmed))
    except ConfigNotReadyError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc


@validate_app.command("reproduce")
def validate_reproduce(
    run_id: Annotated[
        str | None,
        typer.Option(
            help="Model run to check. Default: the official and the screening fit named in "
            "config/project.yaml."
        ),
    ] = None,
    allow_unconfirmed: Annotated[bool, typer.Option()] = False,
) -> None:
    """Fit a named model run again from its own passes and require its stored figures back,
    equal to the last digit; also check its passes are still in the pass table.

    One fit per model run checked (decision record 0045). Exit 1 when a run does not repeat,
    2 when a run or the pass table is missing. The report gives overall figures only.
    """
    from methanewatch.model.run import ConfigNotReadyError
    from methanewatch.validate import gates

    try:
        _gate(_run_or_exit(gates.reproduce, run_id, allow_unconfirmed=allow_unconfirmed))
    except ConfigNotReadyError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc


@validate_app.command("earlier-period")
def validate_earlier_period(
    run_id: Annotated[
        str | None,
        typer.Option(help="A fit of the earlier period. Default: publish.earlier_model_run."),
    ] = None,
    allow_unconfirmed: Annotated[bool, typer.Option()] = False,
) -> None:
    """How much the fit of the earlier aircraft passes rests on: passes per landfill, how many
    landfills end with an estimate, and a refit without the passes whose plumes have no rate.

    There is no pass mark. The report gives overall figures only (decision record 0060); the row
    for each landfill goes to data/processed/validation/earlier-period/.
    """
    from methanewatch.model.run import ConfigNotReadyError
    from methanewatch.validate import gates

    try:
        _run_or_exit(gates.earlier_period, run_id, allow_unconfirmed=allow_unconfirmed)
    except ConfigNotReadyError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc


@validate_app.command("detection-limits")
def validate_detection_limits(
    run_id: Annotated[
        str | None,
        typer.Option(
            help="Model run to refit. Default: the official and the screening fit named in "
            "config/project.yaml."
        ),
    ] = None,
    allow_unconfirmed: Annotated[bool, typer.Option()] = False,
    refit: Annotated[
        bool, typer.Option(help="--no-refit writes the comparison alone, with no model fit.")
    ] = True,
) -> None:
    """Set the assumed detection curves beside Carbon Mapper's own per-scene figures, then
    refit a model run with curves taken from those figures and report how far the estimates
    move (no threshold).

    Reads the cached Carbon Mapper pulls and the pass table; four fits per model run
    (decision record 0047). Nothing in config changes. The public report gives per-instrument
    and overall figures only; the rows per pass and per landfill stay in data/processed.
    """
    from methanewatch.model.run import ConfigNotReadyError
    from methanewatch.validate import gates

    try:
        _gate(
            _run_or_exit(
                gates.detection_limits, run_id, allow_unconfirmed=allow_unconfirmed, refit=refit
            )
        )
    except ConfigNotReadyError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc


@validate_app.command("unep-plumes")
def validate_unep_plumes() -> None:
    """How often UNEP lists a plume at a landfill on a day the project recorded none, and how
    far UNEP's list, Carbon Mapper's and NASA's agree (no threshold; decision record 0059).

    Reads the tables on disk; nothing is downloaded and no pass or detection changes. The report
    holds overall counts; the rows per landfill and day go to
    data/interim/unep_plumes/cross_check.csv.
    """
    from methanewatch.validate import unep_plumes

    project = config.load_project()
    out_root = project.resolve(project.paths.reports) / "validation"
    typer.echo(f"wrote {_run_or_exit(unep_plumes.run, project, out_root)}")


@validate_app.command("published-flights")
def validate_published_flights() -> None:
    """Set the published table of landfill plume flights beside this project's own count of the
    same flights and its estimate of the earlier period (no threshold; decision record 0066).

    Prints the comparison and writes it, with its rows, to data/interim/published_flights/. It
    is never written under reports/, because the table's terms are not settled.
    """
    from methanewatch.validate import published_flights

    typer.echo(_run_or_exit(published_flights.run, config.load_project()))


@validate_app.command("repair-synthetic")
def validate_repair_synthetic(
    worlds: Annotated[int, typer.Option(help="Independent simulated worlds.")] = 40,
    per_world: Annotated[int, typer.Option(help="Pseudo-repairs per world.")] = 4,
    power: Annotated[int, typer.Option(help="Fits per injected-drop factor.")] = 15,
) -> None:
    """Dry run of the repair test on synthetic data: placebo false-positive rate and power."""
    from methanewatch.validate import repair_synthetic

    _run(repair_synthetic.run, worlds, per_world, power, (0.75, 0.5, 0.25, 0.1))


@validate_app.command("placebo")
def validate_placebo(
    allow_unconfirmed: Annotated[
        bool, typer.Option(help="Use unconfirmed POD curves; stamps the report provisional.")
    ] = False,
    include_unsearched: Annotated[
        list[str] | None,
        typer.Option(
            help="Keep this instrument's passes although its plume search has not run, so "
            "each one counts as a pass that saw nothing. Repeat for several."
        ),
    ] = None,
    site: FitSites = None,
    tier: FitTiers = None,
    fit: Annotated[
        str | None,
        typer.Option(
            "--fit",
            help="Use the sites of this model run (processed/runs) in place of --tier and "
            "--site. With no choice at all, the official fit's sites are used.",
        ),
    ] = None,
    max_fits: Annotated[
        int | None,
        typer.Option(help="At most this many fits (default: repair.placebo.max_fits)."),
    ] = None,
) -> None:
    """Gate 5: the repair test at fake check dates on the real pass schedules.

    Runs `mw repair run`'s test at a fake date on the first of each month at each chosen
    landfill, with the same windows, rule and controls, and reports the share called "drop"
    or "rise" (pass mark 10%). Exits 0 on a pass, 1 on a fail, and 2 when too few fake dates
    could be judged for the share to mean anything (decision record 0039).
    """
    from methanewatch.model.run import ConfigNotReadyError
    from methanewatch.validate import gates

    instruments = config.load_instruments()
    if instruments.unconfirmed() and not allow_unconfirmed:
        typer.secho(
            "unconfirmed POD curves: "
            + ", ".join(instruments.unconfirmed())
            + " (rerun with --allow-unconfirmed for a provisional report)",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    try:
        status = _run_or_exit(
            gates.placebo,
            allow_unconfirmed=allow_unconfirmed,
            include_unsearched=tuple(include_unsearched or ()),
            sites=tuple(site or ()),
            tiers=tuple(tier or ()),
            fit_run_id=fit,
            max_fits=max_fits,
        )
    except ConfigNotReadyError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    if status == "not-judged":
        typer.secho("too few passes to judge Gate 5", fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(code=2)
    _gate(status == "pass")


@report_app.command("build")
def report_build(run_id: Annotated[str, typer.Option()]) -> None:
    """Build the static dashboard for a model run into reports/site."""
    from methanewatch.report import build

    project = config.load_project()
    out = project.resolve(project.paths.reports) / "site"
    try:
        index = _run_or_exit(build.build_site, project, run_id, out)
    except build.LintError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"wrote {index}")


@wind_app.command("get")
def wind_get(
    lon: Annotated[float, typer.Option()],
    lat: Annotated[float, typer.Option()],
    time: Annotated[str, typer.Option(help="UTC, e.g. 2025-06-27T19:04")],
    product: Annotated[str, typer.Option(help="hrrr or era5")] = "hrrr",
) -> None:
    """10 m wind at a point (downloads and caches a small GRIB or NetCDF subset)."""
    import pandas as pd

    from methanewatch.wind.era5 import Era5Provider
    from methanewatch.wind.hrrr import HrrrProvider

    project = config.load_project()
    cache = project.resolve(project.paths.raw) / "wind" / product
    providers = {"hrrr": HrrrProvider, "era5": Era5Provider}
    if product not in providers:
        raise typer.BadParameter("product must be hrrr or era5")
    w = providers[product](cache).get(lon, lat, pd.Timestamp(time, tz="UTC"))
    typer.echo(
        f"{w.product} {w.product_version}: u10 {w.u10:.2f} m/s, v10 {w.v10:.2f} m/s, "
        f"speed {w.speed:.2f} m/s"
    )


@population_app.command("build")
def population_build() -> None:
    """Residents within the configured radii of each site -> data/interim/population.csv."""
    import geopandas as gpd
    import pandas as pd

    from methanewatch.population import LABEL, MissingCensusKeyError, residents_within

    project = config.load_project()
    radii = config.load_impact().population_radius_km
    path = project.resolve(project.paths.interim) / "sites.parquet"
    if not path.exists():
        typer.secho("run `mw sites build` first", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    sites = gpd.read_parquet(path)
    if sites.empty:
        typer.secho("no site polygons yet", fg=typer.colors.YELLOW)
        raise typer.Exit(code=2)
    rows = []
    try:
        for site in sites.itertuples():
            counts = residents_within(site.geometry, radii, project.crs_metric)
            rows += [
                {"site_id": site.site_id, "radius_km": r, "residents": n} for r, n in counts.items()
            ]
    except MissingCensusKeyError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc
    out = project.resolve(project.paths.interim) / "population.csv"
    pd.DataFrame(rows).assign(label=LABEL).to_csv(out, index=False)
    typer.echo(f"wrote {out}")


@context_app.command("pm25-layer")
def context_pm25_layer(
    offline: Annotated[
        bool, typer.Option(help="Rebuild from the newest file on disk, no download")
    ] = False,
    year: Annotated[
        int | None, typer.Option(help="Year to pull (default: the newest year the source lists)")
    ] = None,
    out_dir: Annotated[
        Path, typer.Option(help="Where the map image and its JSON are written")
    ] = config.REPO_ROOT / "web" / "public" / "context",
) -> None:
    """Washington University's satellite-derived fine particles (SatPM V6.GL.03), one annual
    average clipped to the project's box, as a map image and its key, as context only
    (-> web/public/context/pm25.png and pm25.json, which are committed)."""
    from methanewatch import pm25_layer

    project = config.load_project()
    raw = project.resolve(project.paths.raw)
    bbox = project.context.pm25_layer_bbox
    counts = _run_or_exit(pm25_layer.build, raw, bbox, out_dir, year, offline)
    typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))


@features_app.command("build")
def features_build() -> None:
    """One row of traits per site -> data/interim/site_features.parquet (ADR 0008)."""
    from methanewatch import features

    table = _run_or_exit(features.write_site_features, config.load_project())
    typer.echo(f"wrote {len(table)} sites to data/interim/site_features.parquet")


@datasets_app.command("build")
def datasets_build(
    only: Annotated[
        list[str] | None,
        typer.Option(
            help="emit, sentinel2, carbonmapper, ghgrp, calrecycle, census, boundaries, "
            "air-districts, sentinel2-crops, emit-files"
        ),
    ] = None,
) -> None:
    """Write datasets/<source>/ from the raw pulls in data/raw.

    ``sentinel2-crops`` and ``emit-files`` read pixels over the network and run only when
    named; ``emit-files`` needs the Earthdata login in ~/.netrc.
    """
    from methanewatch import datasets

    project = config.load_project()
    raw = project.resolve(project.paths.raw)
    interim = project.resolve(project.paths.interim)
    root = project.resolve(project.paths.datasets)
    sites = datasets.reference_points(root / "calrecycle" / "swis_pilot_sites.csv")
    steps = {
        "emit": lambda: datasets.build_emit(raw, root / "emit"),
        "sentinel2": lambda: datasets.build_sentinel2(raw, root / "sentinel2"),
        "carbonmapper": lambda: datasets.build_carbonmapper(raw, root / "carbonmapper"),
        "ghgrp": lambda: datasets.build_ghgrp(raw, interim, root / "ghgrp"),
        "calrecycle": lambda: datasets.build_calrecycle(raw, root / "calrecycle"),
        "census": lambda: datasets.build_census(
            raw, root / "census", sites, radius_km=6, county_fips=project.county_fips
        ),
        "boundaries": lambda: datasets.build_boundaries(
            raw, root / "boundaries", list(project.county_fips), project.carb_districts
        ),
        "air-districts": lambda: datasets.build_air_districts(raw, root / "boundaries"),
        "sentinel2-crops": lambda: datasets.build_sentinel2_crops(root, interim, sites),
        "emit-files": lambda: datasets.build_emit_files(raw, root, sites),
    }
    unknown = set(only or []) - set(steps)
    if unknown:
        raise typer.BadParameter(f"unknown dataset(s): {', '.join(sorted(unknown))}")
    network = {"sentinel2-crops", "emit-files"}
    for name in only or [s for s in steps if s not in network]:
        counts = _run_or_exit(steps[name])
        typer.echo(", ".join(f"{k}: {v}" for k, v in counts.items()))
        if name == "boundaries":
            from methanewatch.ingest.boundaries import DISTRICT_AS_OF, DISTRICT_CAVEAT

            typer.secho(
                f"air district outline is as of {DISTRICT_AS_OF}: {DISTRICT_CAVEAT}",
                fg=typer.colors.YELLOW,
            )


if __name__ == "__main__":
    app()


# --- publish ------------------------------------------------------------------------------


def _publications_dir() -> Path:
    project = config.load_project()
    return project.resolve(project.paths.processed) / "publications"


def _dsn() -> str:
    from methanewatch.publish.load import NoDatabaseError, dsn_from_env

    try:
        return dsn_from_env()
    except NoDatabaseError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc


@publish_app.command("build")
def publish_build(
    model_run: Annotated[str | None, typer.Option(help="Model run id (processed/runs).")] = None,
    screening_run: Annotated[
        str | None,
        typer.Option(
            help="A second model run for the sites --model-run does not have. Its rows are "
            "marked provisional."
        ),
    ] = None,
    check_run: Annotated[
        str | None, typer.Option(help="Check run id (processed/repair_outcomes).")
    ] = None,
    refresh: Annotated[str | None, typer.Option(help="Refresh id; default the latest.")] = None,
    allow_simulated: Annotated[
        bool, typer.Option(help="Accept a synthetic demo run (draft or review only).")
    ] = False,
    notes: Annotated[str | None, typer.Option(help="A note stored with the publication.")] = None,
) -> None:
    """Assemble a snapshot of one run, check it, and write it under processed/publications."""
    from methanewatch.publish import snapshot as snap

    project = config.load_project()
    try:
        s = _run_or_exit(
            snap.build,
            project,
            config.load_data_terms(),
            config.load_impact(),
            model_run_id=model_run,
            screening_run_id=screening_run,
            check_run_id=check_run,
            refresh_id=refresh,
            allow_simulated=allow_simulated,
            notes=notes,
        )
    except (
        snap.SimulatedRunError,
        snap.WordingError,
        snap.MeasureError,
        snap.RegulatorError,
        snap.WrongPeriodError,
    ) as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    out = s.write(_publications_dir())
    for name, df in s.tables.items():
        typer.echo(f"{name}: {len(df)} rows")
    used, left = s.model_instruments()
    if used:
        gaps = "; left out: " + ", ".join(f"{k} ({v})" for k, v in left.items()) if left else ""
        typer.echo(f"model run instruments: {', '.join(used)}{gaps}")
    if s.publication.get("screening_run_id"):
        est = s.tables["site_estimates"]
        n = int((est["model_run_id"] == s.publication["screening_run_id"]).sum())
        typer.echo(f"screening run {s.publication['screening_run_id']}: {n} provisional estimates")
    flags = ", ".join(k for k in ("simulated", "provisional") if s.publication[k])
    typer.echo(
        f"wrote {out} (data through {s.publication['data_through']}{', ' + flags if flags else ''})"
    )
    typer.echo(f"publication {s.publish_id}")


@publish_app.command("check")
def publish_check(
    publish_id: Annotated[str, typer.Argument(help="A built publication id.")],
) -> None:
    """Run the wording check again over a built snapshot's text fields."""
    from methanewatch.publish.snapshot import Snapshot, check_wording

    folder = _publications_dir() / publish_id
    if not folder.exists():
        typer.secho(f"no snapshot at {folder}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    problems = check_wording(Snapshot.read(folder).tables)
    for p in problems:
        typer.secho(p, fg=typer.colors.RED, err=True)
    if problems:
        raise typer.Exit(code=1)
    typer.echo("wording check passed")


@publish_app.command("push")
def publish_push(
    publish_id: Annotated[str, typer.Argument(help="A built publication id.")],
) -> None:
    """Load a built snapshot into the database as a draft, in one transaction."""
    from methanewatch.publish.load import push
    from methanewatch.publish.snapshot import Snapshot

    folder = _publications_dir() / publish_id
    if not folder.exists():
        typer.secho(
            f"no snapshot at {folder}; run `mw publish build` first", fg=typer.colors.RED, err=True
        )
        raise typer.Exit(code=2)
    try:
        counts = push(Snapshot.read(folder), _dsn())
    except Exception as exc:  # psycopg errors carry the plain reason, e.g. a paused project
        typer.secho(f"push failed, nothing was loaded: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    for name, n in counts.items():
        typer.echo(f"{name}: {n} rows")
    typer.echo(f"loaded {publish_id} as draft")


@publish_app.command("set-visibility")
def publish_set_visibility(
    publish_id: Annotated[str, typer.Argument()],
    visibility: Annotated[str, typer.Argument(help="draft, review or public")],
    yes: Annotated[bool, typer.Option("--yes", help="Skip the confirmation for public.")] = False,
) -> None:
    """Promote a publication. Public needs confirmation and never accepts a simulated run."""
    from methanewatch.publish.load import set_visibility

    if visibility == "public" and not yes:
        typer.confirm(f"Make {publish_id} visible on the public website?", abort=True)
    try:
        result = set_visibility(_dsn(), publish_id, visibility)
    except (ValueError, LookupError) as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"{result['publish_id']}: {result['from']} -> {result['to']}")
    hook = os.environ.get(
        "CF_DEPLOY_HOOK_PUBLIC" if visibility == "public" else "CF_DEPLOY_HOOK_REVIEW"
    )
    if hook:
        import httpx

        r = httpx.post(hook, timeout=30)
        typer.echo(f"deploy hook: {r.status_code}")


@publish_app.command("list")
def publish_list() -> None:
    """Publications in the database, newest first."""
    from methanewatch.publish.load import list_publications

    for p in list_publications(_dsn()):
        flags = " ".join(k for k in ("simulated", "provisional") if p[k])
        typer.echo(
            f"{p['publish_id']}  {p['visibility']:7}  data through {p['data_through']}  {flags}"
        )


@publish_app.command("prune")
def publish_prune(
    keep_review: Annotated[
        int, typer.Option(help="Newest review copies to keep (at least 1).")
    ] = 8,
    keep_draft: Annotated[int, typer.Option(help="Newest drafts to keep.")] = 2,
    apply: Annotated[
        bool, typer.Option("--apply", help="Delete them. Without this, only list them.")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Skip the confirmation.")] = False,
) -> None:
    """List old draft and review publications in the database, and with --apply remove them.

    A public publication and the newest review copy always stay (ADR 0021). The snapshot
    folders on disk are not touched, so a removed publication can be pushed again.
    """
    from methanewatch.publish.load import prune

    try:
        plan = prune(_dsn(), keep_review=keep_review, keep_draft=keep_draft)
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    for p in plan["publications"]:
        typer.echo(f"{p['publish_id']}  {p['visibility']:7}  data through {p['data_through']}")
    n, total = len(plan["publications"]), sum(plan["rows"].values())
    kept = ", ".join(f"{v} {k}" for k, v in sorted(plan["kept"].items())) or "none"
    typer.echo(f"{n} publications and {total} rows could be removed; staying: {kept}")
    if not n:
        return
    if not apply:
        typer.echo("dry run: nothing was removed; add --apply to remove them")
        return
    if not yes:
        typer.confirm(f"Remove these {n} publications from the database?", abort=True)
    done = prune(_dsn(), keep_review=keep_review, keep_draft=keep_draft, apply=True)
    typer.echo(f"removed {done['deleted']} publications")


@publish_app.command("boundaries")
def publish_boundaries(
    apply: Annotated[
        bool, typer.Option("--apply", help="Write them. Without this, only list them.")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Skip the confirmation.")] = False,
) -> None:
    """List the county and air district lines for the map, and with --apply load them.

    Only the regions in config/public_scope.json, and only files whose terms are confirmed in
    config/data_terms.yaml: the table is read by the public map. Every county and district row
    is replaced in one transaction; no other table is touched (ADR 0040).
    """
    from methanewatch.publish import boundaries as bnd

    project = config.load_project()
    try:
        plan = bnd.plan(
            project,
            config.load_public_scope(),
            config.load_data_terms(),
            project.resolve(project.paths.datasets) / "boundaries",
        )
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"regions in the public scope: {', '.join(plan.regions) or 'none'}")
    for o in plan.outlines:
        shift = f"  moved at most {o.shift_m:.0f} m" if o.shift_m is not None else ""
        typer.echo(
            f"{o.boundary_id:24} {o.kind:12} {o.name:28} {o.points:6} points "
            f"{o.bytes / 1000:7.1f} KB{shift}"
        )
    for line in plan.skipped:
        typer.echo(line)
    typer.echo(
        f"{len(plan.outlines)} lines; boundaries.geojson would be "
        f"{plan.geojson_bytes / 1000:.1f} KB"
    )
    if not apply:
        typer.echo("dry run: nothing was written; add --apply to load them")
        return
    if not yes:
        typer.confirm(
            f"Replace the map's county and district lines with these {len(plan.outlines)}?",
            abort=True,
        )
    try:
        done = bnd.apply(_dsn(), plan.outlines)
    except Exception as exc:  # psycopg errors carry the plain reason, e.g. a paused project
        typer.secho(f"load failed, nothing was changed: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"removed {done['removed']} rows, loaded {done['loaded']}")


# --- scheduled run ------------------------------------------------------------------------


@app.command("scheduled-run")
def scheduled_run(
    push: Annotated[
        bool, typer.Option(help="Load the snapshot into the database and mark it review.")
    ] = True,
    datasets: Annotated[
        bool, typer.Option(help="Rewrite datasets/ for EMIT, Sentinel-2 and Carbon Mapper.")
    ] = True,
    skip: Annotated[
        list[str] | None, typer.Option(help="Source to leave out: emit, sentinel2, carbonmapper")
    ] = None,
    branch: Annotated[
        str | None, typer.Option(help="Stop unless the checkout is on this branch, e.g. main.")
    ] = None,
    notify: Annotated[
        bool, typer.Option(help="Show a macOS notification if the run stops.")
    ] = False,
) -> None:
    """Refresh, rebuild datasets, build and push a review snapshot, call the review deploy hook.

    The snapshot carries the official fit (publish.official_model_run) only while the refreshed
    detections still match it for the sites it covers; otherwise it is loaded as a draft and the
    run stops before review. Sites added to the registry after the fit do not stop it. A fit
    named in publish.screening_model_run fills in the sites the official fit lacks.
    Exits 0 when every step ran and 2 when the run stopped, with the step and the reason; both
    are kept in data/processed/scheduled/<run_id>.json. Never makes anything public.
    """
    from methanewatch import scheduled

    m = scheduled.run(
        config.load_project(),
        push=push,
        build_datasets=datasets,
        skip=skip or (),
        branch=branch,
    )
    for name, result in m["steps"].items():
        if result.get("not_run"):
            typer.echo(f"{name}: not run")
        elif result.get("skipped"):
            typer.echo(f"{name}: skipped ({result['reason']})")
        elif result["ok"]:
            no_estimates = result.get("no_estimates")
            no_screening = result.get("screening_no_estimates")
            typer.echo(
                f"{name}: ok ({result['seconds']} s)"
                + (f"; no estimates: {no_estimates}" if no_estimates else "")
                + (f"; no screening estimates: {no_screening}" if no_screening else "")
            )
        else:
            typer.secho(f"{name}: FAILED {result['error']}", fg=typer.colors.RED, err=True)
        if result.get("warning"):
            typer.secho(f"WARNING: {result['warning']}", fg=typer.colors.YELLOW, err=True)
    touched = m["database_touch"]
    if touched.get("skipped"):
        typer.echo(f"database: not touched separately ({touched['reason']})")
    elif touched["ok"]:
        typer.echo(f"database: reachable (select 1, {touched['seconds']} s)")
    else:
        hint = f" ({touched['hint']})" if touched.get("hint") else ""
        typer.secho(f"database: {touched['error']}{hint}", fg=typer.colors.RED, err=True)
    typer.echo(f"manifest: data/processed/scheduled/{m['run_id']}.json")
    if not m["ok"]:
        typer.secho(f"stopped at {m['stopped_at']}: {m['reason']}", fg=typer.colors.RED, err=True)
        if notify:
            db = "" if touched["ok"] else f"{touched['error'].capitalize()}. "
            scheduled.notify(f"{db}Stopped at {m['stopped_at']}: {m['reason']}")
        raise typer.Exit(code=2)
    if m["visibility"] == "review":
        typer.echo(f"publication {m['publish_id']} is visible to the review build")
    else:
        typer.echo(f"publication {m['publish_id']} built, not loaded (--no-push)")


@app.command("scheduled-plist")
def scheduled_plist(
    out: Annotated[
        Path | None, typer.Option(help="Write the job here instead of printing it.")
    ] = None,
    datasets: Annotated[
        bool, typer.Option(help="Let the job rewrite datasets/ (left for you to commit).")
    ] = True,
) -> None:
    """The launchd job that runs `mw scheduled-run` on main twice a week from this checkout.

    Run it from the checkout the job should use. It only writes a file; loading the job is a
    separate `launchctl` command (README, "Scheduled run").
    """
    import sys

    from methanewatch import scheduled

    mw = Path(sys.executable).with_name("mw")
    if not mw.exists():
        typer.secho(f"no mw entry point next to {sys.executable}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    plist = scheduled.launchd_plist(config.REPO_ROOT, mw, datasets=datasets)
    if out is None:
        typer.echo(plist.decode())
        return
    out = out.expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(plist)
    domain = "gui/$(id -u)"
    typer.echo(f"wrote {out}")
    typer.echo(f"load it:  launchctl bootstrap {domain} {out}")
    typer.echo(f"run now:  launchctl kickstart {domain}/{scheduled.LAUNCHD_LABEL}")
    typer.echo(f"remove:   launchctl bootout {domain}/{scheduled.LAUNCHD_LABEL}")
    typer.echo(f"log:      {scheduled.LAUNCHD_LOG}")
