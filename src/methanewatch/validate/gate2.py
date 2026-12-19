"""Gate 2: does Sentinel-2 show a plume that Carbon Mapper also shows? (decision record 0048)

For every Carbon Mapper plume attributed to a landfill the check asks, in order:

1. Is there a Sentinel-2 scene of the landfill within a day of the plume?
2. Is that scene clear enough over the landfill (Sen2Cor's clear share, the rule the pass
   table uses)?
3. Is the plume at or above the rate Sentinel-2 is taken to see?
4. Does the plume test fire at the plume's origin, more strongly than it fires on control
   maps where no plume is expected?
5. For a plume found that way, does Sentinel-2's own rate interval overlap Carbon Mapper's?

The gate passes when one plume at or above the limit gets a yes to all five. If none does,
the plan's fallback applies: reproduce a published plume with a published rate, to show the
retrieval works, and record that no local match exists.

Per-plume rows stay in the git-ignored ``data/processed/validation/gate2``; the report holds
overall counts only (Carbon Mapper data is display-only, decision record 0017).
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import box, shape

from methanewatch import provenance
from methanewatch.config import (
    ProjectConfig,
    S2CrossCheck,
    S2Example,
    load_instruments,
    load_quantify,
    load_sentinel2,
)
from methanewatch.sentinel2 import column
from methanewatch.sentinel2 import crosscheck as cc
from methanewatch.sentinel2 import sitecloud as sc

SOURCE = "s2gate2"
ENDPOINT = (
    "earth-search sentinel-2-l1c (scenes) and L2A (SCL); gcp-public-data-sentinel-2 "
    "(L1C pixels); HRRR and GEOS-FP (10 m wind)"
)
ATTRIBUTED = ("inside", "buffer")
RATE_BINS = [0, 500, 1000, 2000, np.inf]
RATE_LABELS = ["under 500", "500 to 1,000", "1,000 to 2,000", "2,000 and over"]
NO_RATE = "no rate published"
HALF_M = sc.WINDOW_M / 2
N_REFERENCE_CANDIDATES = 4
CROP_ATTEMPTS = 3  # a window read over the network fails now and then
Z90 = 1.6449  # half-width of a 90% interval in standard deviations

# Why a plume was or was not tested
NO_SCENE = "no scene within the window"
NOT_CLEAR = "no clear scene"
NO_REFERENCE = "no no-plume reference scene"
NO_PIXELS = "pixels not read"
OUTSIDE = "origin outside the crop"
MASKED = "origin masked"
TESTED = "tested"


class MissingInputError(FileNotFoundError):
    """An input the check cannot run without. The command exits 2 and names it."""


# --- plumes and scenes ---------------------------------------------------------------------


def attributed_plumes(plumes: pd.DataFrame) -> pd.DataFrame:
    """Carbon Mapper plumes attributed to a landfill (inside its outline or its buffer)."""
    keep = plumes[plumes["attribution"].isin(ATTRIBUTED) & plumes["site_id"].notna()].copy()
    keep["acquired_utc"] = pd.to_datetime(keep["acquired_utc"], utc=True)
    cols = ["plume_id", "site_id", "instrument", "acquired_utc", "origin_lon", "origin_lat"]
    return keep[[*cols, "q_kg_hr", "q_sigma_kg_hr"]].reset_index(drop=True)


def site_windows(sites: gpd.GeoDataFrame) -> pd.DataFrame:
    """Each site's crop centre (EPSG:32610 and lon/lat) and its 6 km window in lon/lat."""
    centres = sc.site_centres(sites)
    to_ll = Transformer.from_crs(sc.METRIC_CRS, 4326, always_xy=True)
    lon, lat = to_ll.transform(centres["x"].to_numpy(), centres["y"].to_numpy())
    wins = gpd.GeoSeries(
        [box(x - HALF_M, y - HALF_M, x + HALF_M, y + HALF_M) for x, y in
         zip(centres["x"], centres["y"], strict=True)],
        crs=sc.METRIC_CRS,
    ).to_crs(4326)  # fmt: skip
    return centres.assign(lon=lon, lat=lat, window=wins.to_numpy())


def scene_rows(items: list[dict], site_id: str, window) -> list[dict]:
    """Catalogue items as scene rows for one site; ``covers`` says the scene holds the
    site's whole window."""
    rows = []
    for it in items:
        p = it["properties"]
        uri = p.get("s2:product_uri")
        if not uri:
            continue
        rows.append(
            {
                "site_id": site_id,
                "scene_id": it["id"],
                "product_uri": uri,
                "acquired_utc": p["datetime"],
                "platform": p.get("platform") or cc.platform_of(uri),
                "relative_orbit": cc.relative_orbit(uri),
                "tile_cloud_pct": p.get("eo:cloud_cover"),
                "covers": bool(shape(it["geometry"]).contains(window)),
            }
        )
    return rows


def search_scenes(windows: pd.DataFrame, start: str, end: str, client=None) -> pd.DataFrame:
    """Every L1C scene over each site's centre between two dates, from Earth Search."""
    from pystac_client import Client

    from methanewatch.sentinel2.search import COLLECTION, EARTH_SEARCH, PAGE_SIZE

    client = client or Client.open(EARTH_SEARCH)
    rows = []
    for w in windows.itertuples():
        search = client.search(
            collections=[COLLECTION],
            intersects={"type": "Point", "coordinates": [w.lon, w.lat]},
            datetime=f"{start}/{end}",
            limit=PAGE_SIZE,
        )
        rows += scene_rows([it.to_dict() for it in search.items()], w.site_id, w.window)
    return scene_table(pd.DataFrame(rows))


