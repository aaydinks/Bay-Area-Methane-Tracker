"""NASA EMIT methane products (docs/PLAN.md section 5, phase 2b).

Collections (LP DAAC; version 1 was decommissioned March 26, 2026):
- ``EMITL2BCH4ENH``: per-scene methane enhancement. Its granule footprints are
  EMIT's overpasses, available from CMR metadata without a login. Version 002 up to
  its last day, version 003 after it (decision record 0057).
- ``EMITL2BCH4PLM``: reviewed plume complexes, version 002 only; NASA has published no
  version 003. The footprint and time are in CMR metadata; the emission rate and its
  uncertainty are in a ``CH4PLMMETA`` JSON file that needs an Earthdata login
  (``pull_plume_metadata``, decision record 0061).

A scene is a pass only if a plume search covers its day. ``split_scenes`` holds back the
scenes after ``ingest.emit_plume_search_through`` (config/project.yaml).

Plumes are manually reviewed before release, so a scene with no plume is not
proof of no leak. The model handles that through the detection curve and the
release probability.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Polygon, box

from methanewatch.provenance import PullManifest, pull_time

ENH = "EMITL2BCH4ENH"
PLM = "EMITL2BCH4PLM"
VERSION = "002"
VERSION_003 = "003"
# The last day scenes are read from version 002; later ones come from version 003. From NASA's
# catalogue (CMR), checked 2026-12-30: the version 002 scene collection ends
# 2026-08-31T01:26Z and has no later scene. Version 003 also lists earlier scenes, but far
# fewer than version 002 around the project's counties, so it is never read for them.
VERSION_002_THROUGH = date(2026, 8, 31)


def _polygon(umm: dict) -> Polygon:
    geo = umm["SpatialExtent"]["HorizontalSpatialDomain"]["Geometry"]
    pts = geo["GPolygons"][0]["Boundary"]["Points"]
    return Polygon([(p["Longitude"], p["Latitude"]) for p in pts])


def _time(umm: dict) -> str:
    t = umm["TemporalExtent"]
    return t["RangeDateTime"]["BeginningDateTime"] if "RangeDateTime" in t else t["SingleDateTime"]


def _day(umm: dict) -> date:
    return date.fromisoformat(_time(umm)[:10])  # CMR times are UTC


def _version(umm: dict) -> str:
    """The granule's collection version; raises on one the build does not expect."""
    version = umm["CollectionReference"].get("Version", VERSION)
    if version not in (VERSION, VERSION_003):
        raise ValueError(f"refusing EMIT granule version {version}: {umm['GranuleUR']}")
    if version == VERSION_003 and _day(umm) <= VERSION_002_THROUGH:
        raise ValueError(
            f"refusing EMIT granule version {version} dated {_day(umm)}: scenes up to "
            f"{VERSION_002_THROUGH} are read from version {VERSION}: {umm['GranuleUR']}"
        )
    return version


def _attr(umm: dict, name: str) -> str | None:
    for a in umm.get("AdditionalAttributes", []):
        if a["Name"] == name:
            return a["Values"][0]
    return None


def search_granules(
    short_name: str,
    bbox: tuple[float, float, float, float],
    start: date,
    end: date,
    version: str = VERSION,
) -> list[dict]:
    """CMR search; returns raw UMM-G records (metadata only, no login needed)."""
    import earthaccess

    results = earthaccess.search_data(
        short_name=short_name,
        version=version,
        bounding_box=bbox,
        temporal=(start.isoformat(), end.isoformat()),
        count=-1,
    )
    return [dict(r) for r in results]


