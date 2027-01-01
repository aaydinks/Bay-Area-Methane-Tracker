"""Ingest steps that write raw pulls and the interim tables ``coverage build`` reads.

The three sources of the pass table each have a ``write_*`` step that builds their interim
tables from the finished pulls under ``data/raw`` and nothing else; ``ingest_*`` downloads a
new pull and then calls it. ``mw rebuild`` calls only the ``write_*`` steps (ADR 0046).

- EMIT: scene footprints -> ``interim/footprints/emit.parquet``; scenes after the last day a
  plume search covers -> ``interim/emit_scenes_not_searched.parquet``, which no later step
  reads (ADR 0057); every plume complex NASA has listed, with whether it still does ->
  ``interim/emit_plume_outlines.parquet``. Once the complexes' metadata files are downloaded
  (`mw ingest emit-plumes`, Earthdata login), those still listed, with NASA's rates ->
  ``interim/plumes/emit-v2.parquet`` (ADR 0061).
- Sentinel-2: scene footprints -> ``interim/footprints/sentinel2.parquet``.
- Carbon Mapper: aircraft and Tanager scene footprints ->
  ``interim/footprints/carbonmapper.parquet``; plumes with rates ->
  ``interim/plumes/carbonmapper.parquet``. Built from every finished pull: one
  row per scene, and one row per plume at its most recently modified version.
- GHGRP: subpart HH facilities in the project's counties ->
  ``interim/ghgrp_facilities_<year>.csv``; reports for crosswalked sites ->
  ``interim/operator_reports.parquet``, and every gas they reported ->
  ``interim/site_metrics/ghgrp.parquet``.
- GHGRP subpart HH detail: the figures behind each crosswalked landfill's reported methane ->
  four tables in ``interim/ghgrp_detail/`` and six yearly measures in
  ``interim/site_metrics/ghgrp-detail.parquet`` (ADR 0031).

- Carbon Mapper CO2: plumes and scenes from their own raw folder -> counts per landfill and
  year in ``interim/site_metrics/carbonmapper-co2.parquet``, and nothing else (ADR 0024).
- Carbon Mapper before the model's window (2016 to July 2022): older aircraft plumes and scenes
  from their own raw folder -> ``interim/carbonmapper_history/`` and yearly counts of days flown
  over and days with a plume in ``interim/site_metrics/carbonmapper-history.parquet``; never
  the current footprint, plume, pass or detection tables (ADR 0035). The earlier period's own
  passes and detections go beside them in ``interim/carbonmapper_history/`` (ADR 0060).
- EPA landfill gas program (LMOP): EPA's California workbook -> how each matched landfill is
  run, in ``interim/site_metrics/epa-lmop.parquet``, and the EPA landfills in the project's
  counties that no site is matched to in ``interim/lmop_unmatched.csv`` (ADR 0025).
- Water-monitoring records: the State Water Board's open files of GeoTracker land disposal
  records, wells and PFAS tests -> ``interim/geotracker/`` and counts for each landfill whose
  match is confirmed, in ``interim/site_metrics/geotracker.parquet`` (ADR 0052). No test
  result is read.
- CalEnviroScreen: the state's geodatabase of census tracts -> the score of the tract each
  landfill sits in and of the tracts around it, in ``interim/site_metrics/calenviroscreen.parquet``
  (ADR 0026). Context only.
- EPA air monitors: EPA's annual file for each of five years -> the nearest fine-particle and
  NO2 monitor to each landfill, in ``interim/site_metrics/epa-aqs.parquet`` (ADR 0027).
  Context only.
- EPA's Air Quality Index by county: EPA's county file for each of the same five years -> the
  project's counties in ``interim/epa-aqi/county_aqi.parquet``, and each landfill's county at
  its newest year with a row in ``interim/site_metrics/epa-aqi.parquet`` (ADR 0037). Context
  only.
- EPA landfill reports (WebFIRE): the twice-yearly reports matched landfills file under the
  federal landfill air rule -> their reporting periods, the readings listed as over a limit
  and the wells listed as added, in ``interim/webfire/`` (ADR 0028), and a count of each per
  report in ``interim/site_metrics/epa-webfire.parquet`` (ADR 0029).
- Agency records (ADR 0032): the air district's table of notices it has issued and ECHO's
  Clean Air Act file -> the records at matched landfills in ``interim/notices/``, and yearly
  counts of the air district's notices in ``interim/site_metrics/baaqmd-notices.parquet``.
- Reported air pollutants: CARB's emission inventory for each landfill's matched facility
  record -> ``interim/pollutants/``, and its criteria pollutants and eight toxic substances
  for the newest database year in ``interim/site_metrics/carb-criteria.parquet`` and
  ``carb-toxics.parquet``; the Bay Area Air District's toxic inventory is read only to check
  CARB's toxic figures (ADR 0033).
- EPA's National Emissions Inventory (ADR 0050): the facility-level file of the newest
  inventory -> each matched record and its figures in ``interim/nei/``, and six criteria
  pollutants and seven other substances that California submitted for each confirmed match in
  ``interim/site_metrics/epa-nei-criteria.parquet`` and ``epa-nei-toxics.parquet``.
- CARB's satellite methane programme (ADR 0034): the dashboard's file of plume events, the
  operator's answer to each as CARB notes it -> every event placed against the registry
  outlines in ``interim/calsmp/``, and yearly counts per landfill in
  ``interim/site_metrics/carb-calsmp.parquet``. The provider's rates are never read.
- Climate TRACE (ADR 0053): the release's California landfill lists for methane, NMVOC and fine
  particles, and the record of each source near a landfill -> every source in
  ``interim/climate_trace/sources.parquet``, the sources near each landfill in
  ``interim/climate_trace/match_candidates.csv``, and the figures of each landfill confirmed in
  ``data/registry/climate_trace_crosswalk.csv`` in ``interim/site_metrics/climate-trace.parquet``.
  Another group's model, shown as context only.
- CalRecycle SWIS records (ADR 0051): each landfill's inspection list, the items inspectors
  noted, and its landfill activity's page -> ``interim/swis_records/``, yearly counts of
  inspections in ``interim/site_metrics/calrecycle-inspections.parquet``, the landfill's
  details as of the pull in ``interim/site_metrics/calrecycle-site-details.parquet`` and the
  facts about its inspections on file in ``calrecycle-inspections-on-file.parquet``.
- Whole-site flights (ADR 0058): four publications of aircraft flights that measured a
  landfill's whole emission on one day -> every flight in
  ``interim/whole_site_flights/flights.parquet`` and, for each landfill in
  ``data/registry/whole_site_flights_crosswalk.csv``, its flights and their range in
  ``interim/site_metrics/guha-2020-flights.parquet`` (open) and ``carb-flights.parquet``
  (review only). Never a pass or a detection.
- UNEP's plume list (ADR 0059): the plumes UNEP lists from satellites with a fine pixel ->
  ``interim/unep_plumes/plumes.parquet``, placed against the registry outlines, and yearly
  counts of days with one in ``interim/site_metrics/unep-plumes.parquet``. A list of detections
  only: never the footprint, plume, pass or detection tables.
- The published table of landfill plume flights (ADR 0066), Cusworth et al. 2024 -> the days,
  plumes and averages of the landfills in ``data/registry/published_flights_crosswalk.csv`` in
  ``interim/published_flights/``, and four figures per landfill in
  ``interim/site_metrics/cusworth-2024-flights.parquet``. The same flights as the older aircraft
  passes, so never a pass, a detection or an input of a fit.

Footprint tables are rebuilt from every raw pull of that source, deduplicated by
scene, so repeated or overlapping pulls are safe.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import geopandas as gpd
import pandas as pd

from methanewatch import provenance, schemas
from methanewatch.attribution import attribute_plumes
from methanewatch.config import ProjectConfig, load_impact
from methanewatch.ingest import (
    aqi,
    aqs,
    calenviroscreen,
    carbonmapper,
    carbonmapper_co2,
    carbonmapper_history,
    climate_trace,
    emit,
    geotracker,
    ghgrp,
    ghgrp_detail,
    lmop,
    nei,
    pollutants,
    published_flights,
    webfire,
    whole_site_flights,
)
from methanewatch.provenance import PullManifest
from methanewatch.sentinel2 import search as s2

BBox = tuple[float, float, float, float]


def registry_bbox(project: ProjectConfig) -> BBox | None:
    """Bounds of all site polygons plus the plume search radius, or None if no sites yet."""
    path = project.resolve(project.paths.interim) / "sites.parquet"
    if not path.exists():
        return None
    sites = gpd.read_parquet(path)
    if sites.empty:
        return None
    buffered = sites.to_crs(project.crs_metric).buffer(project.attribution.search_radius_km * 1000)
    minx, miny, maxx, maxy = buffered.to_crs("EPSG:4326").total_bounds
    return (float(minx), float(miny), float(maxx), float(maxy))


def _write_footprints(frames: list[gpd.GeoDataFrame], out: Path) -> int:
    fp = pd.concat(frames, ignore_index=True).drop_duplicates("scene_id")
    out.parent.mkdir(parents=True, exist_ok=True)
    gpd.GeoDataFrame(fp, geometry="geometry", crs="EPSG:4326").to_parquet(out)
    return len(fp)


def _checked(pulls: list[Path], verify: bool) -> int:
    """Check each pull's files against its manifest when ``verify``; the number checked."""
    return sum(provenance.verify_pull(p) for p in pulls) if verify else 0


