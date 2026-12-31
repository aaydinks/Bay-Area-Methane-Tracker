"""Carbon Mapper's older aircraft passes, before the project's window (ADR 0035, ADR 0060).

Carbon Mapper's API also serves methane scenes and plumes from aircraft campaigns flown before
August 2022, when the project's window starts. This step counts them per landfill and year, and
builds the passes and detections of the earlier period, which has a fit of its own
(``mw model fit --period earlier``). They are never part of the current methane estimate.

Checked live against the API on 2026-12-04, in the box around the registry's landfills:

- ``/catalog/plume-csv`` with a closed ``datetime`` interval returns the methane plumes of those
  years, with the same columns as the newer list. They come from two instruments, which the list
  names ``AVIRIS-NG`` (code ``ang``, provider NASA-JPL AVIRIS-NG) and ``Global Airborne
  Observatory`` (code ``GAO``, provider ASU GDCS).
- Scene footprints are in the scene-level ``l2b-ch4-*`` collections. For these years only
  ``l2b-ch4-mf-v1`` and ``l2b-ch4-mf-v3`` held scenes. The collection list is read at each pull
  and written into the pull's manifest, because each processing version gets a new collection.
- A plume's id starts with the name of the flight line it was found in, which is the id of its
  scene, so the step can say how many plumes come from a flight line the scene list lacks.

The wall between these passes and the methane model:

- Raw pulls live under ``data/raw/carbonmapper-history/``. The methane steps look only in
  ``data/raw/carbonmapper/``.
- The tables live under ``data/interim/carbonmapper_history/``. ``coverage build`` reads only
  ``interim/footprints/`` and ``interim/plumes/``.
- Instrument codes are named here, in Carbon Mapper's words. For the earlier fit they are mapped
  to keys of ``config/instruments.yaml`` that belong to the earlier period alone; the current
  tables' schemas and the current fit refuse those keys.
- The window ends the day before ``ingest.start``. A pull or a table holding anything later
  stops, so no plume is counted both here and in the model.
- ``plumes.parquet`` and the yearly counts keep no emission rate. ``detections.parquet`` keeps the
  total for each pass, for the earlier fit only; it is never published (ADR 0017, ADR 0060).
"""

from __future__ import annotations

import io
import json
from datetime import date, timedelta
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd

from methanewatch import schemas
from methanewatch.config import Coverage
from methanewatch.coverage.overpasses import build_detections, from_footprints
from methanewatch.ingest import carbonmapper
from methanewatch.ingest.carbonmapper import API, PAGE, BBox
from methanewatch.provenance import PullManifest

SOURCE = "carbonmapper-history"  # the raw folder, the pull-id prefix and the data_terms key
GAS = "CH4"
SCENE_PREFIX = "l2b-ch4-"
PLUME_FILE = "plumes_ch4.csv"
INTERIM = "carbonmapper_history"  # the interim folder; never footprints/ or plumes/
EARLIEST = date(2014, 1, 1)  # before the oldest collection's first scene (2014-10-05)
UNIT = "count"
PASSES = "cm_history_passes"
PLUME_DAYS = "cm_history_plume_days"
# Carbon Mapper's instrument codes for these years -> its own names for them. Deliberately not
# the keys of config/instruments.yaml; ``instrument_keys`` gives those for the earlier fit.
PLATFORMS = {"ang": "AVIRIS-NG", "gao": "Global Airborne Observatory"}
# AVIRIS-NG's releases were flown up to 3800 m (Conrad et al. 2023, Sect. 2.4), which is a pixel
# of about 3.8 m. Coarser scenes were flown higher and have their own, extrapolated curve.
TESTED_PIXEL_M = 3.8


def window_end(model_start: date) -> date:
    """The last day this step may count: the day before the methane model's window opens."""
    return model_start - timedelta(days=1)


def scene_collections(client: httpx.Client, end: date) -> list[str]:
    """Scene-level methane collections that may hold a scene on or before ``end``.

    A collection whose listed time span starts after ``end`` is skipped; every other one is
    searched, whatever its span says, so a span that is out of date loses nothing.
    """
    listed = carbonmapper._get(client, "/stac/collections", []).json()["collections"]
    ids = []
    for c in listed:
        if not c["id"].startswith(SCENE_PREFIX):
            continue
        interval = (c.get("extent") or {}).get("temporal", {}).get("interval") or [[None, None]]
        first = interval[0][0]
        if first is None or pd.Timestamp(first).date() <= end:
            ids.append(c["id"])
    if not ids:
        raise RuntimeError(f"Carbon Mapper lists no collection named {SCENE_PREFIX}*")
    return sorted(ids)


