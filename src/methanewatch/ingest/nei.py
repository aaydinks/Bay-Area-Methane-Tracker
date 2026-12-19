"""The air pollutants in EPA's National Emissions Inventory for each landfill's record (ADR 0050).

EPA builds the National Emissions Inventory (NEI) every three years from what state, local and
tribal air agencies submit, and fills some gaps with its own estimates. Checked live on
2026-12-19:

- The newest inventory is the 2023 NEI. Its "Supporting Data and Summaries" page (last updated
  2026-10-28) links a "Facility-level by Pollutant" file. The link served on 2026-12-19 is
  ``eis_report_38234_2023NEI_facility_summary_21jul2026.zip`` (38.7 MB, no login); the older
  name beside it answers 404. A newer release is a new address: check the page.
- The zip holds ``criteria_38234.txt`` (the report's settings: data set 2023NEI, annual,
  routine emissions) and ``emis_sum_fac_38234.csv``, one row per facility and pollutant for the
  whole country, with the facility's EIS id, the program system that submitted it, the agency's
  own facility id, its name and address, the pollutant, the total, its unit (``TON`` or ``LB``),
  and the data sets the figure came from.
- In California nearly every point record comes from CARB (program system ``CARB``), and its
  agency facility id is CARB's key run together: county (two digits), air basin (two), district
  (two) and the district's facility id, as in ``4313039013`` for Bay Area facility 9013 in Santa
  Clara County. The codes below were read off the records already matched by address in
  ``carb_facility_crosswalk.csv`` (ADR 0033).
- The data set says who made a figure. ``2023CARB`` is California's own submission. EPA's
  technical support document for the 2023 NEI (section 3.2.2, table 3.1) names the rest:
  ``2023EPA_LF`` is EPA's landfill estimate from the methane reported to the Greenhouse Gas
  Reporting Program and default gas concentrations; ``2023EPA_HAPAug`` and
  ``2023EPA_HAPAug-PMAug`` are hazardous air pollutants EPA worked out from the agency's
  criteria pollutants by emission factor ratios; ``2023EPA_PMaug`` fills in parts of particulate
  matter. A figure is shown only when the agency's own submission is its only data set.
- Units: the same document (section 3.6) turns metric tonnes into "tons" by multiplying by
  1.1023, so ``TON`` is the short ton; ``LB`` is the pound. Nothing is converted here.

The file's outlier columns (outlier minimum and maximum, the outlier flag, the national maximum)
set each figure against a threshold. They are dropped as the file is read and never stored.

Each landfill is matched to one NEI record by hand in ``data/registry/nei_facility_crosswalk.csv``.
A match is confirmed only when the record is the CARB record matched to the landfill by address,
in CARB's crosswalk or, for a Bay Area record, in ECHO's under the air district's site number.
Records at the same address that belong to someone else (an energy plant, a compost site) and
EPA's own estimate records for a landfill are named in the notes and never added in.
"""

from __future__ import annotations

import io
import re
import shutil
import zipfile
from pathlib import Path

import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest

RAW = "epa-nei"  # the raw folder of a pull
CRITERIA_SOURCE = "epa-nei-criteria"  # keys of config/data_terms.yaml
TOXICS_SOURCE = "epa-nei-toxics"

PAGE = "https://www.epa.gov/air-emissions-inventories/2023-nei-supporting-data-and-summaries"
DOWNLOAD = (
    "https://gaftp.epa.gov/air/nei/2023/data_summaries/"
    "eis_report_38234_2023NEI_facility_summary_21jul2026.zip"
)
ARCHIVE = "2023NEI_facility_summary.zip"
DATA_FILE = "emis_sum_fac_38234.csv"
SETTINGS_FILE = "criteria_38234.txt"
STATE = "CA"
CHUNK = 250_000

# The exact first line of the data file. Anything else (a changed layout, an error page) stops.
HEADER = (
    "epa region code,state,fips state code,tribal name,fips code,county,eis facility id,"
    "program system code,agency facility id,tri facility id,company name,site name,"
    "primary naics code,primary naics description,facility source type,site latitude,"
    "site longitude,address,city,zip code,postal abbreviation,reporting period,"
    "emissions operating type,pollutant code,pollutant desc,pollutant type(s),hap type,"
    "total emissions,emissions uom,data set,source data set list,outlier minimum,"
    "outlier maximum,outlier?,national maximum"
)
# Columns that compare a figure with a threshold. Never read into a table.
DROPPED = ("outlier minimum", "outlier maximum", "outlier?", "national maximum")