def scene_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per site and pass: where a pass has several products (two tiles, or a later
    reprocessing), the first by name that holds the site's whole window."""
    if df.empty:
        return df
    df = df.copy()
    df["acquired_utc"] = pd.to_datetime(df["acquired_utc"], utc=True, format="ISO8601")
    df["day"] = df["acquired_utc"].dt.floor("D")
    df = df[df["covers"]].sort_values(["site_id", "day", "platform", "scene_id"])
    return df.drop_duplicates(["site_id", "day", "platform"]).reset_index(drop=True)


def match(plumes: pd.DataFrame, scenes: pd.DataFrame, max_days: int) -> pd.DataFrame:
    """Every (plume, scene) pair at one site whose UTC dates are at most ``max_days`` apart."""
    p = plumes.assign(plume_day=plumes["acquired_utc"].dt.floor("D"))
    cols = ["site_id", "scene_id", "product_uri", "acquired_utc", "day", "platform"]
    m = p.merge(scenes[cols], on="site_id", suffixes=("", "_s2"))
    m["day_gap"] = (m["day"] - m["plume_day"]).dt.days
    m["hours_apart"] = (m["acquired_utc_s2"] - m["acquired_utc"]).abs() / pd.Timedelta(hours=1)
    return m[m["day_gap"].abs() <= max_days].reset_index(drop=True)


def pick_scene(pairs: pd.DataFrame, clear: pd.Series, min_clear: float) -> pd.DataFrame:
    """For each plume, the clear scene closest in time; ``clear`` is the Sen2Cor clear share
    by (site_id, product_uri). Plumes with no clear scene are left out."""
    key = pd.MultiIndex.from_frame(pairs[["site_id", "product_uri"]])
    share = clear.reindex(key).to_numpy()
    ok = pairs.assign(clear_share=share)
    ok = ok[ok["clear_share"] >= min_clear]
    ok = ok.assign(abs_gap=ok["day_gap"].abs()).sort_values(["plume_id", "abs_gap", "hours_apart"])
    return ok.drop_duplicates("plume_id").drop(columns="abs_gap").reset_index(drop=True)


def reference_candidates(
    target: pd.Series, scenes: pd.DataFrame, plume_days: pd.Series, cfg: S2CrossCheck
) -> pd.DataFrame:
    """Earlier scenes that could serve as the no-plume reference of ``target``, newest first.

    Same site, same satellite and same orbit track (so the same view of the ground); within
    ``reference_max_age_days``; tile cloud at most ``reference_max_tile_cloud_pct``; and no
    known plume at the site within ``quiet_days``. ``plume_days`` are the UTC days of every
    plume at the site.
    """
    s = scenes[
        (scenes["site_id"] == target["site_id"])
        & (scenes["platform"] == target["platform"])
        & (scenes["relative_orbit"] == target["relative_orbit"])
        & (scenes["day"] < target["day"])
        & (scenes["day"] >= target["day"] - pd.Timedelta(days=cfg.reference_max_age_days))
        & (scenes["tile_cloud_pct"].fillna(100) <= cfg.reference_max_tile_cloud_pct)
    ]
    if len(plume_days) and len(s):
        days = _naive(plume_days)
        gap = np.abs(_naive(s["day"])[:, None] - days[None, :]).min(axis=1)
        s = s[gap > np.timedelta64(cfg.quiet_days, "D")]
    return s.sort_values("day", ascending=False).head(N_REFERENCE_CANDIDATES)


def _naive(days: pd.Series) -> np.ndarray:
    """UTC days as plain numpy dates."""
    return pd.to_datetime(days, utc=True).dt.tz_localize(None).to_numpy()


# --- downloads, each kept under a pull folder ----------------------------------------------


@dataclass
class Store:
    """Where downloads are kept: earlier pulls are read, new files go to ``pull_dir``."""

    root: Path  # data/raw/s2gate2
    pull_dir: Path
    offline: bool = False
    new: list[Path] = field(default_factory=list)

    def roots(self) -> list[Path]:
        prior = sorted((p for p in self.root.glob(f"{SOURCE}-*") if p.is_dir()), reverse=True)
        return [self.pull_dir, *[p for p in prior if p != self.pull_dir]]

    def find(self, *parts: str) -> Path | None:
        for r in self.roots():
            p = r.joinpath(*parts)
            if p.exists():
                return p
        return None

    def crop(self, key: str, product_uri: str, lon: float, lat: float) -> Path | None:
        """The cached crop, else a new one from the mirror; None when it cannot be had."""
        rel = cc.crop_file(Path("crops"), key, product_uri)
        hit = self.find(*rel.parts)
        if hit or self.offline:
            return hit
        out = self.pull_dir / rel
        for attempt in range(CROP_ATTEMPTS):
            try:
                cc.fetch_crop(product_uri, lon, lat, HALF_M, out)
            except Exception as exc:  # one scene failing must not stop the others; it is counted
                out.unlink(missing_ok=True)
                if attempt == CROP_ATTEMPTS - 1:
                    print(f"  could not read {product_uri}: {type(exc).__name__}: {exc}")
                    return None
            else:
                break
        self.new.append(out)
        return out


def clear_shares(passes: pd.DataFrame, store: Store, raw: Path, workers: int) -> pd.Series:
    """Sen2Cor's clear share over the site for each (site_id, product_uri) of ``passes``.

    Uses the windows already saved by ``mw s2 site-clear`` and by earlier runs of this
    check; reads the rest from Earth Search unless offline. NaN where there is no share.
    """
    from methanewatch.sentinel2 import siteclear

    if passes.empty:
        return pd.Series(dtype=float)
    p = passes.drop_duplicates(["site_id", "product_uri"]).copy()
    p["overpass_id"] = p["site_id"] + ":" + p["product_uri"]
    p["day"] = p["acquired_utc"].dt.strftime("%Y-%m-%d")
    p["baseline"] = p["product_uri"].str.extract(r"_(N\d{4})_", expand=False)
    p["valid_frac"] = np.nan
    roots = [r / "scl" for r in store.roots()[1:]]
    roots += [d for d in (raw / siteclear.SOURCE).glob(f"{siteclear.SOURCE}-*") if d.is_dir()]
    windows = [d for d in (raw / "s2windows").glob("s2windows-*") if d.is_dir()]
    pull = store.pull_dir / "scl"
    if store.offline:
        cached = [
            any(siteclear.cache_file(r, s, u).exists() for r in [pull, *roots])
            or any(sc.cache_file(r, s, u).exists() for r in windows)
            for s, u in zip(p["site_id"], p["product_uri"], strict=True)
        ]
        p = p[cached]
        if p.empty:
            return pd.Series(dtype=float)
    df, new = siteclear.run(p, roots, windows, pull, workers=workers)
    store.new += new
    return df.set_index(["site_id", "product_uri"])["valid_frac_site"]


