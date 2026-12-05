"""CARB's satellite methane programme (CalSMP): what operators reported after each plume notice
(ADR 0034).

Checked live on 2026-12-04:

- CARB's dashboard (https://ww2.arb.ca.gov/our-work/programs/california-satellite-methane-project/calsmp-dashboard)
  is a Tableau Public workbook. The workbook file, https://public.tableau.com/workbooks/CalSMPDashboard.twb,
  is a zip that names the dashboard's CSV on CARB's own site, for example
  ``https://ww2.arb.ca.gov/sites/default/files/classic/CalSMP/calsmp_dashboard_2026-11-30_142752.csv``.
  The file name changes with each update, so the address is read from the workbook on every
  pull, never written into the code.
- CARB's data dictionary for the file
  (https://ww2.arb.ca.gov/sites/default/files/classic/CalSMP/calsmp_dashboard_data_dictionary.xlsx;
  the workbook names the file, its folder was confirmed by a live call) defines each column.
  The timestamp is "Local Pacific Time". The rate, its uncertainty and the wind are "reported
  by the satellite data provider" (Carbon Mapper), so they are display-only (ADR 0017): they
  stay in the raw pull and are never read into a table here.
- Each row is one plume event: a plume, the source CARB placed it at (with coordinates), the
  event's status and CARB's note on what the operator reported. On that day the file held 238
  events, every one with a status of "Operator Notified - Open" or "- Resolved".
- The file has **no date of the notice, of the operator's reply or of any repair**. CARB's
  dictionary lists such fields for its own database, but they are not in the public file.

What CARB's notes say the operator reported is the operator's own statement to the state. It is
not a finding by CARB or by this project.
"""

from __future__ import annotations

import io
import re
import shutil
import zipfile
from datetime import date
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.attribution import attribute_plumes
from methanewatch.provenance import PullManifest

SOURCE = "carb-calsmp"
WORKBOOK = "https://public.tableau.com/workbooks/CalSMPDashboard.twb"
DASHBOARD = (
    "https://ww2.arb.ca.gov/our-work/programs/california-satellite-methane-project/calsmp-dashboard"
)
WORKBOOK_FILE = "workbook.twb"
TABLE_FILE = "calsmp_dashboard.csv"
TIMEZONE = "America/Los_Angeles"  # the dictionary: "Timestamp (Local Pacific Time)"

_CSV_ADDRESS = re.compile(
    r"https://ww2\.arb\.ca\.gov/sites/default/files/classic/CalSMP/calsmp_dashboard_[\w\-]+\.csv"
)

# The file's columns, in order, as CARB writes them, and the name each is read under. ``None``
# marks a column that is never read: the satellite data provider's values (display-only, ADR
# 0017) and its plume names and links.
COLUMNS = {
    "Plume Timestamp": "observed_local",
    "Emission Event ID": "event_id",
    "Event Status": "status",
    "Notes": "notes",
    "Emission Rate (kg/hr)": None,
    "Emission Rate Uncertainty (kg/hr)": None,
    "Wind Speed (m/s)": None,
    "Wind Direction (°)": None,
    "Location": "location",
    "Operator": "operator",
    "Sector": "sector",
    "Facility Type": "facility_type",
    "Source ID": "source_id",
    "Source Longitude": "lon",
    "Source Latitude": "lat",
    "Plume ID": None,
    "Plume Name": None,
    "Plume Link": None,
    "Plume TIFF": None,
}

# The two statuses, and what CARB's dictionary says they mean (read 2026-12-04):
#   Resolved: "Operator notified, issue addressed (no exceedance and/or concentration above
#     regulatory threshold, repaired, temporary activity or allowable emissions resolved)"
#   Open: "Operator notified, issue still unresolved (pending, overdue, deferred, or plume
#     persists)"
RESOLVED = "Operator Notified - Resolved"
OPEN = "Operator Notified - Open"
STATUSES = (RESOLVED, OPEN)
# CARB's sector for landfills; an event of another sector beside a landfill is ambiguous
WASTE_SECTORS = ("Waste",)