def pull(
    short_name: str,
    bbox: tuple[float, float, float, float],
    start: date,
    end: date,
    raw_root: Path,
) -> Path:
    """Save one collection's scene list. For scenes, version 003 is asked too, for the days
    after version 002's last one, and both answers go into the same file."""
    params = {
        "short_name": short_name,
        "version": VERSION,
        "bbox": bbox,
        "start": start.isoformat(),
        "end": end.isoformat(),
    }
    records = search_granules(short_name, bbox, start, end)
    if short_name == ENH and end > VERSION_002_THROUGH:
        start_003 = max(start, VERSION_002_THROUGH + timedelta(days=1))
        params["version_003_start"] = start_003.isoformat()
        later = search_granules(short_name, bbox, start_003, end, VERSION_003)
        # A search also returns a scene that began just before midnight on the day before
        records += [r for r in later if _day(r["umm"]) >= start_003]
    manifest = PullManifest.start(f"emit-{short_name.lower()}", "earthaccess.search_data", params)
    pull_dir = raw_root / "emit" / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    path = pull_dir / "granules.json"
    path.write_text(json.dumps(records, indent=1, default=str))
    manifest.finish(pull_dir, [path], n_records=len(records))
    return pull_dir


def split_scenes(records: list[dict], searched_through: date) -> tuple[list[dict], list[dict]]:
    """Scene records a plume search covers, and those held back because none does.

    A scene is held back when it is dated after ``searched_through``, whichever version it
    came from: counted as a pass it would read as "looked and saw nothing" (decision records
    0016 and 0057). The two versions name a scene differently but give it the same start
    time, so a version 003 record with a version 002 record's start time is dropped.
    """
    in_002 = {_time(r["umm"]) for r in records if _version(r["umm"]) == VERSION}
    searched, held = [], []
    for r in records:
        u = r["umm"]
        if _version(u) == VERSION_003 and _time(u) in in_002:
            continue
        (searched if _day(u) <= searched_through else held).append(r)
    return searched, held


def footprints(records: list[dict]) -> gpd.GeoDataFrame:
    """EMIT scene footprints in the layout ``coverage.overpasses.from_footprints`` expects.

    ``valid_frac`` comes from the scene-level ``CloudCover`` percentage. That is a
    scene average, not the cloud share over a site; ``emit_clear`` gives that share
    from the per-pixel mask, and the coverage step uses it once it has been read
    (decision record 0062).
    """
    rows = []
    for r in records:
        u = r["umm"]
        _version(u)  # stops on a version the build does not expect
        cloud = u.get("CloudCover")
        rows.append(
            {
                "scene_id": u["GranuleUR"],
                "instrument": "emit",
                "acquired_utc": _time(u),
                "valid_frac": 1 - cloud / 100 if cloud is not None else 1.0,
                "geometry": _polygon(u),
            }
        )
    columns = ["scene_id", "instrument", "acquired_utc", "valid_frac", "geometry"]
    gdf = gpd.GeoDataFrame(rows, columns=columns, geometry="geometry", crs="EPSG:4326")
    gdf["acquired_utc"] = pd.to_datetime(gdf["acquired_utc"], utc=True, format="ISO8601")
    return gdf


def plume_outlines(records: list[dict]) -> gpd.GeoDataFrame:
    """Plume-complex outlines and times from CMR metadata (no rates; see module doc)."""
    rows = []
    for r in records:
        u = r["umm"]
        rows.append(
            {
                "plume_id": f"emit-{_attr(u, 'PLUME_ID')}-{_time(u)[:10]}",
                "granule_ur": u["GranuleUR"],
                "acquired_utc": _time(u),
                "source_scenes": _attr(u, "SOURCE_SCENES"),
                "geometry": _polygon(u),
            }
        )
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")
    gdf["acquired_utc"] = pd.to_datetime(gdf["acquired_utc"], utc=True, format="ISO8601")
    return gdf


def load_pull(pull_dir: Path) -> list[dict]:
    return json.loads((pull_dir / "granules.json").read_text())


