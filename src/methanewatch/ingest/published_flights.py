"""The published table of landfill plume flights, 2016 to 2022 (ADR 0066).

Cusworth et al. 2024 (Science 383:1499, doi 10.1126/science.adi7735) flew imaging spectrometers
over US landfills and publish, for each one where they saw a plume, the days flown, the days
with a plume and an average rate. The paper's Data S1 is one workbook, which EPA also hosts
(doi 10.23719/1531980). It is read here as a record for each landfill, and as a check on this
project's own estimate of the earlier period (``validate/published_flights.py``).

**These are not new passes.** They are the AVIRIS-NG and Global Airborne Observatory flights the
project already holds as ``carbonmapper-history`` (ADR 0035) and fits as the earlier period
(ADR 0060). Nothing here is ever a pass, a detection or an input of a fit.

**What the average is.** The workbook does not say how it is made. Its own sheets do: it is the
mean of the daily rates, times the days with a plume over the days flown, so a day with no plume
counts as zero. A day whose plumes have no rate is left out of the mean. The uncertainty is the
mean daily uncertainty scaled the same way. The step checks this for every landfill it keeps.
The rates are of plumes, not of the whole landfill.

**A landfill that is not listed** may have been flown with no plume seen: every landfill in the
table has at least one day with a plume.

The licence is not settled (``config/data_terms.yaml``), so the rows stay in review copies and no
figure from the workbook is written into this repository.
"""

from __future__ import annotations

import io
from pathlib import Path

import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest, finished_pulls

NAME = "published-flights"  # the pull folder and the command
INTERIM = "published_flights"  # the folder under data/interim
SOURCE = "cusworth-2024-flights"  # key of config/data_terms.yaml
URL = "https://pasteur.epa.gov/uploads/10.23719/1531980/science.adi7735_data_s1.xlsx"
RECORD = "https://doi.org/10.23719/1531980"  # EPA's record, which a reader can open
FILE = "science.adi7735_data_s1.xlsx"
CROSSWALK_FILE = "published_flights_crosswalk.csv"
SPAN = "2016 to 2022"  # the years the paper's flights cover

LANDFILLS, DAYS, PLUMES = (
    "Time-Averaged Source List",
    "Daily-Average Landfill Emission",
    "Unique plume detections",
)
# sheet -> its columns as the workbook names them, and the names used here. The units are in
# the headers, so a change of unit stops the step.
COLUMNS = {
    LANDFILLS: {
        "GHGRP ID": "facility_id",
        "Average Emission Rate over all overpasses (kg/h)": "rate_kg_hr",
        "Average Uncertainty Rate over all overpasses (kg/h)": "uncertainty_kg_hr",
        "Average reported GHGRP emissions (METRIC TONS CO2e)": "reported_t_co2e",
        "Number of days landfill was flown": "days_flown",
        "Number of days where point sources were detected": "days_with_plume",
    },
    DAYS: {
        "GHGRP ID": "facility_id",
        "Observation Date": "day",
        "Average Landfill Point Source Emission (kg/h)": "rate_kg_hr",
        "Average Landfill Point Source Emission Uncertainty (kg/h)": "uncertainty_kg_hr",
    },
    PLUMES: {
        "GHGRP ID": "facility_id",
        "Latitude of Plume Origin": "origin_lat",
        "Longitude of Plume Origin": "origin_lon",
        "Plume Candidate ID (UTC time of detection)": "plume_id",
        "Instantaneous Emission Rate (kg/h)": "rate_kg_hr",
        "Instantaneous Emission Rate Uncertainty (kg/h)": "uncertainty_kg_hr",
    },
}
# The plume sheet writes Guadalupe's number without its first digits. The other two sheets have
# it in full for the same day, and the plumes start on Guadalupe's outline (checked 2026-12-31).
# One named correction, not a rule.
MISPRINTED_IDS = {7837: 1007837}
TOLERANCE = 0.01  # share by which an average may differ from the one its daily rates give

UNITS = {
    "cusworth_days_flown": "count",
    "cusworth_days_with_plume": "count",
    "cusworth_rate": "kg/hr",
    "cusworth_rate_pm": "kg/hr",
}


class LayoutError(ValueError):
    """The workbook is not laid out as this step reads it, or disagrees with itself."""


# ---- pull -----------------------------------------------------------------------------------


@retry(
    retry=retry_if_exception_type(httpx.HTTPError),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, max=30),
    reraise=True,
)
def _get(client: httpx.Client, url: str) -> bytes:
    r = client.get(url, timeout=180)
    r.raise_for_status()
    return r.content