def plume_list(client: httpx.Client, bbox: BBox, start: date, end: date) -> pd.DataFrame:
    """Every methane plume in ``bbox`` from ``start`` to ``end`` inclusive, all sectors."""
    base = [("plume_gas", GAS), ("datetime", f"{start.isoformat()}T00:00:00Z/{end}T23:59:59Z")]
    base += [("bbox", str(b)) for b in bbox]
    pages, offset = [], 0
    while True:
        params = [*base, ("limit", str(PAGE)), ("offset", str(offset))]
        text = carbonmapper._get(client, "/catalog/plume-csv", params).text
        page = pd.read_csv(io.StringIO(text)) if text.strip() else pd.DataFrame()
        pages.append(page)
        if len(page) < PAGE:
            break
        offset += PAGE
    return pd.concat(pages, ignore_index=True)


def check_window(times: pd.Series, end: date, what: str) -> None:
    """Stop if anything is dated after ``end``: it belongs to the model's window, not here."""
    if len(times) and pd.to_datetime(times, utc=True, format="ISO8601").max() >= pd.Timestamp(
        end + timedelta(days=1), tz="UTC"
    ):
        raise ValueError(f"{what} dated after {end}: the model's window starts the next day")


def _only_methane(plumes: pd.DataFrame) -> None:
    if len(plumes) and not (plumes["gas"] == GAS).all():
        raise ValueError(f"the plume list holds other gases: {sorted(set(plumes['gas']))}")


def pull(bbox: BBox, start: date, end: date, raw_root: Path) -> Path:
    """Write the older plume list and every older scene collection to one raw pull directory.

    Everything is downloaded and checked before the directory is created, as the methane pull
    does, so a failed pull leaves nothing behind.
    """
    manifest = PullManifest.start(
        SOURCE,
        f"{API}/catalog/plume-csv; {API}/stac/search",
        {"bbox": bbox, "start": start.isoformat(), "end": end.isoformat(), "plume_gas": GAS},
    )
    with httpx.Client(headers=carbonmapper._headers(), follow_redirects=True) as client:
        plumes = plume_list(client, bbox, start, end)
        collections = scene_collections(client, end)
        scenes = {c: carbonmapper.stac_scenes(client, bbox, start, end, c) for c in collections}
        manifest.params["scene_collections"] = collections
        manifest.params["token_used"] = "Authorization" in client.headers
    _only_methane(plumes)
    if len(plumes):
        check_window(plumes["datetime"], end, "a plume")
    for collection, items in scenes.items():
        check_window(pd.Series([i["properties"]["datetime"] for i in items]), end, collection)
    pull_dir = raw_root / SOURCE / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    files = [pull_dir / PLUME_FILE]
    plumes.to_csv(files[0], index=False)
    for collection, items in scenes.items():
        path = pull_dir / f"scenes_{collection}.json"
        path.write_text(json.dumps(items))
        files.append(path)
    manifest.finish(pull_dir, files, n_records=len(plumes) + sum(len(v) for v in scenes.values()))
    return pull_dir


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories of this source with a manifest, oldest first."""
    pulls = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def merged_plumes(pulls: list[Path]) -> pd.DataFrame:
    """One row per plume across pulls, at its most recently modified version."""
    try:
        table = carbonmapper.merged_plumes(pulls, PLUME_FILE)
    except FileNotFoundError:
        raise FileNotFoundError(
            "no older Carbon Mapper pull yet; run `mw ingest carbonmapper-history`"
        ) from None
    _only_methane(table)
    return table


def merged_scenes(pulls: list[Path]) -> gpd.GeoDataFrame:
    """One row per scene across pulls and collections; empty if no scene was pulled."""
    try:
        return carbonmapper.merged_scenes(pulls)
    except FileNotFoundError:
        return carbonmapper.scenes_table([])


def _platform(codes: pd.Series, what: str) -> pd.Series:
    code = codes.astype(str).str.lower()
    unknown = sorted(set(code) - set(PLATFORMS))
    if unknown:
        raise ValueError(f"{what} from instruments this step does not know: {unknown}")
    return code.map(PLATFORMS)


def plume_table(merged: pd.DataFrame) -> pd.DataFrame:
    """The plumes in a lean layout: where, when, which instrument and sector, and no rate."""
    columns = [
        "plume_id",
        "acquired_utc",
        "platform",
        "origin_lon",
        "origin_lat",
        "ipcc_sector",
        "data_version",
        "flight_line",
        "pull_id",
    ]
    if merged.empty:
        return pd.DataFrame(columns=columns)
    plume_id = merged["plume_id"].astype(str)
    out = pd.DataFrame(
        {
            "plume_id": plume_id,
            "acquired_utc": pd.to_datetime(merged["datetime"], utc=True, format="ISO8601"),
            "platform": _platform(merged["instrument"], "plumes"),
            "origin_lon": merged["plume_longitude"].astype(float),
            "origin_lat": merged["plume_latitude"].astype(float),
            "ipcc_sector": merged["ipcc_sector"],
            "data_version": merged["emission_version"].astype("string"),
            # a plume id is its flight line's name, a dash and a letter
            "flight_line": plume_id.str.rsplit("-", n=1).str[0],
            "pull_id": merged["pull_id"],
        }
    )
    return out[columns].sort_values(["acquired_utc", "plume_id"]).reset_index(drop=True)


def scene_table(scenes: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Scene footprints with Carbon Mapper's name for the instrument that flew them, and the
    pixel size, from which the flying height is read (ADR 0060)."""
    cols = ["scene_id", "acquired_utc", "platform", "version", "gsd_m", "geometry"]
    if scenes.empty:
        return gpd.GeoDataFrame(scenes[cols], geometry="geometry", crs="EPSG:4326")
    out = scenes.assign(platform=_platform(scenes["platform"], "scenes"))[cols]
    return gpd.GeoDataFrame(out, geometry="geometry", crs="EPSG:4326").reset_index(drop=True)


