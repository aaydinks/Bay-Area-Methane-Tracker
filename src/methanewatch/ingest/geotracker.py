"""Water-monitoring records a landfill files with its regional water board (ADR 0052).

California landfills monitor groundwater and leachate and report to their regional water
board. The State Water Resources Control Board keeps the records in GeoTracker, under its land
disposal program. Checked live on 2026-12-19:

- GeoTracker itself (``geotracker.waterboards.ca.gov``) and the board's groundwater system
  GAMA (``gamagroundwater.waterboards.ca.gov``) answer a script with a browser check (HTTP 403,
  "Just a moment..."). This step does not work around that check and never requests those hosts.
  So the per-county files of monitoring results that those sites offer are not read.
- The board publishes three files on the state's open data portal, ``data.ca.gov``, which
  documents its API for scripts at ``/docs/developer-documentation`` (base address
  ``https://publish.data.ca.gov/api/3/action/``, no login, no key):

  - "GeoTracker Sites": one row per GeoTracker record, with the board's case type and status.
    A landfill is a record of case type ``Land Disposal Site``. The file has no CalRecycle
    number, so each landfill is matched by hand in ``data/registry/geotracker_crosswalk.csv``.
  - "GAMA - All Wells (Location data only)": the wells and sampling points GAMA holds, with
    their source. A point from GeoTracker is named ``<record id>-<point name>``.
  - "GAMA - PFAS (Statewide)": one row per test for a PFAS substance, the only test results of
    GeoTracker's that the portal holds.

Only rows of the matched records are requested, and only the columns named below. The columns
that hold a test's result, its unit and its reporting limit are never requested: this project
shows that a test is on file, not what it found, and compares nothing with any limit.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest, pull_time

SOURCE = "geotracker"  # the key of this source in config/data_terms.yaml
API = "https://publish.data.ca.gov/api/3/action/"
# The portal asks scripts to name themselves; nothing about the project or its owner is sent.
USER_AGENT = "landfill-records-reader (python-httpx)"

# The three files, by the portal's own resource id and name (read 2026-12-19). A file that no
# longer carries its name here stops the pull: the id would then point at something else.
RESOURCES = {
    "sites": ("dc042197-e538-4a8b-9266-9c288aa72dcd", "GeoTracker Sites"),
    "wells": ("805e6762-1b82-48d9-b68f-5d79cca06ace", "GAMA - All Wells (Location data only)"),
    "pfas": ("c7cd50a2-2a68-44a1-8d40-4e767f363964", "GAMA - PFAS (Statewide)"),
}
# The portal's pages for the two datasets the files belong to, which the website links to
SITES_PAGE = "https://data.ca.gov/dataset/ground-water-water-quality-regulatory-information"
RESULTS_PAGE = "https://data.ca.gov/dataset/ground-water-water-quality-results"

CASE_TYPE = "Land Disposal Site"
SITE_FIELDS = (
    "GLOBAL_ID",
    "BUSINESS_NAME",
    "STREET_NUMBER",
    "STREET_NAME",
    "CITY",
    "COUNTY",
    "CASE_TYPE",
    "STATUS",
    "STATUS_DATE",
    "LEAD_AGENCY",
)
WELL_FIELDS = ("gm_well_id", "gm_dataset_name", "gm_data_source", "gm_well_category")
# Which substance was tested for, where and when. Never the result columns.
PFAS_FIELDS = (
    "gm_well_id",
    "gm_chemical_vvl",
    "gm_chemical_name",
    "gm_samp_collection_date",
    "src_well_category",
)
NEVER_READ = ("gm_result", "gm_result_modifier", "gm_reporting_limit", "src_result")
ROW_LIMIT = 32_000  # the most rows the portal returns for one request
IDS_PER_REQUEST = 20
RECORD_ID = re.compile(r"^[A-Z0-9]{6,20}$")
BLANK = ("", "NA", "NaN", "None")

# Measure ids in config/metrics.yaml, each with its unit
RECORD = "water_record"
STATUS = "water_status"
POINTS = "water_points"
PFAS_YEAR = "water_pfas_year"
PFAS_SAMPLES = "water_pfas_samples"
PFAS_SUBSTANCES = "water_pfas_substances"
UNITS = {
    RECORD: "text",
    STATUS: "text",
    POINTS: "count",
    PFAS_YEAR: "year",
    PFAS_SAMPLES: "count",
    PFAS_SUBSTANCES: "count",
}


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _get(client: httpx.Client, action: str, params: dict) -> dict:
    """One call of the portal's API: the ``result`` of a successful answer."""
    r = client.get(API + action, params=params, timeout=180)
    r.raise_for_status()
    body = r.json()
    if not body.get("success"):
        raise ValueError(f"the data portal refused {action}: {body.get('error')}")
    return body["result"]