def emit_pulls(raw: Path, short_name: str, through: datetime | None = None) -> list[Path]:
    """Finished EMIT pulls of one collection, oldest first."""
    return provenance.finished_pulls(raw / "emit", f"emit-{short_name.lower()}-", through)


def sentinel2_pulls(raw: Path, through: datetime | None = None) -> list[Path]:
    """Finished Sentinel-2 scene searches, oldest first."""
    return provenance.finished_pulls(raw / "sentinel2", "sentinel2-", through)


def carbonmapper_pulls(raw: Path, through: datetime | None = None) -> list[Path]:
    """Finished Carbon Mapper pulls, oldest first."""
    return provenance.through(carbonmapper.finished_pulls(raw), through)


# What `mw ingest emit` and a refresh report; the reason is there only when scenes are held back
EMIT_COUNTS = (
    "emit_scenes",
    "emit_scenes_held_back",
    "held_back_because",
    "emit_plume_complexes",
    "emit_complexes_withdrawn",
    "emit_complexes_by_rate",
)


def ingest_emit(project: ProjectConfig, bbox: BBox, start: date, end: date) -> dict[str, int]:
    raw = project.resolve(project.paths.raw)
    emit.pull(emit.ENH, bbox, start, end, raw)
    emit.pull(emit.PLM, bbox, start, end, raw)
    counts = write_emit(project)
    return {k: counts[k] for k in EMIT_COUNTS if k in counts}


def ingest_emit_plumes(project: ProjectConfig) -> dict:
    """Download the metadata file of every complex in the saved searches, then rebuild.

    Kept out of ``ingest_emit``, which a refresh calls: this step needs an Earthdata login,
    and one that has expired must not stop the scene list from being read.
    """
    raw = project.resolve(project.paths.raw)
    found = emit_pulls(raw, emit.PLM)
    if not found:
        raise FileNotFoundError("no saved EMIT plume search yet; run `mw ingest emit`")
    records = [r for p in found for r in emit.load_pull(p)]
    pull = emit.pull_plume_metadata(records, raw, emit.earthdata_session())
    gone = json.loads((pull / "manifest.json").read_text())["params"]["not_available"]
    counts = write_emit(project)
    return {
        "pull": pull.name,
        "files_not_available": len(gone),
        **{k: counts[k] for k in EMIT_COUNTS if k in counts},
    }


def write_emit(
    project: ProjectConfig, *, through: datetime | None = None, verify: bool = False
) -> dict:
    """Interim EMIT footprints and plume-complex outlines from every finished pull on disk.

    Scenes dated after ``ingest.emit_plume_search_through`` go to their own table instead of
    the footprints, so they never become passes (ADR 0057). The plume table is written only
    when the complexes' metadata files have been downloaded, and removed otherwise, so the
    tables always follow from the pulls that were read (ADR 0061).

    Reads ``data/raw/emit`` only. ``through`` keeps the pulls started at or before that time;
    ``verify`` checks each pull's files against its manifest first.
    """
    raw = project.resolve(project.paths.raw)
    interim = project.resolve(project.paths.interim)
    pulls = {name: emit_pulls(raw, name, through) for name in (emit.ENH, emit.PLM)}
    for name, found in pulls.items():
        if not found:
            raise FileNotFoundError(
                f"no saved EMIT pull of {name} under data/raw/emit"
                + (f" started by {through:%Y-%m-%d %H:%M:%S} UTC" if through else "")
                + "; run `mw ingest emit`"
            )
    metadata = provenance.finished_pulls(raw / "emit", f"{emit.METADATA_PULL}-", through)
    checked = _checked([*(p for found in pulls.values() for p in found), *metadata], verify)

    def records(name: str) -> list[dict]:
        return [r for p in pulls[name] for r in emit.load_pull(p)]

    through_day = project.ingest.emit_plume_search_through
    searched, held = emit.split_scenes(records(emit.ENH), through_day)
    n_fp = _write_footprints([emit.footprints(searched)], interim / "footprints" / "emit.parquet")
    # Written even when empty, so an earlier run's table is never left behind
    n_held = _write_footprints(
        [emit.footprints(held)], interim / "emit_scenes_not_searched.parquet"
    )
    held_back: dict = {"emit_scenes_held_back": n_held}
    if n_held:
        held_back["held_back_because"] = f"no plume search covers scenes after {through_day}"
    outlines = emit.complexes(pulls[emit.PLM])
    outlines.to_parquet(interim / "emit_plume_outlines.parquet")
    plume_path = interim / "plumes" / "emit-v2.parquet"
    by_rate = {}
    if metadata:
        plumes = emit.complex_plumes(
            outlines, emit.load_plume_metadata(metadata), project.crs_metric
        )
        plume_path.parent.mkdir(parents=True, exist_ok=True)
        plumes.to_parquet(plume_path)
        by_rate["emit_complexes_by_rate"] = plumes["rate_status"].value_counts().to_dict()
    else:
        plume_path.unlink(missing_ok=True)
    return {
        "pulls": sum(len(found) for found in pulls.values()),
        "newest_pull": max(found[-1].name for found in pulls.values()),
        "files_checked": checked,
        "emit_scenes": n_fp,
        **held_back,
        "emit_plume_complexes": len(outlines),
        "emit_complexes_withdrawn": int((~outlines["listed"]).sum()),
        **by_rate,
    }


def ingest_carbonmapper(project: ProjectConfig, bbox: BBox, start: date, end: date) -> dict:
    carbonmapper.pull(bbox, start, end, project.resolve(project.paths.raw))
    return write_carbonmapper(project)


def write_carbonmapper(
    project: ProjectConfig, *, through: datetime | None = None, verify: bool = False
) -> dict:
    """Interim footprint and plume tables merged from every finished Carbon Mapper pull.

    Reads ``data/raw/carbonmapper`` only. ``through`` keeps the pulls started at or before
    that time; ``verify`` checks each pull's files against its manifest first.
    """
    pulls = carbonmapper_pulls(project.resolve(project.paths.raw), through)
    if not pulls:
        raise FileNotFoundError(
            "no saved Carbon Mapper pull under data/raw/carbonmapper"
            + (f" started by {through:%Y-%m-%d %H:%M:%S} UTC" if through else "")
            + "; run `mw ingest carbonmapper`"
        )
    checked = _checked(pulls, verify)
    interim = project.resolve(project.paths.interim)
    fp = carbonmapper.footprints(carbonmapper.merged_scenes(pulls))
    n_fp = _write_footprints([fp], interim / "footprints" / "carbonmapper.parquet")
    plumes = carbonmapper.plumes(carbonmapper.merged_plumes(pulls))
    out = interim / "plumes" / "carbonmapper.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    plumes.to_parquet(out)
    return {
        "pulls": len(pulls),
        "newest_pull": pulls[-1].name,
        "files_checked": checked,
        "scenes": n_fp,
        "scenes_by_instrument": fp["instrument"].value_counts().to_dict(),
        "plumes": len(plumes),
        "plumes_with_rate": int(plumes["q_kg_hr"].notna().sum()),
        "plume_versions": plumes["data_version"].value_counts().to_dict(),
    }


def ingest_carbonmapper_co2(project: ProjectConfig, bbox: BBox, start: date, end: date) -> dict:
    carbonmapper_co2.pull(bbox, start, end, project.resolve(project.paths.raw))
    return write_carbonmapper_co2(project)


def write_carbonmapper_co2(project: ProjectConfig) -> dict:
    """CO2 plume and pass counts per landfill and year, from every finished CO2 pull.

    Rerun this after the registry changes: the counts depend on each landfill's outline.
    """
    pulls = carbonmapper_co2.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no Carbon Mapper CO2 pull yet; run `mw ingest carbonmapper-co2`")
    interim = project.resolve(project.paths.interim)
    if not (interim / "sites.parquet").exists():
        raise FileNotFoundError("no site table yet; run `mw sites build`")
    sites = gpd.read_parquet(interim / "sites.parquet")
    plumes = carbonmapper_co2.merged_plumes(pulls)
    scenes = carbonmapper_co2.merged_scenes(pulls)
    near = carbonmapper_co2.plumes_near(
        plumes, sites, buffer_m=project.attribution.buffer_m, metric_crs=project.crs_metric
    )
    passes = carbonmapper_co2.passes_over(
        scenes,
        sites,
        min_coverage_frac=project.coverage.min_coverage_frac,
        metric_crs=project.crs_metric,
    )
    rows = carbonmapper_co2.yearly_counts(near, passes, pulls[-1].name)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{carbonmapper_co2.SOURCE}.parquet")
    return {
        "pulls": len(pulls),
        "newest_pull": pulls[-1].name,
        "co2_plumes": len(plumes),
        "co2_plumes_by_sector": plumes["ipcc_sector"].fillna("no tag").value_counts().to_dict(),
        "co2_scenes": len(scenes),
        "sites_with_a_pass": int(passes["site_id"].nunique()),
        "site_days_searched": len(passes),
        "plumes_near_a_site": int(near["plume_id"].nunique()),
        "near_plumes_by_sector": near.drop_duplicates("plume_id")["ipcc_sector"]
        .fillna("no tag")
        .value_counts()
        .to_dict(),
        "rows": len(rows),
    }


