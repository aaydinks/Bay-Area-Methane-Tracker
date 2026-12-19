"""Sen2Cor's clear share over each site on each Sentinel-2 pass (ADR 0014).

Only sites of the tiers in ``coverage.sentinel2_site_tiers`` (``config/project.yaml``,
``pilot`` by default) get Sentinel-2 passes, here and in the coverage step.

ADR 0014's check of the cloud model did not hold, so the share that decides whether a
Sentinel-2 pass counts comes from Sen2Cor, not from the model. Only Sen2Cor's scene
classification (SCL) is read, never the 13 L1C bands:

- **Window.** The same 6 km window as ``sitecloud``, around the site polygon's centroid and
  snapped to the tile's 60 m grid. The grid comes from the SCL file's own transform, which is
  the tile's.
- **Scored area.** The central 254 x 254 pixels (5.08 km), as in ADR 0013 and ADR 0014.
- **Clear share.** One minus the share of SCL classes 3, 8, 9 and 10 among pixels with data.
  Class 0 is no data.

A pass has no Sen2Cor share when Earth Search holds no matching L2A granule, or when more than
1% of the scored area has no data (ADR 0014's rule for partial windows). Such a pass keeps the
tile figure, and that is marked.

Windows are cached under ``data/raw/s2scl/<pull>/``. The 13-band windows already under
``data/raw/s2windows/`` are reused when their SCL covers the scored area. A pass with no L2A
match has no window to cache, so a later run asks Earth Search again; the answer itself is
kept, in the pull's ``no_l2a.json``, the first time a pass gets it.

With ``offline`` nothing is asked of Earth Search (``mw rebuild``, ADR 0046). A pass then takes
its saved window; a pass with no saved window at all that a pull recorded as having no L2A
match keeps the tile figure, as it did when the table was first built; any other pass with no
usable saved window stops the step, which names how many there are.

A cached window is reused only while it is the window the pass asks for. The cache is filed by
site and scene, so when a site's outline changes and its centroid moves, the windows cut around
the old centroid are read again around the new one.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.offline import NetworkForbidden
from methanewatch.sentinel2 import sitecloud as sc

SOURCE = "s2scl"
ENDPOINT = "earth-search sentinel-2-c1-l2a / sentinel-2-l2a (SCL)"
TABLE = "s2_site_clear.parquet"
# Why a pass has (or lacks) a Sen2Cor share
SITE = schemas.VALID_FRAC_SITE
NO_L2A = "no-l2a"
PARTIAL = "partial"
ERROR = "error"
NOT_SAVED = "not-saved"  # offline only: no usable saved window and no recorded answer
NO_L2A_FILE = "no_l2a.json"


class WindowsNotSaved(FileNotFoundError):
    """Sentinel-2 passes whose Sen2Cor window is not among the saved downloads."""


@dataclass
class SclWindow:
    """One cached SCL window and its place on the ground."""

    scl: np.ndarray
    bounds: np.ndarray
    source: dict

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp.npz")
        np.savez_compressed(tmp, scl=self.scl, bounds=self.bounds, meta=json.dumps(self.source))
        tmp.rename(path)
        return path

    @staticmethod
    def load(path: Path) -> SclWindow:
        with np.load(path) as z:
            return SclWindow(z["scl"], z["bounds"], json.loads(str(z["meta"])))


def _vsi(href: str) -> str:
    return f"/vsicurl/{href}"


def cache_file(root: Path, site_id: str, product_uri: str) -> Path:
    return root / site_id / f"{product_uri.removesuffix('.SAFE')}.npz"


def centred(bounds: np.ndarray, x: float, y: float) -> bool:
    """Whether ``bounds`` is the window ``sitecloud.snapped_bounds`` cuts around (x, y).

    Snapping to the 60 m grid moves a window by at most half a grid step on each axis, so a
    window whose centre is further than that from (x, y) was cut around another point.
    """
    left, bottom, right, top = (float(v) for v in bounds)
    half = sc.GRID_M / 2
    return abs((left + right) / 2 - x) <= half and abs((bottom + top) / 2 - y) <= half


def share(scl: np.ndarray) -> dict:
    """Sen2Cor's clear share and its no-data share over the scored area."""
    rs, cs = sc.scored_slice()
    s = scl[rs, cs]
    ok = s != sc.SCL_NODATA
    return {
        "clear_scl": float(1 - np.isin(s[ok], sc.SCL_UNUSABLE).mean()) if ok.any() else np.nan,
        "scl_nodata_share": float(1 - ok.mean()),
    }


