"""The air pollutants each landfill reports through its air district to the state (ADR 0033).

California's air districts report the emissions of every permitted facility to the California
Air Resources Board (CARB), which keeps them in its emission inventory database (CEIDARS) and
serves them through its Facility Search Tool. Checked live on 2026-12-04:

- The tool's form, ``facinfo.php``, offers one database year at a time; 2024 was the newest.
- A county's list of facilities, ``faccrit_output.csv``, gives each facility record's district,
  id, name, street address, city and industry code (SIC). A facility id is assigned by its
  district, so a record is keyed by county, air basin, district and id together.
- A facility's own detail, ``facdet_output.csv``, gives its criteria pollutants in tons a year
  (``sort=C``) and its toxic air contaminants in pounds a year, one row per substance
  (``sort=T``). CARB's reporting guidelines for air districts (2026 edition) say criteria
  pollutants are reported in tons per year and toxics in pounds per year, with "2000 lbs in a
  ton". The detail page warns that the toxic data "may come from various years".
- The Bay Area Air District publishes its own workbook, "Toxic Air Contaminant Inventory for
  2024", of every permitted facility's toxic emissions in pounds a year, as reported to CARB.
  It is read here only to check whether CARB's toxic figures for a Bay Area landfill are the
  district's figures for that year. Its figures are not shown.

Only figures are read. Nothing about health risk is downloaded: the tool's toxics list export
(``factox_output.csv``) carries risk and prioritisation columns and is never requested.

Each landfill is matched to one facility record by hand in
``data/registry/carb_facility_crosswalk.csv``. Separate records at the same address (an energy
plant, a compost site) are never added to it. Nothing is converted.
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from urllib.parse import urlencode

import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest

CRITERIA_SOURCE = "carb-criteria"  # keys of config/data_terms.yaml
TOXICS_SOURCE = "carb-toxics"
DISTRICT_SOURCE = "baaqmd-tac"
CARB_RAW = "carb-inventory"  # the raw folder of a pull from CARB's Facility Search Tool

TOOL = "https://www.arb.ca.gov/app/emsinv/iframe/facinfo/"
FORM = TOOL + "facinfo.php"
LIST = TOOL + "faccrit_output.csv"
DETAIL = TOOL + "facdet_output.csv"
PAGE = TOOL + "facdet.php"  # the facility's own page, which the website links to

# The Bay Area Air District's workbook, as its Toxic Air Contaminants page linked it on
# 2026-12-04 (posted 2026-06-16). A newer inventory is a new address: check that page.
DISTRICT_PAGE = "https://www.baaqmd.gov/about-air-quality/emission-inventory/toxic-air-contaminants"
DISTRICT_YEAR = 2024
DISTRICT_WORKBOOK = (
    "https://www.baaqmd.gov/~/media/files/engineering/air-toxics-annual-report/2026/"
    "toxic-air-contaminant-inventory-for-2024-xlsx.xlsx"
)
DISTRICT_HEADER = (
    "County",
    "City",
    "Plant Name",
    "Facility Number",
    "Address",
    "Zip Code",
    "SIC Code",
    "Longitude",
    "Latitude",
    "Pollutant Code",
    "Pollutant",
    "Emissions pounds/year",
)
BAY_AREA = "BA"  # CARB's code for the Bay Area air district

# The exact first line of each export. Anything else (an error page, a changed layout) stops.
LIST_HEADER = (
    '"CO","AB","FACID","DIS","FNAME","FSTREET","FCITY","FZIP","FSIC","COID","DISN","CHAPIS",'
    '"CERR_CODE","TOGT","ROGT","COT","NOXT","SOXT","PMT","PM10T"'
)
CRITERIA_HEADER = '"POLLUTANT ID","POLLUTANT NAME","EMISSIONS_TONS_YR"'
TOXICS_HEADER = '"FACID","CO","AB","DIS","POLLUTANT_ID","POLLUTANT","EMISSIONS_LBS_YR"'

TONS = "short tons/yr"
POUNDS = "lb/yr"
BOM = chr(0xFEFF)  # a byte-order mark some exports may start with
RECORD = "carb_facility_record"
# metric id -> CARB's pollutant name in the criteria detail, in the order of config/metrics.yaml.
# PM, PM10 and PM2.5 share one pollutant id there, so the name is the key.
CRITERIA: dict[str, str] = {
    "carb_tog": "TOG",
    "carb_rog": "ROG",
    "carb_co": "CO",
    "carb_nox": "NOX",
    "carb_sox": "SOX",
    "carb_pm10": "PM10",
    "carb_pm25": "PM2.5",
}
# metric id -> CAS number in the toxics detail. The eight substances are those listed for nearly
# every matched landfill in the 2024 pull (ADR 0033), not chosen by size or by toxicity.
TOXICS: dict[str, str] = {
    "carb_h2s": "7783064",
    "carb_benzene": "71432",
    "carb_vinyl_chloride": "75014",
    "carb_toluene": "108883",
    "carb_xylenes": "1330207",
    "carb_ethylbenzene": "100414",
    "carb_perc": "127184",
    "carb_hexane": "110543",
}


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _get(client: httpx.Client, url: str) -> httpx.Response:
    r = client.get(url, timeout=120)
    r.raise_for_status()
    return r


def newest_year(form: str) -> int:
    """The database year the tool's form selects by default: its newest."""
    found = re.findall(r"<option\s+value=(\d{4})\s+selected", form)
    if len(found) != 1:
        raise ValueError(f"expected one selected database year on {FORM}, found {len(found)}")
    return int(found[0])