def ingest_carbonmapper_history(project: ProjectConfig, bbox: BBox, start: date, end: date) -> dict:
    last = carbonmapper_history.window_end(project.ingest.start)
    if end > last:
        raise ValueError(
            f"the older passes end on {last}; from {project.ingest.start} they belong to the "
            "model's window (`mw ingest carbonmapper`)"
        )
    carbonmapper_history.pull(bbox, start, end, project.resolve(project.paths.raw))
    return write_carbonmapper_history(project)


def write_carbonmapper_history(project: ProjectConfig) -> dict:
    """Yearly counts of the older aircraft passes and plume days, from every finished pull, and
    the passes and detections of the earlier period's own fit (ADR 0060).

    Writes ``interim/carbonmapper_history/`` and ``interim/site_metrics/carbonmapper-history
    .parquet`` and nothing else. Rerun it after the registry changes: the counts depend on each
    landfill's outline.
    """
    hist = carbonmapper_history
    pulls = hist.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError(
            "no older Carbon Mapper pull yet; run `mw ingest carbonmapper-history`"
        )
    interim = project.resolve(project.paths.interim)
    if not (interim / "sites.parquet").exists():
        raise FileNotFoundError("no site table yet; run `mw sites build`")
    sites = gpd.read_parquet(interim / "sites.parquet")
    nb_path = interim / "neighbors.parquet"
    neighbors = gpd.read_parquet(nb_path) if nb_path.exists() else sites.iloc[0:0]
    last = hist.window_end(project.ingest.start)
    merged = hist.merged_plumes(pulls)
    plumes = hist.plume_table(merged)
    scenes = hist.scene_table(hist.merged_scenes(pulls))
    hist.check_window(plumes["acquired_utc"], last, "a plume")
    hist.check_window(scenes["acquired_utc"], last, "a scene")

    # The methane model's own attribution rule (ADR 0022): only inside and buffer are counted.
    attributed = (
        attribute_plumes(
            plumes,
            sites,
            neighbors,
            buffer_m=project.attribution.buffer_m,
            search_radius_m=project.attribution.search_radius_km * 1000,
            metric_crs=project.crs_metric,
            waste_sectors=project.attribution.waste_sectors,
        )
        if len(plumes)
        else plumes.assign(site_id=None, attribution=None, distance_m=None)
    )
    assigned = attributed[attributed["attribution"].isin(["inside", "buffer"])]
    passes = carbonmapper_co2.passes_over(
        scenes,
        sites,
        min_coverage_frac=project.coverage.min_coverage_frac,
        metric_crs=project.crs_metric,
    )
    found = hist.plume_days(assigned)
    rows = hist.yearly_counts(passes, found, pulls[-1].name)
    overpasses, detections, fit_counts = hist.earlier_passes(
        scenes,
        sites,
        attributed,
        hist.plume_rates(merged),
        project.coverage,
        project.crs_metric,
    )

    out = interim / hist.INTERIM
    out.mkdir(parents=True, exist_ok=True)
    attributed.to_parquet(out / "plumes.parquet")
    scenes.to_parquet(out / "scenes.parquet")
    overpasses.to_parquet(out / "overpasses.parquet")
    detections.to_parquet(out / "detections.parquet")
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{hist.SOURCE}.parquet")

    ambiguous = attributed[attributed["attribution"] == "ambiguous"]
    uncounted = found.merge(passes, on=["site_id", "day", "year"], how="left", indicator=True)
    times = pd.concat([plumes["acquired_utc"], scenes["acquired_utc"]])
    return {
        "pulls": len(pulls),
        "newest_pull": pulls[-1].name,
        "first_day": str(times.min().date()) if len(times) else None,
        "last_day": str(times.max().date()) if len(times) else None,
        "scenes": len(scenes),
        "scenes_by_instrument": scenes["platform"].value_counts().to_dict(),
        "plumes": len(plumes),
        "plumes_by_instrument": plumes["platform"].value_counts().to_dict(),
        "waste_sector_plumes": int(
            plumes["ipcc_sector"].isin(project.attribution.waste_sectors).sum()
        ),
        "plumes_whose_flight_line_is_not_listed": int(
            (~plumes["flight_line"].isin(set(scenes["scene_id"]))).sum()
        ),
        "plumes_assigned": len(assigned),
        "plumes_ambiguous": len(ambiguous),
        "ambiguous_by_sector": ambiguous["ipcc_sector"].fillna("no tag").value_counts().to_dict(),
        "sites_with_a_pass": int(passes["site_id"].nunique()),
        "site_days_flown": len(passes),
        "sites_with_a_plume": int(found["site_id"].nunique()),
        "plume_days": len(found),
        "plume_days_without_a_counted_pass": int((uncounted["_merge"] == "left_only").sum()),
        "rows": len(rows),
        **fit_counts,
    }


def ingest_sentinel2(
    project: ProjectConfig, bbox: BBox, start: date, end: date, max_cloud: float = 100.0
) -> dict[str, int]:
    raw = project.resolve(project.paths.raw)
    items = s2.search_scenes(bbox, start, end, max_cloud=max_cloud)
    manifest = PullManifest.start(
        "sentinel2",
        f"{s2.EARTH_SEARCH} {s2.COLLECTION}",
        {"bbox": bbox, "start": start.isoformat(), "end": end.isoformat(), "max_cloud": max_cloud},
    )
    pull_dir = raw / "sentinel2" / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    path = pull_dir / "items.json"
    path.write_text(json.dumps(items))
    manifest.finish(pull_dir, [path], n_records=len(items))

    counts = write_sentinel2(project)
    return {
        "sentinel2_scenes_this_pull": len(items),
        "sentinel2_scenes_total": counts["sentinel2_scenes"],
    }


def write_sentinel2(
    project: ProjectConfig, *, through: datetime | None = None, verify: bool = False
) -> dict:
    """Interim Sentinel-2 footprints from every finished scene search on disk.

    Reads ``data/raw/sentinel2`` only. ``through`` keeps the pulls started at or before that
    time; ``verify`` checks each pull's files against its manifest first.
    """
    raw = project.resolve(project.paths.raw)
    interim = project.resolve(project.paths.interim)
    pulls = [p for p in sentinel2_pulls(raw, through) if (p / "items.json").exists()]
    if not pulls:
        raise FileNotFoundError(
            "no saved Sentinel-2 scene search under data/raw/sentinel2"
            + (f" started by {through:%Y-%m-%d %H:%M:%S} UTC" if through else "")
            + "; run `mw s2 search`"
        )
    checked = _checked(pulls, verify)
    frames = [s2.footprints(json.loads((p / "items.json").read_text())) for p in pulls]
    n = _write_footprints(frames, interim / "footprints" / "sentinel2.parquet")
    return {
        "pulls": len(pulls),
        "newest_pull": pulls[-1].name,
        "files_checked": checked,
        "sentinel2_scenes": n,
    }


def ingest_ghgrp(project: ProjectConfig, year: int) -> dict[str, int]:
    raw = project.resolve(project.paths.raw)
    interim = project.resolve(project.paths.interim)
    registry = project.resolve(project.paths.registry)
    interim.mkdir(parents=True, exist_ok=True)

    facilities = ghgrp.facilities_in([c.name for c in project.counties], year)
    facilities.to_csv(interim / f"ghgrp_facilities_{year}.csv", index=False)

    crosswalk = pd.read_csv(registry / "operator_crosswalk.csv", dtype=str)
    ids = crosswalk["ghgrp_facility_id"].dropna().tolist()
    if not ids:
        return {"facilities_in_regions": len(facilities), "operator_rows": 0}
    pull_dir = ghgrp.pull_reports(ids, raw)
    reports = ghgrp.normalize(pull_dir, crosswalk, load_impact().ghgrp_gwp_ch4.by_year())
    reports.to_parquet(interim / "operator_reports.parquet")
    # Every gas the matched facilities reported, for the measures table (ADR 0019)
    gases, left_out = ghgrp.normalize_gases(pull_dir, crosswalk)
    (interim / "site_metrics").mkdir(exist_ok=True)
    gases.to_parquet(interim / "site_metrics" / "ghgrp.parquet")
    return {
        "facilities_in_regions": len(facilities),
        "operator_rows": len(reports),
        "gas_rows": len(gases),
        "gas_rows_left_out": int(left_out["rows"].sum()),
    }


def ingest_ghgrp_detail(project: ProjectConfig) -> dict:
    registry = project.resolve(project.paths.registry)
    crosswalk = ghgrp_detail.read_crosswalk(registry / "operator_crosswalk.csv")
    ghgrp_detail.pull(crosswalk["ghgrp_facility_id"].tolist(), project.resolve(project.paths.raw))
    return write_ghgrp_detail(project)