def wind_speed(product: str, lon: float, lat: float, when: pd.Timestamp, store: Store) -> float:
    """10 m wind speed (m/s) from ``hrrr`` or ``geos-fp``; raises when it cannot be had."""
    if product == "geos-fp":
        from methanewatch.wind.geosfp import GeosFpProvider, indices

        it, iy, ix = indices(lon, lat, when)
        from methanewatch.wind.geosfp import START

        name = f"geosfp_{iy}_{ix}_{START + pd.Timedelta(hours=it):%Y%m%dT%H}.json"
        hit = store.find("wind", name)
        if hit is None and store.offline:
            raise FileNotFoundError(f"no cached GEOS-FP wind for {when}")
        cache = hit.parent if hit else store.pull_dir / "wind"
        speed = GeosFpProvider(cache).get(lon, lat, when).speed
        if hit is None:
            store.new.append(cache / name)
        return speed
    if product == "hrrr":
        if store.offline:
            raise FileNotFoundError("HRRR wind is not read offline")
        from methanewatch.wind.hrrr import HrrrProvider

        cache = store.pull_dir / "wind" / "hrrr"
        before = set(cache.rglob("*")) if cache.exists() else set()
        speed = HrrrProvider(cache).get(lon, lat, when).speed
        store.new += [p for p in cache.rglob("*") if p.is_file() and p not in before]
        return speed
    raise ValueError(f"unknown wind product {product}")


# --- the test on one target scene ----------------------------------------------------------


@dataclass
class PlumeScore:
    status: str
    score: float = np.nan
    pixels: int = 0
    controls: tuple[float, ...] = ()


def score_plumes(
    target: cc.Crop,
    reference: cc.Crop,
    second: cc.Crop | None,
    origins: list[tuple[float, float]],
    cfg: S2CrossCheck,
) -> tuple[list[PlumeScore], cc.PairMaps]:
    """The plume test at each origin (x, y in the crop's CRS) of one target scene.

    Controls for each origin: the plume-day map with its sign turned, and, when there is a
    second reference, the no-plume pair (reference against second reference) both ways up.
    """
    maps = cc.pair_maps(target, reference)
    quiet = cc.pair_maps(reference, second) if second is not None else None
    out = []
    for x, y in origins:
        if not cc.inside_window(maps.absorption, x, y, cfg.match_radius_m):
            out.append(PlumeScore(OUTSIDE))
            continue
        near = cc.disc(maps.absorption, x, y, cfg.match_radius_m)
        if cc.valid_share(maps.valid, near) < cc.MIN_VALID_AT_ORIGIN:
            out.append(PlumeScore(MASKED))
            continue
        score, pixels = cc.origin_score(maps.absorption.values, near)
        controls = [cc.origin_score(-maps.absorption.values, near)[0]]
        if quiet is not None and cc.valid_share(quiet.valid, near) >= cc.MIN_VALID_AT_ORIGIN:
            controls.append(cc.origin_score(quiet.absorption.values, near)[0])
            controls.append(cc.origin_score(-quiet.absorption.values, near)[0])
        out.append(PlumeScore(TESTED, score, pixels, tuple(controls)))
    return out, maps


def threshold(controls: np.ndarray, quantile: float) -> float:
    """The score a plume must beat: the given quantile of the control scores."""
    return float(np.quantile(controls, quantile)) if len(controls) else float("inf")


def intervals_overlap(lo_a: float, hi_a: float, lo_b: float, hi_b: float) -> bool:
    return bool(lo_a <= hi_b and lo_b <= hi_a)


def carbon_mapper_interval(q: float, sigma: float) -> tuple[float, float]:
    """Carbon Mapper's 90% interval from its rate and 1-sigma error; the rate alone if it
    publishes no error."""
    if not np.isfinite(sigma):
        return q, q
    return max(q - Z90 * sigma, 0.0), q + Z90 * sigma


# --- the published example (the plan's fallback) -------------------------------------------


@dataclass
class ExampleResult:
    done: bool
    reason: str
    detected: bool = False
    repeat_detected: bool = False
    quiet_pair_fired: bool = False
    score: float = np.nan
    score_repeat: float = np.nan
    largest_control: float = np.nan
    precision_mol_m2: float = np.nan
    wind_ms: float = np.nan
    rate_t_hr: float = np.nan
    rate_lo_t_hr: float = np.nan
    rate_hi_t_hr: float = np.nan
    rate_repeat_t_hr: float = np.nan
    rate_repeat_lo_t_hr: float = np.nan
    rate_repeat_hi_t_hr: float = np.nan
    overlaps_published: bool = False


