"""NASA AVIRIS-3 methane images over the landfills (decision record 0063).

The ORNL DAAC publishes AVIRIS-3 Level 2B greenhouse-gas images (collection
``AV3_L2B_GHG_2358``, doi:10.3334/ORNLDAAC/2358). One granule is a piece of a flight line,
with three single-band methane rasters, from the user's guide (revision 2024-10-08):

- ``*_CH4_ORT.tif``: enhancement, ppm m (path-integrated, above the background);
- ``*_CH4_UNC_ORT.tif``: uncertainty from measurement noise, ppm m;
- ``*_CH4_SNS_ORT.tif``: sensitivity, no unit; saved beside the others and not applied.

All are in UTM with nodata -9999. An uncertainty or sensitivity of -1 marks a gas flare or
its surroundings. The guide warns that the enhancement also holds false signals from the
ground, and the collection has no plume list. So an image here is a pass nobody has searched,
and nothing in this module writes to ``interim/footprints`` or ``interim/plumes``
(decision record 0016).

The granule list needs no login. The rasters need an Earthdata token in ``EARTHDATA_TOKEN``.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.crs import CRS
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject, transform, transform_bounds
from rasterio.windows import Window
from shapely.affinity import translate
from shapely.geometry import MultiPoint, Point
from shapely.geometry.base import BaseGeometry

from methanewatch.config import Av3Controls, Aviris3Config, ProjectConfig, load_aviris3
from methanewatch.ingest import emit
from methanewatch.provenance import PullManifest, finished_pulls

BBox = tuple[float, float, float, float]

SOURCE = "aviris3"
WINDOWS = "aviris3-windows"
WINDS = "aviris3-winds"
TABLES = "aviris3"  # folder under data/interim
NODATA = -9999.0
LAYERS = {"CH4_ORT": "enhancement_ppm_m", "CH4_UNC_ORT": "uncertainty_ppm_m",
          "CH4_SNS_ORT": "sensitivity"}  # fmt: skip

# What a flight line over a landfill is to the test
TEST = "test"  # Carbon Mapper searched this very flight line
UNSEARCHED = "unsearched"  # no Carbon Mapper pass at the landfill that day
NOT_USABLE = "pass not usable"  # Carbon Mapper's own image covers too little of the landfill
OTHER_LINE = "other line"  # Carbon Mapper has a pass that day, from other flight lines

LANDFILL, CONTROL = "landfill", "control"
ATTEMPTS = 3
PROBE_CLEAR_M = 5000


class TokenError(FileNotFoundError):
    """No Earthdata token, or one the archive does not accept. Commands exit 2 on it."""


# --- the granule list (no login) -----------------------------------------------------------


def pull(bbox: BBox, raw_root: Path, cfg: Aviris3Config | None = None) -> Path:
    """Save NASA's list of AVIRIS-3 methane granules touching ``bbox``."""
    import earthaccess

    cfg = cfg or load_aviris3()
    found = earthaccess.search_data(concept_id=cfg.concept_id, bounding_box=bbox, count=-1)
    records = [dict(r) for r in found]
    manifest = PullManifest.start(
        SOURCE, "earthaccess.search_data", {"concept_id": cfg.concept_id, "bbox": bbox}
    )
    pull_dir = raw_root / SOURCE / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    path = pull_dir / "granules.json"
    path.write_text(json.dumps(records, default=str))
    manifest.finish(pull_dir, [path], n_records=len(records))
    return pull_dir


def latest_records(raw_root: Path) -> list[dict]:
    pulls = finished_pulls(raw_root / SOURCE, f"{SOURCE}-")
    if not pulls:
        raise FileNotFoundError("no AVIRIS-3 granule list yet; run `mw ingest aviris3`")
    return emit.load_pull(pulls[-1])


