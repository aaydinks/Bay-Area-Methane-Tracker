"""The clear share over each landfill on each EMIT pass (decision record 0062).

An EMIT scene is about 72 km across, and its catalogue entry has one cloud figure for all of it.
This step reads NASA's methane enhancement file (``EMITL2BCH4ENH``) around each landfill instead:

- **What counts as clear.** A pixel that has an enhancement. NASA sets the pixels its L2A mask
  flags as cloud, cirrus or water to no-data in that file, with saturated pixels and flares
  (EMIT L2B trace gas ATBD, sections 4.2.1, 4.2.4 and 5; ``parallel_mf.py`` in ``emit-ghg``
  v0.3.3 to v0.3.8, the versions that made the project's scenes).
- **Where.** Inside the landfill's outline, on points ``POINT_M`` apart, leaving out those that
  are blank so much more often than the rest that they must be water (``ground``).
- **Several scenes in one day.** A point is clear if any of the day's scenes has data there. A
  scene's file can stop short of its catalogue outline, so one scene of a pair is often empty
  over a landfill that the other shows whole. A pass is therefore judged only when every one of
  its scenes has been read.
- **Which passes.** Those whose footprint covers enough of the landfill to be usable at all.

``pull`` reads the windows (Earthdata login needed) into ``data/raw/emit-clear/<pull_id>/``. Its
manifest is written only once every scene has been read or found missing from the server, so a
stopped run counts for nothing until the next one has finished the same folder.

``build`` makes ``data/interim/emit_site_clear.parquet`` from finished pulls and never uses the
network. With no finished pull there is no table, and every EMIT pass keeps its scene figure.
With one, a pass that has no saved window stops the step; it is not given the scene figure.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
import shapely
from pyproj import Transformer
from rasterio.windows import Window, from_bounds
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from methanewatch import provenance
from methanewatch.config import ProjectConfig
from methanewatch.coverage.overpasses import scene_too_cloudy
from methanewatch.ingest import emit

SOURCE = "emit-clear"
TABLE = "emit_site_clear.parquet"
MARGIN_M = 1000  # read around the outline's bounding box, so a small redraw needs no new read
POINT_M = 30  # half a pixel
WATER_RATIO = 0.5  # see ``ground``
MIN_PASSES = 8
WORKERS = 4  # scenes read at once
NOT_ON_SERVER_FILE = "not_on_server.json"

# Why a pass has (or lacks) a clear share
SITE = "site"
NOT_ON_SERVER = "not-on-server"  # NASA's server has no file for one of its scenes (HTTP 404)
NOT_SAVED = "not-saved"  # no saved window for one of its scenes


class AccessRefused(PermissionError):
    """NASA's server did not accept the Earthdata login."""


class WindowsNotSaved(FileNotFoundError):
    """EMIT passes with a scene that has no saved window."""


class ScenesNotRead(RuntimeError):
    """Scenes that could not be read; the windows that were read are kept."""


# --- Passes and windows ------------------------------------------------------------------


def passes(project: ProjectConfig) -> pd.DataFrame:
    """The EMIT passes whose footprint covers enough of the landfill, from the interim tables."""
    from methanewatch.coverage.overpasses import from_footprints

    interim = project.resolve(project.paths.interim)
    footprints = gpd.read_parquet(interim / "footprints" / "emit.parquet")
    ov = from_footprints(
        footprints,
        gpd.read_parquet(interim / "sites.parquet"),
        project.coverage,
        source="cmr-granule",
        metric_crs=project.crs_metric,
    )
    if ov.empty:
        return ov
    return ov[ov["coverage_frac"] >= project.coverage.min_coverage_frac].reset_index(drop=True)


def outlines(project: ProjectConfig) -> gpd.GeoSeries:
    """Landfill outlines in metres, by site id."""
    sites = gpd.read_parquet(project.resolve(project.paths.interim) / "sites.parquet")
    return sites.to_crs(project.crs_metric).set_index("site_id").geometry


def window_file(root: Path, site_id: str, scene_id: str) -> Path:
    return root / site_id / f"{scene_id}.tif"


