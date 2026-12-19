"""One Sentinel-2 pass against a no-plume pass of the same place (decision record 0048).

The pieces Gate 2 is built from, for a pair of small crops:

- ``fetch_crop`` and ``load_crop``: a window of one L1C scene from the public mirror, as
  reflectance, with the Sun and view angles from the scene's own metadata.
- ``pair_maps``: the two-pass signal (fractional absorption in band 12), and the methane
  column where the paper publishes a conversion for the satellite.
- ``origin_score``: how strongly the plume test fires at a given point of a map. The same
  score is taken on control maps (a pair of no-plume days, and each map with its sign
  turned), so a plume is counted only when it stands out from what surface change alone
  produces.
- ``paper_mask`` and ``rate``: the plume mask the wind calibration was made for, and the
  rate with its interval.

Nothing here reads Carbon Mapper data; the caller supplies the points to test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import xarray as xr
from scipy import ndimage

from methanewatch import quantify
from methanewatch.config import QuantifyConfig, S2CrossCheck, S2Detection, load_sentinel2
from methanewatch.sentinel2 import column, crops, detect, masks, retrieval

PLATFORMS = {"S2A": "sentinel-2a", "S2B": "sentinel-2b", "S2C": "sentinel-2c"}
SNAP_M = 20.0  # crop centres sit on the 20 m grid, so two passes share their pixels
MIN_VALID_AT_ORIGIN = 0.5  # share of unmasked pixels needed within the match radius


def platform_of(product_uri: str) -> str:
    """``sentinel-2a`` for a product named ``S2A_MSIL1C_...``."""
    key = product_uri[:3]
    if key not in PLATFORMS:
        raise ValueError(f"unexpected product name {product_uri}")
    return PLATFORMS[key]


def sensing_time(product_uri: str) -> pd.Timestamp:
    m = re.match(r"S2[ABC]_MSIL1C_(\d{8}T\d{6})_", product_uri)
    if not m:
        raise ValueError(f"unexpected product name {product_uri}")
    return pd.Timestamp(m.group(1), tz="UTC")


def relative_orbit(product_uri: str) -> int:
    m = re.search(r"_R(\d{3})_", product_uri)
    if not m:
        raise ValueError(f"unexpected product name {product_uri}")
    return int(m.group(1))


def parse_angles(tile_metadata_xml: str) -> dict[str, float]:
    """Mean Sun zenith and mean band-12 view zenith (degrees) from a granule's MTD_TL.xml."""
    sun = re.search(r"<Mean_Sun_Angle>\s*<ZENITH_ANGLE[^>]*>([\d.eE+-]+)<", tile_metadata_xml, re.S)
    if not sun:
        raise ValueError("no Mean_Sun_Angle in the tile metadata")
    view = re.findall(
        r'<Mean_Viewing_Incidence_Angle bandId="12">\s*<ZENITH_ANGLE[^>]*>([\d.eE+-]+)<',
        tile_metadata_xml,
        re.S,
    )
    return {
        "sun_zenith_deg": float(sun.group(1)),
        "view_zenith_deg": float(view[0]) if view else 0.0,
    }


def angles(product_uri: str) -> dict[str, float]:
    """Sun and view angles of a product on the public mirror."""
    prefix = crops.product_prefix(product_uri)
    params = {"prefix": f"{prefix}GRANULE/", "fields": "items(name)", "maxResults": 1000}
    items = crops._get(f"{crops.GCS}/storage/v1/b/{crops.BUCKET}/o", params).json().get("items", [])
    hit = [i["name"] for i in items if i["name"].endswith("/MTD_TL.xml")]
    if len(hit) != 1:
        raise FileNotFoundError(f"MTD_TL.xml not found once under {prefix}")
    return parse_angles(crops._get(f"{crops.GCS}/{crops.BUCKET}/{hit[0]}").text)


def crop_file(root: Path, key: str, product_uri: str) -> Path:
    return root / key / f"{product_uri.removesuffix('.SAFE')}.tif"


def fetch_crop(product_uri: str, lon: float, lat: float, half_m: float, out: Path) -> Path:
    """Cut one scene's window from the public mirror, with its angles in the file's tags."""
    return crops.crop(product_uri, lon, lat, half_m, out, angles(product_uri), snap_m=SNAP_M)