def scenes(records: Iterable[dict]) -> gpd.GeoDataFrame:
    """One row per granule: its flight line, time, campaign, software version and outline.

    Flight lines are in lower case, as Carbon Mapper writes the same flights.
    """
    rows = []
    for r in records:
        u = r["umm"]
        rows.append(
            {
                "granule_ur": u["GranuleUR"],
                "line": emit._attr(u, "FLIGHTLINE").lower(),
                "acquired_utc": emit._time(u),
                "campaign": emit._attr(u, "Campaign"),
                "software": u.get("PGEVersionClass", {}).get("PGEVersion"),
                "geometry": emit._polygon(u),
            }
        )
    columns = ["granule_ur", "line", "acquired_utc", "campaign", "software", "geometry"]
    gdf = gpd.GeoDataFrame(rows, columns=columns, geometry="geometry", crs="EPSG:4326")
    gdf["acquired_utc"] = pd.to_datetime(gdf["acquired_utc"], utc=True, format="ISO8601")
    return gdf.drop_duplicates("granule_ur").reset_index(drop=True)


# --- flight lines over landfills -----------------------------------------------------------


def role(line: str, aircraft_pass: pd.Series | None) -> str:
    """What a flight line is to the test, from the landfill's aircraft pass of that day."""
    if aircraft_pass is None:
        return UNSEARCHED
    if not aircraft_pass["usable"]:
        return NOT_USABLE
    listed = {str(s).lower() for s in aircraft_pass["scene_ids"]}
    return TEST if line in listed else OTHER_LINE


def control_offset(
    outline: BaseGeometry,
    line_outline: BaseGeometry,
    landfills: BaseGeometry,
    plume_points: BaseGeometry,
    cfg: Av3Controls,
    min_coverage: float,
) -> tuple[float, float] | None:
    """How far to move a landfill's outline to its control place, metres (east, north).

    The nearest place on a fixed grid that the same flight line covers as well as a pass
    needs, away from every landfill and every published plume. None when there is none.
    """
    n = int(cfg.max_distance_m // cfg.step_m)
    steps = np.arange(-n, n + 1) * cfg.step_m
    grid = [(np.hypot(dx, dy), dy, dx) for dx in steps for dy in steps]
    for d, dy, dx in sorted(g for g in grid if 0 < g[0] <= cfg.max_distance_m):
        if d < cfg.min_distance_landfill_m:
            continue
        moved = translate(outline, dx, dy)
        if (
            moved.intersection(line_outline).area >= min_coverage * outline.area
            and moved.distance(landfills) >= cfg.min_distance_landfill_m
            and (plume_points.is_empty or moved.distance(plume_points) >= cfg.min_distance_plume_m)
        ):
            return float(dx), float(dy)
    return None


def landfill_lines(
    scenes_table: gpd.GeoDataFrame,
    sites: gpd.GeoDataFrame,
    overpasses: pd.DataFrame,
    plumes: pd.DataFrame,
    metric_crs: str,
    cfg: Aviris3Config | None = None,
) -> pd.DataFrame:
    """Every flight line that covers a landfill well enough, with its role and control place.

    The pieces of one flight line are joined first, so a landfill cut by the edge between two
    pieces still counts as covered.
    """
    cfg = cfg or load_aviris3()
    need = cfg.window.min_line_coverage
    sc = scenes_table.to_crs(metric_crs)
    sc["day"] = sc["acquired_utc"].dt.strftime("%Y-%m-%d")
    st = sites[["site_id", "geometry"]].to_crs(metric_crs)
    outlines = st.set_index("site_id").geometry
    all_landfills = outlines.union_all()
    points = gpd.GeoSeries(
        gpd.points_from_xy(plumes["origin_lon"], plumes["origin_lat"]), crs="EPSG:4326"
    ).to_crs(metric_crs)
    plume_points = MultiPoint(list(points))

    air = overpasses[overpasses["instrument"] == "aircraft"]
    passes = {(p["site_id"], p["acquired_utc"].strftime("%Y-%m-%d")): p for _, p in air.iterrows()}
    line_outline = {k: d.geometry.union_all() for k, d in sc.groupby("line")}
    pairs = gpd.sjoin(sc, st, predicate="intersects", how="inner")
    rows = []
    for (site, line), d in pairs.groupby(["site_id", "line"]):
        outline = outlines[site]
        cover = line_outline[line].intersection(outline).area / outline.area
        if cover < need:
            continue
        by_piece = d.geometry.map(lambda g, o=outline: g.intersection(o).area)
        d = d.assign(piece=by_piece).sort_values(["piece", "granule_ur"], ascending=[False, True])
        day = d["day"].min()
        what = role(line, passes.get((site, day)))
        offset = None
        if what == TEST:
            offset = control_offset(
                outline, line_outline[line], all_landfills, plume_points, cfg.controls, need
            )
        rows.append(
            {
                "site_id": site,
                "day": day,
                "line": line,
                "role": what,
                "acquired_utc": d["acquired_utc"].iloc[0],
                "coverage_frac": min(cover, 1.0),
                "campaign": d["campaign"].iloc[0],
                "software": d["software"].iloc[0],
                "control_dx_m": offset[0] if offset else np.nan,
                "control_dy_m": offset[1] if offset else np.nan,
            }
        )
    columns = ["site_id", "day", "line", "role", "acquired_utc", "coverage_frac", "campaign",
               "software", "control_dx_m", "control_dy_m"]  # fmt: skip
    out = pd.DataFrame(rows, columns=columns)
    return out.sort_values(["site_id", "day", "line"]).reset_index(drop=True)


def write_tables(project: ProjectConfig) -> dict[str, int]:
    """``interim/aviris3``: the granule outlines and the flight lines over each landfill."""
    interim = project.resolve(project.paths.interim)
    needed = ["sites.parquet", "overpasses.parquet", "plumes_attributed.parquet"]
    missing = [n for n in needed if not (interim / n).exists()]
    if missing:
        raise FileNotFoundError(f"run `mw coverage build` first; missing {missing}")
    table = scenes(latest_records(project.resolve(project.paths.raw)))
    lines = landfill_lines(
        table,
        gpd.read_parquet(interim / "sites.parquet"),
        pd.read_parquet(interim / "overpasses.parquet"),
        pd.read_parquet(interim / "plumes_attributed.parquet"),
        project.crs_metric,
    )
    out = interim / TABLES
    out.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out / "scenes.parquet")
    lines.to_parquet(out / "landfill_lines.parquet")

    def days(what: str) -> int:
        return len(lines.loc[lines["role"] == what, ["site_id", "day"]].drop_duplicates())

    return {
        "granules": len(table),
        "flight_lines": table["line"].nunique(),
        "flight_lines_over_landfills": len(lines),
        "landfill_days_for_the_test": days(TEST),
        "landfill_days_not_searched": days(UNSEARCHED),
        "landfill_days_left_out": days(NOT_USABLE) + days(OTHER_LINE),
        "control_places": int(lines["control_dx_m"].notna().sum()),
    }


