"""The fine-particle map layer: a picture of the region's air, drawn under the landfills (ADR 0036).

Checked live on 2026-12-04:

- The Atmospheric Composition Analysis Group at Washington University in St. Louis publishes
  satellite-derived surface PM2.5 as SatPM. Its page for version V6.GL.03 says the files are
  "licensed under CC BY 4.0" and gives the reference to cite: Shen et al. (2024), ACS ES&T Air,
  doi:10.1021/acsestair.3c00054. The bucket's README asks users to cite that paper.
- The files sit in a public bucket that needs no login. The North America folder holds one
  annual file a year from 1998 to 2024 (about 90 MB each).
- The 2024 file holds one variable, ``PM25``, in ``ug/m3``, on a 0.01 degree grid of
  latitude and longitude (cell centres at x.xx5). Cells with no estimate (open water) hold
  -999.9 and the file names no fill value, so anything below zero is read as "no estimate".

This is context under ADR 0020 as amended on 2026-12-04: it describes the air across the
region and is never attributed to a landfill. Nothing here reads the grid at a landfill: no
figure per landfill is made, and the outputs carry no site.

The outputs are two small files the website serves as they are: a PNG of the clipped grid,
coloured with one calm ramp and resampled to Web Mercator rows (a map image is stretched
linearly between its corners in Web Mercator, while the grid is regular in latitude), and a
JSON beside it with the corners, year, unit, ramp, source, licence and citation.
"""

from __future__ import annotations

import io
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from PIL import Image
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch.config import BBox
from methanewatch.provenance import PullManifest, sha256_file

