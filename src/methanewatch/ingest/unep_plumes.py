"""UNEP's list of methane plumes, as a second list of detections beside the project's own
(decision record 0059).

UNEP's International Methane Emissions Observatory (IMEO) publishes the plumes its Methane Alert
and Response System (MARS) lists in satellite scenes, on its Eye on Methane site. Checked live on
2026-12-30:

- One zip at a fixed address, open, no login, about 12 MB, replaced in place (that day's copy was
  dated the same day). It holds a plume CSV (32,988 rows for the world, 24 columns), a source
  CSV, a data dictionary (PDF) and the licence text.
- The dictionary says ``lat`` and ``lon`` are the *source's* location, so every plume of one
  source carries the same point. They are not where that day's plume started.
- ``detection_institution`` says who detected the plume. Most are UNEP's own; some are credited
  to NASA JPL's EMIT team, Carbon Mapper, SRON, Kayrros and others.
- The dictionary dates every requantified rate after 2026-02-20, so rates change between copies.

What the list is not: it holds detections only. It does not say which scenes were searched and
found empty, so nothing here is a pass, a searched scene or a zero. The tables live under
``data/interim/unep_plumes/``; the model reads only ``interim/footprints/`` and
``interim/plumes/``, and the platforms carry UNEP's names, never the keys of
``config/instruments.yaml``.
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd

from methanewatch import provenance, schemas
from methanewatch.attribution import attribute_plumes
from methanewatch.provenance import PullManifest

SOURCE = "unep-plumes"  # the raw folder, the pull-id prefix and the data_terms key
INTERIM = "unep_plumes"  # the interim folder; never footprints/ or plumes/
URL = (
    "https://unepazeconomyadlsstorage.blob.core.windows.net/public/"
    "unep_methanedata_detected_plumes_csv.zip"
)
ZIP_FILE = "unep_plumes.zip"
CONTENTS = "contents"  # the zip's files go in their own folder, apart from anything else
PLUME_FILE = "unep_methanedata_detected_plumes.csv"
LICENCE_FILE = "LICENSE-CC-BY-NC-SA.txt"
# The only members taken out of the zip, by exact name
MEMBERS = (
    PLUME_FILE,
    LICENCE_FILE,
    "unep_methanedata_detected_sources.csv",
    "definitions_detected_plumes_sources.pdf",
)
MAX_BYTES = 200_000_000  # for the zip and for each file in it; the real ones are about 12 MB

# UNEP's satellite names -> the short name used here. Kept: a ground pixel of 60 m or finer, so
# a landfill is many pixels. Pixel sizes: Tiemann et al. (arXiv:2408.15122), Table 1, read
# 2026-12-30 (EMIT 60 m; EnMAP, PRISMA and Landsat 30 m; Sentinel-2 20 m) and Table 3 (Carbon
# Mapper's own satellite, Tanager, 30 m).
KEPT = {
    "EMIT - NASA": "EMIT",
    "EnMAP - DLR": "EnMAP",
    "PRISMA - ASI": "PRISMA",
    "Sentinel-2 - ESA": "Sentinel-2",
    "Landsat - NASA/USGS": "Landsat",
    "Planet Tanager": "Tanager",
}
# Left out: one ground pixel is at least as wide as the 500 m margin of the attribution rule, so
# a point cannot be tied to one landfill. Same table: TROPOMI 5.5 x 7 km, GOES 1 to 2 km, VIIRS
# 750 m, Sentinel-3 500 m. UNEP's dictionary also calls its TROPOMI points approximate.
TOO_COARSE = (
    "Sentinel-5P/TROPOMI - ESA",
    "GOES - NOAA",
    "VIIRS - NASA/NOAA",
    "Sentinel-3 - ESA",
)
WASTE_SECTORS = ("Waste",)  # UNEP's word for it; Carbon Mapper's tag is another text
CARBON_MAPPER = "Carbon Mapper"  # plumes credited to it are the project's own source again
ASSIGNED = ("inside", "buffer")

COLUMNS = {
    "id_plume": "plume_id",
    "source_id": "source_id",
    "satellite": "satellite",
    "plume_date_utc": "acquired_utc",
    "lat": "origin_lat",
    "lon": "origin_lon",
    "sector": "ipcc_sector",
    "detection_institution": "detected_by",
    "tile": "scene",
    "ch4_fluxrate": "rate_kg_hr",
    "ch4_fluxrate_std": "rate_sigma_kg_hr",
    "last_update": "last_update",
}

UNIT = "count"
DAYS = "unep_plume_days"
DAYS_BY_PLATFORM = {"EMIT": "unep_plume_days_emit", "EnMAP": "unep_plume_days_enmap"}
DAYS_NEW = "unep_plume_days_not_in_cm"

BBox = tuple[float, float, float, float]


def _members(blob: bytes) -> dict[str, bytes]:
    """The expected files of the zip, by exact name; anything else in it is left alone."""
    out = {}
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        for info in zf.infolist():
            if info.filename not in MEMBERS:
                continue
            if info.file_size > MAX_BYTES:
                raise ValueError(f"{info.filename} is {info.file_size} bytes, far over the usual")
            out[info.filename] = zf.read(info)
    missing = {PLUME_FILE, LICENCE_FILE} - set(out)
    if missing:
        raise ValueError(f"UNEP's zip no longer holds {sorted(missing)}")
    return out


def licence_title(text: str) -> str:
    """The first line of the licence file, such as ``Attribution-NonCommercial-ShareAlike 4.0``."""
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def _download(client: httpx.Client) -> tuple[bytes, dict[str, str | None]]:
    with client.stream("GET", URL) as r:
        r.raise_for_status()
        buf = bytearray()
        for chunk in r.iter_bytes():
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError(f"UNEP's zip is over {MAX_BYTES} bytes, far over the usual")
        return bytes(buf), {k: r.headers.get(k) for k in ("etag", "last-modified")}


def pull(raw_root: Path) -> Path:
    """Save UNEP's zip and its files. Everything is read and checked before a folder is made,
    so a failed pull leaves nothing behind."""
    manifest = PullManifest.start(SOURCE, URL, {})
    with httpx.Client(
        headers={"User-Agent": "methanewatch"}, follow_redirects=True, timeout=120
    ) as client:
        blob, headers = _download(client)
    members = _members(blob)
    rows = read_table(io.BytesIO(members[PLUME_FILE]))
    # The address carries no version, so the copy is told apart by these
    manifest.params = {
        "etag": headers["etag"],
        "last_modified": headers["last-modified"],
        "licence_in_zip": licence_title(members[LICENCE_FILE].decode("utf-8", "replace")),
    }
    pull_dir = raw_root / SOURCE / manifest.pull_id
    contents = pull_dir / CONTENTS
    contents.mkdir(parents=True)
    files = [pull_dir / ZIP_FILE]
    files[0].write_bytes(blob)
    for name, data in members.items():
        files.append(contents / name)
        files[-1].write_bytes(data)
    manifest.finish(pull_dir, files, n_records=len(rows))
    return pull_dir


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first. Only the newest is ever read: UNEP
    replaces the whole list, so a merge would keep plumes it has withdrawn."""
    return provenance.finished_pulls(raw_root / SOURCE, f"{SOURCE}-")