@retry(
    retry=retry_if_exception_type(rasterio.errors.RasterioError),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, max=30),
    reraise=True,
)
def scl_bounds(href: str, x: float, y: float) -> np.ndarray:
    """The 6 km window around (x, y), on the grid of the SCL file's tile."""
    with rasterio.Env(**sc.GDAL_ENV), rasterio.open(_vsi(href)) as src:
        if src.crs.to_epsg() != 32610:
            raise ValueError(f"{href} is not in EPSG:32610")
        if tuple(src.res) != (sc.RES_M, sc.RES_M):
            raise ValueError(f"{href} is not on a {sc.RES_M} m grid")
        return np.asarray(sc.snapped_bounds(src.transform.c, src.transform.f, x, y))


def fetch(product_uri: str, x: float, y: float, client=None) -> SclWindow | None:
    """The fullest SCL window of the pass, or None when Earth Search has no L2A match."""
    cands = sc.scl_candidates(product_uri, client)
    if not cands:
        return None
    bounds = scl_bounds(cands[0]["href"], x, y)
    scl, src = sc.fullest_scl(cands, bounds)
    return SclWindow(scl, bounds, src)


def _from_window13(path: Path) -> SclWindow | None:
    """The SCL part of a cached 13-band window, if it has one."""
    with np.load(path) as z:
        if not z["scl"].size:
            return None
        meta = json.loads(str(z["meta"]))
        return SclWindow(z["scl"], z["bounds"], meta["scl_source"])


def run(
    passes: pd.DataFrame,
    cache_roots: list[Path],
    window_roots: list[Path],
    pull_dir: Path,
    *,
    workers: int = 8,
    client=None,
    offline: bool = False,
    no_l2a: frozenset[tuple[str, str]] = frozenset(),
) -> tuple[pd.DataFrame, list[Path]]:
    """Sen2Cor's share for every pass of ``sitecloud.pass_table``.

    SCL windows under ``pull_dir`` or ``cache_roots`` (newest pull first) are not read again,
    nor are 13-band windows under ``window_roots`` whose SCL covers the scored area, as long
    as they were cut around the pass's own centre (``centred``). New windows are written
    under ``pull_dir``. Earth Search is opened only if a pass needs it.
    Returns one row per pass and the new files.

    With ``offline``, Earth Search is never opened and nothing is written. A pass with no
    usable saved window is ``NO_L2A`` when ``no_l2a`` holds its (site, product) and no window
    of it was ever saved, and ``NOT_SAVED`` otherwise.
    """
    lock = threading.Lock()
    opened = [client]

    def catalogue():
        with lock:
            if opened[0] is None:
                from pystac_client import Client

                from methanewatch.sentinel2.search import EARTH_SEARCH

                opened[0] = Client.open(EARTH_SEARCH)
            return opened[0]

    def get(r) -> tuple[SclWindow | None, Path | None, str, str | None]:
        saved = False  # a window of this pass is on disk, usable or not
        for root in [pull_dir, *sorted(cache_roots, reverse=True)]:
            p = cache_file(root, r.site_id, r.product_uri)
            if p.exists():
                saved = True
                w = SclWindow.load(p)
                if centred(w.bounds, r.x, r.y):
                    return w, p, "cached", None
        for root in sorted(window_roots, reverse=True):
            p = sc.cache_file(root, r.site_id, r.product_uri)
            if p.exists():
                saved = True
                w = _from_window13(p)
                if (
                    w is not None
                    and centred(w.bounds, r.x, r.y)
                    and share(w.scl)["scl_nodata_share"] <= sc.MAX_NODATA_SHARE
                ):
                    return w, p, "window", None
        if offline:
            recorded = not saved and (r.site_id, r.product_uri) in no_l2a
            return None, None, NO_L2A if recorded else NOT_SAVED, None
        try:
            w = fetch(r.product_uri, r.x, r.y, catalogue())
        except NetworkForbidden:  # a guard is on: stop, do not list it as a pass that failed
            raise
        except Exception as exc:  # one pass failing must not stop the others; it is listed
            return None, None, ERROR, f"{type(exc).__name__}: {exc}"
        if w is None:
            return None, None, NO_L2A, None
        return w, w.save(cache_file(pull_dir, r.site_id, r.product_uri)), "new", None

    keep = ["overpass_id", "site_id", "day", "acquired_utc", "scene_id", "product_uri"]
    keep += ["platform", "baseline", "valid_frac"]
    rows, new = [], []
    with ThreadPoolExecutor(workers) as pool:
        got = pool.map(get, passes.itertuples())
        for r, (w, path, status, error) in zip(passes.itertuples(), got, strict=True):
            row = {k: getattr(r, k) for k in keep}
            row |= {"clear_scl": np.nan, "scl_nodata_share": np.nan, "scl_collection": None}
            row |= {"scl_item": None, "fetch": status, "error": error, "file": None}
            if w is not None:
                row |= share(w.scl)
                row |= {"scl_collection": w.source.get("collection")}
                row |= {"scl_item": w.source.get("item"), "file": str(path)}
            if status == "new":
                new.append(path)
            rows.append(row)
    return site_shares(pd.DataFrame(rows, columns=[*keep, *_ROW])), new