def _clean(value) -> str | None:
    """A field as text, or None where the file writes one of its blanks."""
    if value is None:
        return None
    text = " ".join(str(value).split())
    return None if text in BLANK else text


def _same(a: str | None, b: str | None) -> bool:
    return " ".join((a or "").upper().split()) == " ".join((b or "").upper().split())


def street(number, name) -> str | None:
    """A record's street as the file writes it, number first; the file's blanks are left out."""
    parts = [p for p in (_clean(number), _clean(name)) if p]
    return " ".join(parts) or None


def read_crosswalk(path: Path) -> pd.DataFrame:
    """The hand-kept match of landfills to GeoTracker land disposal records.

    One record per landfill and one landfill per record. ``confirmed`` is true only where the
    record's street number and street name are those CalRecycle gives for the landfill. Every
    other match is by name and place: it waits for a hand check and gives no figure.
    ``geotracker_name`` and ``geotracker_street`` are the record's own, as the file wrote them
    when the match was made, so a record that has changed since is noticed.
    """
    xw = pd.read_csv(path, dtype=str, keep_default_na=False)
    xw["confirmed"] = xw["confirmed"].str.lower() == "true"
    matched = xw[xw["global_id"] != ""]
    bad = sorted(i for i in matched["global_id"] if not RECORD_ID.match(i))
    if bad:
        raise ValueError(f"not GeoTracker record ids: {bad}")
    repeated = sorted(set(matched.loc[matched["global_id"].duplicated(), "global_id"]))
    if repeated:
        raise ValueError(f"GeoTracker records {repeated} are matched to more than one landfill")
    unmatched_but_confirmed = sorted(xw.loc[xw["confirmed"] & (xw["global_id"] == ""), "site_id"])
    if unmatched_but_confirmed:
        raise ValueError(f"confirmed with no record id: {unmatched_but_confirmed}")
    return xw


def matched(crosswalk: pd.DataFrame) -> pd.DataFrame:
    return crosswalk[crosswalk["global_id"] != ""]


def resource(client: httpx.Client, key: str) -> dict:
    """A file's address and date on the portal, after checking it is still the file named."""
    resource_id, name = RESOURCES[key]
    got = _get(client, "resource_show", {"id": resource_id})
    if got.get("name") != name:
        raise ValueError(
            f"the portal's file {resource_id} is now {got.get('name')!r}, not {name!r}"
        )
    if not got.get("datastore_active"):
        raise ValueError(f"the portal no longer serves the rows of {name!r}")
    return {
        "resource_id": resource_id,
        "name": name,
        "file_url": got.get("url"),
        "last_modified": got.get("last_modified"),
    }


def _checked(rows: list[dict], fields: tuple[str, ...], what: str) -> list[dict]:
    """Rows with exactly the columns asked for. Anything else means the file has changed."""
    for row in rows:
        missing = [f for f in fields if f not in row]
        if missing:
            raise ValueError(f"{what} has no column {missing}; its layout has changed")
    return [{f: row[f] for f in fields} for row in rows]


def land_disposal_sites(client: httpx.Client) -> list[dict]:
    """Every GeoTracker record of case type Land Disposal Site, statewide (about 2,000 rows)."""
    resource_id, name = RESOURCES["sites"]
    got = _get(
        client,
        "datastore_search",
        {
            "resource_id": resource_id,
            "filters": json.dumps({"CASE_TYPE": CASE_TYPE}),
            "fields": ",".join(SITE_FIELDS),
            "limit": ROW_LIMIT,
        },
    )
    rows = got["records"]
    if not rows or len(rows) != got.get("total") or len(rows) >= ROW_LIMIT:
        raise ValueError(f"{name!r} gave {len(rows)} of {got.get('total')} land disposal records")
    return _checked(rows, SITE_FIELDS, name)


def query(key: str, fields: tuple[str, ...], ids: list[str]) -> str:
    """The request for the rows of some records in the wells or the PFAS file.

    A point's name starts with its record's id and a hyphen, and a record id holds no hyphen.
    """
    bad = [i for i in ids if not RECORD_ID.match(i)]
    if bad:
        raise ValueError(f"not GeoTracker record ids: {bad}")
    resource_id, _ = RESOURCES[key]
    listed = ", ".join(f"'{i}'" for i in ids)
    return (
        f'SELECT {", ".join(fields)} FROM "{resource_id}" '
        f"WHERE split_part(gm_well_id, '-', 1) IN ({listed}) ORDER BY gm_well_id"
    )