def pull(raw_root: Path, client: httpx.Client | None = None) -> Path:
    """Download the workbook with a manifest. It is read first, so a file this step cannot read
    leaves nothing behind."""
    with client or httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as c:
        body = _get(c, URL)
    sheets = read_workbook(body)
    manifest = PullManifest.start(NAME, URL, {"record": RECORD})
    pull_dir = raw_root / NAME / manifest.pull_id
    pull_dir.mkdir(parents=True)
    path = pull_dir / FILE
    path.write_bytes(body)
    manifest.finish(pull_dir, [path], n_records=sum(len(s) for s in sheets.values()))
    return pull_dir


def pulls(raw_root: Path) -> list[Path]:
    """Finished pulls, oldest first."""
    return finished_pulls(raw_root / NAME, f"{NAME}-")


# ---- read the workbook ----------------------------------------------------------------------


def read_workbook(body: bytes) -> dict[str, pd.DataFrame]:
    """The three sheets with this module's column names, checked against each other."""
    if not body.startswith(b"PK"):
        raise LayoutError(f"{URL} did not return a workbook")
    book = pd.read_excel(io.BytesIO(body), sheet_name=None, engine="openpyxl")
    if set(book) != set(COLUMNS):
        raise LayoutError(f"the workbook has the sheets {sorted(book)}")
    sheets = {}
    for name, columns in COLUMNS.items():
        found = [str(c).strip() for c in book[name].columns]
        if found != list(columns):
            raise LayoutError(f"the sheet {name!r} has the columns {found}")
        sheets[name] = book[name].set_axis(list(columns.values()), axis=1)
    landfills, days, plumes = (sheets[k] for k in (LANDFILLS, DAYS, PLUMES))
    days["day"] = pd.to_datetime(days["day"]).dt.strftime("%Y-%m-%d")
    plumes["facility_id"] = plumes["facility_id"].replace(MISPRINTED_IDS)
    stamp = plumes["plume_id"].astype(str).str.extract(r"^(?:ang|GAO)(\d{8})t\d{6}")[0]
    if stamp.isna().any():
        raise LayoutError("a plume's name holds no date")
    plumes["day"] = pd.to_datetime(stamp, format="%Y%m%d").dt.strftime("%Y-%m-%d")
    _check(landfills, days, plumes)
    return sheets


def _check(landfills: pd.DataFrame, days: pd.DataFrame, plumes: pd.DataFrame) -> None:
    """The sheets must describe the same days. The list of averages leaves some landfills of the
    other two out, and a plume's name can appear twice, so neither is checked."""
    keys = ["facility_id", "day"]
    if landfills["facility_id"].duplicated().any() or days.duplicated(keys).any():
        raise LayoutError("a landfill, or a landfill's day, is listed twice")
    listed = set(days[keys].itertuples(index=False, name=None))
    seen = set(plumes[keys].itertuples(index=False, name=None))
    if listed != seen:
        raise LayoutError(f"the daily and plume sheets differ on {sorted(listed ^ seen)[:5]}")
    counted = landfills["facility_id"].map(days["facility_id"].value_counts())
    wrong = landfills.loc[counted != landfills["days_with_plume"], "facility_id"]
    if len(wrong):
        raise LayoutError(f"days with a plume do not match the daily sheet for {wrong.tolist()}")


def check_averages(landfills: pd.DataFrame, days: pd.DataFrame) -> None:
    """An average must be the mean daily rate times the share of days flown that had a plume,
    because the page says so. Its uncertainty must be made the same way. Checked for the
    landfills kept only: one elsewhere in the country lists more days with a plume than days
    flown."""
    over = landfills.loc[landfills["days_with_plume"] > landfills["days_flown"], "site_id"]
    if len(over):
        raise LayoutError(f"more days with a plume than days flown at {over.tolist()}")
    share = landfills["days_with_plume"] / landfills["days_flown"]
    for column in ("rate_kg_hr", "uncertainty_kg_hr"):
        mean = landfills["site_id"].map(days.groupby("site_id")[column].mean())
        given, expected = landfills[column], mean * share
        differs = ~np.isclose(given, expected, rtol=TOLERANCE, equal_nan=True)
        if differs.any():
            raise LayoutError(
                f"{column}: the average is not made from the daily figures for "
                f"{landfills.loc[differs, 'site_id'].tolist()}"
            )


# ---- match to the registry ------------------------------------------------------------------