def write_ghgrp_detail(project: ProjectConfig) -> dict:
    """The subpart HH detail of each matched landfill, from the newest pull (ADR 0031).

    Rerun this after ``data/registry/operator_crosswalk.csv`` changes. A corrected match needs
    no download; a newly matched facility does, because only matched facilities are downloaded.
    """
    pulls = ghgrp_detail.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no EPA subpart HH detail yet; run `mw ingest ghgrp-detail`")
    newest = pulls[-1]
    registry = project.resolve(project.paths.registry)
    crosswalk = ghgrp_detail.read_crosswalk(registry / "operator_crosswalk.csv")
    got = ghgrp_detail.tables(newest, crosswalk)
    interim = project.resolve(project.paths.interim)
    out = interim / "ghgrp_detail"
    out.mkdir(parents=True, exist_ok=True)
    for table, name in ghgrp_detail.INTERIM.items():
        got[table].to_parquet(out / f"{name}.parquet")
    rows, left_out = ghgrp_detail.measures(got, pull_id=newest.name)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{ghgrp_detail.SOURCE}.parquet")
    left_out.to_csv(out / "left_off_pages.csv", index=False)
    years = rows["period"].astype(int)
    return {
        "pull": newest.name,
        "landfills_with_rows": int(rows["site_id"].nunique()),
        "first_year": int(years.min()) if len(rows) else None,
        "last_year": int(years.max()) if len(rows) else None,
        "measure_rows": len(rows),
        "figures_left_off_pages": int(left_out["rows"].sum()),
    }


def ingest_pollutants(project: ProjectConfig) -> dict:
    registry = project.resolve(project.paths.registry)
    crosswalk = pollutants.read_crosswalk(registry / "carb_facility_crosswalk.csv")
    raw = project.resolve(project.paths.raw)
    pollutants.pull(crosswalk, raw)
    pollutants.pull_district(raw)
    return write_pollutants(project)


def write_pollutants(project: ProjectConfig) -> dict:
    """Each matched landfill's reported air pollutants, from the newest pulls (ADR 0033).

    Rerun this after ``data/registry/carb_facility_crosswalk.csv`` changes. A corrected match
    needs no download; a newly matched record does, because only matched records are pulled.
    """
    raw = project.resolve(project.paths.raw)
    pulls = pollutants.finished_pulls(raw, pollutants.CARB_RAW)
    district_pulls = pollutants.finished_pulls(raw, pollutants.DISTRICT_SOURCE)
    if not pulls or not district_pulls:
        raise FileNotFoundError("no CARB or Air District inventory yet; run `mw ingest pollutants`")
    newest = pulls[-1]
    registry = project.resolve(project.paths.registry)
    crosswalk = pollutants.read_crosswalk(registry / "carb_facility_crosswalk.csv")
    got = pollutants.tables(newest, crosswalk)
    workbook = sorted(district_pulls[-1].glob("*.xlsx"))[-1]
    district = pollutants.district_toxics(workbook, crosswalk)
    check = pollutants.check_toxics(got["toxics"], district)
    rows, left_out = pollutants.measures(got, pull_id=newest.name)

    interim = project.resolve(project.paths.interim)
    out = interim / "pollutants"
    out.mkdir(parents=True, exist_ok=True)
    for name in ("records", "criteria", "toxics"):
        got[name].to_parquet(out / f"carb_{name}.parquet")
    district.to_parquet(out / "district_toxics.parquet")
    check.to_csv(out / "toxics_check.csv", index=False)
    left_out.to_csv(out / "left_off_pages.csv", index=False)
    missing = pollutants.missing_records(got, crosswalk)
    pd.DataFrame({"site_id": missing}).to_csv(out / "records_not_listed.csv", index=False)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    for source in (pollutants.CRITERIA_SOURCE, pollutants.TOXICS_SOURCE):
        part = rows[rows["source"] == source].reset_index(drop=True)
        part.to_parquet(interim / "site_metrics" / f"{source}.parquet")
    years = sorted(set(got["records"]["year"]))
    return {
        "pull": newest.name,
        "database_year": years[-1] if years else None,
        "records_matched": len(pollutants.matched(crosswalk)),
        "records_confirmed": int(pollutants.matched(crosswalk)["confirmed"].sum()),
        "records_not_listed": len(missing),
        "landfills_with_toxics": int(got["toxics"]["site_id"].nunique()),
        "district_inventory_year": pollutants.DISTRICT_YEAR,
        "bay_area_toxics_checked": len(check),
        "bay_area_toxics_agree": int(check["agree"].sum()),
        "measure_rows": len(rows),
        "figures_left_off_pages": int(left_out["rows"].sum()),
    }


def ingest_nei(project: ProjectConfig) -> dict:
    nei.pull(project.resolve(project.paths.raw))
    return write_nei(project)


def write_nei(project: ProjectConfig) -> dict:
    """Each matched landfill's figures in EPA's National Emissions Inventory (ADR 0050).

    Rerun this after ``data/registry/nei_facility_crosswalk.csv`` changes; the whole state is
    in every pull, so a new match needs no download.
    """
    raw = project.resolve(project.paths.raw)
    pulls = nei.finished_pulls(raw)
    if not pulls:
        raise FileNotFoundError("no NEI facility file yet; run `mw ingest nei`")
    newest = pulls[-1]
    registry = project.resolve(project.paths.registry)
    path = registry / "nei_facility_crosswalk.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing: the match of landfills to NEI records")
    carb = pollutants.read_crosswalk(registry / "carb_facility_crosswalk.csv")
    from methanewatch.ingest import echo

    echo_path = registry / "echo_crosswalk.csv"
    echo_xw = echo.read_crosswalk(echo_path) if echo_path.exists() else None
    crosswalk = nei.read_crosswalk(path, carb, echo_xw)
    archive = newest / nei.ARCHIVE
    year = nei.inventory_year(archive)
    rows = nei.read_state(archive)
    got = nei.tables(rows, crosswalk, year)
    measures, left_out = nei.measures(got, pull_id=newest.name)

    interim = project.resolve(project.paths.interim)
    out = interim / "nei"
    out.mkdir(parents=True, exist_ok=True)
    nei.state_records(rows).to_parquet(out / "state_records.parquet")
    got["records"].to_parquet(out / "records.parquet")
    got["figures"].to_parquet(out / "figures.parquet")
    left_out.to_csv(out / "left_off_pages.csv", index=False)
    missing = nei.missing_records(got, crosswalk)
    pd.DataFrame({"site_id": missing}).to_csv(out / "records_not_listed.csv", index=False)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    for source in (nei.CRITERIA_SOURCE, nei.TOXICS_SOURCE):
        part = measures[measures["source"] == source].reset_index(drop=True)
        part.to_parquet(interim / "site_metrics" / f"{source}.parquet")
    m = nei.matched(crosswalk)
    figures = measures[measures["metric_id"] != nei.RECORD]
    return {
        "pull": newest.name,
        "inventory_year": year,
        "state_records": int(rows["eis facility id"].nunique()),
        "records_matched": len(m),
        "records_confirmed": int(m["confirmed"].sum()),
        "records_not_listed": len(missing),
        "landfills_with_figures": int(figures["site_id"].nunique()),
        "measure_rows": len(measures),
        "figures_left_off_pages": int(left_out["rows"].sum()),
    }


def ingest_lmop(project: ProjectConfig) -> dict:
    lmop.pull(project.resolve(project.paths.raw))
    return write_lmop(project)


def write_lmop(project: ProjectConfig) -> dict:
    """How each matched landfill is run, from the newest pull of EPA's landfill gas file.

    Rerun this after ``data/registry/lmop_crosswalk.csv`` changes: no download is needed.
    """
    pulls = lmop.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no EPA landfill gas file yet; run `mw ingest lmop`")
    newest = pulls[-1]
    details = lmop.pull_details(newest)
    table = lmop.read_workbook(newest / lmop.FILE)
    crosswalk = lmop.read_crosswalk(project.resolve(project.paths.registry) / "lmop_crosswalk.csv")
    rows, gone = lmop.measures(
        table, crosswalk, edition=details["edition"], url=details["file_url"], pull_id=newest.name
    )
    interim = project.resolve(project.paths.interim)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{lmop.SOURCE}.parquet")
    # EPA landfills in the project's counties that no site is matched to, for a hand check
    listed = lmop.landfills(table)
    in_counties = listed[listed[lmop.C_COUNTY].isin([c.name for c in project.counties])]
    matched = set(crosswalk["lmop_landfill_id"].dropna().astype(int))
    unmatched = in_counties[~in_counties.index.isin(matched)]
    unmatched[[lmop.C_NAME, lmop.C_COUNTY, lmop.C_GHGRP]].to_csv(interim / "lmop_unmatched.csv")
    return {
        "newest_pull": newest.name,
        "edition": details["edition"],
        "epa_landfills_in_file": len(listed),
        "epa_landfills_in_counties": len(in_counties),
        "sites_matched": int(rows["site_id"].nunique()),
        "matches_checked_by_hand": int(rows.loc[rows["confirmed"], "site_id"].nunique()),
        "epa_landfills_unmatched": len(unmatched),
        "matched_but_no_longer_listed": len(gone),
        "rows": len(rows),
    }


def ingest_geotracker(project: ProjectConfig) -> dict:
    registry = project.resolve(project.paths.registry)
    crosswalk = geotracker.read_crosswalk(registry / "geotracker_crosswalk.csv")
    geotracker.pull(crosswalk, project.resolve(project.paths.raw))
    return write_geotracker(project)


