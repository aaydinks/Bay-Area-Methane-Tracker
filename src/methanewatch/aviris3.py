"""A plume search on one AVIRIS-3 methane window, and the rate of what it finds (ADR 0063).

A pixel's noise is the larger of the product's uncertainty and the window's own spread. A
candidate is a joined group of pixels above the background that holds enough strong ones. Its
score is its summed excess in units of its own noise. Whether a candidate counts is decided
elsewhere, against the scores of control places (``validate/aviris3.py``); this module never
says that a plume is there.

The rate follows Carbon Mapper's published method for the same instrument, Q = IME / L x U10
with L the plume's longest straight extent, because the wind calibration in ``quantify.yaml``
was made for Sentinel-2.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from scipy import ndimage
from scipy.spatial import ConvexHull, QhullError
from scipy.spatial.distance import pdist

from methanewatch.config import Av3Rate, Av3Search, QuantifyConfig, load_aviris3, load_quantify
from methanewatch.ingest.aviris3 import NODATA
from methanewatch.quantify import M_CH4
from methanewatch.sentinel2.detect import robust_sigma

GAS_CONSTANT = 8.314462618  # J/(mol K)
EIGHT = np.ones((3, 3), dtype=int)


def ppm_m_to_kg_m2(pressure_pa: float, temperature_k: float) -> float:
    """kg of methane per m2 in 1 ppm m: a layer of pure methane one millionth of a metre deep."""
    return 1e-6 * pressure_pa / (GAS_CONSTANT * temperature_k) * M_CH4


@dataclass(frozen=True)
class Av3Window:
    enhancement: np.ndarray  # ppm m, NaN where unusable
    uncertainty: np.ndarray  # ppm m, NaN where unusable
    x: np.ndarray  # column centres, m
    y: np.ndarray  # row centres, m
    pixel_m: float
    software: str = ""

    @property
    def valid(self) -> np.ndarray:
        return np.isfinite(self.enhancement)

    def inside(self, outline) -> np.ndarray:
        """Pixels whose centre is in ``outline``."""
        import shapely

        xx, yy = np.meshgrid(self.x, self.y)
        return shapely.contains_xy(outline, xx, yy)


def from_arrays(enh, unc, sns, x, y, software: str = "") -> Av3Window:
    """Mask nodata, and the flares the product marks with -1, in every layer alike."""
    ok = np.isfinite(enh) & np.isfinite(unc)
    ok &= (enh != NODATA) & (unc != NODATA) & (sns != NODATA)
    ok &= (unc > 0) & (sns >= 0)
    return Av3Window(
        enhancement=np.where(ok, enh, np.nan).astype(float),
        uncertainty=np.where(ok, unc, np.nan).astype(float),
        x=np.asarray(x, float),
        y=np.asarray(y, float),
        pixel_m=float(abs(x[1] - x[0])),
        software=software,
    )


def load_window(path: Path) -> Av3Window:
    with rasterio.open(path) as src:
        enh, unc, sns = src.read()
        t = src.transform
        x = t.c + t.a * (np.arange(src.width) + 0.5)
        y = t.f + t.e * (np.arange(src.height) + 0.5)
        software = src.tags().get("software", "")
    return from_arrays(enh, unc, sns, x, y, software)


@dataclass(frozen=True)
class Candidate:
    outline: np.ndarray  # mask over the window
    score: float  # summed excess of its strong pixels over the noise of that sum
    n_strong: int
    origin_x: float  # its most upwind strong pixel
    origin_y: float


def background(w: Av3Window) -> tuple[float, np.ndarray]:
    """The window's background (median) and the noise of each pixel, ppm m."""
    if not w.valid.any():
        return np.nan, np.full(w.enhancement.shape, np.nan)
    spread = robust_sigma(w.enhancement)
    return float(np.nanmedian(w.enhancement)), np.maximum(w.uncertainty, spread)