def read_lines(project: ProjectConfig) -> pd.DataFrame:
    path = project.resolve(project.paths.interim) / TABLES / "landfill_lines.parquet"
    if not path.exists():
        raise FileNotFoundError("no AVIRIS-3 flight lines yet; run `mw ingest aviris3`")
    return pd.read_parquet(path)


# --- wind (no login) -----------------------------------------------------------------------


def fetch_winds(project: ProjectConfig, lines: pd.DataFrame) -> int:
    """Save HRRR's 10 m wind at each landfill for the hour of each flight line; the number new.

    Only the values are kept. Winds saved by an earlier pull are not read again.
    """
    from methanewatch.wind.hrrr import HrrrProvider

    raw = project.resolve(project.paths.raw)
    sites = gpd.read_parquet(project.resolve(project.paths.interim) / "sites.parquet")
    centres = sites.set_index("site_id").geometry.to_crs(project.crs_metric).centroid.to_crs(4326)
    have = winds(raw)
    todo = [r for r in lines.itertuples() if (r.site_id, r.line) not in have]
    if not todo:
        return 0
    manifest = PullManifest.start(WINDS, "HRRR surface analysis, 10 m wind (AWS archive)", {})
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        provider = HrrrProvider(Path(tmp))
        for r in todo:
            c = centres[r.site_id]
            w = provider.get(c.x, c.y, r.acquired_utc)
            rows.append(
                {
                    "site_id": r.site_id,
                    "line": r.line,
                    "u10": w.u10,
                    "v10": w.v10,
                    "product": w.product,
                    "hour_utc": w.product_version,
                }
            )
    pull_dir = raw / WINDS / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    path = pull_dir / "winds.json"
    path.write_text(json.dumps(rows, indent=1))
    manifest.finish(pull_dir, [path], n_records=len(rows))
    return len(rows)