def write_geotracker(project: ProjectConfig) -> dict:
    """Each matched landfill's water-monitoring records, from the newest pull (ADR 0052).

    Rerun this after ``data/registry/geotracker_crosswalk.csv`` changes. Confirming a match
    needs no download; a newly matched record does, because wells and PFAS tests are pulled
    only for the records in the match list.
    """
    pulls = geotracker.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no water board files yet; run `mw ingest geotracker`")
    newest = pulls[-1]
    registry = project.resolve(project.paths.registry)
    crosswalk = geotracker.read_crosswalk(registry / "geotracker_crosswalk.csv")
    asked = set(geotracker.pull_details(newest)["global_ids"])
    not_pulled = sorted(set(geotracker.matched(crosswalk)["global_id"]) - asked)
    if not_pulled:
        raise FileNotFoundError(
            f"the newest pull holds no wells or tests for {not_pulled}; "
            "run `mw ingest geotracker` without --offline"
        )
    sites = geotracker.sites_table(geotracker.read(newest, "sites"))
    recs = geotracker.records(sites, crosswalk)
    points = geotracker.sampling_points(geotracker.read(newest, "wells"), crosswalk)
    tests = geotracker.pfas_tests(geotracker.read(newest, "pfas"), crosswalk)
    rows = geotracker.measures(
        recs, points, tests, period=geotracker.period(newest), pull_id=newest.name
    )

    interim = project.resolve(project.paths.interim)
    out = interim / "geotracker"
    out.mkdir(parents=True, exist_ok=True)
    recs.to_parquet(out / "records.parquet")
    points.to_parquet(out / "sampling_points.parquet")
    tests.to_parquet(out / "pfas_tests.parquet")
    # land disposal records in the project's counties that no landfill is matched to, and
    # matched records the file no longer lists or lists differently: both for a hand check
    in_counties = sites[sites["county"].isin([c.name for c in project.counties])]
    unmatched = in_counties[~in_counties["global_id"].isin(crosswalk["global_id"])]
    unmatched.sort_values(["county", "name"]).to_csv(out / "unmatched.csv", index=False)
    gone = geotracker.not_listed(sites, crosswalk)
    changed = sorted(recs.loc[~recs["as_matched"], "site_id"])
    pd.DataFrame(
        {
            "site_id": [*gone, *changed],
            "reason": ["no longer listed"] * len(gone) + ["name or street changed"] * len(changed),
        }
    ).to_csv(out / "records_to_check.csv", index=False)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{geotracker.SOURCE}.parquet")

    shown = set(rows["site_id"])
    files = geotracker.pull_details(newest)["files"]
    return {
        "pull": newest.name,
        "period": geotracker.period(newest),
        "sites_file_dated": (files["sites"]["last_modified"] or "")[:10],
        "wells_file_dated": (files["wells"]["last_modified"] or "")[:10],
        "pfas_file_dated": (files["pfas"]["last_modified"] or "")[:10],
        "land_disposal_records_in_file": len(sites),
        "land_disposal_records_in_counties": len(in_counties),
        "landfills_with_a_candidate_record": len(geotracker.matched(crosswalk)),
        "matches_confirmed_by_address": int(crosswalk["confirmed"].sum()),
        "matches_awaiting_a_hand_check": int((~geotracker.matched(crosswalk)["confirmed"]).sum()),
        "matched_but_no_longer_listed": len(gone),
        "matched_but_changed": len(changed),
        "landfills_with_figures": len(shown),
        "landfills_with_sampling_points": int(
            rows.loc[rows["metric_id"] == geotracker.POINTS, "site_id"].nunique()
        ),
        "landfills_with_pfas_tests": int(
            rows.loc[rows["metric_id"] == geotracker.PFAS_YEAR, "site_id"].nunique()
        ),
        "records_in_counties_unmatched": len(unmatched),
        "measure_rows": len(rows),
    }


def ingest_calenviroscreen(project: ProjectConfig) -> dict:
    calenviroscreen.pull(project.resolve(project.paths.raw))
    return write_calenviroscreen(project)


def write_calenviroscreen(project: ProjectConfig) -> dict:
    """The state's score for the census tracts around each landfill, from the newest pull.

    Rerun this after the registry changes: the tracts depend on each landfill's outline. No
    download is needed.
    """
    pulls = calenviroscreen.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no CalEnviroScreen file yet; run `mw ingest calenviroscreen`")
    interim = project.resolve(project.paths.interim)
    if not (interim / "sites.parquet").exists():
        raise FileNotFoundError("no site table yet; run `mw sites build`")
    newest = pulls[-1]
    tracts = calenviroscreen.read_tracts(newest / calenviroscreen.FILE)
    sites = gpd.read_parquet(interim / "sites.parquet")
    rows, outside = calenviroscreen.measures(
        tracts, sites, metric_crs=project.crs_metric, pull_id=newest.name
    )
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{calenviroscreen.SOURCE}.parquet")
    own = rows[rows["metric_id"] == calenviroscreen.TRACT]
    scored = set(rows.loc[rows["metric_id"] == calenviroscreen.SCORE, "site_id"])
    return {
        "newest_pull": newest.name,
        "version": calenviroscreen.pull_details(newest)["version"],
        "tracts_in_file": len(tracts),
        "sites_on_a_tract": len(own),
        "sites_on_a_scored_tract": len(scored),
        "sites_with_a_provisional_outline": int((~own["confirmed"]).sum()),
        "sites_on_no_tract": len(outside),
        "rows": len(rows),
    }


def ingest_aqs(project: ProjectConfig, last_year: int | None = None) -> dict:
    aqs.pull(project.resolve(project.paths.raw), last_year)
    return write_aqs(project)


def write_aqs(project: ProjectConfig) -> dict:
    """The nearest air monitors to each landfill, from the newest pull.

    Rerun this after the registry changes: distances are measured from each landfill's
    outline. No download is needed.
    """
    pulls = aqs.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no EPA air monitor files yet; run `mw ingest aqs`")
    interim = project.resolve(project.paths.interim)
    if not (interim / "sites.parquet").exists():
        raise FileNotFoundError("no site table yet; run `mw sites build`")
    newest = pulls[-1]
    years = aqs.pull_years(newest)
    table = aqs.read_pull(newest)
    sites = gpd.read_parquet(interim / "sites.parquet")
    rows, none_near = aqs.measures(
        table,
        sites,
        metric_crs=project.crs_metric,
        pull_id=newest.name,
        years=years,
        near_km=project.context.monitor_limit_km,
    )
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{aqs.SOURCE}.parquet")
    with_any = rows.drop_duplicates("site_id")
    return {
        "newest_pull": newest.name,
        "years": aqs.period(years),
        "sites_with_a_fine_particle_monitor": len(sites) - len(none_near[aqs.PM25.key]),
        "sites_with_an_no2_monitor": len(sites) - len(none_near[aqs.NO2.key]),
        "sites_with_neither": len(sites) - len(with_any),
        "sites_with_a_provisional_outline": int((~with_any["confirmed"]).sum()),
        "rows": len(rows),
    }


def ingest_aqi(project: ProjectConfig, last_year: int | None = None) -> dict:
    aqi.pull(project.resolve(project.paths.raw), last_year)
    return write_aqi(project)


def write_aqi(project: ProjectConfig) -> dict:
    """EPA's Air Quality Index for each landfill's county, from the newest pull.

    The county is the registry's, so only a change to the registry needs a rerun. No download
    is needed.
    """
    pulls = aqi.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no EPA county index files yet; run `mw ingest aqi`")
    interim = project.resolve(project.paths.interim)
    if not (interim / "sites.parquet").exists():
        raise FileNotFoundError("no site table yet; run `mw sites build`")
    newest = pulls[-1]
    years = aqi.pull_years(newest)
    fips = {c.name: c.fips for c in project.counties}
    counties = aqi.county_table(aqi.read_pull(newest), fips)
    sites = gpd.read_parquet(interim / "sites.parquet")
    rows = aqi.measures(counties, sites, fips, pull_id=newest.name, years=years)
    (interim / "epa-aqi").mkdir(parents=True, exist_ok=True)
    counties.to_parquet(interim / "epa-aqi" / "county_aqi.parquet")
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{aqi.SOURCE}.parquet")
    shown = aqi.newest_rows(counties)["year"]
    listed = set(shown.index)
    return {
        "newest_pull": newest.name,
        "years": aqs.period(years),
        # A county with no row in any year may be a name EPA spells differently: check by hand.
        "counties_with_no_row": ", ".join(sorted(set(fips) - listed)) or "none",
        "year_shown": "; ".join(
            f"{year}: {', '.join(sorted(shown.index[shown == year]))}"
            for year in sorted(set(shown), reverse=True)
        ),
        "sites_with_figures": int(sites["county"].isin(listed).sum()),
        "sites_with_county_not_listed": int((~sites["county"].isin(listed)).sum()),
        "rows": len(rows),
    }


def _sites(project: ProjectConfig) -> gpd.GeoDataFrame:
    path = project.resolve(project.paths.interim) / "sites.parquet"
    if not path.exists():
        raise FileNotFoundError("no site table yet; run `mw sites build`")
    return gpd.read_parquet(path)