# What the operator reported, in the groups CARB's definition of a resolved event names: no
# exceedance, repaired, temporary activity, allowable emissions. CARB writes its notes in a
# small set of set phrases. Each phrase seen on 2026-12-04 is listed here with the groups it
# belongs to; a note in words not seen before stops the read, so a new kind of answer is
# grouped by a person, never by a guess. "No answer listed" is a note that says only that CARB
# notified the operator.
NO_ANSWER = "no_answer"
REPAIR = "repair"
NO_EXCEEDANCE = "no_exceedance"
TEMPORARY = "temporary"
ALLOWABLE = "allowable"
GROUPS = (NO_ANSWER, REPAIR, NO_EXCEEDANCE, TEMPORARY, ALLOWABLE)
_N = "CARB notified operator."
NOTES: dict[str, tuple[str, ...]] = {
    _N: (NO_ANSWER,),
    f"{_N} Operator monitored and repaired.": (REPAIR,),
    f"{_N} Operator monitored and repaired. Operator reported that they were aware of the "
    "exceedance prior to notification.": (REPAIR,),
    f"{_N} Operator monitored and repairs were in progress.": (REPAIR,),
    f"{_N} Operator monitored and repairs were in progress. Operator reported that they were "
    "aware of the exceedance prior to notification.": (REPAIR,),
    f"{_N} Operator reported that they were aware of the exceedance prior to notification and "
    "repairs were in progress, not monitored.": (REPAIR,),
    f"{_N} Operator was aware about the cause of emissions prior to notification and already "
    "repaired.": (REPAIR,),
    f"{_N} Operator inspected and repaired.": (REPAIR,),
    f"{_N} Operator inspected, reported concentration above regulatory threshold, and repaired.": (
        REPAIR,
    ),
    f"{_N} Operator inspected, reported concentration above regulatory threshold, equipment "
    "taken out of service until repairs are completed.": (REPAIR,),
    f"{_N} Operator inspected and found a leaking component, equipment taken out of service "
    "until repairs are completed. Leak was isolated and eliminated; equipment is no longer "
    "leaking.": (REPAIR,),
    f"{_N} Operator monitored and reported that no exceedance was found.": (NO_EXCEEDANCE,),
    f"{_N} Operator inspected and no exceedance was found.": (NO_EXCEEDANCE,),
    f"{_N} Operator inspected and reported concentration below regulatory threshold.": (
        NO_EXCEEDANCE,
    ),
    f"{_N} Air district performed inspection. Operator monitored and reported that no "
    "exceedance was found.": (NO_EXCEEDANCE,),
    f"{_N} Operator monitored and reported that no exceedance was found. Operator found "
    "exceedances in other parts of the landfill in response to the notification.": (NO_EXCEEDANCE,),
    f"{_N} Operator monitored and reported that no exceedance was found but repairs were "
    "implemented in response to the notification.": (NO_EXCEEDANCE, REPAIR),
    f"{_N} Operator inspected, reported concentration below regulatory threshold, and repaired.": (
        NO_EXCEEDANCE,
        REPAIR,
    ),
    f"{_N} Operator reported suspected cause due to temporary activity on the date of the plume "
    "observation, not monitored.": (TEMPORARY,),
    f"{_N} Operator monitored and reported that no exceedance was found. Operator reported "
    "suspected cause due to temporary activity on the date of the plume observation.": (
        NO_EXCEEDANCE,
        TEMPORARY,
    ),
    f"{_N} Operator reported suspected cause due to temporary activity on the date of the plume "
    "observation, repair completed, monitored.": (TEMPORARY, REPAIR),
    f"{_N} Operator inspected, reported temporary activity and concentration above regulatory "
    "threshold, and is deferring repair until temporary activity is complete.": (TEMPORARY,),
    f"{_N} Operator inspected and reported permitted emissions from venting.": (ALLOWABLE,),
    # CARB's own statement, not the operator's answer: in none of the groups
    "At the present time, operator has met regulatory requirements addressing the plume "
    "notification. CARB staff pursuing further investigation around the larger region.": (),
}

# A year is counted only once the pull is this long after it ends: CARB publishes a plume 30
# days after it was seen
POSTING_MARGIN_DAYS = 31