def example_from_crops(
    ex: S2Example, cfg: S2CrossCheck, target: cc.Crop, ref: cc.Crop, ref2: cc.Crop, u10_ms: float
) -> ExampleResult:
    """Reproduce the published plume from its three crops and the wind at the pass.

    Done means: the test fires at the published source against both no-plume days, more
    strongly than on any control (each map with its sign turned, and the pair of no-plume
    days both ways up); and the rate's 90% interval overlaps the published rate plus or
    minus its published error.
    """
    x, y = Transformer.from_crs(4326, target.crs, always_xy=True).transform(ex.lon, ex.lat)
    fwd, rep, quiet = cc.pair_maps(target, ref), cc.pair_maps(target, ref2), cc.pair_maps(ref, ref2)
    near = cc.disc(fwd.absorption, x, y, cfg.match_radius_m)
    score = cc.origin_score(fwd.absorption.values, near)[0]
    score_rep = cc.origin_score(rep.absorption.values, near)[0]
    controls = [
        cc.origin_score(-fwd.absorption.values, near)[0],
        cc.origin_score(-rep.absorption.values, near)[0],
        cc.origin_score(quiet.absorption.values, near)[0],
        cc.origin_score(-quiet.absorption.values, near)[0],
    ]
    top = max(controls)
    res = ExampleResult(
        done=False,
        reason="",
        detected=score > top and score > 0,
        repeat_detected=score_rep > top and score_rep > 0,
        quiet_pair_fired=max(controls[2:]) >= min(score, score_rep),
        score=score,
        score_repeat=score_rep,
        largest_control=top,
        wind_ms=u10_ms,
    )
    lo_pub = (ex.published_rate_t_hr - ex.published_rate_sigma_t_hr) * 1000
    hi_pub = (ex.published_rate_t_hr + ex.published_rate_sigma_t_hr) * 1000
    rates = []
    for maps in (fwd, rep):
        mask = cc.paper_mask(maps.column, x, y, cfg)
        r = cc.rate(maps.column, mask, maps.valid, u10_ms, rng=np.random.default_rng(0))
        rates.append((maps, mask, r))
    res.precision_mol_m2 = cc.scene_precision(fwd.column, rates[0][1], x, y, cfg)
    if rates[0][2] is not None:
        r = rates[0][2].rate
        res.rate_t_hr, res.rate_lo_t_hr, res.rate_hi_t_hr = (
            r.median_kg_hr / 1000,
            r.lo_kg_hr / 1000,
            r.hi_kg_hr / 1000,
        )
        res.overlaps_published = intervals_overlap(r.lo_kg_hr, r.hi_kg_hr, lo_pub, hi_pub)
    if rates[1][2] is not None:
        r = rates[1][2].rate
        res.rate_repeat_t_hr, res.rate_repeat_lo_t_hr, res.rate_repeat_hi_t_hr = (
            r.median_kg_hr / 1000,
            r.lo_kg_hr / 1000,
            r.hi_kg_hr / 1000,
        )
    if not (res.detected and res.repeat_detected):
        res.reason = "the plume test did not stand out at the published source"
    elif not res.overlaps_published:
        res.reason = "the rate interval does not overlap the published rate"
    else:
        res.done, res.reason = True, "reproduced"
    return res


def run_example(store: Store) -> ExampleResult:
    """The plan's fallback on the published example in ``config/sentinel2.yaml``."""
    s2 = load_sentinel2()
    ex, cfg = s2.example, s2.crosscheck
    if ex is None:
        return ExampleResult(False, "not done: no published example is configured")
    uris = [ex.target, ex.reference, ex.second_reference]
    with ThreadPoolExecutor(3) as pool:
        paths = list(pool.map(lambda u: store.crop("example", u, ex.lon, ex.lat), uris))
    if any(p is None for p in paths):
        return ExampleResult(False, "not done: the example's pixels could not be read")
    target, ref, ref2 = (cc.load_crop(p) for p in paths)
    try:
        u10 = wind_speed(ex.wind_product, ex.lon, ex.lat, target.acquired_utc, store)
    except Exception as exc:
        return ExampleResult(False, f"not done: no wind for the example ({type(exc).__name__})")
    return example_from_crops(ex, cfg, target, ref, ref2, u10)


# --- the whole check -----------------------------------------------------------------------


@dataclass
class Gate2Result:
    status: str  # pass, fallback or fail
    counts: dict
    by_rate: pd.DataFrame
    example: ExampleResult | None
    plumes: pd.DataFrame  # per-plume rows; never committed

    @property
    def passed(self) -> bool:
        return self.status in ("pass", "fallback")


def rate_bin(q: pd.Series) -> pd.Series:
    b = pd.cut(q, RATE_BINS, labels=RATE_LABELS, right=False).astype(object)
    return b.where(q.notna(), NO_RATE)


def summarize(plumes: pd.DataFrame, limit: float) -> tuple[dict, pd.DataFrame]:
    """Overall counts, and the same counts by Carbon Mapper rate bin."""
    p = plumes.assign(bin=rate_bin(plumes["q_kg_hr"]))
    above = p["q_kg_hr"] >= limit
    counts = {
        "plumes": len(p),
        "landfills": int(p["site_id"].nunique()),
        "with_scene": int(p["has_scene"].sum()),
        "same_day_scene": int(p["same_day"].sum()),
        "with_clear_scene": int(p["has_clear_scene"].sum()),
        "tested": int((p["status"] == TESTED).sum()),
        "above_limit": int(above.sum()),
        "above_limit_with_scene": int((above & p["has_scene"]).sum()),
        "above_limit_with_clear_scene": int((above & p["has_clear_scene"]).sum()),
        "above_limit_tested": int((above & (p["status"] == TESTED)).sum()),
        "recovered": int(p["recovered"].sum()),
        "recovered_above_limit": int((above & p["recovered"]).sum()),
        "recovered_with_rate": int(p["s2_rate_kg_hr"].notna().sum()),
        "intervals_overlap": int(p["intervals_overlap"].sum()),
        "above_limit_intervals_overlap": int((above & p["intervals_overlap"]).sum()),
        "untested": {
            k: int(v) for k, v in p.loc[p["status"] != TESTED, "status"].value_counts().items()
        },
    }
    rows = []
    for label in [*RATE_LABELS, NO_RATE]:
        g = p[p["bin"] == label]
        rows.append(
            {
                "Carbon Mapper rate, kg/hr": label,
                "plumes": len(g),
                "scene within a day": int(g["has_scene"].sum()),
                "clear scene": int(g["has_clear_scene"].sum()),
                "tested": int((g["status"] == TESTED).sum()),
                "recovered": int(g["recovered"].sum()),
            }
        )
    return counts, pd.DataFrame(rows)