def read_table(path: Path | io.BytesIO) -> pd.DataFrame:
    """The world list in the project's column names. A missing column or a satellite nobody has
    placed on either side of the pixel-size rule stops the read."""
    raw = pd.read_csv(path, low_memory=False)
    missing = sorted(set(COLUMNS) - set(raw.columns))
    if missing:
        raise ValueError(f"UNEP's plume list no longer has the columns {missing}")
    unknown = sorted(set(raw["satellite"].astype(str)) - set(KEPT) - set(TOO_COARSE))
    if unknown:
        raise ValueError(
            f"UNEP's plume list names satellites this step does not know: {unknown}. Add each to "
            "KEPT or TOO_COARSE in ingest/unep_plumes.py by its ground pixel size"
        )
    out = raw[list(COLUMNS)].rename(columns=COLUMNS)
    out["acquired_utc"] = pd.to_datetime(out["acquired_utc"], utc=True, format="ISO8601")
    if out["plume_id"].duplicated().any():
        raise ValueError("UNEP's plume list repeats a plume id")
    return out


def in_box(table: pd.DataFrame, bbox: BBox) -> pd.DataFrame:
    west, south, east, north = bbox
    lon, lat = table["origin_lon"], table["origin_lat"]
    return table[lon.between(west, east) & lat.between(south, north)]


def stamps(scene: object) -> set[str]:
    """The start times written into a scene name, such as ``20230404T195131``. UNEP joins the
    names of two scenes with ``__`` when a plume crosses both. NASA's scene ids carry the same
    start time, so the two lists meet on it."""
    return set(re.findall(r"(?<!\d)\d{8}T\d{6}(?!\d)", str(scene)))