def saved_window(roots: Iterable[Path], site_id: str, scene_id: str, box: tuple) -> Path | None:
    """The first saved window of this landfill and scene that holds the whole of ``box``
    (degrees). One cut around an earlier, smaller outline is passed over."""
    for root in roots:
        path = window_file(root, site_id, scene_id)
        if path.exists():
            with rasterio.open(path) as src:
                b = src.bounds
            if b.left <= box[0] and b.bottom <= box[1] and b.right >= box[2] and b.top >= box[3]:
                return path
    return None


def _boxes(outline: gpd.GeoSeries, margin_m: float) -> dict[str, tuple]:
    grown = outline.buffer(margin_m, join_style="mitre") if margin_m else outline
    bounds = grown.to_crs("EPSG:4326").bounds
    return dict(zip(bounds.index, bounds.itertuples(index=False, name=None), strict=True))


def cut_window(src: rasterio.DatasetReader, box: tuple, out: Path, tags: dict) -> Path:
    """Save the enhancement inside ``box`` (degrees). Pixels beyond the file are no-data."""
    if src.crs.to_epsg() != 4326 or src.nodata is None:
        raise ValueError(f"unexpected EMIT grid: CRS {src.crs}, no-data value {src.nodata}")
    w = from_bounds(*box, src.transform)
    row, col = int(np.floor(w.row_off)), int(np.floor(w.col_off))
    height = int(np.ceil(w.row_off + w.height)) - row
    width = int(np.ceil(w.col_off + w.width)) - col
    data = np.full((height, width), src.nodata, "float32")
    r0, r1 = max(row, 0), min(row + height, src.height)
    c0, c1 = max(col, 0), min(col + width, src.width)
    if r0 < r1 and c0 < c1:
        part = src.read(1, window=Window(c0, r0, c1 - c0, r1 - r0))
        data[r0 - row : r1 - row, c0 - col : c1 - col] = part
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}")
    profile = {"driver": "GTiff", "height": height, "width": width, "count": 1}
    profile |= {"dtype": "float32", "crs": src.crs, "nodata": src.nodata, "compress": "deflate"}
    transform = src.window_transform(Window(col, row, width, height))
    with rasterio.open(tmp, "w", transform=transform, **profile) as dst:
        dst.write(data, 1)
        dst.set_band_description(1, "enhancement_ppm_m")
        dst.update_tags(**tags)
    tmp.rename(out)
    return out


def outline_points(outline, metric_crs: str) -> tuple[np.ndarray, np.ndarray]:
    """Longitudes and latitudes of points ``POINT_M`` apart inside ``outline`` (metres)."""
    x0, y0, x1, y1 = (v / POINT_M for v in outline.bounds)
    xs = np.arange(np.floor(x0), np.ceil(x1) + 1) * POINT_M
    ys = np.arange(np.floor(y0), np.ceil(y1) + 1) * POINT_M
    x, y = (a.ravel() for a in np.meshgrid(xs, ys))
    inside = shapely.contains_xy(outline, x, y)
    to_degrees = Transformer.from_crs(metric_crs, "EPSG:4326", always_xy=True)
    return to_degrees.transform(x[inside], y[inside])


def clear_points(points: tuple[np.ndarray, np.ndarray], files: Iterable[Path]) -> np.ndarray:
    """Whether at least one of ``files`` has an enhancement at each point.

    Each file is sampled on its own grid, since two scenes of one day are not on the same one.
    """
    clear = np.zeros(len(points[0]), bool)
    for path in files:
        with rasterio.open(path) as src:
            data, nodata, inverse = src.read(1), src.nodata, ~src.transform
        col, row = (np.floor(v).astype(int) for v in inverse @ points)
        on = (row >= 0) & (row < data.shape[0]) & (col >= 0) & (col < data.shape[1])
        value = data[row[on], col[on]]
        clear[on] |= np.isfinite(value) & (value != nodata)
    return clear