def expected_detections(plumes: pd.DataFrame) -> float | None:
    """How many of the tested plumes with a rate the configured Sentinel-2 detection curve
    expects to be seen (``config/instruments.yaml``, unconfirmed)."""
    from methanewatch.model.pod import pod

    inst = load_instruments().instruments.get("sentinel2")
    q = plumes.loc[(plumes["status"] == TESTED) & plumes["q_kg_hr"].notna(), "q_kg_hr"]
    if inst is None or q.empty:
        return None
    return float(np.sum(pod(q.to_numpy(), inst.pod.q50_kg_hr, inst.pod.w)))


def run_local(project: ProjectConfig, store: Store, *, workers: int = 4) -> pd.DataFrame:
    """Steps 1 to 5 for every attributed Carbon Mapper plume; one row per plume."""
    s2 = load_sentinel2()
    cfg = s2.crosscheck
    interim = project.resolve(project.paths.interim)
    raw = project.resolve(project.paths.raw)
    needed = [interim / "plumes_attributed.parquet", interim / "sites.parquet"]
    missing = [str(p) for p in needed if not p.exists()]
    if missing:
        raise MissingInputError(f"run `mw coverage build` first; missing {missing}")
    all_plumes = pd.read_parquet(needed[0])
    plumes = attributed_plumes(all_plumes)
    sites = gpd.read_parquet(needed[1])
    windows = site_windows(sites[sites["site_id"].isin(plumes["site_id"].unique())])
    win = windows.set_index("site_id")

    # 1. scenes within a day
    start = plumes["acquired_utc"].min() - pd.Timedelta(days=cfg.reference_max_age_days + 30)
    end = plumes["acquired_utc"].max() + pd.Timedelta(days=cfg.max_days + 1)
    span = {"start": f"{start:%Y-%m-%d}", "end": f"{end:%Y-%m-%d}"}
    cached = store.find("scenes.parquet")
    meta = store.find("scenes.json")
    scenes = None
    if cached is not None and meta is not None:
        had = json.loads(meta.read_text())
        if (
            had["start"] <= span["start"]
            and had["end"] >= span["end"]
            and set(had["sites"]) >= set(windows["site_id"])
        ):
            scenes = pd.read_parquet(cached)
    if scenes is None:
        if store.offline:
            raise MissingInputError(
                "no saved Sentinel-2 scene list covers these plumes; run `mw validate gate2` "
                "once without --offline"
            )
        print(f"searching Earth Search for scenes over {len(windows)} landfills")
        scenes = search_scenes(windows, span["start"], span["end"])
        store.pull_dir.mkdir(parents=True, exist_ok=True)
        scenes.to_parquet(store.pull_dir / "scenes.parquet")
        (store.pull_dir / "scenes.json").write_text(
            json.dumps(span | {"sites": sorted(windows["site_id"])})
        )
        store.new += [store.pull_dir / "scenes.parquet", store.pull_dir / "scenes.json"]
    pairs = match(plumes, scenes, cfg.max_days)

    # 2. clear enough over the landfill
    passes = pairs.drop_duplicates(["site_id", "product_uri"])[
        ["site_id", "scene_id", "product_uri", "platform"]
    ].assign(
        acquired_utc=lambda d: d["product_uri"].map(cc.sensing_time),
        x=lambda d: d["site_id"].map(win["x"]),
        y=lambda d: d["site_id"].map(win["y"]),
    )
    print(f"reading Sen2Cor's clear share for {len(passes)} site-scenes")
    clear = clear_shares(passes, store, raw, workers)
    chosen = pick_scene(pairs, clear, project.coverage.min_valid_frac)

    out = plumes.copy()
    out["has_scene"] = out["plume_id"].isin(pairs["plume_id"])
    out["same_day"] = out["plume_id"].isin(pairs.loc[pairs["day_gap"] == 0, "plume_id"])
    out["has_clear_scene"] = out["plume_id"].isin(chosen["plume_id"])
    keep = ["plume_id", "product_uri", "platform", "day", "day_gap", "hours_apart", "clear_share"]
    out = out.merge(
        chosen[keep].rename(columns={"platform": "s2_platform", "day": "s2_day"}),
        on="plume_id",
        how="left",
    )
    out["status"] = np.where(out["has_clear_scene"], NO_REFERENCE, NOT_CLEAR)
    out.loc[~out["has_scene"], "status"] = NO_SCENE
    for col in ("score", "largest_control", "s2_rate_kg_hr", "s2_lo_kg_hr", "s2_hi_kg_hr"):
        out[col] = np.nan
    out["u10_ms"] = np.nan
    out["recovered"] = False
    out["intervals_overlap"] = False
    out["reference_uri"] = None
    out["controls"] = None

    # 4. the plume test, one target scene at a time
    site_days = all_plumes[all_plumes["site_id"].notna()].assign(
        day=lambda d: pd.to_datetime(d["acquired_utc"], utc=True).dt.floor("D")
    )
    targets = chosen.drop_duplicates(["site_id", "product_uri"])
    scene_key = scenes.set_index(["site_id", "product_uri"])
    plans = []
    for t in targets.itertuples():
        row = scene_key.loc[(t.site_id, t.product_uri)]
        target = pd.Series({"site_id": t.site_id, **row.to_dict()})
        days = site_days.loc[site_days["site_id"] == t.site_id, "day"].drop_duplicates()
        plans.append((t.site_id, t.product_uri, reference_candidates(target, scenes, days, cfg)))
    cands = pd.concat([c for _, _, c in plans]) if plans else pd.DataFrame()
    ref_clear = pd.Series(dtype=float)
    if len(cands):
        ref_passes = cands.drop_duplicates(["site_id", "product_uri"])[
            ["site_id", "scene_id", "product_uri", "platform"]
        ].assign(
            acquired_utc=lambda d: d["product_uri"].map(cc.sensing_time),
            x=lambda d: d["site_id"].map(win["x"]),
            y=lambda d: d["site_id"].map(win["y"]),
        )
        print(f"reading Sen2Cor's clear share for {len(ref_passes)} candidate reference scenes")
        ref_clear = clear_shares(ref_passes, store, raw, workers)
    jobs = []
    for site_id, uri, c in plans:
        ok = [
            u
            for u in c["product_uri"]
            if ref_clear.get((site_id, u), np.nan) >= cfg.reference_min_clear
        ]
        jobs.append((site_id, uri, ok[:2]))
    wanted = sorted({(s, u) for s, uri, refs in jobs if refs for u in [uri, *refs]})
    print(f"reading pixels for {len(wanted)} site-scenes ({len(jobs)} target scenes)")
    with ThreadPoolExecutor(workers) as pool:
        got = pool.map(lambda k: store.crop(k[0], k[1], win.loc[k[0], "lon"], win.loc[k[0], "lat"]),
                       wanted)  # fmt: skip
        crop_path = dict(zip(wanted, got, strict=True))

    to_xy = Transformer.from_crs(4326, sc.METRIC_CRS, always_xy=True)
    kept_maps = {}
    for site_id, uri, refs in jobs:
        rows = out.index[(out["site_id"] == site_id) & (out["product_uri"] == uri)]
        if not refs:
            continue
        paths = [crop_path.get((site_id, u)) for u in [uri, *refs]]
        if paths[0] is None or paths[1] is None:
            out.loc[rows, "status"] = NO_PIXELS
            continue
        target, ref = cc.load_crop(paths[0]), cc.load_crop(paths[1])
        second = cc.load_crop(paths[2]) if len(paths) > 2 and paths[2] is not None else None
        xs, ys = to_xy.transform(
            out.loc[rows, "origin_lon"].to_numpy(), out.loc[rows, "origin_lat"].to_numpy()
        )
        try:
            scores, maps = score_plumes(target, ref, second, list(zip(xs, ys, strict=True)), cfg)
        except ValueError as exc:
            print(f"  {site_id} {uri}: {exc}")
            out.loc[rows, "status"] = NO_PIXELS
            continue
        kept_maps[(site_id, uri)] = (maps, target)
        out.loc[rows, "reference_uri"] = refs[0]
        for i, s in zip(rows, scores, strict=True):
            out.loc[i, "status"] = s.status
            out.loc[i, "score"] = s.score
            out.loc[i, "controls"] = json.dumps(list(s.controls))
            out.loc[i, "largest_control"] = max(s.controls) if s.controls else np.nan

    tested = out["status"] == TESTED
    pool_scores = np.array(
        [v for c in out.loc[tested, "controls"] for v in json.loads(c)], dtype=float
    )
    cut = threshold(pool_scores, cfg.null_quantile)
    out["threshold"] = cut
    above_bar = tested & (out["score"] > cut) & (out["score"] > 0)
    out["recovered"] = above_bar & (out["score"] > out["largest_control"])
    out.attrs = {
        "n_controls": len(pool_scores),
        "controls_fired": int((pool_scores > 0).sum()),
        "threshold": cut,
        "plume_day_fired": int((out.loc[tested, "score"] > 0).sum()),
        "above_pooled_bar": int(above_bar.sum()),
    }

    # 5. rate of each recovered plume, where the satellite has a published conversion
    quant = load_quantify()
    gaps = []
    for i in out.index[out["recovered"]]:
        site_id, uri = out.loc[i, "site_id"], out.loc[i, "product_uri"]
        maps, target = kept_maps[(site_id, uri)]
        if maps.column is None:
            continue
        x, y = to_xy.transform(out.loc[i, "origin_lon"], out.loc[i, "origin_lat"])
        mask = cc.paper_mask(maps.column, x, y, cfg)
        when = scene_key.loc[(site_id, uri), "acquired_utc"]
        try:
            u10 = wind_speed("hrrr", win.loc[site_id, "lon"], win.loc[site_id, "lat"], when, store)
        except Exception as exc:
            print(f"  no wind for {site_id} {when}: {type(exc).__name__}: {exc}")
            continue
        r = cc.rate(maps.column, mask, maps.valid, u10, cfg=quant, rng=np.random.default_rng(0))
        if r is None:
            continue
        out.loc[i, "u10_ms"] = u10
        out.loc[i, "s2_rate_kg_hr"] = r.rate.median_kg_hr
        out.loc[i, "s2_lo_kg_hr"] = r.rate.lo_kg_hr
        out.loc[i, "s2_hi_kg_hr"] = r.rate.hi_kg_hr
        q = out.loc[i, "q_kg_hr"]
        if np.isfinite(q):
            lo, hi = carbon_mapper_interval(q, out.loc[i, "q_sigma_kg_hr"])
            out.loc[i, "intervals_overlap"] = intervals_overlap(
                r.rate.lo_kg_hr, r.rate.hi_kg_hr, lo, hi
            )
            if hi > 0:
                gaps.append(r.rate.lo_kg_hr / hi)
    # How far Sentinel-2's interval starts above the top of Carbon Mapper's, at the least
    out.attrs["smallest_rate_gap"] = min(gaps) if gaps else None
    return out