# CARB's codes for the air basins and districts of the registry, as they appear inside the
# NEI's agency facility id (read off the records matched by address; ADR 0050).
BASIN_CODES = {"SF": "13", "SJV": "14", "SV": "16"}
DISTRICT_CODES = {"BA": "03", "SAC": "24", "SJU": "30", "YS": "35"}

TONS = "short tons/yr"
POUNDS = "lb/yr"
UNITS = {TONS: "TON", POUNDS: "LB"}  # the file's own word for each unit
RECORD = "nei_facility_record"
# metric id -> the NEI pollutant code, in the order of config/metrics.yaml. Particulate matter
# is the primary figure (filterable plus condensable): EPA's caveats tell users to use it.
CRITERIA: dict[str, str] = {
    "nei_voc": "VOC",
    "nei_co": "CO",
    "nei_nox": "NOX",
    "nei_so2": "SO2",
    "nei_pm10": "PM10-PRI",
    "nei_pm25": "PM25-PRI",
}
# The substances that at least 19 of the 25 confirmed records list in California's own
# submission for 2023 (ADR 0050), most listed first; not chosen by size or by toxicity.
TOXICS: dict[str, str] = {
    "nei_vinyl_chloride": "75014",
    "nei_h2s": "7783064",
    "nei_hexane": "110543",
    "nei_perc": "127184",
    "nei_ethylbenzene": "100414",
    "nei_tce": "79016",
    "nei_edc": "107062",
}


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _download(url: str, path: Path, client: httpx.Client | None = None) -> str | None:
    """Stream the file to ``path``; the server's Last-Modified date, if it gives one."""
    with (
        client or httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as c,
        c.stream("GET", url, timeout=900) as r,
    ):
        r.raise_for_status()
        with path.open("wb") as fh:
            for block in r.iter_bytes(1 << 20):
                fh.write(block)
        return r.headers.get("last-modified")