_ROW = ["clear_scl", "scl_nodata_share", "scl_collection", "scl_item", "fetch", "error", "file"]


def site_shares(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``site_source`` and ``valid_frac_site`` (NaN where there is no Sen2Cor share)."""
    df = df.copy()
    full = df["scl_nodata_share"] <= sc.MAX_NODATA_SHARE
    df["site_source"] = np.select(
        [df["fetch"] == ERROR, df["fetch"] == NO_L2A, df["fetch"] == NOT_SAVED, ~full],
        [ERROR, NO_L2A, NOT_SAVED, PARTIAL],
        default=SITE,
    )
    df["valid_frac_site"] = df["clear_scl"].where(df["site_source"] == SITE)
    return df


def passes_from_footprints(project) -> pd.DataFrame:
    """Every Sentinel-2 site-day the coverage step will build, with its scene and window centre.

    Built from the footprints and sites, not from ``overpasses.parquet``, because the coverage
    step reads this module's table to build that file. Like that step, it takes only the
    sites of the configured tiers (``overpasses.sentinel2_sites``).
    """
    import geopandas as gpd

    from methanewatch.coverage.overpasses import from_footprints, sentinel2_sites

    interim = project.resolve(project.paths.interim)
    fp_path = interim / "footprints" / "sentinel2.parquet"
    if not fp_path.exists():
        return pd.DataFrame()
    fp = gpd.read_parquet(fp_path)
    sites = sentinel2_sites(gpd.read_parquet(interim / "sites.parquet"), project.coverage)
    if sites.empty:
        return pd.DataFrame()
    ov = from_footprints(
        fp, sites, project.coverage, source="s2-scene", metric_crs=project.crs_metric
    )
    if ov.empty:
        return pd.DataFrame()
    return sc.pass_table(ov, fp, sites)


def recorded_no_l2a(pulls: list[Path]) -> frozenset[tuple[str, str]]:
    """Every (site, product) that a finished pull recorded as having no L2A match."""
    found = set()
    for p in pulls:
        path = p / NO_L2A_FILE
        if path.exists() and (p / "manifest.json").exists():
            found |= {(r["site_id"], r["product_uri"]) for r in json.loads(path.read_text())}
    return frozenset(found)


def pull(project, *, workers: int = 8, client=None, offline: bool = False) -> dict:
    """Sen2Cor's share for every Sentinel-2 site-day of the configured tiers, written to
    ``data/interim``.

    New SCL windows go to ``data/raw/s2scl/<pull_id>/`` with a manifest; a run that reads
    nothing new writes no pull. The table ``data/interim/s2_site_clear.parquet`` holds every
    pass, with ``valid_frac_site`` where Sen2Cor gives a share and the reason where it does
    not. Passes already cached take about a second in all, so every run covers every pass.

    A pass Earth Search has no L2A match for is listed in the pull's ``no_l2a.json`` the first
    time it gets that answer, so the answer is among the saved downloads.

    With ``offline`` only saved windows and recorded answers are used, ``data/raw`` is not
    written to, and the files read are checked against their manifests. If a pass has
    neither, ``WindowsNotSaved`` is raised and the table is left as it was.
    """
    from methanewatch import provenance

    interim = project.resolve(project.paths.interim)
    raw = project.resolve(project.paths.raw)
    passes = passes_from_footprints(project)
    if passes.empty:
        return {"passes": 0}

    root = raw / SOURCE
    prior = [p for p in root.glob(f"{SOURCE}-*") if p.is_dir()]
    window_roots = [p for p in (raw / "s2windows").glob("s2windows-*") if p.is_dir()]
    known = recorded_no_l2a(prior)
    if offline:
        df, _ = run(passes, prior, window_roots, root / "none", offline=True, no_l2a=known)
        lost = df[df["fetch"] == NOT_SAVED]
        if len(lost):
            examples = ", ".join(lost["overpass_id"].head(3))
            raise WindowsNotSaved(
                f"{len(lost)} of {len(df)} Sentinel-2 passes have no usable saved Sen2Cor "
                f"window under data/raw/{SOURCE} or data/raw/s2windows and no recorded "
                f"answer (for example {examples}); run `mw s2 site-clear` with network access"
            )
        answers = [
            p / NO_L2A_FILE
            for p in prior
            if (p / NO_L2A_FILE).exists() and (p / "manifest.json").exists()
        ]
        checked = provenance.verify_files([*(Path(f) for f in df["file"].dropna()), *answers])
        df.to_parquet(interim / TABLE)
        counts = df["site_source"].value_counts().to_dict()
        return {"passes": len(df), "files_checked": checked, **counts}

    params = {"window_m": sc.WINDOW_M, "score_px": sc.SCORE_PX, "n_passes": len(passes)}
    man = provenance.PullManifest.start(SOURCE, ENDPOINT, params | {"workers": workers})
    pull_dir = root / man.pull_id
    df, new = run(passes, prior, window_roots, pull_dir, workers=workers, client=client)
    none = df[df["fetch"] == NO_L2A]
    if not set(zip(none["site_id"], none["product_uri"], strict=True)) <= known:
        pull_dir.mkdir(parents=True, exist_ok=True)
        record = pull_dir / NO_L2A_FILE
        rows = none[["overpass_id", "site_id", "product_uri"]].to_dict("records")
        record.write_text(json.dumps(rows, indent=1))
        files = [*new, record]
    else:
        files = new
    if files:
        man.finish(pull_dir, files, len(new))
    df.to_parquet(interim / TABLE)
    counts = df["site_source"].value_counts().to_dict()
    pull_id = man.pull_id if files else None
    return {"passes": len(df), "new_windows": len(new), "pull_id": pull_id, **counts}


def refresh_step(project) -> dict:
    """``pull`` for ``mw refresh``. Passes Earth Search could not serve keep the tile figure;
    the step then fails, so the refresh is not reported as complete. Only passes over sites of
    the configured tiers are read, so only those can fail it."""
    counts = pull(project)
    if counts.get(ERROR):
        raise RuntimeError(
            f"{counts[ERROR]} of {counts['passes']} Sentinel-2 passes could not be read from "
            "Earth Search; they keep the tile figure until a later refresh"
        )
    return counts