M_EVENTS = "carb_plume_events"
M_REPAIR = "carb_plume_events_repair"
M_NO_EXCEEDANCE = "carb_plume_events_no_exceedance"
M_TEMPORARY = "carb_plume_events_temporary"
M_NO_ANSWER = "carb_plume_events_no_answer"
MEASURES = (M_EVENTS, M_REPAIR, M_NO_EXCEEDANCE, M_TEMPORARY, M_NO_ANSWER)
_MEASURE_GROUP = {
    M_REPAIR: REPAIR,
    M_NO_EXCEEDANCE: NO_EXCEEDANCE,
    M_TEMPORARY: TEMPORARY,
    M_NO_ANSWER: NO_ANSWER,
}
UNIT = "count"
ATTRIBUTED = ("inside", "buffer")


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _get(client: httpx.Client, url: str) -> httpx.Response:
    r = client.get(url, timeout=120)
    r.raise_for_status()
    return r


def csv_address(workbook: bytes) -> str:
    """The address of the dashboard's CSV, as the workbook names it. The workbook is a zip
    holding one ``.twb`` file; exactly one CSV address must be named in it."""
    with zipfile.ZipFile(io.BytesIO(workbook)) as zf:
        names = [n for n in zf.namelist() if n.endswith(".twb")]
        if len(names) != 1:
            raise ValueError(f"the CalSMP workbook holds {len(names)} .twb files, not one")
        text = zf.read(names[0]).decode("utf-8", errors="replace")
    found = sorted(set(_CSV_ADDRESS.findall(text)))
    if len(found) != 1:
        raise ValueError(
            f"the CalSMP workbook names {len(found)} CSV files, not one: {found}; "
            "it no longer points to its data the way it did on 2026-12-04"
        )
    return found[0]


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    pulls = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def pull(raw_root: Path) -> Path:
    """Save the workbook and the CSV it names, as CARB serves them."""
    manifest = PullManifest.start(SOURCE, WORKBOOK, {})
    pull_dir = raw_root / SOURCE / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as client:
            workbook = _get(client, WORKBOOK).content
            address = csv_address(workbook)
            table = _get(client, address).content
        (pull_dir / WORKBOOK_FILE).write_bytes(workbook)
        (pull_dir / TABLE_FILE).write_bytes(table)
        rows = read_table(pull_dir / TABLE_FILE)
    except BaseException:
        shutil.rmtree(pull_dir, ignore_errors=True)
        raise
    manifest.params = {"csv": address}
    manifest.finish(
        pull_dir, [pull_dir / WORKBOOK_FILE, pull_dir / TABLE_FILE], n_records=len(rows)
    )
    return pull_dir


def pull_date(pull_dir: Path) -> date:
    """The day (UTC) a pull was made, from its id."""
    stamp = pull_dir.name.removeprefix(f"{SOURCE}-")
    return pd.Timestamp(stamp[:8]).date()


def read_table(path: Path) -> pd.DataFrame:
    """The CSV as a table with plain column names, every event in the state. The provider's
    rates, wind, plume names and links are never read. A column, status or note not seen on
    2026-12-04 stops the read."""
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if list(raw.columns) != list(COLUMNS):
        raise ValueError(f"the CalSMP file's columns changed: {list(raw.columns)}")
    out = raw[[c for c, name in COLUMNS.items() if name]].rename(columns=COLUMNS)
    out = out.apply(lambda col: col.str.strip())
    local = pd.to_datetime(out["observed_local"], format="%m/%d/%Y %H:%M")
    out["observed_local"] = local
    out["observed_utc"] = (
        local.dt.tz_localize(TIMEZONE, ambiguous="NaT", nonexistent="NaT")
        .dt.tz_convert("UTC")
        .dt.tz_localize(None)
    )
    out["event_id"] = out["event_id"].astype(int)
    out["source_id"] = out["source_id"].replace({"": None})
    for col in ("lon", "lat"):
        out[col] = pd.to_numeric(out[col])
    unknown = sorted(set(out["status"]) - set(STATUSES))
    if unknown:
        raise ValueError(f"the CalSMP file has statuses not seen before: {unknown}")
    notes = out["notes"].str.split().str.join(" ")
    new = sorted(set(notes) - set(NOTES))
    if new:
        raise ValueError(
            "the CalSMP file has notes in words not seen before; add each to calsmp.NOTES with "
            f"the groups it belongs to (ADR 0034): {new}"
        )
    for group in GROUPS:
        out[group] = notes.map(lambda n, g=group: g in NOTES[n])
    return out