def winds(raw_root: Path) -> dict[tuple[str, str], tuple[float, float]]:
    """Saved (u10, v10) in m/s by (site_id, line)."""
    out = {}
    for p in finished_pulls(raw_root / WINDS, f"{WINDS}-"):
        for r in json.loads((p / "winds.json").read_text()):
            out[(r["site_id"], r["line"])] = (r["u10"], r["v10"])
    return out


# --- the rasters (Earthdata token) ---------------------------------------------------------


def token_session():
    """A session with the Earthdata token. Unlike ``emit.earthdata_session`` it uses no other
    login, so a run never falls back on a credential nobody named."""
    import requests

    token = os.environ.get("EARTHDATA_TOKEN")
    if not token:
        raise TokenError("the AVIRIS-3 rasters need EARTHDATA_TOKEN in .env")
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {token}"
    return session


def signed_url(session, url: str) -> str:
    """The short-lived link the archive redirects to; ``TokenError`` when it refuses."""
    r = session.get(url, stream=True, allow_redirects=True, timeout=120)
    try:
        if r.status_code in (401, 403):
            raise TokenError(
                f"the ORNL DAAC refused the Earthdata token ({r.status_code}): {r.text[:200]}. "
                "Renew EARTHDATA_TOKEN in .env"
            )
        r.raise_for_status()
        return r.url
    finally:
        r.close()


def layer_urls(record: dict) -> dict[str, str]:
    """HTTPS links of a granule's three methane rasters, keyed as ``LAYERS``."""
    urls = {}
    for u in record["umm"].get("RelatedUrls", []):
        url = u["URL"]
        for part in LAYERS:
            # "_<hash>_CH4_ORT.tif": the uncertainty and sensitivity names end differently
            if url.startswith("https://") and url.endswith(f"_{part}.tif"):
                urls[part] = url
    missing = sorted(set(LAYERS) - set(urls))
    if missing:
        raise ValueError(f"{record['umm']['GranuleUR']} lists no file for {missing}")
    return urls


@dataclass(frozen=True)
class Piece:
    """Part of one granule's three rasters on the granule's own grid."""

    layers: np.ndarray  # (3, rows, columns), NODATA where empty
    transform: Affine
    crs: CRS


def read_piece(paths: dict[str, str], bounds: BBox, crs: str) -> Piece | None:
    """The part of a granule's rasters that covers ``bounds``; None when none of it does."""
    layers, grid, src_crs = [], None, None
    for part in LAYERS:
        with rasterio.open(paths[part]) as src:
            if src.count != 1 or src.crs is None or not src.crs.is_projected:
                raise ValueError(f"unexpected raster layout for {part}: {src.profile}")
            if src.nodata not in (None, NODATA):
                raise ValueError(f"unexpected nodata {src.nodata} for {part}")
            w, s, e, n = transform_bounds(crs, src.crs, *bounds)
            corners = [~src.transform @ xy for xy in ((w, s), (w, n), (e, s), (e, n))]
            cols, rows = zip(*corners, strict=True)
            c0, c1 = max(int(np.floor(min(cols))) - 2, 0), min(int(max(cols)) + 3, src.width)
            r0, r1 = max(int(np.floor(min(rows))) - 2, 0), min(int(max(rows)) + 3, src.height)
            if c1 <= c0 or r1 <= r0:
                return None
            window = Window(c0, r0, c1 - c0, r1 - r0)
            data = src.read(1, window=window).astype("float32")
            layers.append(np.where(np.isfinite(data), data, NODATA))
            if grid is None:
                grid, src_crs = src.window_transform(window), src.crs
            elif src.window_transform(window) != grid or src.crs != src_crs:
                raise ValueError(f"the rasters of one granule are not on one grid ({part})")
    return Piece(np.stack(layers).astype("float32"), grid, src_crs)


