"""EPA's Air Quality Index for the county each landfill sits in (ADR 0037).

Checked live on 2026-12-04:

- EPA's AirData page of pre-generated files (the same page as the air monitor files of ADR
  0027) lists one file a year, ``annual_aqi_by_county_<year>.zip``: one row per county and
  year for the whole country (985 rows for 2025). The files were dated 2026-06-25.
- EPA's description of the AirData index report, matched to the file's columns by name:
  "Days with AQI" is the number of days on which a monitor in the county reported to EPA; the
  maximum, 90th percentile and median are of the daily index values; each "Days <pollutant>"
  column counts the days that pollutant was the one that set the index. EPA says the current
  year's figures are preliminary until May 1 of the following year.
- The county's index is worked out from the pollutants measured in the county that year. Some
  counties measured fewer pollutants in some years (Sonoma County's 2025 row is set by PM10 on
  every day), and some years have no row for a county at all: the 2025 file has no row for
  Alameda, Contra Costa, Napa, San Francisco, San Mateo or Santa Clara counties, and Napa has
  none after 2021. So each county is read at its own newest year that has a row.

The file also counts days in each of EPA's named bands of the index. Those columns are never
read: the bands carry EPA's words about what a level means for people, and this project makes
no such statement (ADR 0037).

These are context measures (ADR 0020): they describe a whole county's air, from every source,
and are never attributed to a landfill, joined to its methane figures, ranked or compared.
"""

from __future__ import annotations

import io
import json
import zipfile
from datetime import date
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.ingest import aqs
from methanewatch.provenance import PullManifest

SOURCE = "epa-aqi"  # the key of this source in config/data_terms.yaml
BASE = aqs.BASE
PAGE = aqs.PAGE
STATE = "California"
STATE_FIPS = "06"

# Column names as EPA's file writes them. Only these are read.
C_STATE = "State"
C_COUNTY = "County"
C_YEAR = "Year"
C_DAYS = "Days with AQI"
C_MAX = "Max AQI"
C_P90 = "90th Percentile AQI"
C_MEDIAN = "Median AQI"
# The days each pollutant set the county's index, in the order the page lists them
MAIN_POLLUTANT = {
    "ozone": "Days Ozone",
    "pm25": "Days PM2.5",
    "no2": "Days NO2",
    "pm10": "Days PM10",
    "co": "Days CO",
}
FIGURES = (C_DAYS, C_MAX, C_P90, C_MEDIAN, *MAIN_POLLUTANT.values())
COLUMNS = (C_STATE, C_COUNTY, C_YEAR, *FIGURES)

# Measure ids in config/metrics.yaml, each with its unit, in the order the page lists them
COUNTY = "aqi_county"
YEAR = "aqi_year"
FIGURE_IDS = {
    C_DAYS: "aqi_days",
    C_MEDIAN: "aqi_median",
    C_P90: "aqi_p90",
    C_MAX: "aqi_max",
    **{column: f"aqi_main_{key}" for key, column in MAIN_POLLUTANT.items()},
}
UNITS = {
    COUNTY: "county",
    YEAR: "year",
    "aqi_days": "days",
    "aqi_median": "index",
    "aqi_p90": "index",
    "aqi_max": "index",
    **{f"aqi_main_{key}": "days" for key in MAIN_POLLUTANT},
}

# The interim table: one row per project county and year, figures as EPA writes them
TABLE_COLUMNS = ["county", "fips", "year", *FIGURE_IDS.values()]


def file_name(year: int) -> str:
    return f"annual_aqi_by_county_{year}.zip"


def _name(county: str) -> str:
    """A county name as compared: case and spacing do not count."""
    return " ".join(str(county).split()).casefold()


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _get(client: httpx.Client, url: str) -> httpx.Response:
    r = client.get(url, timeout=120)
    r.raise_for_status()
    return r


def read_year(source: Path | bytes, year: int) -> pd.DataFrame:
    """California's rows of one year's file, with only the columns this step reads, as text.

    The file is refused when a column is missing, when it holds another year, or when a figure
    is not a whole number: each means EPA changed the layout, and what to read instead is not
    guessed.
    """
    data = source if isinstance(source, bytes) else source.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1:
            raise ValueError(f"expected one table in EPA's {year} file, found {len(names)}")
        table = pd.read_csv(io.BytesIO(archive.read(names[0])), dtype=str)
    missing = [c for c in COLUMNS if c not in table.columns]
    if missing:
        raise ValueError(f"EPA's {year} file has no column {missing}; its layout has changed")
    if set(table[C_YEAR]) != {str(year)}:
        raise ValueError(f"EPA's {year} file holds rows for other years; its layout has changed")
    table = table.loc[table[C_STATE] == STATE, list(COLUMNS)].reset_index(drop=True)
    if table.empty:
        raise ValueError(f"EPA's {year} file has no {STATE} rows; its layout has changed")
    figures = table[list(FIGURES)]
    if not figures.apply(lambda c: c.str.fullmatch(r"\d+")).all().all():
        raise ValueError(f"EPA's {year} file has a figure that is not a whole number")
    if table.duplicated([C_COUNTY]).any():
        raise ValueError(f"EPA's {year} file gives a county two rows; its layout has changed")
    return table


