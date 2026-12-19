"""From the band-ratio signal to a methane column (decision record 0048).

Varon et al. 2021 (doi:10.5194/amt-14-2771-2021) turn the fractional signal into a column
with a radiative transfer model whose code is available only on request. The paper publishes
one point of that model: for the Sun 40 degrees from overhead and the satellite overhead, a
doubled methane column (an extra 0.65 mol/m2) gives a single-pass signal of -0.029 for
Sentinel-2A and -0.022 for Sentinel-2B.

A straight line through that point, scaled by the light path of the scene at hand, is the
conversion used here. It is the one in the open pipeline named in the project plan
(github.com/mdolmen/methane-detection, MIT licence, ``retrieval.py``), written again from the
paper's figures:

  sensitivity = |m| / (background * amf_reference)      signal per mol/m2 per unit light path
  amf         = 1 / cos(sun zenith) + 1 / cos(view zenith)
  column      = -dR / (sensitivity * amf)

The true curve flattens as the column grows, so the line is exact only at a doubling and
overstates weaker columns. The paper does not say by how much, so every column and rate made
this way is provisional. No point is published for Sentinel-2C; its scenes get no column.
"""

from __future__ import annotations

import math

import numpy as np
import xarray as xr

from methanewatch.config import S2Column, load_sentinel2


class NoColumnConversionError(RuntimeError):
    """No published signal-to-column point for this satellite, or none configured."""


def air_mass_factor(sun_zenith_deg: float, view_zenith_deg: float = 0.0) -> float:
    """Length of the light path through the plume, down and up, relative to straight down."""
    sza, vza = math.radians(sun_zenith_deg), math.radians(view_zenith_deg)
    if not (0 <= sza < math.pi / 2 and 0 <= vza < math.pi / 2):
        raise ValueError(f"angles outside 0 to 90 degrees: {sun_zenith_deg}, {view_zenith_deg}")
    return 1 / math.cos(sza) + 1 / math.cos(vza)


def _column_cfg(cfg: S2Column | None) -> S2Column:
    cfg = cfg or load_sentinel2().column
    if cfg is None:
        raise NoColumnConversionError("config/sentinel2.yaml has no `column` section")
    return cfg


def has_conversion(platform: str, cfg: S2Column | None = None) -> bool:
    cfg = cfg or load_sentinel2().column
    return cfg is not None and platform.lower() in cfg.m_at_doubling


def sensitivity(platform: str, cfg: S2Column | None = None) -> float:
    """Fractional signal per mol/m2 of methane, per unit air mass factor."""
    cfg = _column_cfg(cfg)
    key = platform.lower()
    if key not in cfg.m_at_doubling:
        raise NoColumnConversionError(
            f"no published signal-to-column point for {platform}; "
            f"config/sentinel2.yaml has {', '.join(sorted(cfg.m_at_doubling))}"
        )
    reference = air_mass_factor(cfg.reference_sza_deg, cfg.reference_vza_deg)
    return abs(cfg.m_at_doubling[key]) / (cfg.background_mol_m2 * reference)


def column_mol_m2(
    dr: xr.DataArray | np.ndarray,
    platform: str,
    sun_zenith_deg: float,
    view_zenith_deg: float = 0.0,
    cfg: S2Column | None = None,
):
    """Methane column enhancement (mol/m2) from one scene's single-pass signal dR."""
    scale = sensitivity(platform, cfg) * air_mass_factor(sun_zenith_deg, view_zenith_deg)
    out = -dr / scale
    return out.rename("column_mol_m2") if isinstance(out, xr.DataArray) else out