def list_url(year: int, county: str) -> str:
    """Every facility record of one county in one database year, as CARB's list export."""
    q = {"dbyr": year, "ab_": "", "dis_": "", "co_": county, "fname_": "", "city_": "",
         "sort": "FacilityNameA", "fzip_": "", "fsic_": "", "facid_": "", "all_fac": "C",
         "chapis_only": "", "CERR": "", "dd": ""}  # fmt: skip
    return f"{LIST}?{urlencode(q)}"


def _facility(year: int, county: str, basin: str, district: str, facility_id: str) -> dict:
    return {"dbyr": year, "ab_": basin, "dis_": district, "co_": county, "facid_": facility_id}


def detail_url(
    year: int, county: str, basin: str, district: str, facility_id: str, part: str
) -> str:
    """One facility's criteria (``part="C"``) or toxics (``part="T"``) detail export."""
    q = {**_facility(year, county, basin, district, facility_id), "fname_": "", "city_": "",
         "sort": part, "fzip_": "", "fsic_": "", "all_fac": "", "chapis_only": "", "CERR": "",
         "dd": ""}  # fmt: skip
    return f"{DETAIL}?{urlencode(q)}"


def page_url(year: int, county: str, basin: str, district: str, facility_id: str) -> str:
    """The facility's page in CARB's tool."""
    return (
        f"{PAGE}?{urlencode({**_facility(year, county, basin, district, facility_id), 'dd': ''})}"
    )


def _check(text: str, header: str, what: str, *, may_be_empty: bool = False) -> str:
    """The export, if it starts with its usual header line. A toxics detail for a record that
    lists no toxic substance is a few blank lines with no header (seen 2026-12-04), so that one
    export may be blank; any other text that lacks the header stops the pull."""
    if may_be_empty and not text.strip():
        return text
    first = text.lstrip(BOM).splitlines()[0].strip() if text.strip() else ""
    if first != header:
        raise ValueError(
            f"CARB's {what} export does not start with its usual header: {first[:80]!r}"
        )
    return text


def read_crosswalk(path: Path) -> pd.DataFrame:
    """The hand-kept match of registry sites to CARB facility records. One record may belong
    to one site only."""
    xw = pd.read_csv(path, dtype=str, keep_default_na=False)
    xw["confirmed"] = xw["confirmed"].str.lower() == "true"
    keys = ["carb_county", "carb_air_basin", "carb_district", "carb_facility_id"]
    matched = xw[xw["carb_facility_id"] != ""]
    partial = matched[(matched[keys] == "").any(axis=1)]
    if len(partial):
        raise ValueError(
            f"crosswalk rows {sorted(partial['site_id'])} lack a county, basin or district"
        )
    repeated = matched[matched.duplicated(keys[2:], keep=False)]
    if len(repeated):
        raise ValueError(
            f"CARB records matched to more than one site: {sorted(repeated['site_id'])}"
        )
    return xw


def matched(crosswalk: pd.DataFrame) -> pd.DataFrame:
    return crosswalk[crosswalk["carb_facility_id"] != ""]