@dataclass(frozen=True)
class Crop:
    """One pass over one place: reflectance bands on a 20 m grid, and how it was lit."""

    product_uri: str
    platform: str
    acquired_utc: pd.Timestamp
    sun_zenith_deg: float
    view_zenith_deg: float
    crs: str
    scene: xr.Dataset
    nodata: xr.DataArray

    @property
    def valid(self) -> xr.DataArray:
        return masks.artifact_mask(self.scene) & ~self.nodata


def load_crop(path: Path) -> Crop:
    """A crop written by ``fetch_crop``, as reflectance ``(DN + offset) / quantification``."""
    with rasterio.open(path) as src:
        tags = src.tags()
        dn = src.read().astype("float64")
        names = list(src.descriptions)
        tr = src.transform
        xs = tr.c + tr.a * (np.arange(src.width) + 0.5)
        ys = tr.f + tr.e * (np.arange(src.height) + 0.5)
        crs = src.crs.to_string()
    quant = float(tags["quantification"])
    data = {}
    for i, band in enumerate(names):
        refl = (dn[i] + float(tags[f"offset_{band}"])) / quant
        data[band] = (("y", "x"), np.where(dn[i] > 0, refl, np.nan))
    coords = {"y": ys, "x": xs}
    nodata = xr.DataArray((dn[names.index("B11")] <= 0) | (dn[names.index("B12")] <= 0),
                          coords=coords, dims=("y", "x"))  # fmt: skip
    uri = tags["product_uri"]
    return Crop(
        product_uri=uri,
        platform=platform_of(uri),
        acquired_utc=sensing_time(uri),
        sun_zenith_deg=float(tags["sun_zenith_deg"]),
        view_zenith_deg=float(tags["view_zenith_deg"]),
        crs=crs,
        scene=xr.Dataset(data, coords=coords),
        nodata=nodata,
    )


@dataclass(frozen=True)
class PairMaps:
    absorption: xr.DataArray  # two-pass fractional absorption in band 12; NaN where masked
    column: xr.DataArray | None  # mol/m2, where both satellites have a published conversion
    valid: xr.DataArray


def pair_maps(target: Crop, reference: Crop) -> PairMaps:
    """The two-pass maps of a target pass against a no-plume reference pass.

    The column follows the paper's order: each pass is converted with its own satellite and
    light path, then the reference is subtracted.
    """
    if target.scene["B12"].shape != reference.scene["B12"].shape or not np.allclose(
        target.scene["x"].values, reference.scene["x"].values
    ):
        raise ValueError("the two crops are not on one grid")
    valid = target.valid & reference.valid
    if not bool(valid.any()):
        raise ValueError("no pixel is usable in both crops")
    dr_t = retrieval.single_pass(target.scene, valid)
    dr_r = retrieval.single_pass(reference.scene, valid)
    absorption = retrieval.fractional_absorption((dr_t - dr_r).rename("dR_mbmp"))
    col = None
    if column.has_conversion(target.platform) and column.has_conversion(reference.platform):
        col = column.column_mol_m2(
            dr_t, target.platform, target.sun_zenith_deg, target.view_zenith_deg
        ) - column.column_mol_m2(
            dr_r, reference.platform, reference.sun_zenith_deg, reference.view_zenith_deg
        )
        col = col.rename("column_mol_m2")
    return PairMaps(absorption=absorption, column=col, valid=valid)


def disc(like: xr.DataArray, x: float, y: float, radius_m: float) -> np.ndarray:
    """Pixels of ``like`` whose centre is within ``radius_m`` of (x, y)."""
    xx, yy = np.meshgrid(like["x"].values, like["y"].values)
    return (xx - x) ** 2 + (yy - y) ** 2 <= radius_m**2


def inside_window(like: xr.DataArray, x: float, y: float, radius_m: float) -> bool:
    xs, ys = like["x"].values, like["y"].values
    return bool(
        xs.min() <= x - radius_m
        and x + radius_m <= xs.max()
        and ys.min() <= y - radius_m
        and y + radius_m <= ys.max()
    )


