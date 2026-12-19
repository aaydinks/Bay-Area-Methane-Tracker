"""GEOS-FP 10 m wind from NASA's public data server (no login).

GEOS-FP is the wind product Varon et al. 2021 used for their Sentinel-2 rates: one-hour
averages on a 0.25 x 0.3125 degree grid. It covers the globe, so it serves places HRRR does
not. One request returns the two wind components at the grid point nearest the site for the
hour that holds the time asked for. The collection starts on 2017-12-01.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import httpx
import pandas as pd
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from methanewatch.wind.base import Wind

DODS = "https://opendap.nccs.nasa.gov/dods/GEOS-5/fp/0.25_deg/assim/tavg1_2d_slv_Nx"
START = pd.Timestamp("2017-12-01T00:00", tz="UTC")  # the first hour, stamped 00:30
LAT0, DLAT, LON0, DLON = -90.0, 0.25, -180.0, 0.3125
FILL = 1e14


def indices(lon: float, lat: float, time_utc: datetime) -> tuple[int, int, int]:
    """Time, latitude and longitude positions of the hour and grid point for a request."""
    t = pd.Timestamp(time_utc)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    it = int((t - START) // pd.Timedelta(hours=1))
    if it < 0:
        raise ValueError(f"GEOS-FP hourly winds start on {START.date()}; asked for {t}")
    return it, round((lat - LAT0) / DLAT), round((lon - LON0) / DLON) % 1152


def parse_ascii(text: str, name: str) -> float:
    """The single value of ``name`` in the server's plain-text answer."""
    m = re.search(rf"^{name}, \[1\]\[1\]\[1\]\s*\n\[0\]\[0\],\s*([-\d.eE+]+)", text, re.M)
    if not m:
        raise ValueError(f"no value for {name} in the GEOS-FP answer")
    value = float(m.group(1))
    if abs(value) > FILL:
        raise ValueError(f"GEOS-FP has no {name} for that hour and place")
    return value


@retry(
    retry=retry_if_exception_type(httpx.HTTPError),
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=2, max=30),
    reraise=True,
)
def _fetch(url: str) -> str:
    r = httpx.get(url, timeout=120)
    r.raise_for_status()
    return r.text


class GeosFpProvider:
    product = "geos-fp-tavg1-2d-slv"

    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir

    def get(self, lon: float, lat: float, time_utc: datetime) -> Wind:
        it, iy, ix = indices(lon, lat, time_utc)
        hour = START + pd.Timedelta(hours=it)
        target = self.cache_dir / f"geosfp_{iy}_{ix}_{hour:%Y%m%dT%H}.json"
        if not target.exists():
            sel = f"[{it}][{iy}][{ix}]"
            text = _fetch(f"{DODS}.ascii?u10m{sel},v10m{sel}")
            values = {"u10": parse_ascii(text, "u10m"), "v10": parse_ascii(text, "v10m")}
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(values | {"hour_start_utc": hour.isoformat()}))
        values = json.loads(target.read_text())
        return Wind(
            u10=values["u10"], v10=values["v10"], product=self.product, product_version=str(hour)
        )