def place(
    table: pd.DataFrame,
    sites: gpd.GeoDataFrame,
    neighbors: gpd.GeoDataFrame,
    *,
    buffer_m: float,
    search_radius_m: float,
    metric_crs: str,
) -> pd.DataFrame:
    """The fine-pixel plumes placed against the registry outlines by the project's own rule
    (``attribution.py``): inside an outline or within the margin is the landfill's; beside
    another landfill or known source as well, or of a sector other than waste, is ambiguous and
    never assigned."""
    fine = table[table["satellite"].isin(KEPT)]
    fine = fine.assign(platform=fine["satellite"].map(KEPT)).drop(columns="satellite")
    placed = attribute_plumes(
        fine,
        sites,
        neighbors,
        buffer_m=buffer_m,
        search_radius_m=search_radius_m,
        metric_crs=metric_crs,
        waste_sectors=WASTE_SECTORS,
    )
    placed = placed.rename(columns={"ipcc_sector": "sector"})
    placed = placed.sort_values(["acquired_utc", "plume_id"]).reset_index(drop=True)
    return schemas.unep_plumes.validate(placed)


def assigned(placed: pd.DataFrame) -> pd.DataFrame:
    """The plumes counted for a landfill. One credited to Carbon Mapper is left out: it is the
    project's own source again, not a second opinion."""
    keep = placed["attribution"].isin(ASSIGNED) & (placed["detected_by"] != CARBON_MAPPER)
    return placed[keep]


def plume_days(plumes: pd.DataFrame) -> pd.DataFrame:
    """One row per (landfill, UTC day, platform) with at least one plume counted for it."""
    keys = ["site_id", "day", "platform"]
    if plumes.empty:
        return pd.DataFrame(columns=[*keys, "scenes", "detected_by", "rate_kg_hr", "n_plumes"])
    by = plumes.assign(day=plumes["acquired_utc"].dt.floor("D")).groupby(keys, as_index=False)
    return by.agg(
        scenes=("scene", lambda s: sorted(set().union(*map(stamps, s)))),
        detected_by=("detected_by", lambda s: "; ".join(sorted(set(s)))),
        rate_kg_hr=("rate_kg_hr", "max"),
        n_plumes=("plume_id", "size"),
    )


def carbon_mapper_days(attributed: pd.DataFrame) -> pd.DataFrame:
    """(landfill, UTC day) pairs with a Carbon Mapper plume at the landfill, any instrument.

    A plume the attribution rule holds back as ambiguous counts here too: Carbon Mapper did list
    one at the landfill, so a UNEP plume that day is not new."""
    cm = attributed[
        (attributed["source"] == "carbonmapper")
        & attributed["attribution"].isin([*ASSIGNED, "ambiguous"])
    ]
    day = pd.to_datetime(cm["acquired_utc"], utc=True).dt.floor("D")
    pairs = pd.DataFrame({"site_id": cm["site_id"].astype(str), "day": day})
    return pairs.drop_duplicates().reset_index(drop=True)


def yearly_counts(days: pd.DataFrame, cm_days: pd.DataFrame, pull_id: str) -> pd.DataFrame:
    """``site_metrics`` rows: days with a UNEP-listed plume, in all and by instrument, and how
    many have no Carbon Mapper plume at the landfill that day.

    The list does not say which scenes were searched, so a year or an instrument with no plume
    gets no row, never a 0. The one 0 that can appear is in the last count: every UNEP day of
    that year is also in Carbon Mapper's list.
    """
    each = days[["site_id", "day"]].drop_duplicates()
    known = each.merge(cm_days, how="left", on=["site_id", "day"], indicator=True)
    new = (known["_merge"] == "left_only").astype(int)
    parts = [
        each.assign(metric_id=DAYS, n=1),
        known[["site_id", "day"]].assign(metric_id=DAYS_NEW, n=new),
    ]
    for platform, metric_id in DAYS_BY_PLATFORM.items():
        mine = days.loc[days["platform"] == platform, ["site_id", "day"]].drop_duplicates()
        parts.append(mine.assign(metric_id=metric_id, n=1))
    rows = pd.concat([p for p in parts if len(p)] or parts[:1], ignore_index=True)
    rows["period"] = pd.DatetimeIndex(pd.to_datetime(rows["day"], utc=True)).year.astype(str)
    rows = rows.groupby(["site_id", "period", "metric_id"], as_index=False)["n"].sum()
    out = pd.DataFrame(
        {
            "site_id": rows["site_id"].astype(str),
            "metric_id": rows["metric_id"],
            "period": rows["period"],
            "source": SOURCE,
            "value": rows["n"].astype(float),
            "value_text": None,
            "unit": UNIT,
            "kind": "observed",
            "confirmed": True,  # counted by a fixed rule from UNEP's own list
            "source_id": None,
            "url": None,
            "pull_id": pull_id,
        }
    )
    return schemas.site_metrics.validate(out)