SOURCE = "satpm"  # the raw folder, the pull-id prefix and the key in config/data_terms.yaml
VERSION = "V6.GL.03"
BUCKET = "https://satpmdata.s3.amazonaws.com"
FOLDER = "V6GL03/CNNPM25/Annual/NA/"
PAGE = "https://www.satpm.org/v6-gl-03"
PUBLISHER = "Atmospheric Composition Analysis Group, Washington University in St. Louis"
VARIABLE = "PM25"
FILE_UNITS = "ug/m3"
UNIT = "µg/m³"
CELL = 0.01  # degrees, in latitude and longitude
CHECKED_ON = "2026-12-04"
LICENCE = {"name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
CREDIT = f"{PUBLISHER}, SatPM {VERSION} surface PM2.5"
CITATION = (
    "Shen, S., Li, C., van Donkelaar, A., Jacobs, N., Wang, C. and Martin, R. V. (2024). "
    "Enhancing Global Estimation of Fine Particulate Matter Concentrations by Including "
    "Geophysical a Priori Information in Deep Learning. ACS ES&T Air. "
    "doi:10.1021/acsestair.3c00054"
)
FILE_PATTERN = re.compile(r"V6GL03\.CNNPM25\.NA\.(\d{4})01-\1(12)\.nc")

# One calm sequential ramp (ColorBrewer "Purples", without its near-white first step): readable
# for colour-blind readers because it changes in lightness, and clear of the red used for plumes
# and the green used for landfills. The anchors are evenly spaced over a rounded range that
# holds every 2024 value in the box (3.4 to 12.9). No anchor or tick is set at an air-quality
# standard or guideline: a break there would compare the map with the standard by another route.
RAMP_MIN = 3.0
RAMP_MAX = 13.0
RAMP_COLOURS = ("#dadaeb", "#bcbddc", "#9e9ac8", "#756bb1", "#54278f")
TICKS = (3, 8, 13)
LEVELS = 100  # the ramp is drawn in 0.1 µg/m³ steps
# Output rows per source row: twice as many rows as the grid has keeps each source row's
# edges within a quarter of a cell of where they belong after the change of projection.
OVERSAMPLE = 2


@dataclass(frozen=True)
class Layer:
    """The clipped grid, north at the top, with no-estimate cells as NaN."""

    values: np.ndarray  # (rows, cols), float, row 0 is the northern edge
    bbox: BBox  # cell edges: west, south, east, north
    year: int


# --- the grid --------------------------------------------------------------------------------


def check_box(bbox: BBox, cell: float = CELL) -> None:
    """A box whose sides are not on the grid's cell edges would cut cells in half."""
    west, south, east, north = bbox
    if not (west < east and south < north):
        raise ValueError(f"box {bbox} is not (west, south, east, north)")
    for edge in bbox:
        if abs(edge / cell - round(edge / cell)) > 1e-6:
            raise ValueError(f"box edge {edge} is not on a {cell} degree cell edge")


def clip(values: np.ndarray, lat: np.ndarray, lon: np.ndarray, bbox: BBox) -> np.ndarray:
    """The cells whose centres fall inside the box, north at the top, no estimate as NaN.

    ``values`` is indexed (lat, lon) in the file's own order. Any value below zero or not a
    number is "no estimate": the source writes -999.9 over open water and names no fill value.
    """
    check_box(bbox)
    west, south, east, north = bbox
    rows = np.flatnonzero((lat > south) & (lat < north))
    cols = np.flatnonzero((lon > west) & (lon < east))
    expected = (round((north - south) / CELL), round((east - west) / CELL))
    if (len(rows), len(cols)) != expected:
        raise ValueError(
            f"the grid holds {len(rows)} x {len(cols)} cells in the box, not {expected}: "
            "its spacing is not the expected 0.01 degree"
        )
    out = np.asarray(values[np.ix_(rows, cols)], dtype=float)
    if lat[rows[0]] < lat[rows[-1]]:
        out = out[::-1]
    if lon[cols[0]] > lon[cols[-1]]:
        out = out[:, ::-1]
    return np.where(np.isfinite(out) & (out >= 0), out, np.nan)


def mercator_y(lat_deg: float | np.ndarray) -> float | np.ndarray:
    """Web Mercator northing on the unit sphere (radians)."""
    return np.log(np.tan(np.pi / 4 + np.radians(lat_deg) / 2))


def latitude(y: float | np.ndarray) -> float | np.ndarray:
    return np.degrees(2 * np.arctan(np.exp(y)) - np.pi / 2)


def mercator_rows(north: float, south: float, cell: float = CELL) -> int:
    """How many evenly spaced Web Mercator rows the image gets."""
    span = float(mercator_y(north) - mercator_y(south))
    return math.ceil(OVERSAMPLE * span / math.radians(cell))


def to_mercator(grid: np.ndarray, north: float, south: float, height: int) -> np.ndarray:
    """Resample a north-up grid that is regular in latitude to rows regular in Web Mercator.

    Each output row takes the source row under its centre (nearest neighbour, so values are
    never blended with a cell that has no estimate). Columns are unchanged: Web Mercator is
    linear in longitude.
    """
    n_rows = grid.shape[0]
    cell = (north - south) / n_rows
    y_n, y_s = mercator_y(north), mercator_y(south)
    centres = y_n - (np.arange(height) + 0.5) * (y_n - y_s) / height
    source = np.floor((north - latitude(centres)) / cell).astype(int)
    return grid[np.clip(source, 0, n_rows - 1)]


# --- colour ----------------------------------------------------------------------------------


def _rgb(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def anchors() -> list[float]:
    """The value at each ramp colour, evenly spaced from RAMP_MIN to RAMP_MAX."""
    n = len(RAMP_COLOURS)
    return [round(RAMP_MIN + i * (RAMP_MAX - RAMP_MIN) / (n - 1), 3) for i in range(n)]


def palette() -> list[tuple[int, int, int]]:
    """LEVELS colours along the ramp, darkest last."""
    at = np.array(anchors())
    rgb = np.array([_rgb(c) for c in RAMP_COLOURS], dtype=float)
    centres = RAMP_MIN + (np.arange(LEVELS) + 0.5) * (RAMP_MAX - RAMP_MIN) / LEVELS
    return [
        tuple(round(float(np.interp(v, at, rgb[:, k]))) for k in range(3))  # type: ignore[misc]
        for v in centres
    ]


def level_index(grid: np.ndarray) -> np.ndarray:
    """Palette index per cell: 0 for no estimate, 1..LEVELS along the ramp (ends clamped)."""
    scaled = (np.nan_to_num(grid, nan=RAMP_MIN) - RAMP_MIN) / (RAMP_MAX - RAMP_MIN) * LEVELS
    idx = np.clip(np.floor(scaled), 0, LEVELS - 1).astype(np.uint8) + 1
    return np.where(np.isnan(grid), 0, idx).astype(np.uint8)


def png_bytes(grid: np.ndarray) -> bytes:
    """A palette PNG: index 0 is fully transparent, the rest the ramp, fully opaque.

    The map sets the layer's transparency, so the picture itself carries none beyond the cells
    with no estimate. No text chunk or date is written, so the same grid gives the same bytes.
    """
    image = Image.fromarray(level_index(grid), mode="P")
    flat = [0, 0, 0, *[c for rgb in palette() for c in rgb]]
    image.putpalette(flat)
    image.info["transparency"] = 0
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True, transparency=0)
    return out.getvalue()


# --- the layer files ------------------------------------------------------------------------


def metadata(layer: Layer, width: int, height: int, source: dict[str, Any]) -> dict[str, Any]:
    """What the map and its key need: corners, year, unit, ramp, source, licence, citation.

    Only figures about the whole box are written (the range of its values). Nothing is tied to
    a place inside it.
    """
    west, south, east, north = layer.bbox
    valid = layer.values[np.isfinite(layer.values)]
    return {
        "layer": "pm25",
        "kind": "context",
        "measure": "Fine particles (PM2.5), annual average",
        "year": layer.year,
        "unit": UNIT,
        "image": "pm25.png",
        "width": width,
        "height": height,
        # Top left, top right, bottom right, bottom left, as MapLibre's image source takes them.
        # These are the outer edges of the edge cells, not their centres.
        "coordinates": [[west, north], [east, north], [east, south], [west, south]],
        "grid": (
            f"{CELL} degree cells in latitude and longitude (WGS84), resampled to "
            f"{height} rows evenly spaced in Web Mercator"
        ),
        "no_estimate": "transparent (open water)",
        "box_range": [round(float(valid.min()), 1), round(float(valid.max()), 1)],
        "ramp": {
            "min": RAMP_MIN,
            "max": RAMP_MAX,
            "colours": list(RAMP_COLOURS),
            "values": anchors(),
            "ticks": list(TICKS),
            "step": round((RAMP_MAX - RAMP_MIN) / LEVELS, 3),
        },
        "source": {
            "name": f"SatPM {VERSION}",
            "publisher": PUBLISHER,
            "page": PAGE,
            **source,
        },
        "licence": LICENCE,
        "credit": CREDIT,
        "citation": CITATION,
        "checked_on": CHECKED_ON,
    }


def write_layer(layer: Layer, out_dir: Path, source: dict[str, Any]) -> dict[str, Any]:
    """Resample, colour and write ``pm25.png`` and ``pm25.json`` into ``out_dir``."""
    _, south, _, north = layer.bbox
    height = mercator_rows(north, south)
    image = to_mercator(layer.values, north, south, height)
    out_dir.mkdir(parents=True, exist_ok=True)
    png = out_dir / "pm25.png"
    png.write_bytes(png_bytes(image))
    meta = metadata(layer, image.shape[1], height, source)
    (out_dir / "pm25.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    return {
        "year": layer.year,
        "cells": int(layer.values.size),
        "cells_with_no_estimate": int(np.isnan(layer.values).sum()),
        "range": meta["box_range"],
        "image": f"{image.shape[1]} x {height} px",
        "png_bytes": png.stat().st_size,
    }


# --- the download ---------------------------------------------------------------------------


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _get(client: httpx.Client, url: str, **kwargs: Any) -> httpx.Response:
    r = client.get(url, timeout=120, **kwargs)
    r.raise_for_status()
    return r


def file_name(year: int) -> str:
    return f"V6GL03.CNNPM25.NA.{year}01-{year}12.nc"


def years_listed(listing_xml: str) -> list[int]:
    """The years the bucket's North America folder holds an annual file for."""
    keys = re.findall(r"<Key>([^<]+)</Key>", listing_xml)
    return sorted(
        int(m.group(1)) for k in keys if (m := FILE_PATTERN.fullmatch(k.removeprefix(FOLDER)))
    )


def pull(raw_root: Path, year: int | None = None) -> Path:
    """Download one year's North America file into its own raw folder, with a manifest.

    With no year, the newest year the bucket lists. The file is written under a temporary name
    and only renamed once complete, so a failed pull leaves no manifest behind.
    """
    with httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as client:
        listing = _get(client, f"{BUCKET}/", params={"prefix": FOLDER}).text
        years = years_listed(listing)
        if not years:
            raise ValueError(f"the bucket lists no annual file under {FOLDER}; its layout changed")
        year = year or years[-1]
        if year not in years:
            raise ValueError(f"the bucket has no {year} file; it lists {years[0]} to {years[-1]}")
        url = f"{BUCKET}/{FOLDER}{file_name(year)}"
        manifest = PullManifest.start(SOURCE, url, {"year": year, "version": VERSION})
        pull_dir = raw_root / SOURCE / manifest.pull_id
        pull_dir.mkdir(parents=True, exist_ok=True)
        path = pull_dir / file_name(year)
        part = path.with_suffix(".part")
        with client.stream("GET", url, timeout=600) as r:
            r.raise_for_status()
            manifest.params["last_modified"] = r.headers.get("last-modified")
            with part.open("wb") as fh:
                for chunk in r.iter_bytes(1 << 20):
                    fh.write(chunk)
        part.rename(path)
    read_file(path, year)  # refuse a file whose layout changed before the pull is recorded
    manifest.finish(pull_dir, [path], n_records=1)
    return pull_dir


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    pulls = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def read_file(path: Path, year: int, bbox: BBox | None = None) -> Layer | None:
    """Check the file's layout and, given a box, clip it.

    The file is refused when the variable, its unit, its grid spacing or its year is not what
    was checked on 2026-12-04.
    """
    import xarray as xr

    with xr.open_dataset(path, engine="netcdf4", mask_and_scale=False) as ds:
        if VARIABLE not in ds.data_vars:
            raise ValueError(f"{path.name} has no variable {VARIABLE}; its layout has changed")
        units = ds[VARIABLE].attrs.get("units")
        if units != FILE_UNITS:
            raise ValueError(f"{path.name} gives {VARIABLE} in {units!r}, not {FILE_UNITS!r}")
        for key in ("LAT_DELTA", "LON_DELTA"):
            if abs(float(ds.attrs.get(key, 0)) - CELL) > 1e-9:
                raise ValueError(f"{path.name} has {key} {ds.attrs.get(key)}, not {CELL}")
        if str(ds.attrs.get("TIMECOVERAGE")) != str(year):
            raise ValueError(f"{path.name} covers {ds.attrs.get('TIMECOVERAGE')}, not {year}")
        if bbox is None:
            return None
        lat = ds["lat"].to_numpy().astype(float)
        lon = ds["lon"].to_numpy().astype(float)
        west, south, east, north = bbox
        rows = np.flatnonzero((lat > south) & (lat < north))
        cols = np.flatnonzero((lon > west) & (lon < east))
        if not len(rows) or not len(cols):
            raise ValueError(f"{path.name} holds no cell inside the box {bbox}")
        window = ds[VARIABLE].isel(
            lat=slice(rows[0], rows[-1] + 1), lon=slice(cols[0], cols[-1] + 1)
        )
        window_lat = lat[rows[0] : rows[-1] + 1]
        window_lon = lon[cols[0] : cols[-1] + 1]
        values = clip(window.to_numpy(), window_lat, window_lon, bbox)
    return Layer(values=values, bbox=bbox, year=year)


def build(
    raw_root: Path, bbox: BBox, out_dir: Path, year: int | None = None, offline: bool = False
) -> dict:
    """Pull (unless offline) and write the layer files from the newest pull."""
    check_box(bbox)
    if not offline:
        pull(raw_root, year)
    pulls = finished_pulls(raw_root)
    if not pulls:
        raise FileNotFoundError("no SatPM file yet; run `mw context pm25-layer` without --offline")
    newest = pulls[-1]
    manifest = json.loads((newest / "manifest.json").read_text())
    pulled_year = int(manifest["params"]["year"])
    path = newest / file_name(pulled_year)
    layer = read_file(path, pulled_year, bbox)
    assert layer is not None
    source = {
        "file": f"{BUCKET}/{FOLDER}{path.name}",
        "sha256": sha256_file(path),
        "pull_id": manifest["pull_id"],
    }
    return {"pull_id": manifest["pull_id"], **write_layer(layer, out_dir, source)}