def complexes(pulls: list[Path]) -> gpd.GeoDataFrame:
    """Every plume complex the saved searches ever listed, one row each, and whether NASA still
    lists it (decision record 0061).

    NASA can take a complex back: on 2026-12-02 it deleted 25 of the 43 in the project's box.
    So each complex is looked up in the newest search that should have returned it:

    - ``listed``: that search has it;
    - ``last_listed``: the UTC day of the newest search that has it;
    - ``first_missing``: for a complex no longer listed, the day of the next search without it.

    A search counts as one that should have returned a complex only if the middle of the
    outline is in the search's box and the observation day is in its window, so a search of a
    smaller area withdraws nothing. An empty answer is not taken as evidence either.
    """
    searches, records = [], []
    for p in sorted(pulls, key=lambda p: pull_time(p.name)):
        found = load_pull(p)
        records += found
        if found:
            params = json.loads((p / "manifest.json").read_text()).get("params") or {}
            searches.append((pull_time(p.name), params, {r["umm"]["GranuleUR"] for r in found}))
    out = plume_outlines(records).drop_duplicates("granule_ur").copy()

    def seen(row) -> tuple[bool, str, str | None]:
        should = [
            (when, row.granule_ur in names)
            for when, params, names in searches
            if row.granule_ur in names or _covers(params, row)
        ]
        last = max(when for when, has in should if has)
        later = [when for when, has in should if when > last]
        return not later, f"{last:%Y-%m-%d}", f"{later[0]:%Y-%m-%d}" if later else None

    status = [seen(row) for row in out.itertuples()]
    out["listed"] = pd.Series([s[0] for s in status], index=out.index, dtype=bool)
    out["last_listed"] = pd.Series([s[1] for s in status], index=out.index, dtype=object)
    out["first_missing"] = pd.Series([s[2] for s in status], index=out.index, dtype=object)
    return out


def _covers(params: dict, row) -> bool:
    """Whether a search with these parameters should return this complex."""
    day = f"{row.acquired_utc:%Y-%m-%d}"
    # The search's last day is left out: a search may stop at its start
    if "start" in params and not params["start"] <= day < params["end"]:
        return False
    return "bbox" not in params or box(*params["bbox"]).contains(row.geometry.centroid)


# --- Files behind an Earthdata login (~/.netrc) ------------------------------------

ENH_LAYERS = {
    "CH4ENH": "enhancement_ppm_m",
    "CH4UNCERT": "uncertainty_ppm_m",
    "CH4SENS": "sensitivity",
}


def data_urls(record: dict) -> dict[str, str]:
    """HTTPS links of a granule's protected files, keyed by product part (``CH4ENH``...)."""
    urls = {}
    for u in record["umm"].get("RelatedUrls", []):
        url = u["URL"]
        if u.get("Type") == "GET DATA" and url.startswith("https://"):
            name = url.rsplit("/", 1)[-1]
            part = name.split("_")[2]  # EMIT_L2B_<part>_<version>_...
            urls[part] = url
    return urls


def earthdata_session():
    """HTTPS session for LP DAAC files.

    Uses the Earthdata bearer token in ``EARTHDATA_TOKEN`` (set in ``.env``) when
    present, otherwise the login in ``~/.netrc``. The token is never logged.
    """
    token = os.environ.get("EARTHDATA_TOKEN")
    if token:
        import requests

        session = requests.Session()
        session.headers["Authorization"] = f"Bearer {token}"
        return session
    import earthaccess

    auth = earthaccess.login(strategy="netrc")
    if not auth or not auth.authenticated:
        raise PermissionError(
            "no Earthdata login: set EARTHDATA_TOKEN in .env or add urs.earthdata.nasa.gov "
            "to ~/.netrc"
        )
    return earthaccess.get_requests_https_session()


def plume_metadata(record: dict, session) -> dict:
    """The CH4PLMMETA JSON of a plume complex: rate, uncertainty, maximum enhancement."""
    r = session.get(data_urls(record)["CH4PLMMETA"], timeout=120)
    r.raise_for_status()
    return r.json()


METADATA_PULL = "emit-ch4plmmeta"
# The metadata file's own field names, read from NASA's files. NASA's algorithm document
# (EMIT_L2B_TRACE_GAS_ATBD.md, sections 4.2.5 and 6.3, read 2026-12-30) gives the rate Q in
# kg/hr and its uncertainty as sigma_Q in the same unit, one standard deviation, from wind and
# instrument noise only: "a lower bound on the uncertainty".
RATE = "Emissions Rate Estimate (kg/hr)"
RATE_SIGMA = "Emissions Rate Estimate Uncertainty (kg/hr)"
NOT_GIVEN = ("NA", "N/A")
# Whether a complex has a rate: NASA gives one, NASA gives none, or its file was not read
RATE_GIVEN, RATE_NOT_GIVEN, RATE_NOT_READ = "given", "not-given", "not-read"