def ingest_climate_trace(project: ProjectConfig) -> dict:
    sites = _sites(project)
    crosswalk_path = project.resolve(project.paths.registry) / "climate_trace_crosswalk.csv"
    by_hand: tuple[str, ...] = ()
    if crosswalk_path.exists():
        xw = climate_trace.read_crosswalk(crosswalk_path)
        by_hand = tuple(xw.loc[xw["status"] == climate_trace.BY_HAND, "ct_source_id"])
    climate_trace.pull(project.resolve(project.paths.raw), sites, also=by_hand)
    return write_climate_trace(project)


def write_climate_trace(project: ProjectConfig) -> dict:
    """Climate TRACE's figures for each confirmed landfill, from the newest pull (ADR 0053).

    Only a change to the registry or its crosswalk needs a rerun; no download is needed.
    """
    pulls = climate_trace.pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no Climate TRACE pull yet; run `mw ingest climate-trace`")
    crosswalk_path = project.resolve(project.paths.registry) / "climate_trace_crosswalk.csv"
    if not crosswalk_path.exists():
        raise FileNotFoundError(f"no crosswalk at {crosswalk_path}")
    sites = _sites(project)
    newest = pulls[-1]
    sources = climate_trace.read_pull(newest)
    cands = climate_trace.candidates(sources, sites)
    crosswalk = climate_trace.read_crosswalk(crosswalk_path)
    rows, left_out = climate_trace.measures(sources, crosswalk, cands, sites, pull_id=newest.name)
    interim = project.resolve(project.paths.interim)
    out_dir = interim / "climate_trace"
    out_dir.mkdir(parents=True, exist_ok=True)
    sources.to_parquet(out_dir / "sources.parquet")
    cands.to_csv(out_dir / "match_candidates.csv", index=False)
    suggested = climate_trace.suggest(cands, sites)
    suggested.to_csv(out_dir / "suggested_crosswalk.csv", index=False)
    left_out.to_csv(out_dir / "left_out.csv", index=False)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{climate_trace.SOURCE}.parquet")
    params = climate_trace.pull_params(newest)
    status = crosswalk["status"].value_counts()
    # A match a person confirmed is theirs to keep; the rule is compared with the rest.
    differs = suggested.merge(crosswalk, on="site_id", suffixes=("_rule", ""))
    differs = differs[
        (differs["status_rule"] != differs["status"]) & (differs["status"] != climate_trace.BY_HAND)
    ]
    return {
        "newest_pull": newest.name,
        "release": params["release"],
        "year": params["year"],
        "california_landfills": len(sources),
        "sources_near_a_site": int(cands["source_id"].nunique()),
        "crosswalk_confirmed": int(status.get("confirmed", 0)),
        "crosswalk_confirmed_by_hand": int(status.get(climate_trace.BY_HAND, 0)),
        "crosswalk_awaiting_check": int(status.get("check", 0)),
        "crosswalk_no_source_near": int(status.get("none", 0)),
        "sites_with_figures": int(rows["site_id"].nunique()) if len(rows) else 0,
        "confirmed_left_out": len(left_out),
        # Where the rule would now say something else than the crosswalk: check by hand.
        "rule_differs_from_crosswalk": ", ".join(sorted(differs["site_id"])) or "none",
        "rows": len(rows),
    }


def ingest_webfire(project: ProjectConfig) -> dict:
    registry = project.resolve(project.paths.registry)
    crosswalk = webfire.read_crosswalk(registry / "webfire_crosswalk.csv")
    webfire.pull(project.resolve(project.paths.raw), crosswalk)
    return write_webfire(project)


def write_webfire(project: ProjectConfig) -> dict:
    """The landfill reports filed with EPA, from the newest pull, as three tables.

    Rerun this after ``data/registry/webfire_crosswalk.csv`` changes. A corrected match needs
    no download; a newly matched facility does, because only matched reports are downloaded.
    """
    pulls = webfire.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no EPA landfill reports yet; run `mw ingest webfire`")
    newest = pulls[-1]
    registry = project.resolve(project.paths.registry)
    crosswalk = webfire.read_crosswalk(registry / "webfire_crosswalk.csv")
    got = webfire.tables(newest, crosswalk)
    filings = schemas.webfire_filings.validate(got["filings"])
    over = schemas.webfire_over_limit.validate(got["over_limit"])
    wells = schemas.webfire_wells.validate(got["wells"])
    out = project.resolve(project.paths.interim) / "webfire"
    out.mkdir(parents=True, exist_ok=True)
    filings.to_parquet(out / "filings.parquet")
    over.to_parquet(out / "over_limit.parquet")
    wells.to_parquet(out / "wells.parquet")
    listing = webfire.read_listing(newest)
    unmatched = webfire.unmatched(listing, crosswalk, [c.name for c in project.counties])
    unmatched.to_csv(out / "unmatched.csv", index=False)
    # the counts a landfill's page shows, one set per report that stands (ADR 0029)
    rows, left_out = webfire.measures(filings, over, wells, pull_id=newest.name)
    interim = project.resolve(project.paths.interim)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{webfire.SOURCE}.parquet")
    left_out.to_csv(out / "left_off_pages.csv", index=False)
    standing = filings[~filings["superseded"]]
    surface = over[over["kind"] == webfire.SURFACE]
    return {
        "newest_pull": newest.name,
        "california_reports_listed": len(listing),
        "sites_with_a_report": int(filings["site_id"].nunique()),
        "reports": int(filings["document_id"].nunique()),
        "reports_not_read": int((~filings["has_template"]).sum()),
        "reports_superseded": int(filings.loc[filings["superseded"], "document_id"].nunique()),
        "matches_checked_by_hand": int(filings.loc[filings["confirmed"], "site_id"].nunique()),
        "earliest_period_start": str(standing["period_start"].min().date()),
        "latest_period_end": str(standing["period_end"].max().date()),
        "surface_readings_over_limit": len(surface),
        "of_which_with_an_end_date": int(surface["end"].notna().sum()),
        "wellhead_measurements_over_limit": int((over["kind"] != webfire.SURFACE).sum()),
        "wells_or_expansions_listed": len(wells),
        "unmatched_facilities_to_check": len(unmatched),
        "reports_counted_for_pages": int(rows["source_id"].nunique()),
        "reports_left_off_pages": len(left_out),
        "readings_of_a_kind_not_counted": int((~over["kind"].isin(webfire.COUNTED)).sum()),
    }


def ingest_notices(project: ProjectConfig) -> dict:
    """Pull the air district's table of notices and ECHO's Clean Air Act file, then read both."""
    from methanewatch.ingest import echo, notices

    raw = project.resolve(project.paths.raw)
    notices.pull(raw)
    echo.pull(raw)
    return write_notices(project)


def write_notices(project: ProjectConfig) -> dict:
    """Agency records at the landfills, from the newest pull of each source (ADR 0032).

    Writes ``interim/notices/district_notices.parquet`` (the air district's notices under a
    matched site number), ``interim/notices/echo_events.parquet`` (ECHO's dated Clean Air Act
    records under a matched programme id), two lists to check by hand, and the yearly counts
    for a landfill's page in ``interim/site_metrics/baaqmd-notices.parquet``. Nothing from
    ECHO reaches a page. Rerun this after either crosswalk changes; no download is needed.
    """
    from methanewatch.ingest import echo, notices

    raw = project.resolve(project.paths.raw)
    district_pulls = notices.finished_pulls(raw)
    echo_pulls = echo.finished_pulls(raw)
    if not district_pulls or not echo_pulls:
        raise FileNotFoundError(
            "no pull of the notices table or of ECHO yet; run `mw ingest notices`"
        )
    registry = project.resolve(project.paths.registry)
    out = project.resolve(project.paths.interim) / "notices"
    out.mkdir(parents=True, exist_ok=True)

    # the air district's table
    newest = district_pulls[-1]
    table = notices.read_table(newest / notices.TABLE_FILE)
    xw = notices.read_crosswalk(registry / "notices_crosswalk.csv")
    matched = schemas.district_notices.validate(notices.match(table, xw))
    matched.to_parquet(out / "district_notices.parquet")
    notices.unmatched(table, xw).to_csv(out / "district_unmatched.csv", index=False)
    pulled = notices.pull_date(newest)
    years = notices.covered_years(table, pulled)
    rows = notices.measures(matched, xw, years, pull_id=newest.name)
    interim = project.resolve(project.paths.interim)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{notices.SOURCE}.parquet")

    # ECHO's Clean Air Act records
    newest_echo = echo_pulls[-1]
    archive = newest_echo / echo.ARCHIVE
    exw = echo.read_crosswalk(registry / "echo_crosswalk.csv")
    fac = echo.facilities(archive)
    problems = echo.check_crosswalk(exw, fac)
    if problems:
        raise ValueError("echo_crosswalk.csv needs a look: " + "; ".join(problems))
    events = schemas.echo_events.validate(echo.events(archive, exw, fac))
    events.to_parquet(out / "echo_events.parquet")
    # which pulls the tables come from, for `mw repair propose`
    pulls = {
        "district": {"pull_id": newest.name, "pulled": str(pulled)},
        "echo": {"pull_id": newest_echo.name, "pulled": str(echo.pull_date(newest_echo))},
    }
    (out / "pulls.json").write_text(json.dumps(pulls, indent=2))

    kept = matched[matched["status"] != notices.CANCELLED]
    matched_sites = exw.loc[exw["air_id"] != "", "site_id"]
    confirmed_sites = exw[exw["air_id"] != ""].groupby("site_id")["confirmed"].all()
    evaluations = events[events["event"] == "evaluation"]
    return {
        "newest_table": newest.name,
        "notices_in_table": len(table),
        "table_issued_from": str(table["issued"].min().date()),
        "table_issued_to": str(table["issued"].max().date()),
        "notices_dated_after_the_pull": int((table["issued"] > pd.Timestamp(pulled)).sum()),
        "landfills_with_a_district_site_number": int(
            xw.loc[xw["district_site"] != "", "site_id"].nunique()
        ),
        "notices_at_matched_landfills": len(matched),
        "of_which_cancelled": int((matched["status"] == notices.CANCELLED).sum()),
        "of_which_citing_the_landfill_gas_rule": int(kept["landfill_gas_rule"].sum()),
        "years_counted_for_pages": ", ".join(map(str, years)) or "none",
        "page_rows": len(rows),
        "newest_echo": newest_echo.name,
        "landfills_with_an_echo_id": int(matched_sites.nunique()),
        "of_which_confirmed_by_address": int(confirmed_sites.sum()),
        "echo_records": len(events),
        "echo_evaluations": len(evaluations),
        "echo_on_site_evaluations": int(evaluations["on_site"].sum()),
        "echo_earliest": str(events["date"].min().date()) if len(events) else "none",
        "echo_latest": str(events["date"].max().date()) if len(events) else "none",
    }