def rows_for(client: httpx.Client, key: str, fields: tuple[str, ...], ids: list[str]) -> list[dict]:
    """The rows of the given records, a few records a request so no answer is cut short."""
    name = RESOURCES[key][1]
    rows: list[dict] = []
    for start in range(0, len(ids), IDS_PER_REQUEST):
        got = _get(
            client,
            "datastore_search_sql",
            {"sql": query(key, fields, ids[start : start + IDS_PER_REQUEST])},
        )
        if got.get("records_truncated") or len(got["records"]) >= ROW_LIMIT:
            raise ValueError(f"{name!r} cut an answer short; ask for fewer records a request")
        rows += _checked(got["records"], fields, name)
    return rows


def pull(crosswalk: pd.DataFrame, raw_root: Path, client: httpx.Client | None = None) -> Path:
    """Save the land disposal records, and the wells and PFAS tests of the matched records.

    Everything is fetched and checked before the folder is made, so a failed pull leaves
    nothing behind. Rows are asked for every record in the match list, checked by hand or
    not, so the hand check has them to look at; only confirmed matches reach a page.
    """
    ids = sorted(matched(crosswalk)["global_id"])
    manifest = PullManifest.start(SOURCE, API, {"case_type": CASE_TYPE, "global_ids": ids})
    own = client is None
    client = client or httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    try:
        files = {key: resource(client, key) for key in RESOURCES}
        parts = {
            "sites": land_disposal_sites(client),
            "wells": rows_for(client, "wells", WELL_FIELDS, ids),
            "pfas": rows_for(client, "pfas", PFAS_FIELDS, ids),
        }
    finally:
        if own:
            client.close()
    manifest.params |= {
        "files": files,
        "columns": {"sites": SITE_FIELDS, "wells": WELL_FIELDS, "pfas": PFAS_FIELDS},
        "columns_never_requested": NEVER_READ,
    }
    pull_dir = raw_root / SOURCE / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    try:
        paths = []
        for key, rows in parts.items():
            path = pull_dir / f"{key}.json"
            path.write_text(json.dumps(rows, indent=1, sort_keys=True))
            paths.append(path)
        manifest.finish(pull_dir, paths, n_records=sum(len(r) for r in parts.values()))
    except BaseException:
        shutil.rmtree(pull_dir, ignore_errors=True)
        raise
    return pull_dir


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    pulls = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def pull_details(pull_dir: Path) -> dict:
    """What a pull recorded: the files' addresses and dates, and the records it asked for."""
    return json.loads((pull_dir / "manifest.json").read_text())["params"]


def period(pull_dir: Path) -> str:
    """The month (UTC) the files were read, as ``YYYY-MM``: the period every figure carries."""
    return pull_time(pull_dir.name).strftime("%Y-%m")


def read(pull_dir: Path, key: str) -> list[dict]:
    return json.loads((pull_dir / f"{key}.json").read_text())


def sites_table(rows: list[dict]) -> pd.DataFrame:
    """The land disposal records as a table, with the file's blanks made empty."""
    out = pd.DataFrame(
        {
            "global_id": [r["GLOBAL_ID"] for r in rows],
            "name": [_clean(r["BUSINESS_NAME"]) for r in rows],
            "street": [street(r["STREET_NUMBER"], r["STREET_NAME"]) for r in rows],
            "city": [_clean(r["CITY"]) for r in rows],
            "county": [_clean(r["COUNTY"]) for r in rows],
            "status": [_clean(r["STATUS"]) for r in rows],
            "status_date": [(_clean(r["STATUS_DATE"]) or "")[:10] or None for r in rows],
            "lead_agency": [_clean(r["LEAD_AGENCY"]) for r in rows],
        }
    )
    repeated = sorted(set(out.loc[out["global_id"].duplicated(), "global_id"]))
    if repeated:
        raise ValueError(f"the file lists GeoTracker records {repeated} more than once")
    return out


def records(sites: pd.DataFrame, crosswalk: pd.DataFrame) -> pd.DataFrame:
    """One row per matched landfill whose record the file still lists.

    ``as_matched`` is true when the record's name and street are still the ones written in the
    match list. A confirmed match rests on that street, so a record that has changed gives no
    figure until a person has looked at it again.
    """
    got = matched(crosswalk).merge(sites, on="global_id", how="inner")
    got["as_matched"] = [
        _same(r.name, r.geotracker_name) and _same(r.street, r.geotracker_street)
        for r in got.itertuples()
    ]
    return schemas.geotracker_records.validate(
        got[list(schemas.geotracker_records.columns)].reset_index(drop=True)
    )


def not_listed(sites: pd.DataFrame, crosswalk: pd.DataFrame) -> list[str]:
    """Matched landfills whose record the file no longer lists as a land disposal site."""
    xw = matched(crosswalk)
    return sorted(xw.loc[~xw["global_id"].isin(sites["global_id"]), "site_id"])


def _record_of(point_ids: pd.Series) -> pd.Series:
    return point_ids.str.split("-", n=1).str[0]