def ground(clear: np.ndarray) -> np.ndarray:
    """Which points of an outline are scored, from ``clear`` (passes x points).

    NASA blanks water as it blanks cloud, so a landfill whose outline takes in some of the Bay
    would look partly cloudy on every pass. Cloud comes and goes over all of a landfill alike;
    water is blank far more often than the land beside it. A point is left out when it has data
    less than ``WATER_RATIO`` times as often as the outline's best-seen point. With fewer than
    ``MIN_PASSES`` passes that cannot be told, and every point is scored.
    """
    often = clear.mean(axis=0)
    if len(clear) < MIN_PASSES:
        return np.ones(len(often), bool)
    return often >= WATER_RATIO * often.max()


# --- The table ---------------------------------------------------------------------------


def shares(
    ov: pd.DataFrame,
    outline: gpd.GeoSeries,
    roots: list[Path],
    metric_crs: str,
    not_on_server: frozenset[str] = frozenset(),
) -> tuple[pd.DataFrame, list[Path]]:
    """One row per pass of ``ov`` with its clear share, and the window files used."""
    boxes = _boxes(outline, 0)
    rows, used = [], []
    for site_id, site_passes in ov.groupby("site_id", sort=False):
        points = outline_points(outline[site_id], metric_crs)
        site_rows, clear = [], []
        for r in site_passes.itertuples():
            files = {s: saved_window(roots, site_id, s, boxes[site_id]) for s in r.scene_ids}
            unread = [s for s, path in files.items() if path is None]
            status = SITE
            if unread:
                status = NOT_ON_SERVER if set(unread) <= not_on_server else NOT_SAVED
            else:
                clear.append(clear_points(points, files.values()))
                used += files.values()
            site_rows.append(
                {
                    "overpass_id": r.overpass_id,
                    "site_id": site_id,
                    "acquired_utc": r.acquired_utc,
                    "n_scenes": len(files),
                    "valid_frac_scene": r.valid_frac,
                    "valid_frac_site": np.nan,
                    "outline_scored": np.nan,
                    "status": status,
                }
            )
        if clear:
            scored = ground(np.array(clear))
            shown = iter(np.array(clear)[:, scored].mean(axis=1))
            for row in site_rows:
                if row["status"] == SITE:
                    row["valid_frac_site"] = float(next(shown))
                    row["outline_scored"] = float(scored.mean())
        rows += site_rows
    columns = ["overpass_id", "site_id", "acquired_utc", "n_scenes", "valid_frac_scene"]
    columns += ["valid_frac_site", "outline_scored", "status"]
    return pd.DataFrame(rows, columns=columns), used


def build(project: ProjectConfig, *, through: datetime | None = None, verify: bool = False) -> dict:
    """Write the table from finished pulls, without the network.

    ``through`` keeps the pulls started at or before that time, so a pass table from before the
    first pull is rebuilt as it was. With ``verify`` each file read is checked against its
    manifest.
    """
    path = project.resolve(project.paths.interim) / TABLE
    root = project.resolve(project.paths.raw) / SOURCE
    pulls = provenance.finished_pulls(root, f"{SOURCE}-", through)
    if not pulls:
        path.unlink(missing_ok=True)
        return {"pulls": 0, "note": "no saved EMIT windows; EMIT passes keep the scene figure"}
    records = [p / NOT_ON_SERVER_FILE for p in pulls if (p / NOT_ON_SERVER_FILE).exists()]
    absent = frozenset(s for f in records for s in json.loads(f.read_text()))
    ov = passes(project)
    df, used = shares(ov, outlines(project), pulls[::-1], project.crs_metric, absent)
    lost = df[df["status"] == NOT_SAVED]
    if len(lost):
        raise WindowsNotSaved(
            f"{len(lost)} of {len(df)} EMIT passes have no saved window under data/raw/{SOURCE} "
            f"for every scene (for example {', '.join(lost['overpass_id'].head(3))}); run "
            "`mw ingest emit-clear` with network access"
        )
    counts: dict = {"pulls": len(pulls), "passes": len(df)}
    if verify:
        counts["files_checked"] = provenance.verify_files([*used, *records])
    df.to_parquet(path)
    return counts | df["status"].value_counts().to_dict()


# --- The download ------------------------------------------------------------------------