def ingest_swis_records(project: ProjectConfig, *, log=None) -> dict:
    """Pull each landfill's SWIS records, then read them. Slow: SWIS takes about 20 seconds a
    call, and a pull that stops is picked up where it stopped by the next run."""
    from methanewatch.ingest import swis_records

    interim = project.resolve(project.paths.interim)
    if not (interim / "sites.parquet").exists():
        raise FileNotFoundError("no site table yet; run `mw sites build`")
    sites = pd.read_parquet(interim / "sites.parquet", columns=["site_id", "swis_number"])
    sites = sites[sites["swis_number"].notna() & (sites["swis_number"] != "")]
    numbers = dict(zip(sites["site_id"], sites["swis_number"], strict=True))
    swis_records.pull(project.resolve(project.paths.raw), numbers, log=log)
    return write_swis_records(project)


def write_swis_records(project: ProjectConfig) -> dict:
    """CalRecycle SWIS records at the landfills, from the newest finished pull (ADR 0051).

    Writes ``interim/swis_records/`` (the sites as SWIS lists them, every inspection, and the
    items noted at the inspections in the years counted), yearly counts for a landfill's page in
    ``interim/site_metrics/calrecycle-inspections.parquet``, the landfill's details as of the
    pull in ``interim/site_metrics/calrecycle-site-details.parquet`` and the facts about its
    inspections on file in ``calrecycle-inspections-on-file.parquet``. No download is needed.
    """
    from methanewatch.ingest import swis_records

    pulls = swis_records.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no SWIS records pull yet; run `mw ingest swis-records`")
    newest = pulls[-1]
    sites = swis_records.read_sites(newest)
    inspections = swis_records.read_inspections(newest)
    items = swis_records.read_items(newest)
    out = project.resolve(project.paths.interim) / "swis_records"
    out.mkdir(parents=True, exist_ok=True)
    sites.to_parquet(out / "sites.parquet")
    inspections.to_parquet(out / "inspections.parquet")
    items.to_parquet(out / "items.parquet")
    years = swis_records.covered_years(swis_records.pull_date(newest))
    counts = swis_records.measures(newest, inspections, items, years)
    details = swis_records.detail_measures(newest)
    interim = project.resolve(project.paths.interim)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    counts.to_parquet(interim / "site_metrics" / f"{swis_records.SOURCE}.parquet")
    for source in (swis_records.DETAILS_SOURCE, swis_records.ON_FILE_SOURCE):
        part = details[details["source"] == source].reset_index(drop=True)
        part.to_parquet(interim / "site_metrics" / f"{source}.parquet")

    on_file = swis_records.read_on_file(newest)
    in_years = inspections[
        inspections["landfill"]
        & (inspections["status"] == swis_records.PUBLISHED)
        & inspections["date"].dt.year.isin(years)
    ]
    gas = set(items.loc[items["gas_related"], "inspection_id"])
    return {
        "newest_pull": newest.name,
        "landfills_asked_for": len(sites),
        "listed_once_in_swis": int((sites["listed"] == 1).sum()),
        "not_listed_once": ", ".join(sites.loc[sites["listed"] != 1, "site_id"]) or "none",
        "with_a_landfill_activity": int((sites["landfill_activities"] > 0).sum()),
        "without_one": ", ".join(
            sites.loc[(sites["listed"] == 1) & (sites["landfill_activities"] == 0), "site_id"]
        )
        or "none",
        "inspections_on_file": int(on_file["on_file"].sum()),
        "landfills_with_an_inspection_on_file": int((on_file["on_file"] > 0).sum()),
        "oldest_on_file": str(on_file["oldest"].min().date()) if len(on_file) else "none",
        "newest_on_file": str(on_file["newest"].max().date()) if len(on_file) else "none",
        "years_counted_for_pages": ", ".join(map(str, years)),
        "inspections_in_those_years": len(in_years),
        "landfills_with_one_in_those_years": int(in_years["site_id"].nunique()),
        "of_which_not_met_noted": int(in_years["not_met"].sum()),
        "of_which_concern_noted": int(in_years["concern"].sum()),
        "of_which_gas_item_noted": int(in_years["inspection_id"].isin(gas).sum()),
        "items_read": len(items),
        "gas_items": int(items["gas_related"].sum()),
        "count_rows": len(counts),
        "landfills_with_details": int(
            details.loc[details["source"] == swis_records.DETAILS_SOURCE, "site_id"].nunique()
        ),
        "detail_rows": len(details),
    }


def ingest_calsmp(project: ProjectConfig) -> dict:
    """Pull CARB's satellite methane dashboard file, then read it."""
    from methanewatch.ingest import calsmp

    calsmp.pull(project.resolve(project.paths.raw))
    return write_calsmp(project)


def write_calsmp(project: ProjectConfig) -> dict:
    """CARB's plume events placed at the landfills, from the newest pull (ADR 0034).

    Writes ``interim/calsmp/events.parquet`` (every event in the file, placed against the
    registry outlines, with no rate), ``interim/calsmp/pulls.json`` for `mw repair propose`, and
    the yearly counts for a landfill's page in ``interim/site_metrics/carb-calsmp.parquet``.
    Rerun this after the registry outlines change; no download is needed.
    """
    from methanewatch.ingest import calsmp

    pulls = calsmp.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no pull of CARB's CalSMP file yet; run `mw ingest plume-notices`")
    interim = project.resolve(project.paths.interim)
    if not (interim / "sites.parquet").exists():
        raise FileNotFoundError("no site table yet; run `mw sites build`")
    sites = gpd.read_parquet(interim / "sites.parquet")
    nb_path = interim / "neighbors.parquet"
    neighbors = gpd.read_parquet(nb_path) if nb_path.exists() else sites.iloc[0:0]
    newest = pulls[-1]
    table = calsmp.read_table(newest / calsmp.TABLE_FILE)
    events = calsmp.attribute(
        table,
        sites,
        neighbors,
        buffer_m=project.attribution.buffer_m,
        search_radius_m=project.attribution.search_radius_km * 1000,
        metric_crs=project.crs_metric,
    )
    out = interim / "calsmp"
    out.mkdir(parents=True, exist_ok=True)
    events.to_parquet(out / "events.parquet")
    pulled = calsmp.pull_date(newest)
    manifest = json.loads((newest / "manifest.json").read_text())
    address = manifest.get("params", {}).get("csv")
    (out / "pulls.json").write_text(
        json.dumps({"pull_id": newest.name, "pulled": str(pulled), "csv": address}, indent=2)
    )
    years = calsmp.covered_years(events, pulled)
    rows = calsmp.measures(events, years, pull_id=newest.name)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{calsmp.SOURCE}.parquet")

    at = events[events["attribution"].isin(calsmp.ATTRIBUTED)]
    plumes_path = interim / "plumes_attributed.parquet"
    in_table = (
        str(calsmp.in_plume_table(events, pd.read_parquet(plumes_path)))
        if plumes_path.exists()
        else "not checked (no plumes_attributed.parquet; run `mw coverage build`)"
    )
    near = events[events["attribution"] == "nearby"]
    return {
        "newest_pull": newest.name,
        "events_in_file": len(events),
        "observed_from": str(events["observed_local"].min().date()),
        "observed_to": str(events["observed_local"].max().date()),
        "events_at_registry_landfills": len(at),
        "landfills_with_events": int(at["site_id"].nunique()),
        "events_ambiguous": int((events["attribution"] == "ambiguous").sum()),
        "events_near_but_outside_a_buffer": len(near),
        "of_the_landfill_events_resolved": int((at["status"] == calsmp.RESOLVED).sum()),
        "of_the_landfill_events_repair": int(at[calsmp.REPAIR].sum()),
        "of_the_landfill_events_no_exceedance": int(at[calsmp.NO_EXCEEDANCE].sum()),
        "of_the_landfill_events_temporary": int(at[calsmp.TEMPORARY].sum()),
        "of_the_landfill_events_allowable": int(at[calsmp.ALLOWABLE].sum()),
        "of_the_landfill_events_no_answer": int(at[calsmp.NO_ANSWER].sum()),
        "of_the_landfill_events_in_the_project_plume_table": in_table,
        "years_counted_for_pages": ", ".join(map(str, years)) or "none",
        "page_rows": len(rows),
        # CARB's name for each matched landfill beside the registry's, to read by eye
        "matched_names": "; ".join(
            f"{s} = {loc}"
            for s, loc in sorted(set(zip(at["site_id"], at["location"], strict=True)))
        ),
    }