def settings(archive: Path) -> dict[str, str]:
    """The report's own settings, from the small text file beside the data."""
    with zipfile.ZipFile(archive) as z:
        text = z.read(SETTINGS_FILE).decode("latin-1")
    found = {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            found[key.strip()] = value.strip()
    return found


def inventory_year(archive: Path) -> int:
    """The inventory year, from the report's data set (``2023NEI``)."""
    data_set = settings(archive).get("Data Set", "")
    m = re.fullmatch(r"(\d{4})NEI", data_set)
    if not m:
        raise ValueError(f"the NEI file names no inventory year: data set {data_set!r}")
    return int(m.group(1))


def check_archive(archive: Path) -> None:
    """Stop unless the zip holds both files and the data file starts with its usual header."""
    with zipfile.ZipFile(archive) as z:
        missing = sorted({DATA_FILE, SETTINGS_FILE} - set(z.namelist()))
        if missing:
            raise ValueError(f"the NEI file no longer holds {missing}")
        with z.open(DATA_FILE) as fh:
            first = fh.readline().decode("latin-1").lstrip(chr(0xFEFF)).strip()
    if first != HEADER:
        raise ValueError(f"the NEI data file does not start with its usual header: {first[:80]!r}")


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    pulls = sorted((raw_root / RAW).glob(f"{RAW}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def pull(raw_root: Path, client: httpx.Client | None = None) -> Path:
    """Save the facility-level file as served, checked first. A failed pull leaves nothing."""
    manifest = PullManifest.start(RAW, PAGE, {"file_url": DOWNLOAD})
    pull_dir = raw_root / RAW / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    path = pull_dir / ARCHIVE
    try:
        modified = _download(DOWNLOAD, path, client)
        check_archive(path)
        year = inventory_year(path)
        found = settings(path)
    except BaseException:
        shutil.rmtree(pull_dir, ignore_errors=True)
        raise
    manifest.params |= {
        "last_modified": modified,
        "inventory_year": year,
        "data_set": found.get("Data Set"),
        "report_type": found.get("Report Type"),
    }
    manifest.finish(pull_dir, [path], n_records=1)
    return pull_dir


def read_state(archive: Path, state: str = STATE) -> pd.DataFrame:
    """Every row of one state, as text, without the outlier columns. Read in chunks."""
    check_archive(archive)
    parts = []
    with zipfile.ZipFile(archive) as z, z.open(DATA_FILE) as fh:
        text = io.TextIOWrapper(fh, encoding="latin-1")
        for chunk in pd.read_csv(text, dtype=str, keep_default_na=False, chunksize=CHUNK):
            parts.append(chunk.loc[chunk["state"] == state].drop(columns=list(DROPPED)))
    return pd.concat(parts, ignore_index=True)


def state_records(rows: pd.DataFrame) -> pd.DataFrame:
    """One row per facility record of the state: the list a match is checked against."""
    cols = {
        "eis facility id": "eis_facility_id",
        "program system code": "program_system",
        "agency facility id": "agency_facility_id",
        "company name": "company",
        "site name": "site_name",
        "address": "address",
        "city": "city",
        "zip code": "zip",
        "county": "county",
        "primary naics code": "naics",
        "facility source type": "source_type",
    }
    out = rows.drop_duplicates("eis facility id")[list(cols)].rename(columns=cols)
    return out.sort_values("eis_facility_id", key=lambda s: s.astype(int)).reset_index(drop=True)


def carb_key(county: str, basin: str, district: str, facility_id: str) -> str:
    """CARB's facility key as the NEI writes it: county, basin, district, then the district's id."""
    return f"{int(county):02d}{BASIN_CODES[basin]}{DISTRICT_CODES[district]}{facility_id}"


def echo_confirms(echo: pd.DataFrame | None, site_id: str, district: str, facility_id: str) -> bool:
    """Whether ECHO's crosswalk matches the landfill by address to the air district's own site
    with this number. A Bay Area air programme id ends in the district's site number, as
    ``CABAA00006085A9013`` is site A9013 (ADR 0032), and that number is CARB's facility id."""
    if echo is None or district != "BA":
        return False
    rows = echo[(echo["site_id"] == site_id) & echo["confirmed"]]
    return bool(rows["air_id"].str.endswith(f"A{facility_id}").any())


def read_crosswalk(
    path: Path, carb: pd.DataFrame, echo: pd.DataFrame | None = None
) -> pd.DataFrame:
    """The hand-kept match of registry sites to NEI records, checked against the CARB match.

    ``carb`` is ``carb_facility_crosswalk.csv`` as ``pollutants.read_crosswalk`` reads it, and
    ``echo`` is ``echo_crosswalk.csv`` as ``echo.read_crosswalk`` reads it. A match is confirmed
    only when the NEI record carries the key of the CARB record matched to the landfill, and
    that record is matched to it by address: in CARB's crosswalk, or in ECHO's under the air
    district's site with the same number. An NEI record may belong to one site only.
    """
    xw = pd.read_csv(path, dtype=str, keep_default_na=False)
    xw["confirmed"] = xw["confirmed"].str.lower() == "true"
    matched = xw[xw["eis_facility_id"] != ""]
    repeated = sorted(set(matched.loc[matched["eis_facility_id"].duplicated(), "eis_facility_id"]))
    if repeated:
        raise ValueError(f"NEI records {repeated} are matched to more than one site")
    by_site = carb.set_index("site_id")
    for r in matched[matched["confirmed"]].itertuples():
        if r.site_id not in by_site.index or by_site.loc[r.site_id, "carb_facility_id"] == "":
            raise ValueError(f"{r.site_id}: a confirmed NEI match needs a CARB match")
        c = by_site.loc[r.site_id]
        by_address = c["confirmed"] or echo_confirms(
            echo, r.site_id, c["carb_district"], c["carb_facility_id"]
        )
        if not by_address:
            raise ValueError(f"{r.site_id}: its CARB record is not matched by address, so not this")
        key = carb_key(
            c["carb_county"], c["carb_air_basin"], c["carb_district"], c["carb_facility_id"]
        )
        if r.agency_facility_id != key:
            raise ValueError(
                f"{r.site_id}: NEI agency id {r.agency_facility_id} is not CARB's key {key}"
            )
    return xw


def matched(crosswalk: pd.DataFrame) -> pd.DataFrame:
    return crosswalk[crosswalk["eis_facility_id"] != ""]


def tables(rows: pd.DataFrame, crosswalk: pd.DataFrame, year: int) -> dict[str, pd.DataFrame]:
    """The matched records and every figure the file holds for them, each with its ``site_id``.

    ``records`` is one row per matched record found in the file, with the address the NEI
    gives; the agency id in the file must be the one in the crosswalk. ``figures`` keeps every
    pollutant row as EPA wrote it, beside a typed figure and whether the agency's own submission
    is its only data set.
    """
    m = matched(crosswalk)
    mine = rows[rows["eis facility id"].isin(set(m["eis_facility_id"]))]
    records, figures = [], []
    for r in m.itertuples():
        hit = mine[mine["eis facility id"] == r.eis_facility_id]
        if hit.empty:
            continue
        h = hit.iloc[0]
        if h["agency facility id"] != r.agency_facility_id:
            raise ValueError(
                f"{r.site_id}: NEI record {r.eis_facility_id} carries agency id "
                f"{h['agency facility id']!r}, not {r.agency_facility_id!r}"
            )
        records.append(
            {
                "site_id": r.site_id,
                "eis_facility_id": r.eis_facility_id,
                "program_system": h["program system code"],
                "agency_facility_id": h["agency facility id"],
                "site_name": h["site name"],
                "address": h["address"],
                "city": h["city"],
                "confirmed": bool(r.confirmed),
                "year": year,
            }
        )
        own = f"{year}{h['program system code']}"  # the agency's own submission, as 2023CARB
        figures += [
            {
                "site_id": r.site_id,
                "eis_facility_id": r.eis_facility_id,
                "pollutant_code": p["pollutant code"],
                "pollutant": p["pollutant desc"],
                "pollutant_type": p["pollutant type(s)"],
                "figure_as_written": p["total emissions"],
                "value": pd.to_numeric(p["total emissions"], errors="coerce"),
                "uom": p["emissions uom"],
                "data_sets": p["source data set list"],
                "agency_only": p["source data set list"] == own,
                "year": year,
            }
            for _, p in hit.iterrows()
        ]
    return {
        name: schema.validate(pd.DataFrame(data, columns=list(schema.columns)))
        for name, data, schema in (
            ("records", records, schemas.nei_records),
            ("figures", figures, schemas.nei_figures),
        )
    }


def missing_records(got: dict[str, pd.DataFrame], crosswalk: pd.DataFrame) -> list[str]:
    """Sites whose matched record the file does not hold."""
    return sorted(set(matched(crosswalk)["site_id"]) - set(got["records"]["site_id"]))


def record_text(rec: pd.Series) -> str:
    """The record as the NEI names it: name, street, city, EIS id and the agency's id."""
    parts = [p for p in (rec["site_name"], rec["address"], rec["city"]) if p]
    text = ", ".join(parts) + (
        f" (EIS facility {rec['eis_facility_id']}; CARB facility key {rec['agency_facility_id']})"
    )
    return re.sub(r"\s+", " ", text)


def measures(got: dict[str, pd.DataFrame], *, pull_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``site_metrics`` rows for each confirmed match, under the inventory year.

    The record itself is one row (its name and address, as text), then six criteria pollutants
    in short tons a year and seven other substances in pounds a year. Only a figure the agency
    submitted is written: one that EPA estimated, or added to, gives no row. A pollutant with no
    such figure gives no row, so the page reads "not listed", never zero; a 0 that the agency
    submitted stays 0. A match that waits on a hand check gives no row at all. Every figure
    left off is returned with the reason.
    """
    records = got["records"][got["records"]["confirmed"]].set_index("site_id")
    rows, left_out = [], []

    def add(site_id: str, metric_id: str, source: str, unit: str, value=None, text=None) -> None:
        rec = records.loc[site_id]
        rows.append(
            {
                "site_id": site_id,
                "metric_id": metric_id,
                "period": str(int(rec["year"])),
                "source": source,
                "value": value,
                "value_text": text,
                "unit": unit,
                "kind": "reported",
                "confirmed": True,
                "source_id": rec["eis_facility_id"],
                "url": PAGE,
                "pull_id": pull_id,
            }
        )

    for site_id, rec in records.iterrows():
        add(str(site_id), RECORD, CRITERIA_SOURCE, "text", text=record_text(rec))

    df = got["figures"]
    df = df[df["site_id"].isin(records.index)]
    for wanted, source, unit in (
        (CRITERIA, CRITERIA_SOURCE, TONS),
        (TOXICS, TOXICS_SOURCE, POUNDS),
    ):
        for metric_id, code in wanted.items():
            hits = df[df["pollutant_code"] == code]
            twice = hits.duplicated("site_id", keep=False)
            other_unit = hits["uom"] != UNITS[unit]
            by_epa = ~hits["agency_only"]
            bad = hits["value"].isna()
            reasons = (
                ("listed more than once", twice),
                ("in another unit", other_unit & ~twice),
                ("estimated or added to by EPA", by_epa & ~twice & ~other_unit),
                ("not a number", bad & ~twice & ~other_unit & ~by_epa),
            )
            for reason, mask in reasons:
                if mask.any():
                    left_out.append(
                        {"metric_id": metric_id, "reason": reason, "rows": int(mask.sum())}
                    )
            keep = ~twice & ~other_unit & ~by_epa & ~bad
            for h in hits[keep].itertuples():
                add(h.site_id, metric_id, source, unit, value=float(h.value))

    columns = [*schemas.site_metrics.columns, "pull_id"]
    out = pd.DataFrame(rows, columns=columns)
    out = out.sort_values(["site_id", "metric_id"]).reset_index(drop=True)
    gone = pd.DataFrame(left_out, columns=["metric_id", "reason", "rows"])
    return schemas.site_metrics.validate(out), gone