def run(
    project: ProjectConfig,
    out_root: Path,
    *,
    offline: bool = False,
    workers: int = 4,
    skip_example: bool = False,
) -> Gate2Result:
    """Run Gate 2 and write its report. Raises ``MissingInputError`` when an input is absent."""
    s2 = load_sentinel2()
    if s2.crosscheck is None or s2.column is None:
        raise MissingInputError(
            "config/sentinel2.yaml needs its `crosscheck` and `column` sections for Gate 2"
        )
    raw = project.resolve(project.paths.raw)
    man = provenance.PullManifest.start(SOURCE, ENDPOINT, {"offline": offline})
    store = Store(root=raw / SOURCE, pull_dir=raw / SOURCE / man.pull_id, offline=offline)
    plumes = run_local(project, store, workers=workers)
    limit = float(s2.crosscheck.limit_kg_hr.value)
    counts, by_rate = summarize(plumes, limit)
    counts |= plumes.attrs
    counts["expected_under_curve"] = expected_detections(plumes)
    counts["platforms_tested"] = {
        k: int(v)
        for k, v in plumes.loc[plumes["status"] == TESTED, "s2_platform"].value_counts().items()
    }
    counts["tested_without_conversion"] = int(
        (
            (plumes["status"] == TESTED)
            & ~plumes["s2_platform"].fillna("").map(column.has_conversion)
        ).sum()
    )
    direct = counts["above_limit_intervals_overlap"] > 0
    example = None
    if not direct and not skip_example:
        print("no local plume reproduced; trying the published example")
        example = run_example(store)
    status = "pass" if direct else "fallback" if example is not None and example.done else "fail"
    if store.new:
        man.finish(store.pull_dir, [p for p in store.new if p.exists()], len(store.new))

    report_id = provenance.new_id("gate2")
    processed = project.resolve(project.paths.processed) / "validation" / "gate2" / report_id
    processed.mkdir(parents=True, exist_ok=True)
    plumes.attrs = {}
    plumes.to_parquet(processed / "plumes.parquet")
    result = Gate2Result(status, counts, by_rate, example, plumes)
    path = write_report(result, out_root, report_id, limit, pull_id=man.pull_id if store.new
                        else None, offline=offline)  # fmt: skip
    print(f"{status.upper()}; wrote {path}; per-plume rows in {processed}")
    return result