def pull(crosswalk: pd.DataFrame, raw_root: Path, client: httpx.Client | None = None) -> Path:
    """Download the county lists and each matched record's two detail exports, newest year.

    Everything is fetched and checked before the folder is made, so a failed pull, or a tool
    that answers with an error page, leaves nothing behind.
    """
    m = matched(crosswalk)
    manifest = PullManifest.start(CARB_RAW, TOOL, {"facilities": len(m)})
    files: dict[str, str] = {}
    with client or httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as c:
        year = newest_year(_get(c, FORM).text)
        for county in sorted(set(m["carb_county"]), key=int):
            text = _get(c, list_url(year, county)).content.decode("latin-1")
            files[f"list/county-{county}.csv"] = _check(text, LIST_HEADER, "facility list")
        for r in m.itertuples():
            key = (year, r.carb_county, r.carb_air_basin, r.carb_district, r.carb_facility_id)
            stem = f"detail/{r.carb_district}-{r.carb_facility_id}"
            text = _get(c, detail_url(*key, "C")).content.decode("latin-1")
            files[f"{stem}-criteria.csv"] = _check(text, CRITERIA_HEADER, "criteria detail")
            text = _get(c, detail_url(*key, "T")).content.decode("latin-1")
            files[f"{stem}-toxics.csv"] = _check(
                text, TOXICS_HEADER, "toxics detail", may_be_empty=True
            )
    manifest.params |= {
        "database_year": year,
        "list_request": list_url(year, "<county>"),
        "detail_request": detail_url(year, "<county>", "<basin>", "<district>", "<id>", "<C|T>"),
    }
    pull_dir = raw_root / CARB_RAW / manifest.pull_id
    paths = []
    for name, text in files.items():
        path = pull_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="latin-1")
        paths.append(path)
    manifest.finish(pull_dir, paths, n_records=len(files))
    return pull_dir


def read_district_workbook(content: bytes | Path, year: int = DISTRICT_YEAR) -> pd.DataFrame:
    """The sheet ``<year> TAC Inventory``, checked for its header row. Its notes sheet and the
    district-wide totals are not read."""
    source = io.BytesIO(content) if isinstance(content, bytes) else content
    raw = pd.read_excel(source, sheet_name=f"{year} TAC Inventory", header=None, dtype=object)
    found = [
        i for i, row in raw.iterrows() if tuple(row.iloc[: len(DISTRICT_HEADER)]) == DISTRICT_HEADER
    ]
    if len(found) != 1:
        raise ValueError(
            "the Air District's workbook has no single header row; its layout has changed"
        )
    table = raw.iloc[found[0] + 1 :, : len(DISTRICT_HEADER)]
    table.columns = list(DISTRICT_HEADER)
    return table.dropna(how="all").reset_index(drop=True)


def pull_district(raw_root: Path, client: httpx.Client | None = None) -> Path:
    """Download the Bay Area Air District's toxic inventory workbook into its own raw folder."""
    manifest = PullManifest.start(DISTRICT_SOURCE, DISTRICT_PAGE, {"year": DISTRICT_YEAR})
    with client or httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as c:
        response = _get(c, DISTRICT_WORKBOOK)
    table = read_district_workbook(response.content)
    manifest.params |= {
        "file_url": DISTRICT_WORKBOOK,
        "last_modified": response.headers.get("last-modified"),
    }
    pull_dir = raw_root / DISTRICT_SOURCE / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    path = pull_dir / f"tac-inventory-{DISTRICT_YEAR}.xlsx"
    path.write_bytes(response.content)
    manifest.finish(pull_dir, [path], n_records=len(table))
    return pull_dir