def mosaic(pieces: list[Piece], bounds: BBox, crs: str) -> tuple[np.ndarray, Affine]:
    """The pieces of one flight line on one north-up grid over ``bounds``, first piece on top.

    The grid takes the first piece's pixel size and, where that piece is already north-up in
    ``crs``, its pixel edges, so its values are copied and not resampled.
    """
    if not pieces:
        raise ValueError("no piece of the flight line covers the window")
    first = pieces[0]
    t = first.transform
    size = float(np.sqrt(abs(t.a * t.e - t.b * t.d)))
    aligned = t.b == 0 and t.d == 0 and first.crs == CRS.from_user_input(crs)
    x0, y0 = (t.c, t.f) if aligned else (0.0, 0.0)
    west = x0 + np.floor((bounds[0] - x0) / size) * size
    north = y0 + np.ceil((bounds[3] - y0) / size) * size
    width = int(np.ceil((bounds[2] - west) / size))
    height = int(np.ceil((north - bounds[1]) / size))
    grid = Affine(size, 0, west, 0, -size, north)
    out = np.full((len(LAYERS), height, width), NODATA, dtype="float32")
    for p in pieces:
        part = np.full_like(out, NODATA)
        reproject(
            p.layers,
            part,
            src_transform=p.transform,
            src_crs=p.crs,
            src_nodata=NODATA,
            dst_transform=grid,
            dst_crs=crs,
            dst_nodata=NODATA,
            resampling=Resampling.nearest,
        )
        empty = out[0] == NODATA
        out[:, empty] = part[:, empty]
    return out, grid


def write_window(path: Path, data: np.ndarray, grid: Affine, crs: str, tags: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path, "w", driver="GTiff", height=data.shape[1], width=data.shape[2], count=len(LAYERS),
        dtype="float32", crs=crs, transform=grid, nodata=NODATA, compress="deflate", predictor=3,
    ) as dst:  # fmt: skip
        dst.write(data)
        for i, name in enumerate(LAYERS.values(), start=1):
            dst.set_band_description(i, name)
        dst.update_tags(**tags)
    return path


def landfill_file(site_id: str, line: str) -> Path:
    return Path(LANDFILL) / site_id / f"{line}.tif"


def control_file(site_id: str, line: str, dx: float, dy: float) -> Path:
    """Named by where the control place is: a newly published plume can move it, and an image
    of the old place must not be read as the new one."""
    return Path(CONTROL) / site_id / f"{line}_{dx:+.0f}_{dy:+.0f}.tif"


def saved_window(raw_root: Path, rel: Path) -> Path | None:
    """The newest saved window with this name in a finished pull, or None."""
    for p in reversed(finished_pulls(raw_root / WINDOWS, f"{WINDOWS}-")):
        path = p / rel
        if path.exists():
            return path
    return None


def planned(project: ProjectConfig, lines: pd.DataFrame) -> list[tuple[Path, str, BaseGeometry]]:
    """Windows still to be read: (file, flight line, outline in the metric CRS)."""
    raw = project.resolve(project.paths.raw)
    sites = gpd.read_parquet(project.resolve(project.paths.interim) / "sites.parquet")
    outlines = sites.set_index("site_id").geometry.to_crs(project.crs_metric)
    jobs = []
    for r in lines[lines["role"].isin([TEST, UNSEARCHED])].itertuples():
        outline = outlines[r.site_id]
        jobs.append((landfill_file(r.site_id, r.line), r.line, outline))
        if np.isfinite(r.control_dx_m):
            moved = translate(outline, r.control_dx_m, r.control_dy_m)
            rel = control_file(r.site_id, r.line, r.control_dx_m, r.control_dy_m)
            jobs.append((rel, r.line, moved))
    return [j for j in jobs if saved_window(raw, j[0]) is None]