# --- report --------------------------------------------------------------------------------


def _headline(r: Gate2Result) -> str:
    c = r.counts
    if r.status == "pass":
        return (
            "**Result: PASS**. Sentinel-2 shows a plume that Carbon Mapper also shows, and the "
            "two rate intervals overlap."
        )
    none = (
        f"No local plume was reproduced: of {c['plumes']:,} Carbon Mapper plumes, "
        f"{c['above_limit_with_clear_scene']} were both large enough and had a clear "
        f"Sentinel-2 scene within a day; the plume test recovered "
        f"{c['recovered_above_limit']} of them, and none with a rate that agrees."
    )
    if r.status == "fallback":
        return (
            "**Result: FALLBACK**. " + none + " Under the plan's fallback, the retrieval "
            "reproduced a published plume with a rate inside the published range, so the "
            "method works where a plume is large enough."
        )
    why = r.example.reason if r.example is not None else "the published example was not run"
    return "**Result: FAIL**. " + none + f" The plan's fallback was not met: {why}."


def _example_lines(ex: S2Example, e: ExampleResult) -> list[str]:
    lines = ["## The published example (the plan's fallback)", ""]
    lines.append(
        f"The plan's fallback is to reproduce a published plume. The example is the one in "
        f"Varon et al. 2021 (doi:10.5194/amt-14-2771-2021, Sect. 3.4 and Fig. 2): {ex.name}, "
        f"seen by Sentinel-2A on 20 November 2019, with a published rate of "
        f"{ex.published_rate_t_hr:g} ± {ex.published_rate_sigma_t_hr:g} t/hr and a "
        f"single-pixel precision of {ex.published_precision_mol_m2:g} mol/m². The paper also "
        "names two Sentinel-2A days with no plume, before the emissions began and after they "
        "ceased; the first is the reference here and the second repeats the test."
    )
    lines.append("")
    if np.isnan(e.score):
        lines.append(f"**Not done.** {e.reason[0].upper()}{e.reason[1:]}.")
        return lines
    rows = [
        ("plume test at the published source, first reference", f"{e.score:,.0f}"),
        ("plume test at the published source, second reference", f"{e.score_repeat:,.0f}"),
        ("largest score on any control map", f"{e.largest_control:,.0f}"),
        ("single-pixel precision, mol/m²",
         f"{e.precision_mol_m2:.2f} (published {ex.published_precision_mol_m2:g})"),
        ("10 m wind at the pass, m/s", f"{e.wind_ms:.2f}"),
        ("rate, first reference, t/hr",
         f"{e.rate_t_hr:.1f} (90% interval {e.rate_lo_t_hr:.1f} to {e.rate_hi_t_hr:.1f})"),
        ("rate, second reference, t/hr",
         f"{e.rate_repeat_t_hr:.1f} (90% interval {e.rate_repeat_lo_t_hr:.1f} to "
         f"{e.rate_repeat_hi_t_hr:.1f})"),
        ("published rate, t/hr",
         f"{ex.published_rate_t_hr:g} ± {ex.published_rate_sigma_t_hr:g}"),
    ]  # fmt: skip
    lines.append(pd.DataFrame(rows, columns=["figure", "value"]).to_markdown(index=False))
    lines.append("")
    verdict = "**Reproduced.**" if e.done else f"**Not reproduced:** {e.reason}."
    lines.append(
        f"{verdict} The control maps are each map with its sign turned and the pair of "
        "no-plume days both ways up; a plume counts only when it scores above all of them. "
        "The rate uses the paper's own wind product (GEOS-FP), its plume mask and its wind "
        "calibration."
    )
    return lines