def _temporary(exc: BaseException) -> bool:
    if isinstance(exc, requests.HTTPError):
        code = exc.response.status_code
        return code == 429 or code >= 500
    kinds = (requests.ConnectionError, requests.Timeout, rasterio.errors.RasterioIOError)
    return isinstance(exc, kinds)


@retry(
    retry=retry_if_exception(_temporary),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, max=30),
    reraise=True,
)
def read_scene(record: dict, boxes: dict[str, tuple], out: Path, session) -> list[Path]:
    """Save one scene's window around each landfill of ``boxes``, over one signed link."""
    url = emit.data_urls(record)["CH4ENH"]
    try:
        link = emit.signed_url(session, url)
    except requests.HTTPError as exc:
        if exc.response.status_code in (401, 403):
            raise AccessRefused(f"HTTP {exc.response.status_code}") from None
        raise
    if urlsplit(link).hostname == "urs.earthdata.nasa.gov":  # sent to the login page instead
        raise AccessRefused("redirected to the Earthdata login page")
    scene = record["umm"]["GranuleUR"]
    tags = {"granule_ur": scene, "source": url}
    with rasterio.Env(**emit.GDAL_ENV), rasterio.open(f"/vsicurl/{link}") as src:
        return [cut_window(src, box, window_file(out, s, scene), tags) for s, box in boxes.items()]


def pull(
    project: ProjectConfig,
    *,
    workers: int = WORKERS,
    session=None,
    read: Callable[..., list[Path]] = read_scene,
) -> dict:
    """Read the windows not yet saved, then ``build`` the table.

    A run that was stopped is picked up in its own folder. Once NASA's server refuses the login
    nothing more is asked of it (``AccessRefused``). A scene that still fails after its retries
    is listed at the end (``ScenesNotRead``), and the pull stays unfinished.
    """
    raw = project.resolve(project.paths.raw)
    root = raw / SOURCE
    finished = provenance.finished_pulls(root, f"{SOURCE}-")
    left = sorted(p for p in root.glob(f"{SOURCE}-*") if p.is_dir() and p not in finished)
    ov, outline = passes(project), outlines(project)
    params = {"margin_m": MARGIN_M, "layer": "CH4ENH", "n_passes": len(ov)}
    man = provenance.PullManifest.start(SOURCE, "LP DAAC EMITL2BCH4ENH.002 windows", params)
    if left:
        man.pull_id = left[-1].name
        man.started_at = provenance.pull_time(man.pull_id).isoformat()
    out = root / man.pull_id

    known = {s for p in finished for s in _listed(p)}
    boxes, need = _boxes(outline, 0), {}
    for r in ov.itertuples():
        for scene in set(r.scene_ids) - known:
            if not saved_window([out, *finished[::-1]], r.site_id, scene, boxes[r.site_id]):
                need.setdefault(scene, set()).add(r.site_id)
    if not need and not left:
        return {"new_windows": 0, **build(project)}

    from methanewatch.ingest.pipeline import emit_pulls

    records = {
        r["umm"]["GranuleUR"]: r for p in emit_pulls(raw, emit.ENH) for r in emit.load_pull(p)
    }
    if need and session is None:
        session = emit.earthdata_session()
    wide = _boxes(outline, MARGIN_M)
    refused: list[AccessRefused] = []

    def one(scene: str) -> tuple[str, str | None]:
        if refused:
            return scene, "not asked"
        try:
            read(records[scene], {s: wide[s] for s in sorted(need[scene])}, out, session)
        except AccessRefused as exc:
            refused.append(exc)
            return scene, "refused"
        except requests.HTTPError as exc:
            code = exc.response.status_code
            return scene, NOT_ON_SERVER if code == 404 else f"HTTP {code}"
        except Exception as exc:  # one scene failing must not stop the others; it is listed
            return scene, type(exc).__name__  # the message can hold the signed link
        return scene, None

    with ThreadPoolExecutor(workers) as pool:
        ended = dict(pool.map(one, sorted(need)))
    if refused:
        raise AccessRefused(
            f"NASA's server refused the Earthdata login ({refused[0]}). Tokens last 60 days: make "
            "a new one, put it in .env as EARTHDATA_TOKEN and run this again. Windows already "
            "read are kept."
        )
    failed = {s: why for s, why in ended.items() if why not in (None, NOT_ON_SERVER)}
    if failed:
        some = ", ".join(f"{s} ({why})" for s, why in list(failed.items())[:3])
        raise ScenesNotRead(
            f"{len(failed)} of {len(need)} EMIT scenes could not be read (for example {some}); "
            "run this again to pick up where it stopped"
        )
    absent = sorted(s for s, why in ended.items() if why == NOT_ON_SERVER)
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(out.glob("*/EMIT*.tif"))
    if absent:
        record = out / NOT_ON_SERVER_FILE
        record.write_text(json.dumps(absent, indent=1))
        files.append(record)
    man.finish(out, files, n_records=len(files) - bool(absent))
    return {"new_windows": len(files) - bool(absent), "pull_id": man.pull_id, **build(project)}