def fetch_windows(
    project: ProjectConfig,
    lines: pd.DataFrame,
    *,
    workers: int = 4,
    session=None,
    resolve: Callable[[str], str] | None = None,
) -> dict[str, int]:
    """Read each planned window from the archive and save it, with a manifest.

    Range reads only: a flight line is never downloaded whole. A refused token stops the run;
    any other failure is counted and the rest go on. What was read is kept either way.
    ``resolve`` turns an archive link into something rasterio opens (tests pass local files).
    """
    cfg = load_aviris3()
    raw = project.resolve(project.paths.raw)
    crs = project.crs_metric
    jobs = planned(project, lines)
    if not jobs:
        return {"windows": 0, "failed": 0}
    if resolve is None:
        session = session or token_session()

        def resolve(url: str) -> str:
            return f"/vsicurl/{signed_url(session, url)}"

    records = {r["umm"]["GranuleUR"]: r for r in latest_records(raw)}
    table = scenes(records.values()).to_crs(crs)
    manifest = PullManifest.start(
        WINDOWS, "ORNL DAAC AV3_L2B_GHG_2358 rasters, range reads", {"windows": len(jobs)}
    )
    pull_dir = raw / WINDOWS / manifest.pull_id

    def one(job: tuple[Path, str, BaseGeometry]) -> Path | None:
        rel, line, outline = job
        bounds = outline.buffer(cfg.window.margin_m).bounds
        d = table[(table["line"] == line) & table.intersects(outline.buffer(cfg.window.margin_m))]
        order = d.geometry.map(lambda g: -g.intersection(outline).area).sort_values(kind="stable")
        granules = d.loc[order.index, "granule_ur"].tolist()
        for attempt in range(ATTEMPTS):
            try:
                with rasterio.Env(**emit.GDAL_ENV):
                    pieces = []
                    for ur in granules:
                        urls = layer_urls(records[ur])
                        paths = {k: resolve(u) for k, u in urls.items()}
                        piece = read_piece(paths, bounds, crs)
                        pieces += [piece] if piece is not None else []
                data, grid = mosaic(pieces, bounds, crs)
            except TokenError:
                raise
            except Exception as exc:  # one window failing must not stop the others
                if attempt == ATTEMPTS - 1:
                    print(f"  could not read {rel}: {type(exc).__name__}")
                    return None
            else:
                break
        tags = {
            "line": line,
            "granules": ",".join(granules),
            "software": ",".join(sorted(set(d["software"].dropna()))),
        }
        return write_window(pull_dir / rel, data, grid, crs, tags)

    saved: list[Path] = []
    failed = 0
    refused = None
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        futures = [pool.submit(one, j) for j in jobs]
        for f in futures:
            try:
                path = f.result()
            except TokenError as exc:
                refused = exc
                break
            if path is None:
                failed += 1
            else:
                saved.append(path)
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    if refused is not None:
        # Windows other workers finished before the refusal
        saved = sorted(pull_dir.rglob("*.tif")) if pull_dir.exists() else []
    if saved:
        manifest.finish(pull_dir, saved, n_records=len(saved))
    if refused is not None:
        raise refused
    return {"windows": len(saved), "failed": failed}


def probe(project: ProjectConfig, session=None) -> dict:
    """Read a corner of one granule far from every landfill, to check the login and the layout.

    The rule in decision record 0063 was fixed before any image was read, so the first look at
    real values is taken away from the places it will be judged on.
    """
    raw = project.resolve(project.paths.raw)
    interim = project.resolve(project.paths.interim)
    records = {r["umm"]["GranuleUR"]: r for r in latest_records(raw)}
    table = scenes(records.values()).to_crs(project.crs_metric)
    sites = gpd.read_parquet(interim / "sites.parquet").to_crs(project.crs_metric)
    away = table[table.distance(sites.union_all()) > PROBE_CLEAR_M]
    if away.empty:
        raise FileNotFoundError("no AVIRIS-3 granule lies away from every landfill")
    ur = away.sort_values("granule_ur")["granule_ur"].iloc[-1]
    centre: Point = away.loc[away["granule_ur"] == ur].geometry.iloc[0].centroid
    session = session or token_session()
    out: dict = {"granule": ur}
    with rasterio.Env(**emit.GDAL_ENV):
        for part, url in layer_urls(records[ur]).items():
            with rasterio.open(f"/vsicurl/{signed_url(session, url)}") as src:
                (cx,), (cy,) = transform(project.crs_metric, src.crs, [centre.x], [centre.y])
                col, row = (int(v) for v in ~src.transform @ (cx, cy))
                window = Window(max(col - 256, 0), max(row - 256, 0), 512, 512)
                data = src.read(1, window=window)
                good = data[(data != NODATA) & np.isfinite(data)]
                q = np.percentile(good, [1, 50, 99]).round(1).tolist() if good.size else None
                out[part] = {
                    "crs": str(src.crs),
                    "pixel_m": round(float(np.sqrt(abs(src.transform.determinant))), 2),
                    "nodata": src.nodata,
                    "units": src.units[0],
                    "tags": src.tags(),
                    "percentiles_1_50_99": q,
                }
    return out