def ingest_whole_site_flights(project: ProjectConfig) -> dict:
    _sites(project)
    whole_site_flights.pull(project.resolve(project.paths.raw))
    return write_whole_site_flights(project)


def write_whole_site_flights(project: ProjectConfig) -> dict:
    """Published flights that measured a whole landfill, from the newest pull (ADR 0058).

    Only a change to the registry or its crosswalk needs a rerun; no download is needed.
    """
    pulls = whole_site_flights.pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no pull yet; run `mw ingest whole-site-flights`")
    registry = project.resolve(project.paths.registry)
    keyed = whole_site_flights.read_guha_keyed(registry / whole_site_flights.GUHA_FILE)
    crosswalk = whole_site_flights.read_crosswalk(registry / whole_site_flights.CROSSWALK_FILE)
    provenance.verify_pull(pulls[-1])
    flights, unmatched = whole_site_flights.read_pull(pulls[-1], keyed, crosswalk, _sites(project))
    rows = whole_site_flights.measures(flights)
    interim = project.resolve(project.paths.interim)
    out_dir = interim / "whole_site_flights"
    out_dir.mkdir(parents=True, exist_ok=True)
    flights.to_parquet(out_dir / "flights.parquet")
    unmatched.to_csv(out_dir / "unmatched_names.csv", index=False)
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    for source in whole_site_flights.SOURCES:
        mine = rows[rows["source"] == source].reset_index(drop=True)
        mine.to_parquet(interim / "site_metrics" / f"{source}.parquet")
    ours = flights[flights["site_id"].notna()]
    kept = ours[ours["repeat_of"].isna()]
    usable = kept[kept["usable"]]
    per_site = usable["site_id"].value_counts().sort_index()
    return {
        "newest_pull": pulls[-1].name,
        "flights_read": "; ".join(
            f"{k}: {n}" for k, n in flights["publication"].value_counts(sort=False).items()
        ),
        "flights_at_registry_landfills": len(ours),
        "repeats_left_out": int(ours["repeat_of"].notna().sum()),
        "flagged_not_quantitative": int((~kept["usable"]).sum()),
        "usable_flights": len(usable),
        "of_these_open": int((usable["publication"] == "guha-2020").sum()),
        "landfills": len(per_site),
        "usable_flights_per_landfill": ", ".join(f"{k} {n}" for k, n in per_site.items()),
        "names_not_in_the_registry": len(unmatched),
        "rows": len(rows),
    }


def ingest_unep_plumes(project: ProjectConfig) -> dict:
    """Pull UNEP's plume list, then read it."""
    from methanewatch.ingest import unep_plumes

    unep_plumes.pull(project.resolve(project.paths.raw))
    return write_unep_plumes(project)


def write_unep_plumes(project: ProjectConfig) -> dict:
    """UNEP's plumes at the landfills and their yearly counts, from the newest pull (ADR 0059).

    Writes ``interim/unep_plumes/plumes.parquet`` and ``interim/site_metrics/unep-plumes
    .parquet`` and nothing else. One count says how many of the days have no Carbon Mapper plume,
    so rerun this after ``mw coverage build`` as well as after the registry outlines change.
    """
    from methanewatch.ingest import unep_plumes as unep

    pulls = unep.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no pull of UNEP's plume list yet; run `mw ingest unep-plumes`")
    interim = project.resolve(project.paths.interim)
    bbox = registry_bbox(project)
    if bbox is None:
        raise FileNotFoundError("no site table yet; run `mw sites build`")
    if not (interim / "plumes_attributed.parquet").exists():
        raise FileNotFoundError("no plumes_attributed.parquet yet; run `mw coverage build`")
    sites = gpd.read_parquet(interim / "sites.parquet")
    nb_path = interim / "neighbors.parquet"
    neighbors = gpd.read_parquet(nb_path) if nb_path.exists() else sites.iloc[0:0]
    newest = pulls[-1]
    provenance.verify_pull(newest)
    world = unep.read_table(newest / unep.CONTENTS / unep.PLUME_FILE)
    near = unep.in_box(world, bbox)
    placed = unep.place(
        near,
        sites,
        neighbors,
        buffer_m=project.attribution.buffer_m,
        search_radius_m=project.attribution.search_radius_km * 1000,
        metric_crs=project.crs_metric,
    )
    counted = unep.assigned(placed)
    days = unep.plume_days(counted)
    cm_days = unep.carbon_mapper_days(pd.read_parquet(interim / "plumes_attributed.parquet"))
    rows = unep.yearly_counts(days, cm_days, newest.name)

    out = interim / unep.INTERIM
    out.mkdir(parents=True, exist_ok=True)
    placed.to_parquet(out / "plumes.parquet")
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{unep.SOURCE}.parquet")

    params = json.loads((newest / "manifest.json").read_text())["params"]
    coarse = near[near["satellite"].isin(unep.TOO_COARSE)]
    each = days[["site_id", "day"]].drop_duplicates()
    return {
        "newest_pull": newest.name,
        "unep_file_dated": params.get("last_modified"),
        "licence_in_zip": params.get("licence_in_zip"),
        "plumes_in_the_world_list": len(world),
        "plumes_in_the_box": len(near),
        "left_out_as_too_coarse": coarse["satellite"].value_counts().to_dict(),
        "kept_by_satellite": placed["platform"].value_counts().to_dict(),
        "kept_by_who_detected": placed["detected_by"].value_counts().to_dict(),
        "at_a_landfill": len(counted),
        "at_a_landfill_by_satellite": counted["platform"].value_counts().to_dict(),
        "at_a_landfill_ambiguous": int((placed["attribution"] == "ambiguous").sum()),
        "not_at_a_landfill": int(placed["attribution"].isin(["nearby", "none"]).sum()),
        "landfills": int(counted["site_id"].nunique()),
        "landfill_days": len(each),
        "landfill_days_with_no_carbon_mapper_plume": int(
            rows.loc[rows["metric_id"] == unep.DAYS_NEW, "value"].sum()
        ),
        "satellites_with_no_count_of_their_own": sorted(
            set(days["platform"]) - set(unep.DAYS_BY_PLATFORM)
        ),
        "page_rows": len(rows),
    }


def ingest_published_flights(project: ProjectConfig) -> dict:
    """Download the published table of landfill plume flights, then read it."""
    _sites(project)
    published_flights.pull(project.resolve(project.paths.raw))
    return write_published_flights(project)


def write_published_flights(project: ProjectConfig) -> dict:
    """The published table of landfill plume flights, from the newest pull (ADR 0066).

    Only a change to the registry or its crosswalk needs a rerun; no download is needed.
    """
    pulls = published_flights.pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no pull yet; run `mw ingest published-flights`")
    provenance.verify_pull(pulls[-1])
    registry = project.resolve(project.paths.registry)
    crosswalk = published_flights.read_crosswalk(registry / published_flights.CROSSWALK_FILE)
    sheets = published_flights.read_workbook((pulls[-1] / published_flights.FILE).read_bytes())
    landfills, days, plumes = published_flights.match(
        sheets,
        crosswalk,
        _sites(project),
        buffer_m=project.attribution.buffer_m,
        metric_crs=project.crs_metric,
    )
    rows = published_flights.measures(landfills, crosswalk, pulls[-1].name)
    interim = project.resolve(project.paths.interim)
    out = interim / published_flights.INTERIM
    out.mkdir(parents=True, exist_ok=True)
    landfills.to_parquet(out / "landfills.parquet")
    days.to_parquet(out / "days.parquet")
    plumes.to_parquet(out / "plumes.parquet")
    (interim / "site_metrics").mkdir(parents=True, exist_ok=True)
    rows.to_parquet(interim / "site_metrics" / f"{published_flights.SOURCE}.parquet")
    return {
        "newest_pull": pulls[-1].name,
        "landfills_in_the_table": len(sheets[published_flights.LANDFILLS]),
        "matched_to_the_registry": len(landfills),
        "matches_confirmed": int(crosswalk["confirmed"].sum()),
        "days_with_a_plume": len(days),
        "of_these_with_no_rate": int(days["rate_kg_hr"].isna().sum()),
        "plumes": len(plumes),
        "rows": len(rows),
    }