def origin_score(
    values: np.ndarray, near: np.ndarray, cfg: S2Detection | None = None
) -> tuple[float, int]:
    """How strongly the plume test fires at a point: (score, pixels).

    Candidates are the detector's own (``detect.candidate_components``: pixels above the
    map's median + k robust sigma, grouped, at least ``min_pixels``). Of those touching
    ``near``, the score is the largest sum of (value - median) / sigma over a candidate's
    pixels. (0, 0) when no candidate touches the point.
    """
    comps, sigma = detect.candidate_components(values, cfg)
    med = float(np.nanmedian(values)) if np.isfinite(values).any() else np.nan
    best, size = 0.0, 0
    for comp in comps:
        if not (comp & near).any():
            continue
        score = float(np.nansum((values[comp] - med) / sigma))
        if score > best:
            best, size = score, int(comp.sum())
    return best, size


def valid_share(valid: xr.DataArray, near: np.ndarray) -> float:
    return float(valid.values[near].mean()) if near.any() else 0.0


def paper_mask(
    col: xr.DataArray, x: float, y: float, cfg: S2CrossCheck | None = None
) -> xr.DataArray:
    """The plume mask of Varon et al. 2021 (Sect. 4.1), kept where it touches the source.

    Columns above the 95th percentile of a 4 km scene centred on the source, smoothed with a
    3 x 3 median filter; of the connected pieces, those touching the match radius of (x, y).
    The paper's wind calibration (``U_eff``) was made for this mask.
    """
    cfg = cfg or load_sentinel2().crosscheck
    half = cfg.mask_scene_m / 2
    xx, yy = np.meshgrid(col["x"].values, col["y"].values)
    scene = (np.abs(xx - x) <= half) & (np.abs(yy - y) <= half)
    vals = np.where(scene, col.values, np.nan)
    out = np.zeros(vals.shape, bool)
    if np.isfinite(vals).sum() >= 10:
        above = np.nan_to_num(vals, nan=-np.inf) > np.nanpercentile(vals, cfg.mask_percentile)
        smooth = ndimage.median_filter(above.astype(np.uint8), size=cfg.mask_median_px) > 0
        labels, _ = ndimage.label(smooth, structure=np.ones((3, 3), dtype=int))
        touching = np.unique(labels[disc(col, x, y, cfg.match_radius_m) & (labels > 0)])
        out = np.isin(labels, touching) & (labels > 0) & np.isfinite(vals)
    return col.copy(data=out).rename("plume")


def scene_precision(col: xr.DataArray, plume: xr.DataArray, x: float, y: float,
                    cfg: S2CrossCheck | None = None) -> float:  # fmt: skip
    """Spread (standard deviation, mol/m2) of the column outside the plume, over the 4 km
    scene: the single-pixel precision the paper reports."""
    cfg = cfg or load_sentinel2().crosscheck
    half = cfg.mask_scene_m / 2
    xx, yy = np.meshgrid(col["x"].values, col["y"].values)
    bg = (np.abs(xx - x) <= half) & (np.abs(yy - y) <= half) & ~plume.values.astype(bool)
    vals = col.values[bg]
    return float(np.nanstd(vals)) if np.isfinite(vals).any() else float("nan")


@dataclass(frozen=True)
class PlumeRate:
    rate: quantify.Rate
    ime_kg: float
    n_pixels: int
    u10_ms: float


def rate(
    col: xr.DataArray,
    plume: xr.DataArray,
    valid: xr.DataArray,
    u10_ms: float,
    *,
    cfg: QuantifyConfig | None = None,
    rng: np.random.Generator | None = None,
) -> PlumeRate | None:
    """Emission rate of a masked plume by integrated mass enhancement, with its 90% interval.

    None when the mask is empty or its mass is not positive.
    """
    cfg = cfg or quantify.load_quantify()
    if int(plume.values.sum()) == 0:
        return None
    ppb = quantify.mol_m2_to_ppb(col, cfg.surface_pressure_pa)
    measured = quantify.measure_plume(ppb, plume, valid, cfg.surface_pressure_pa)
    if not measured.ime_kg > 0:
        return None
    return PlumeRate(
        rate=quantify.rate_kg_hr(measured, u10_ms, cfg=cfg, rng=rng),
        ime_kg=measured.ime_kg,
        n_pixels=measured.n_pixels,
        u10_ms=u10_ms,
    )