def pull_plume_metadata(records: Iterable[dict], raw_root: Path, session) -> Path:
    """Save the metadata file of every complex in ``records``, one JSON each, with a manifest.

    A refused login stops the step before anything is written. A file NASA no longer holds
    (HTTP 404 or 410) is listed in the manifest under ``not_available``.
    """
    manifest = PullManifest.start(METADATA_PULL, "LP DAAC protected HTTPS, CH4PLMMETA files", {})
    texts, gone = {}, {}
    for r in {r["umm"]["GranuleUR"]: r for r in records}.values():
        name = r["umm"]["GranuleUR"]
        answer = session.get(data_urls(r)["CH4PLMMETA"], timeout=120)
        if answer.status_code in (401, 403):
            raise PermissionError(
                f"NASA Earthdata refused the login (HTTP {answer.status_code}) for {name}; "
                "nothing was saved. Earthdata tokens expire after 60 days: make a new one and "
                "set EARTHDATA_TOKEN in .env"
            )
        if answer.status_code in (404, 410):
            gone[name] = answer.status_code
            continue
        answer.raise_for_status()
        rate(answer.json(), name)  # stops on a file the build could not read back
        texts[name] = answer.text
    if not texts:
        raise FileNotFoundError(f"none of {len(gone)} plume metadata files is at NASA any more")
    manifest.params = {"n_asked": len(texts) + len(gone), "not_available": gone}
    pull_dir = raw_root / "emit" / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, text in sorted(texts.items()):
        paths.append(pull_dir / f"{name}.json")
        paths[-1].write_text(text)
    manifest.finish(pull_dir, paths, n_records=len(paths))
    return pull_dir


def load_plume_metadata(pulls: list[Path]) -> dict[str, tuple[dict, str]]:
    """Granule name -> (metadata file, pull id) over the saved pulls; the newest copy wins."""
    return {
        p.stem: (json.loads(p.read_text()), pull.name)
        for pull in sorted(pulls, key=lambda p: pull_time(p.name))
        for p in sorted(pull.glob("EMIT_*.json"))
    }


def rate(meta: dict, granule_ur: str) -> tuple[float, float]:
    """NASA's rate and its uncertainty (kg/hr); NaN where the file says it gives none.

    Raises on a missing field, on anything that is neither a number nor NASA's "NA", and on a
    file that is not about this complex: the format has then changed and must be looked at.
    """
    features = meta["features"]
    if len(features) != 1:
        raise ValueError(f"{granule_ur}: expected one plume complex, found {len(features)}")
    props = features[0]["properties"]
    number = int(granule_ur.rsplit("_", 1)[-1])
    if props["Plume ID"] != f"CH4_PlumeComplex-{number}":
        raise ValueError(f"{granule_ur}: its metadata file is about {props['Plume ID']}")

    def read(field: str) -> float:
        value = props[field]
        if value in NOT_GIVEN:
            return math.nan
        if isinstance(value, bool) or not isinstance(value, int | float) or not value > 0:
            raise ValueError(f"{granule_ur}: unexpected {field}: {value!r}")
        return float(value)

    return read(RATE), read(RATE_SIGMA)