def attribute(
    table: pd.DataFrame,
    sites: gpd.GeoDataFrame,
    neighbors: gpd.GeoDataFrame,
    *,
    buffer_m: float,
    search_radius_m: float,
    metric_crs: str,
) -> pd.DataFrame:
    """Each event placed against the registry outlines by the project's own rule for plumes
    (``attribution.py``): inside an outline or within the buffer is the landfill's; beside
    another landfill or a known neighbouring source as well, or of a sector other than waste,
    it is ambiguous and never assigned. CARB's coordinates are where it placed the source."""
    placed = attribute_plumes(
        table.assign(origin_lon=table["lon"], origin_lat=table["lat"], ipcc_sector=table["sector"]),
        sites,
        neighbors,
        buffer_m=buffer_m,
        search_radius_m=search_radius_m,
        metric_crs=metric_crs,
        waste_sectors=WASTE_SECTORS,
    )
    placed = placed.drop(columns=["origin_lon", "origin_lat", "ipcc_sector"])
    return schemas.calsmp_events.validate(placed.reset_index(drop=True))


def covered_years(table: pd.DataFrame, pulled: date) -> list[int]:
    """The calendar years the file covers, so that a year with no event is a true zero.

    The programme's list starts with its first plume (May 2025 in the first pull), so earlier
    years are not covered. A year is covered once it ended at least ``POSTING_MARGIN_DAYS``
    before the pull: CARB publishes a plume 30 days after it was seen. Dates after the pull are
    slips and do not count.
    """
    pulled_ts = pd.Timestamp(pulled)
    dated = table.loc[table["observed_local"] <= pulled_ts, "observed_local"]
    if dated.empty:
        return []
    return [
        year
        for year in range(dated.min().year, pulled_ts.year + 1)
        if pd.Timestamp(year, 12, 31) + pd.Timedelta(days=POSTING_MARGIN_DAYS) <= pulled_ts
    ]


def measures(events: pd.DataFrame, years: list[int], *, pull_id: str) -> pd.DataFrame:
    """``site_metrics`` rows for a landfill's page: per covered year, how many plume events
    CARB lists as notified at the landfill, and of those, how many carry each kind of answer
    from the operator.

    Only landfills with at least one event in the file get rows: a landfill CARB lists nothing
    for may never have been looked at. Such a landfill gets a row for every covered year, so a
    year with none reads 0. An event can carry more than one kind of answer.
    """
    mine = events[events["attribution"].isin(ATTRIBUTED)]
    mine = mine.assign(year=mine["observed_local"].dt.year)
    rows = []
    for site_id in sorted(set(mine["site_id"])):
        at = mine[mine["site_id"] == site_id]
        for year in years:
            that = at[at["year"] == year]
            values = {M_EVENTS: len(that)}
            values.update({m: int(that[g].sum()) for m, g in _MEASURE_GROUP.items()})
            for metric_id in MEASURES:
                rows.append(
                    {
                        "site_id": site_id,
                        "metric_id": metric_id,
                        "period": str(year),
                        "source": SOURCE,
                        "value": float(values[metric_id]),
                        "value_text": None,
                        "unit": UNIT,
                        "kind": "reported",
                        # matched by place with the project's own rule for plumes
                        "confirmed": True,
                        "source_id": None,
                        "url": DASHBOARD,
                        "pull_id": pull_id,
                    }
                )
    out = pd.DataFrame(rows, columns=[*schemas.site_metrics.columns, "pull_id"])
    return schemas.site_metrics.validate(out)


def in_plume_table(events: pd.DataFrame, plumes: pd.DataFrame) -> int:
    """How many events at registry landfills have a plume in the project's own table at the
    same landfill on the same day (UTC). A count only: the match itself is never published."""
    mine = events[events["attribution"].isin(ATTRIBUTED)]
    ours = plumes[plumes["attribution"].isin(ATTRIBUTED)]
    days = set(
        zip(ours["site_id"], pd.to_datetime(ours["acquired_utc"], utc=True).dt.date, strict=True)
    )
    keys = zip(mine["site_id"], mine["observed_utc"].dt.date, strict=True)
    return sum(1 for key in keys if key in days)