def candidates(
    w: Av3Window, wind_uv: tuple[float, float], cfg: Av3Search | None = None, *, sign: int = 1
) -> list[Candidate]:
    """Candidate plumes in a window. ``sign=-1`` searches the map turned upside down, where
    any candidate is a false one."""
    cfg = cfg or load_aviris3().search
    level, noise = background(w)
    if not np.isfinite(level):
        return []
    with np.errstate(invalid="ignore"):
        z = np.nan_to_num(sign * (w.enhancement - level) / noise, nan=-np.inf)
    labels, n = ndimage.label(z > cfg.outline_sigma, structure=EIGHT)
    strong = z > cfg.strong_sigma
    # The strong pixels must themselves be joined, or scattered noise would add up
    cores, n_cores = ndimage.label(strong, structure=EIGHT)
    if n == 0 or n_cores == 0:
        return []
    sizes = np.bincount(cores.ravel(), minlength=n_cores + 1)
    sizes[0] = 0
    kept_cores = (sizes >= cfg.min_pixels)[cores]
    out = []
    u, v = wind_uv
    for lab in np.unique(labels[kept_cores]):
        group = labels == lab
        core = group & kept_cores
        iy, ix = np.nonzero(core)
        k = int(np.argmin(w.x[ix] * u + w.y[iy] * v))
        if cfg.dilate_pixels:
            group = ndimage.binary_dilation(group, structure=EIGHT, iterations=cfg.dilate_pixels)
        out.append(
            Candidate(
                outline=group & w.valid,
                score=float(z[core].sum() / np.sqrt(core.sum())),
                n_strong=int(core.sum()),
                origin_x=float(w.x[ix[k]]),
                origin_y=float(w.y[iy[k]]),
            )
        )
    return out


def longest_extent_m(mask: np.ndarray, pixel_m: float) -> float:
    """The longest straight distance across a mask, outer edge to outer edge."""
    pts = np.argwhere(mask).astype(float)
    if len(pts) > 3:
        try:
            pts = pts[ConvexHull(pts).vertices]
        except QhullError:  # all in one row
            pts = np.array([pts.min(axis=0), pts.max(axis=0)])
    return float((pdist(pts).max() if len(pts) > 1 else 0.0) + 1) * pixel_m


@dataclass(frozen=True)
class SiteRate:
    median_kg_hr: float
    lo_kg_hr: float
    hi_kg_hr: float


def rate(
    w: Av3Window,
    found: list[Candidate],
    u10_ms: float,
    *,
    cfg: Av3Rate | None = None,
    quantify: QuantifyConfig | None = None,
    seed: int = 0,
    mass: float = 0.90,
) -> SiteRate | None:
    """Summed emission rate of the plumes found in one image, with its interval.

    The interval holds the wind error (shared by every plume in the image), the pixel noise
    and a spread for the outline and length. None when the summed mass is not positive.
    """
    cfg = cfg or load_aviris3().rate
    qc = quantify or load_quantify()
    level, noise = background(w)
    to_kg = ppm_m_to_kg_m2(qc.surface_pressure_pa, cfg.temperature_k) * w.pixel_m**2
    per_m = var = 0.0
    for c in found:
        length = longest_extent_m(c.outline, w.pixel_m)
        per_m += float((w.enhancement[c.outline] - level).sum()) * to_kg / length
        var += float((noise[c.outline] ** 2).sum()) * (to_kg / length) ** 2
    if not found or per_m <= 0:
        return None
    rng = np.random.default_rng(seed)
    n = qc.n_draws
    u = rng.normal(u10_ms, qc.u10_sigma_ms, n).clip(min=qc.min_u10_ms)
    line_mass = rng.normal(per_m, np.sqrt(var), n)
    q = 3600 * u * line_mass * rng.lognormal(0, cfg.outline_relative_sigma, n)
    lo, med, hi = np.quantile(q, [(1 - mass) / 2, 0.5, (1 + mass) / 2])
    return SiteRate(float(med), float(lo), float(hi))