def _listed(pull_dir: Path) -> list[str]:
    path = pull_dir / NOT_ON_SERVER_FILE
    return json.loads(path.read_text()) if path.exists() else []


# --- What the rule changes ---------------------------------------------------------------


def trial(project: ProjectConfig, windows: Path) -> pd.DataFrame:
    """Clear shares from windows saved for another purpose (``datasets/emit/windows``), for the
    passes they cover. Nothing is written and no network is used."""
    df, _ = shares(passes(project), outlines(project), [windows], project.crs_metric)
    return df[df["status"] == SITE].reset_index(drop=True)


def plume_passes(project: ProjectConfig) -> set[str]:
    """Passes on which some source lists an EMIT plume at the landfill, with a rate or not."""
    path = project.resolve(project.paths.interim) / "plumes_attributed.parquet"
    if not path.exists():
        return set()
    pl = pd.read_parquet(path)
    pl = pl[(pl["instrument"] == "emit") & pl["attribution"].isin(["inside", "buffer"])]
    day = pd.to_datetime(pl["acquired_utc"], utc=True).dt.strftime("%Y-%m-%d")
    return set(pl["site_id"] + ":emit:" + day)


def compare(
    df: pd.DataFrame, min_valid_frac: float, plumes: set[str], max_scene_cloud: float = 1.0
) -> dict:
    """What judging by the landfill changes, for passes with a share: per landfill, in total,
    and for the passes with a plume. A pass in a scene listed above ``max_scene_cloud`` keeps
    the scene figure, as in the pass table, and is counted in ``kept_on_the_scene_figure``."""
    d = df[df["status"] == SITE]
    before = d["valid_frac_scene"] >= min_valid_frac
    clear = d["valid_frac_site"] >= min_valid_frac
    cloudy_scene = scene_too_cloudy(d["valid_frac_scene"], max_scene_cloud)
    d = d.assign(
        before=before,
        after=clear.where(~cloudy_scene, before),
        plume=d["overpass_id"].isin(plumes),
    )
    d = d.assign(gained=d["after"] & ~d["before"], lost=d["before"] & ~d["after"])
    d["gained_with_plume"] = d["gained"] & d["plume"]
    columns = ["before", "after", "gained", "lost", "gained_with_plume"]
    sites = d.groupby("site_id")[columns].sum().astype(int)
    sites.insert(0, "passes", d.groupby("site_id").size())
    partly = d.groupby("site_id")["outline_scored"].first()
    cloudiest = 1 - d.loc[d["plume"], "valid_frac_scene"].min() if d["plume"].any() else None
    beyond = d["gained"] & (1 - d["valid_frac_scene"] > (cloudiest or 0) + 1e-9)
    kept = cloudy_scene & clear & ~before
    return {
        "sites": sites,
        "total": sites.sum().to_dict(),
        "outlines_partly_left_out": partly[partly < 0.9].round(2).to_dict(),
        "plume_passes": int(d["plume"].sum()),
        "plume_passes_not_usable": sorted(d.loc[d["plume"] & ~d["after"], "overpass_id"]),
        "cloudiest_scene_with_a_plume": cloudiest,
        "gained_in_cloudier_scenes": int(beyond.sum()) if cloudiest is not None else None,
        "max_scene_cloud": max_scene_cloud,
        "kept_on_the_scene_figure": int(kept.sum()),
    }