def instrument_keys(scenes: pd.DataFrame) -> pd.Series:
    """The earlier period's key in ``config/instruments.yaml`` for each scene (ADR 0060)."""
    pixel = scenes["gsd_m"].astype(float)
    if pixel.isna().any():
        raise ValueError(
            f"{int(pixel.isna().sum())} older scenes list no pixel size, so their flying height "
            "and detection curve are not known"
        )
    ng = scenes["platform"] == PLATFORMS["ang"]
    key = pd.Series("gao_early", index=scenes.index, dtype=object)
    key[ng] = "aviris_ng"
    key[ng & (pixel > TESTED_PIXEL_M)] = "aviris_ng_high"
    return key


def earlier_passes(
    scenes: gpd.GeoDataFrame,
    sites: gpd.GeoDataFrame,
    attributed: pd.DataFrame,
    rates: pd.DataFrame,
    coverage: Coverage,
    metric_crs: str,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Passes and detections of the earlier period, by the current period's own rules (ADR 0060).

    ``attributed`` is the plume table with each plume's landfill; ``rates`` holds ``plume_id``,
    ``q_kg_hr`` and ``q_sigma_kg_hr``. The coverage step's functions do the work: one scene must
    cover the outline, same-day scenes are one pass, plumes in one scene are summed and the
    day's scenes averaged. A pass whose only plumes have no rate is a pass with no detection
    there, and so it is here. ``n_unrated`` on a detection row counts the plumes left out for that,
    so a check can say what it changes. Returns the two tables and counts for the step to print.
    """
    fp = scenes.assign(instrument=instrument_keys(scenes), valid_frac=1.0)
    overpasses = from_footprints(
        fp,
        sites,
        coverage,
        source="stac-footprint",
        metric_crs=metric_crs,
        schema=schemas.earlier_overpasses,
    )
    if overpasses.empty:
        none = pd.DataFrame(columns=list(schemas.earlier_detections.columns))
        none = schemas.earlier_detections.validate(none).assign(n_unrated=0)
        return overpasses, none, {"fit_passes": 0, "fit_detections": 0}
    by_line = fp.set_index("scene_id")["instrument"]
    pl = attributed.merge(rates, on="plume_id", how="left", validate="one_to_one")
    pl["instrument"] = pl["flight_line"].map(by_line)
    # A plume whose flight line is not in the scene list has no pass of its own to belong to.
    # It is left out here, and its day still shows in the yearly counts.
    pl = pl[pl["instrument"].notna()]
    detections, unmatched = build_detections(overpasses, pl, schema=schemas.earlier_detections)

    keys = ["site_id", "instrument", "day"]
    mine = pl[pl["attribution"].isin(["inside", "buffer"]) & pl["q_kg_hr"].isna()]
    mine = mine.assign(day=mine["acquired_utc"].dt.floor("D"))
    unrated = mine.groupby(keys).size().rename("n_unrated").reset_index()
    detections = (
        detections.assign(day=detections["acquired_utc"].dt.floor("D"))
        .merge(unrated, on=keys, how="left")
        .drop(columns="day")
    )
    detections["n_unrated"] = detections["n_unrated"].fillna(0).astype(int)
    no_rate_only = (detections["n_unrated"] > 0) & ~detections["detected"]
    return (
        overpasses,
        detections,
        {
            "fit_passes": len(detections),
            "fit_detections": int(detections["detected"].sum()),
            "fit_passes_by_instrument": detections["instrument"].value_counts().to_dict(),
            "fit_passes_whose_only_plumes_have_no_rate": int(no_rate_only.sum()),
            "fit_plumes_with_no_counted_pass": int(
                (unmatched["reason"] == "no usable overpass").sum()
            ),
        },
    )


def plume_rates(merged: pd.DataFrame) -> pd.DataFrame:
    """Each plume's listed rate and error, for ``earlier_passes`` alone."""
    if merged.empty:
        return pd.DataFrame(columns=["plume_id", "q_kg_hr", "q_sigma_kg_hr"])
    return pd.DataFrame(
        {
            "plume_id": merged["plume_id"].astype(str),
            "q_kg_hr": merged["emission_auto"].astype(float),
            "q_sigma_kg_hr": merged["emission_uncertainty_auto"].astype(float),
        }
    )


def plume_days(assigned: pd.DataFrame) -> pd.DataFrame:
    """One row per (landfill, UTC day) with at least one plume assigned to the landfill."""
    columns = ["site_id", "day", "year"]
    if assigned.empty:
        return pd.DataFrame(columns=columns)
    day = pd.to_datetime(assigned["acquired_utc"], utc=True).dt.floor("D")
    # the same layout as ``carbonmapper_co2.passes_over``, so the two join on (site, day)
    out = pd.DataFrame(
        {"site_id": assigned["site_id"].astype(str).to_numpy(), "day": day.to_numpy()}
    )
    out = out.drop_duplicates().sort_values(["site_id", "day"]).reset_index(drop=True)
    return out.assign(year=pd.DatetimeIndex(out["day"]).year)[columns]


def yearly_counts(passes: pd.DataFrame, found: pd.DataFrame, pull_id: str) -> pd.DataFrame:
    """``site_metrics`` rows: days a scene covered the landfill, and days with a plume on it.

    A year with a pass gets both counts, so a zero there means "flown over, no plume listed". A
    year with no pass gets no row: nobody looked, which the page reads as "not searched". A year
    with a plume day but no counted pass (a flight crossed only part of the landfill) keeps its
    plume days, with no pass count beside it.
    """
    n_pass = passes.groupby(["site_id", "year"]).size().rename("n").reset_index()
    n_found = found.groupby(["site_id", "year"]).size().rename("n").reset_index()
    searched = n_pass[["site_id", "year"]].merge(n_found, how="left", on=["site_id", "year"])
    unsearched = n_found.merge(n_pass[["site_id", "year"]], how="left", indicator=True)
    unsearched = unsearched[unsearched["_merge"] == "left_only"].drop(columns="_merge")
    plumes = pd.concat([searched.fillna({"n": 0}), unsearched], ignore_index=True)
    rows = pd.concat(
        [n_pass.assign(metric_id=PASSES), plumes.assign(metric_id=PLUME_DAYS)], ignore_index=True
    )
    out = pd.DataFrame(
        {
            "site_id": rows["site_id"].astype(str),
            "metric_id": rows["metric_id"],
            "period": rows["year"].astype(int).astype(str),
            "source": SOURCE,
            "value": rows["n"].astype(float),
            "value_text": None,
            "unit": UNIT,
            "kind": "observed",
            # counted by a fixed rule from Carbon Mapper's own lists
            "confirmed": True,
            "source_id": None,
            "url": None,
            "pull_id": pull_id,
        }
    ).sort_values(["site_id", "period", "metric_id"])
    return schemas.site_metrics.validate(out.reset_index(drop=True))