def read_crosswalk(path: Path) -> pd.DataFrame:
    """EPA facility number -> ``site_id``, one line for each landfill of the table."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    columns = ["site_id", "ghgrp_facility_id", "epa_name", "epa_address", "confirmed", "notes"]
    if list(df.columns) != columns:
        raise ValueError(f"{path.name} has columns {list(df.columns)}; expected {columns}")
    if not df["confirmed"].isin(["true", "false"]).all():
        raise ValueError(f"{path.name}: confirmed must be true or false")
    if df["site_id"].duplicated().any() or df["ghgrp_facility_id"].duplicated().any():
        raise ValueError(f"{path.name} lists a landfill or a facility number twice")
    df["facility_id"] = df["ghgrp_facility_id"].astype(int)
    return df.assign(confirmed=df["confirmed"] == "true")


def match(
    sheets: dict[str, pd.DataFrame],
    crosswalk: pd.DataFrame,
    sites: gpd.GeoDataFrame,
    *,
    buffer_m: float,
    metric_crs: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """The registry's landfills, days and plumes, each with its ``site_id``.

    The plumes' own origins check the match both ways: most plumes of a matched facility must
    start on or beside that landfill, and a facility with a plume on a landfill of the registry
    must be in the crosswalk. Either failure stops the step.
    """
    unknown = sorted(set(crosswalk["site_id"]) - set(sites["site_id"]))
    if unknown:
        raise ValueError(f"{CROSSWALK_FILE} names landfills not in the site table: {unknown}")
    gone = sorted(set(crosswalk["facility_id"]) - set(sheets[LANDFILLS]["facility_id"]))
    if gone:
        raise ValueError(f"{CROSSWALK_FILE} lists facilities the table does not hold: {gone}")
    site_of = crosswalk.set_index("facility_id")["site_id"]
    plumes = sheets[PLUMES].assign(site_id=sheets[PLUMES]["facility_id"].map(site_of))
    origins = gpd.GeoSeries(
        gpd.points_from_xy(plumes["origin_lon"], plumes["origin_lat"]),
        index=plumes.index,
        crs="EPSG:4326",
    ).to_crs(metric_crs)
    beside = sites.set_index("site_id").geometry.to_crs(metric_crs).buffer(buffer_m)
    on_one = origins.within(beside.union_all())
    missed = sorted(set(plumes.loc[on_one & plumes["site_id"].isna(), "facility_id"]))
    if missed:
        raise ValueError(f"{CROSSWALK_FILE} leaves out facilities with a plume here: {missed}")
    ours = plumes[plumes["site_id"].notna()]
    for site_id, rows in ours.groupby("site_id"):
        if origins[rows.index].within(beside[site_id]).mean() < 0.5:
            raise ValueError(f"most plumes of the facility matched to {site_id} start elsewhere")

    def keep(sheet: str, schema) -> pd.DataFrame:
        df = ours if sheet == PLUMES else sheets[sheet]
        df = df.assign(site_id=df["facility_id"].map(site_of)).dropna(subset="site_id")
        return schema.validate(df[list(schema.columns)].reset_index(drop=True))

    landfills = keep(LANDFILLS, schemas.published_flight_landfills)
    days = keep(DAYS, schemas.published_flight_days)
    check_averages(landfills, days)
    return landfills, days, keep(PLUMES, schemas.published_flight_plumes)


# ---- measures -------------------------------------------------------------------------------


def measures(landfills: pd.DataFrame, crosswalk: pd.DataFrame, pull_id: str) -> pd.DataFrame:
    """``site_metrics`` rows: days flown, days with a plume, the average rate and its
    uncertainty. A landfill whose plumes have no rate gets the two counts only."""
    confirmed = crosswalk.set_index("site_id")["confirmed"]
    column = {
        "cusworth_days_flown": "days_flown",
        "cusworth_days_with_plume": "days_with_plume",
        "cusworth_rate": "rate_kg_hr",
        "cusworth_rate_pm": "uncertainty_kg_hr",
    }
    rows = [
        {
            "site_id": r["site_id"],
            "metric_id": metric_id,
            "period": SPAN,
            "source": SOURCE,
            "value": float(r[column[metric_id]]),
            "value_text": None,
            "unit": unit,
            "kind": "context",
            "confirmed": bool(confirmed[r["site_id"]]),
            "source_id": str(r["facility_id"]),
            "url": RECORD,
            "pull_id": pull_id,
        }
        for r in landfills.sort_values("site_id").to_dict("records")
        for metric_id, unit in UNITS.items()
        if pd.notna(r[column[metric_id]])
    ]
    columns = list(schemas.site_metrics.columns)
    return schemas.site_metrics.validate(pd.DataFrame(rows, columns=columns))