def complex_plumes(
    outlines: gpd.GeoDataFrame, metadata: dict[str, tuple[dict, str]], metric_crs: str
) -> pd.DataFrame:
    """The complexes NASA still lists, in the plume layout ``coverage build`` reads.

    NASA gives an outline and no source point, so ``outline_wkt`` carries the outline and
    attribution goes by it (decision record 0061). ``origin_lon`` and ``origin_lat`` are the
    outline's middle, for drawing a dot; they are not where the plume starts.
    ``rate_status`` keeps "NASA gives no rate" apart from "the file has not been read".
    """
    keep = outlines[outlines["listed"]] if "listed" in outlines else outlines
    keep = keep.reset_index(drop=True)
    middle = keep.geometry.to_crs(metric_crs).centroid.to_crs("EPSG:4326")
    rates, status, pull_ids = [], [], []
    for name in keep["granule_ur"]:
        meta, pull_id = metadata.get(name, (None, None))
        q = (math.nan, math.nan) if meta is None else rate(meta, name)
        rates.append(q)
        pull_ids.append(pull_id)
        status.append(
            RATE_NOT_READ if meta is None else RATE_NOT_GIVEN if math.isnan(q[0]) else RATE_GIVEN
        )
    return pd.DataFrame(
        {
            "plume_id": keep["plume_id"],
            "source": "emit-v2",
            "instrument": "emit",
            "acquired_utc": pd.to_datetime(keep["acquired_utc"], utc=True),
            "origin_lon": middle.x,
            "origin_lat": middle.y,
            "q_kg_hr": pd.Series([q for q, _ in rates], dtype=float),
            "q_sigma_kg_hr": pd.Series([s for _, s in rates], dtype=float),
            "data_version": [re.search(r"_CH4PLM_(\d+)_", n)[1] for n in keep["granule_ur"]],
            "pull_id": pd.Series(pull_ids, dtype=object),
            "rate_status": pd.Series(status, dtype=object),
            "outline_wkt": pd.Series(keep.geometry.to_wkt(), dtype=object),
        }
    )


GDAL_ENV = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "GDAL_HTTP_UNSAFESSL": "NO",
}


def signed_url(session, url: str) -> str:
    """Follow LP DAAC's login redirect once and return the short-lived signed file link.

    GDAL drops the Authorization header on that redirect, so the session resolves it
    and GDAL reads windows from the signed link. The link is never written to disk.
    """
    r = session.get(url, stream=True, allow_redirects=True, timeout=120)
    r.close()
    r.raise_for_status()
    return r.url


def site_window(record: dict, lon: float, lat: float, half_m: float, out: Path, session) -> Path:
    """Write enhancement, uncertainty and sensitivity around (lon, lat) as one 3-band GeoTIFF."""
    import numpy as np
    import rasterio
    from pyproj import Transformer
    from rasterio.windows import from_bounds

    urls = data_urls(record)
    to_ll = Transformer.from_crs("EPSG:32610", "EPSG:4326", always_xy=True)
    x, y = Transformer.from_crs("EPSG:4326", "EPSG:32610", always_xy=True).transform(lon, lat)
    xs, ys = to_ll.transform([x - half_m, x + half_m], [y - half_m, y + half_m])
    layers, profile = [], None
    with rasterio.Env(**GDAL_ENV):
        for part in ENH_LAYERS:
            with rasterio.open(f"/vsicurl/{signed_url(session, urls[part])}") as src:
                if src.crs.to_epsg() != 4326:
                    raise ValueError(f"unexpected CRS {src.crs} for {urls[part]}")
                w = from_bounds(xs[0], ys[0], xs[1], ys[1], src.transform).round_offsets()
                w = w.round_lengths()
                data = src.read(1, window=w, boundless=True, fill_value=src.nodata)
                layers.append(data.astype("float32"))
                if profile is None:
                    profile = {
                        "transform": src.window_transform(w),
                        "crs": src.crs,
                        "nodata": src.nodata,
                    }
    stack = np.stack(layers)
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        out,
        "w",
        driver="GTiff",
        height=stack.shape[1],
        width=stack.shape[2],
        count=len(layers),
        dtype="float32",
        compress="deflate",
        predictor=3,
        **profile,
    ) as dst:
        dst.write(stack)
        for i, name in enumerate(ENH_LAYERS.values(), start=1):
            dst.set_band_description(i, name)
        dst.update_tags(granule_ur=record["umm"]["GranuleUR"], source=urls["CH4ENH"])
    return out