def write_report(
    r: Gate2Result,
    out_root: Path,
    report_id: str,
    limit: float,
    *,
    pull_id: str | None = None,
    offline: bool = False,
) -> Path:
    s2 = load_sentinel2()
    cfg = s2.crosscheck
    c = r.counts
    lines = [f"# Gate 2: Sentinel-2 cross-check ({report_id})", "", _headline(r), ""]
    lines.append(
        "The check takes every Carbon Mapper plume attributed to a landfill and asks whether "
        "Sentinel-2 shows it too: is there a scene within a day, is it clear over the "
        "landfill, is the plume large enough, does the plume test fire at the plume's origin "
        "more strongly than on control maps, and do the two rates agree (PLAN phase 3, "
        "decision record 0048). Figures are overall counts; nothing here is a finding about "
        "a landfill."
    )
    lines += ["", "## Counts", ""]
    rows = [
        ("Carbon Mapper plumes attributed to a landfill", c["plumes"]),
        ("landfills they are at", c["landfills"]),
        (f"with a Sentinel-2 scene within {cfg.max_days} day", c["with_scene"]),
        ("of those, a scene the same day", c["same_day_scene"]),
        ("with a scene that is clear over the landfill", c["with_clear_scene"]),
        ("tested (clear scene, a no-plume reference, origin not masked)", c["tested"]),
        (f"at or above Sentinel-2's limit ({limit:,.0f} kg/hr)", c["above_limit"]),
        ("of those, with a scene within a day", c["above_limit_with_scene"]),
        ("of those, with a clear scene", c["above_limit_with_clear_scene"]),
        ("of those, tested", c["above_limit_tested"]),
        ("recovered by the plume test", c["recovered"]),
        ("of those, at or above the limit", c["recovered_above_limit"]),
        ("recovered plumes given a Sentinel-2 rate", c["recovered_with_rate"]),
        ("rate intervals that overlap Carbon Mapper's", c["intervals_overlap"]),
        ("of those, at or above the limit", c["above_limit_intervals_overlap"]),
    ]
    table = pd.DataFrame(rows, columns=["count", "plumes"])
    lines.append(table.to_markdown(index=False, disable_numparse=True))
    lines += ["", "By Carbon Mapper rate:", ""]
    lines.append(r.by_rate.to_markdown(index=False, disable_numparse=True))
    if c["untested"]:
        why = "; ".join(f"{k}: {v}" for k, v in sorted(c["untested"].items()))
        lines += ["", f"Plumes not tested, by reason: {why}."]
    gap = c.get("smallest_rate_gap")
    if gap is not None and gap > 1 and not c["intervals_overlap"]:
        lines += [
            "",
            "Where a recovered plume has both rates, the bottom of Sentinel-2's interval is at "
            f"least {gap:,.0f} times the top of Carbon Mapper's. A gap that size points to a "
            "change in the ground between the two passes, not to methane.",
        ]

    lines += ["", "## How a plume counts as recovered", ""]
    n_ctrl, fired = c["n_controls"], c["controls_fired"]
    chance = (1 - cfg.null_quantile) * c["tested"]
    lines.append(
        f"The plume test groups pixels that stand out from the two-pass map and scores the "
        f"group touching the plume's origin (within {cfg.match_radius_m:g} m). Landfill "
        "surfaces change between passes, so the test fires often where there is no plume. "
        "Each tested plume therefore has control maps: its own map with the sign turned, and "
        "a pair of no-plume days. A plume is recovered only if it scores above "
        f"{cfg.null_quantile:.0%} of all control scores in the run and above every one of "
        "its own controls."
    )
    lines.append("")
    if c["tested"]:
        lines.append(
            f"- The test fired at the origin on {c['plume_day_fired']} of {c['tested']} "
            f"plume-day maps and on {fired} of {n_ctrl} control maps."
        )
        lines.append(
            f"- The bar set by all controls lets through about {chance:.0f} of "
            f"{c['tested']} maps with no plume by construction; {c['above_pooled_bar']} "
            f"plume-day maps cleared it, and {c['recovered']} of those also beat their own "
            "controls. A recovery alone therefore settles nothing; the rate has to agree too."
        )
        if c.get("expected_under_curve") is not None:
            lines.append(
                f"- The Sentinel-2 detection curve in `config/instruments.yaml` (unconfirmed) "
                f"expects {c['expected_under_curve']:.2f} of the tested plumes with a "
                "published rate to be seen."
            )
        if c.get("tested_without_conversion"):
            lines.append(
                f"- {c['tested_without_conversion']} tested plumes were on Sentinel-2C scenes, "
                "for which no signal-to-column figure is published, so they could be "
                "recovered but not given a rate."
            )
    else:
        lines.append("- No plume could be tested.")

    if r.example is not None and s2.example is not None:
        lines += ["", *_example_lines(s2.example, r.example)]

    lines += ["", "## What this does and does not show", ""]
    lines += [
        "- **Rates are provisional.** The signal is turned into a methane column with a "
        "straight line through the one point the paper publishes; the line overstates weak "
        "plumes by an amount the paper does not give. The wind calibration is the paper's, "
        "still marked unconfirmed in `config/quantify.yaml`.",
        f"- **The limit is a working figure.** {limit:,.0f} kg/hr is the plan's figure, not "
        "a measured detection curve for landfills.",
        "- **A reference day may not be plume-free.** A reference has no known plume within "
        f"{cfg.quiet_days} days, but a landfill that emits steadily can still have one.",
        "- **A Sentinel-2 detection never stands alone.** It supports a statement about a "
        "landfill only together with a Carbon Mapper or EMIT plume (PLAN phase 3).",
    ]
    extra = {
        "kind": "real",
        "provisional": True,
        "pull_id": pull_id,
        "offline": offline,
        "gate2": {
            "status": r.status,
            "limit_kg_hr": limit,
            **c,
            "example": None if r.example is None else asdict(r.example),
        },
    }
    manifest = json.dumps(
        _plain(provenance.run_manifest(report_id, extra=extra)), indent=2, default=str
    )
    out = out_root / "gate2"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{report_id}.md"
    path.write_text("\n".join([*lines, "", "## Run manifest", "", "```json", manifest, "```", ""]))
    return path


def _plain(value):
    """Numbers as plain JSON: numpy scalars unwrapped, and no NaN or infinity."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value