def finished_pulls(raw_root: Path, source: str) -> list[Path]:
    """Pull directories of one raw folder that have a manifest, oldest first."""
    pulls = sorted((raw_root / source).glob(f"{source}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def pull_details(pull_dir: Path) -> dict:
    return json.loads((pull_dir / "manifest.json").read_text())["params"]


def _rows(path: Path, header: str, what: str) -> list[dict]:
    blank_ok = header == TOXICS_HEADER
    text = _check(path.read_text(encoding="latin-1"), header, what, may_be_empty=blank_ok)
    return [
        {k: (v or "").strip() for k, v in r.items()}
        for r in csv.DictReader(io.StringIO(text.lstrip(BOM)))
        if any((v or "").strip() for v in r.values())
    ]


def tables(pull_dir: Path, crosswalk: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The matched records and their figures, from one pull, each row with its ``site_id``.

    ``records`` is one row per matched record as CARB's county list gives it (the risk-free
    columns only); a record the list no longer holds is left out here and named by
    ``missing_records``. ``criteria`` and ``toxics`` keep every row of the detail exports, as
    CARB wrote them, beside a typed figure.
    """
    year = int(pull_details(pull_dir)["database_year"])
    listed = pd.DataFrame(
        [
            r
            for p in sorted((pull_dir / "list").glob("*.csv"))
            for r in _rows(p, LIST_HEADER, "list")
        ]
    )
    m = matched(crosswalk)
    records, criteria, toxics = [], [], []
    for r in m.itertuples():
        hit = listed[
            (listed["CO"] == r.carb_county)
            & (listed["AB"] == r.carb_air_basin)
            & (listed["DIS"] == r.carb_district)
            & (listed["FACID"] == r.carb_facility_id)
        ]
        if len(hit) != 1:
            continue
        h = hit.iloc[0]
        records.append(
            {
                "site_id": r.site_id,
                "county": r.carb_county,
                "air_basin": r.carb_air_basin,
                "district": r.carb_district,
                "facility_id": r.carb_facility_id,
                "name": h["FNAME"],
                "street": h["FSTREET"],
                "city": h["FCITY"],
                "zip": h["FZIP"],
                "sic": h["FSIC"],
                "district_name": h["DISN"],
                "confirmed": bool(r.confirmed),
                "year": year,
                "url": page_url(
                    year, r.carb_county, r.carb_air_basin, r.carb_district, r.carb_facility_id
                ),
            }
        )
        stem = pull_dir / "detail" / f"{r.carb_district}-{r.carb_facility_id}"
        for row in _rows(stem.with_name(stem.name + "-criteria.csv"), CRITERIA_HEADER, "criteria"):
            criteria.append(
                {
                    "site_id": r.site_id,
                    "district": r.carb_district,
                    "facility_id": r.carb_facility_id,
                    "pollutant_id": row["POLLUTANT ID"],
                    "pollutant": row["POLLUTANT NAME"],
                    "figure_as_written": row["EMISSIONS_TONS_YR"],
                    "tons_yr": pd.to_numeric(row["EMISSIONS_TONS_YR"], errors="coerce"),
                    "year": year,
                }
            )
        for row in _rows(stem.with_name(stem.name + "-toxics.csv"), TOXICS_HEADER, "toxics"):
            toxics.append(
                {
                    "site_id": r.site_id,
                    "district": r.carb_district,
                    "facility_id": r.carb_facility_id,
                    "cas": row["POLLUTANT_ID"],
                    "pollutant": row["POLLUTANT"],
                    "figure_as_written": row["EMISSIONS_LBS_YR"],
                    "lb_yr": pd.to_numeric(row["EMISSIONS_LBS_YR"], errors="coerce"),
                    "year": year,
                }
            )

    return {
        name: schema.validate(pd.DataFrame(rows, columns=list(schema.columns)))
        for name, rows, schema in (
            ("records", records, schemas.carb_records),
            ("criteria", criteria, schemas.carb_criteria),
            ("toxics", toxics, schemas.carb_toxics),
        )
    }


def missing_records(got: dict[str, pd.DataFrame], crosswalk: pd.DataFrame) -> list[str]:
    """Sites whose matched record this pull's county lists do not hold."""
    return sorted(set(matched(crosswalk)["site_id"]) - set(got["records"]["site_id"]))


def district_toxics(path: Path, crosswalk: pd.DataFrame, year: int = DISTRICT_YEAR) -> pd.DataFrame:
    """The Air District's rows for the landfills matched to a Bay Area record."""
    table = read_district_workbook(path, year)
    ids = matched(crosswalk)
    ids = ids[ids["carb_district"] == BAY_AREA][["site_id", "carb_facility_id"]]
    table["Facility Number"] = table["Facility Number"].map(
        lambda v: str(int(v)) if pd.notna(v) else ""
    )
    df = table.merge(ids, left_on="Facility Number", right_on="carb_facility_id")
    out = pd.DataFrame(
        {
            "site_id": df["site_id"],
            "facility_id": df["Facility Number"],
            "plant_name": df["Plant Name"].astype(str).str.strip(),
            "address": df["Address"].astype(str).str.strip(),
            "city": df["City"].astype(str).str.strip(),
            "pollutant_code": df["Pollutant Code"].map(
                lambda v: str(int(v)) if pd.notna(v) else ""
            ),
            "pollutant": df["Pollutant"].astype(str).str.strip(),
            "lb_yr": pd.to_numeric(df["Emissions pounds/year"], errors="coerce"),
            "year": year,
        }
    )
    return schemas.district_toxics.validate(out.reset_index(drop=True))


def check_toxics(toxics: pd.DataFrame, district: pd.DataFrame) -> pd.DataFrame:
    """For each Bay Area landfill, whether CARB's toxic figures are the district's own figures
    for its inventory year: the same substances, each with the same figure."""
    rows = []
    for site_id, mine in district.groupby("site_id"):
        carb = toxics[toxics["site_id"] == site_id].set_index("cas")["lb_yr"]
        own = mine.set_index("pollutant_code")["lb_yr"]
        both = carb.index.intersection(own.index)
        same = sum(
            abs(carb[c] - own[c]) <= 1e-6 * max(1.0, abs(own[c]))
            for c in both
            if pd.notna(carb[c]) and pd.notna(own[c])
        )
        rows.append(
            {
                "site_id": site_id,
                "facility_id": mine["facility_id"].iloc[0],
                "carb_substances": len(carb),
                "district_substances": len(own),
                "same_figures": int(same),
                "agree": len(carb) == len(own) == len(both) == same,
            }
        )
    cols = [
        "site_id",
        "facility_id",
        "carb_substances",
        "district_substances",
        "same_figures",
        "agree",
    ]
    return pd.DataFrame(rows, columns=cols)


def record_text(rec: pd.Series) -> str:
    """The facility record as CARB names it: name, street, city, id and district."""
    parts = [p for p in (rec["name"], rec["street"], rec["city"]) if p]
    text = ", ".join(parts) + f" (facility {rec['facility_id']}, {rec['district_name']})"
    return re.sub(r"\s+", " ", text)


def measures(got: dict[str, pd.DataFrame], *, pull_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``site_metrics`` rows for each matched record, under CARB's database year.

    The record itself is one row (its name and address, as text), then the seven criteria
    pollutants in short tons a year and the eight toxic substances in pounds a year. A pollutant
    the record does not list gives no row, so the page reads "not listed", never zero. A 0 that
    CARB lists stays 0. A figure that is not a number, or a pollutant listed twice for one
    record, gives no row and is returned with the reason.
    """
    records = got["records"].set_index("site_id")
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
                "confirmed": bool(rec["confirmed"]),
                "source_id": f"{rec['district']}-{rec['facility_id']}",
                "url": rec["url"],
                "pull_id": pull_id,
            }
        )

    for site_id, rec in records.iterrows():
        add(str(site_id), RECORD, CRITERIA_SOURCE, "text", text=record_text(rec))

    for table, key, wanted, source, unit, figure in (
        ("criteria", "pollutant", CRITERIA, CRITERIA_SOURCE, TONS, "tons_yr"),
        ("toxics", "cas", TOXICS, TOXICS_SOURCE, POUNDS, "lb_yr"),
    ):
        df = got[table]
        df = df[df["site_id"].isin(records.index)]
        for metric_id, code in wanted.items():
            hits = df[df[key] == code]
            twice = hits.duplicated("site_id", keep=False)
            bad = hits[figure].isna()
            for reason, mask in (("listed more than once", twice), ("not a number", bad & ~twice)):
                if mask.any():
                    left_out.append(
                        {"metric_id": metric_id, "reason": reason, "rows": int(mask.sum())}
                    )
            for h in hits[~twice & ~bad].itertuples():
                add(h.site_id, metric_id, source, unit, value=float(getattr(h, figure)))

    columns = [*schemas.site_metrics.columns, "pull_id"]
    out = pd.DataFrame(rows, columns=columns)
    out = out.sort_values(["site_id", "metric_id"]).reset_index(drop=True)
    gone = pd.DataFrame(left_out, columns=["metric_id", "reason", "rows"])
    return schemas.site_metrics.validate(out), gone