def sampling_points(rows: list[dict], crosswalk: pd.DataFrame) -> pd.DataFrame:
    """Every well or sampling point the wells file lists under a matched record."""
    got = pd.DataFrame(rows, columns=list(WELL_FIELDS)).rename(
        columns={
            "gm_well_id": "point_id",
            "gm_dataset_name": "dataset",
            "gm_data_source": "data_source",
            "gm_well_category": "category",
        }
    )
    got["global_id"] = _record_of(got["point_id"])
    got = got.drop_duplicates("point_id").merge(
        matched(crosswalk)[["site_id", "global_id"]], on="global_id", how="inner"
    )
    for col in ("dataset", "data_source", "category"):
        got[col] = got[col].map(_clean)
    return schemas.geotracker_points.validate(
        got[list(schemas.geotracker_points.columns)]
        .sort_values(["site_id", "point_id"])
        .reset_index(drop=True)
    )


def pfas_tests(rows: list[dict], crosswalk: pd.DataFrame) -> pd.DataFrame:
    """One row per sampling point, day and PFAS substance tested for under a matched record.

    The file can list a substance twice for one point and day (two laboratories, a repeat). It
    is one test here: what is counted is that the substance was tested for.
    """
    got = pd.DataFrame(rows, columns=list(PFAS_FIELDS)).rename(
        columns={
            "gm_well_id": "point_id",
            "gm_chemical_vvl": "substance_code",
            "gm_chemical_name": "substance",
            "gm_samp_collection_date": "sample_date",
            "src_well_category": "point_kind",
        }
    )
    got["global_id"] = _record_of(got["point_id"])
    got["sample_date"] = pd.to_datetime(got["sample_date"].str[:10], errors="coerce")
    got["point_kind"] = got["point_kind"].map(_clean)
    got = got.dropna(subset=["sample_date"]).drop_duplicates(
        ["point_id", "sample_date", "substance_code"]
    )
    got = got.merge(matched(crosswalk)[["site_id", "global_id"]], on="global_id", how="inner")
    return schemas.geotracker_pfas_tests.validate(
        got[list(schemas.geotracker_pfas_tests.columns)]
        .sort_values(["site_id", "point_id", "sample_date", "substance_code"])
        .reset_index(drop=True)
    )


def record_text(rec) -> str:
    """The record as the board lists it: name, street, town, its id and the board in charge."""
    where = ", ".join(p for p in (rec.name, rec.street, rec.city) if p)
    agency = f", {rec.lead_agency}" if rec.lead_agency else ""
    return f"{where} (GeoTracker record {rec.global_id}{agency})"


def measures(
    recs: pd.DataFrame, points: pd.DataFrame, tests: pd.DataFrame, *, period: str, pull_id: str
) -> pd.DataFrame:
    """``site_metrics`` rows for every landfill whose match is confirmed and unchanged.

    Counts only. A landfill with no point in the wells file, or no PFAS test in the PFAS file,
    gets no row for it, which the pages read as "none listed", never as zero. The PFAS figures
    are for the newest year with a test on file: one year, no series.
    """
    rows = []

    def add(rec, metric_id: str, url: str, value=None, text=None) -> None:
        rows.append(
            {
                "site_id": rec.site_id,
                "metric_id": metric_id,
                "period": period,
                "source": SOURCE,
                "value": value,
                "value_text": text,
                "unit": UNITS[metric_id],
                "kind": "reported",
                "confirmed": True,
                "source_id": rec.global_id,
                "url": url,
                "pull_id": pull_id,
            }
        )

    n_points = points.groupby("site_id")["point_id"].nunique()
    for rec in recs[recs["confirmed"] & recs["as_matched"]].itertuples():
        add(rec, RECORD, SITES_PAGE, text=record_text(rec))
        if rec.status:
            add(rec, STATUS, SITES_PAGE, text=rec.status)
        if rec.site_id in n_points.index:
            add(rec, POINTS, RESULTS_PAGE, float(n_points[rec.site_id]))
        mine = tests[tests["site_id"] == rec.site_id]
        if len(mine):
            year = int(mine["sample_date"].dt.year.max())
            newest = mine[mine["sample_date"].dt.year == year]
            samples = newest.drop_duplicates(["point_id", "sample_date"])
            add(rec, PFAS_YEAR, RESULTS_PAGE, float(year))
            add(rec, PFAS_SAMPLES, RESULTS_PAGE, float(len(samples)))
            add(rec, PFAS_SUBSTANCES, RESULTS_PAGE, float(newest["substance_code"].nunique()))
    out = pd.DataFrame(rows, columns=[*schemas.site_metrics.columns, "pull_id"])
    return schemas.site_metrics.validate(out)