def pull(raw_root: Path, last_year: int | None = None) -> Path:
    """Download EPA's county file for each year read into one raw folder.

    The years are the ones the air monitor step reads (ADR 0027): the newest year EPA holds in
    full and the four before it. Every file is fetched and read before the folder is made, so a
    failed pull leaves nothing behind.
    """
    last_year = last_year or aqs.newest_full_year(date.today())
    years = aqs.years_read(last_year)
    manifest = PullManifest.start(SOURCE, PAGE, {"years": years})
    files = {}
    with httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as client:
        for year in years:
            url = f"{BASE}/{file_name(year)}"
            response = _get(client, url)
            n_rows = len(read_year(response.content, year))
            files[year] = (url, response, n_rows)
    manifest.params |= {
        "files": {
            str(year): {"url": url, "last_modified": response.headers.get("last-modified")}
            for year, (url, response, _) in files.items()
        }
    }
    pull_dir = raw_root / SOURCE / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for year, (_, response, _) in files.items():
        path = pull_dir / file_name(year)
        path.write_bytes(response.content)
        paths.append(path)
    manifest.finish(pull_dir, paths, n_records=sum(n for _, _, n in files.values()))
    return pull_dir


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    pulls = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def pull_years(pull_dir: Path) -> list[int]:
    """The years a pull downloaded."""
    return [int(y) for y in json.loads((pull_dir / "manifest.json").read_text())["params"]["years"]]


def read_pull(pull_dir: Path) -> pd.DataFrame:
    """Every year of a pull as one table of California's rows."""
    years = pull_years(pull_dir)
    return pd.concat([read_year(pull_dir / file_name(y), y) for y in years], ignore_index=True)


def county_table(table: pd.DataFrame, counties: dict[str, str]) -> pd.DataFrame:
    """The rows of the project's counties, one per county and year that EPA lists.

    ``counties`` maps each county's name to its FIPS part (``config/project.yaml``). A county
    and year EPA gives no row for has no row here: it is not a zero.
    """
    fips = {_name(name): code for name, code in counties.items()}
    names = {_name(name): name for name in counties}
    rows = table[table[C_COUNTY].map(_name).isin(fips)]
    out = pd.DataFrame(
        {
            "county": rows[C_COUNTY].map(lambda c: names[_name(c)]),
            "fips": rows[C_COUNTY].map(lambda c: fips[_name(c)]),
            "year": rows[C_YEAR].astype(int),
            **{metric_id: rows[column].astype(int) for column, metric_id in FIGURE_IDS.items()},
        },
        columns=TABLE_COLUMNS,
    )
    out = out.sort_values(["county", "year"], ignore_index=True)
    return schemas.county_aqi.validate(out)


def newest_rows(counties: pd.DataFrame) -> pd.DataFrame:
    """Each county at its own newest year that has a row."""
    newest = counties.sort_values("year").drop_duplicates("county", keep="last")
    return newest.set_index("county")


def measures(
    counties: pd.DataFrame,
    sites: gpd.GeoDataFrame | pd.DataFrame,
    fips: dict[str, str],
    *,
    pull_id: str,
    years: list[int],
    url: str = PAGE,
) -> pd.DataFrame:
    """``site_metrics`` rows: each landfill's county at the county's newest year with a row.

    The county comes from the registry (``sites.csv``), never from the outline, so the rows do
    not change when an outline is redrawn and are not marked unchecked for a provisional one. A
    county with no row in any of ``years`` gets only its name, which the page shows with every
    other measure "not listed".
    """
    newest = newest_rows(counties)
    rows = []
    for site in sites.itertuples():
        county = site.county
        if county not in fips:
            raise ValueError(f"{site.site_id}: county {county!r} is in no region")
        cells: list[tuple[str, float | None, str | None]] = [(COUNTY, None, f"{county} County")]
        if county in newest.index:
            row = newest.loc[county]
            cells.append((YEAR, float(row["year"]), None))
            cells += [(m, float(row[m]), None) for m in FIGURE_IDS.values()]
        rows += [
            {
                "site_id": site.site_id,
                "metric_id": metric_id,
                "period": aqs.period(years),
                "source": SOURCE,
                "value": value,
                "value_text": text,
                "unit": UNITS[metric_id],
                "kind": "context",
                "confirmed": True,
                "source_id": f"{STATE_FIPS}-{fips[county]}",
                "url": url,
                "pull_id": pull_id,
            }
            for metric_id, value, text in cells
        ]
    out = pd.DataFrame(rows, columns=[*schemas.site_metrics.columns, "pull_id"])
    return schemas.site_metrics.validate(out)
