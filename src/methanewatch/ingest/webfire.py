"""EPA WebFIRE: the twice-yearly reports landfills file under the federal landfill air rule.

Checked live on 2026-12-01:

- A landfill under 40 CFR part 63 subpart AAAA files a report every six months through EPA's
  electronic reporting system. EPA posts each one in its WebFIRE report search, which needs no
  login: https://cfpub.epa.gov/webfire/reports/esearch.cfm
- The search is three pages in one session: choose the report type ("Air Emissions Reports"),
  then the state, rule part and subpart, then read one table of results. For California and
  subpart AAAA it listed 196 reports, the oldest submitted on 2025-01-29.
- Each row links to ``dspERTDocumentDetails.cfm?ID=<number>``, which returns the filed zip
  archive itself. An archive holds EPA's spreadsheet template for the report and sometimes the
  operator's own PDF.
- The template (seen at version 3.00) has one sheet per kind of record. In each sheet one row
  holds the field keys (``RecordId``, ``StartDate_Ex`` and so on), the rows under it that start
  with "e.g.:" are EPA's examples, and the operator's rows follow.

What is read here: the reporting period, the readings and wellhead measurements the operator
lists as over a limit of the rule (with the dates it gives), and the wells or collection system
expansions it lists with their installation dates. Everything is kept as the operator wrote it.
How complete the dates are differs between operators, and a report covers only its six months.

A reading over a limit starts a re-check and repair process under the rule. A count of such
readings is the operator's own statement of what its monitoring found. It is not a finding by
EPA or by the project.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import warnings
import zipfile
from html.parser import HTMLParser
from pathlib import Path

import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest

SOURCE = "epa-webfire"
SEARCH = "https://cfpub.epa.gov/webfire/reports/esearch.cfm"
CHOOSE = "https://cfpub.epa.gov/webfire/reports/esearch2.cfm"
RESULTS = "https://cfpub.epa.gov/webfire/reports/eSearchResults.cfm"
DOCUMENT = "https://cfpub.epa.gov/webfire/FIRE/view/dspERTDocumentDetails.cfm?ID={id}"

# what the search is asked for, in the values its own form uses
REPORT_TYPE = "AER"  # "Air Emissions Reports"
STATE = "CA"
PART = "Part 63"
SUBPART = "Subpart AAAA"  # "NESHAP-AAAA: Municipal Solid Waste Landfills"

LISTING = "listing.html"
LISTING_HEADINGS = (
    "Organization",
    "Facility",
    "City",
    "State",
    "County",
    "Submission Date",
    "Report Type",
    "Report Sub Type",
    "Pollutants",
    "Control Devices",
)
# the column after those reads "Document" above the table and "Document Name" below it
DOCUMENT_HEADING = "Document"

# EPA's spreadsheet template for the report, and the sheets and field keys read from it
TEMPLATE = "63.1981(h)"
KEY = "RecordId"
EXAMPLE = "e.g."
S_COMPANY = "Company_Information"
S_OVER = "Exceedances"
S_WELLS = "Well_Expansion"
COMPANY_KEYS = ("CompanyName", "CityName", "StateFacId", "PeriodStartDate", "PeriodEndDate")
OVER_KEYS = ("RegulatedOperation_Ex", "ParameterLimitations_Ex", "StartDate_Ex", "EndDate_Ex")
# Fields a version of the template may lack: version 2.00 has no concentration.
OVER_NUMBERS = {"lat": "Latitude_Ex", "lon": "Longitude_Ex", "ppm": "Concentration_Ex"}
WELL_KEYS = ("Name_WE", "InstallDate_WE", "Location_WE")
MAX_COLUMNS = 40  # some sheets are formatted out to column 16,382
MAX_MEMBER_BYTES = 300 * 1024 * 1024

# The limit a listed reading is over, from the paragraph of 40 CFR 63.1958 the operator picks.
SURFACE = "surface"
LIMITS = {
    "63.1958(d)": SURFACE,  # surface methane under 500 ppm above background
    "63.1958(c)": "wellhead-temperature",
    "63.1958(b)": "wellhead-pressure",
}
OTHER = "other"

# What a landfill's page shows from a report (ADR 0029): how many rows of each kind it lists.
M_SURFACE = "webfire_surface_over"
M_PRESSURE = "webfire_pressure_over"
M_TEMPERATURE = "webfire_temperature_over"
M_WELLS = "webfire_wells_added"
COUNTED = {
    SURFACE: M_SURFACE,
    "wellhead-pressure": M_PRESSURE,
    "wellhead-temperature": M_TEMPERATURE,
}
MEASURES = (*COUNTED.values(), M_WELLS)
UNIT = "count"
NONE_LISTED = "none listed"


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _send(client: httpx.Client, method: str, url: str, **kwargs) -> httpx.Response:
    r = client.request(method, url, timeout=300, **kwargs)
    r.raise_for_status()
    return r


def search(client: httpx.Client) -> str:
    """The page of results for California landfill reports. The three requests share the
    client's cookies, as the site expects."""
    _send(client, "GET", SEARCH)
    _send(client, "POST", CHOOSE, data={"reporttype": REPORT_TYPE, "Submit": "Submit Search"})
    form = {
        "organization": "",
        "facility": "",
        "startdate": "",
        "enddate": "",
        "state": STATE,
        "city": "",
        "zip": "",
        "CFRpart": PART,
        "CFRSubpart": SUBPART,
        "Submit": "Submit Search",
    }
    return _send(client, "POST", RESULTS, data=form).text


class _Rows(HTMLParser):
    """Every table row of a page as a list of cells: text, the first link and its title."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[dict]] = []
        self._row: list[dict] | None = None
        self._cell: dict | None = None

    def _close_cell(self) -> None:
        if self._cell is not None and self._row is not None:
            self._row.append(self._cell)
        self._cell = None

    def _close_row(self) -> None:
        self._close_cell()
        if self._row:
            self.rows.append(self._row)
        self._row = None

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "tr":
            self._close_row()
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._close_cell()
            self._cell = {"text": [], "href": None, "title": None, "heading": tag == "th"}
        elif tag == "a" and self._cell is not None and self._cell["href"] is None:
            found = dict(attrs)
            self._cell["href"] = found.get("href")
            self._cell["title"] = found.get("title")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th"):
            self._close_cell()
        elif tag == "tr":
            self._close_row()

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell["text"].append(data)


def _words(cell: dict) -> str:
    return " ".join(" ".join(cell["text"]).split())


def parse_listing(page: str) -> pd.DataFrame:
    """One row per listed report: who filed it, where, when, and the number of its document.

    The results table is recognised by its headings, so a changed layout stops the pull rather
    than being read wrongly. A search that finds nothing has no such table and also stops it.
    """
    parser = _Rows()
    parser.feed(page)
    width = len(LISTING_HEADINGS) + 1
    headed = any(
        tuple(_words(c) for c in row[: width - 1]) == LISTING_HEADINGS
        and _words(row[width - 1]).startswith(DOCUMENT_HEADING)
        for row in parser.rows
        if len(row) >= width and row[0]["heading"]
    )
    if not headed:
        raise ValueError(
            "EPA's report search returned no table with the expected headings: "
            "its layout has changed, or the search found nothing"
        )
    records = []
    for row in parser.rows:
        if len(row) < width or row[0]["heading"]:
            continue
        link = row[width - 1]
        number = re.search(r"[?&]ID=(\d+)", link["href"] or "")
        if not number:
            continue
        text = [_words(c) for c in row[:width]]
        records.append(
            {
                "organization": text[0],
                "facility": text[1],
                "city": text[2],
                "state": text[3],
                "county": text[4],
                "submitted": text[5],
                "document_id": number.group(1),
                "file_name": (link["title"] or "").strip(),
            }
        )
    listing = pd.DataFrame.from_records(records)
    if listing.empty:
        raise ValueError("EPA's report search listed no reports")
    listing["submitted"] = pd.to_datetime(listing["submitted"], errors="coerce")
    if listing["submitted"].isna().any():
        raise ValueError("EPA's report search lists a report without a readable submission date")
    return listing.drop_duplicates("document_id").reset_index(drop=True)


def _place(value: object) -> str:
    return " ".join(str(value).upper().split())


def county_name(value: object) -> str:
    """A county as EPA's listing writes it ("SANTA CLARA COUNTY", "SAN BERNARDINO COUNT"),
    without the word county. Blank where the listing names none."""
    name = re.sub(r"\s+COUNT(Y)?$", "", _place(value))
    return "" if name in ("NOT PROVIDED", "UNITED STATES") else name


def read_crosswalk(path: Path) -> pd.DataFrame:
    """The hand-kept match of registry sites to the facility names in EPA's listing.

    A site may be listed under more than one name; a name in one city belongs to one site.
    """
    xw = pd.read_csv(path, dtype=str, keep_default_na=False)
    xw["confirmed"] = xw["confirmed"].str.lower() == "true"
    xw["key"] = [
        (_place(f), _place(c))
        for f, c in zip(xw["webfire_facility"], xw["webfire_city"], strict=True)
    ]
    matched = xw[xw["webfire_facility"] != ""]
    repeated = sorted({k for k in matched.loc[matched["key"].duplicated(), "key"]})
    if repeated:
        raise ValueError(f"EPA facilities {repeated} are matched more than once")
    return xw


def match(listing: pd.DataFrame, crosswalk: pd.DataFrame) -> pd.DataFrame:
    """The listed reports of matched facilities, with ``site_id`` and whether the match has
    been checked by hand. Oldest submission first."""
    matched = crosswalk[crosswalk["webfire_facility"] != ""].set_index("key")
    keys = [
        (_place(f), _place(c)) for f, c in zip(listing["facility"], listing["city"], strict=True)
    ]
    found = listing.assign(key=keys)
    found = found[found["key"].isin(matched.index)].copy()
    site = dict(zip(matched.index, matched["site_id"], strict=True))
    checked = dict(zip(matched.index, matched["confirmed"], strict=True))
    found["site_id"] = [site[k] for k in found["key"]]
    found["confirmed"] = [bool(checked[k]) for k in found["key"]]
    return (
        found.drop(columns="key").sort_values(["submitted", "document_id"]).reset_index(drop=True)
    )


def unmatched(listing: pd.DataFrame, crosswalk: pd.DataFrame, counties: list[str]) -> pd.DataFrame:
    """Listed facilities that no site is matched to and that may be in the project's counties:
    those the listing puts in one of them, and those it gives no county for."""
    known = set(crosswalk.loc[crosswalk["webfire_facility"] != "", "key"])
    wanted = {_place(c) for c in counties}
    rows = listing.assign(
        county=[county_name(c) for c in listing["county"]],
        key=[
            (_place(f), _place(c))
            for f, c in zip(listing["facility"], listing["city"], strict=True)
        ],
    )
    rows = rows[~rows["key"].isin(known) & (rows["county"].isin(wanted) | (rows["county"] == ""))]
    out = (
        rows.groupby(["facility", "city", "county"], as_index=False)
        .agg(reports=("document_id", "count"), newest=("submitted", "max"))
        .sort_values(["county", "facility"])
    )
    return out.reset_index(drop=True)


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    pulls = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def pull_documents(pull_dir: Path) -> dict[str, dict]:
    """What a pull holds for each document: its file, facility, submission time and address."""
    return json.loads((pull_dir / "manifest.json").read_text())["params"]["documents"]


def _held(raw_root: Path) -> dict[str, Path]:
    """Documents already on disk from finished pulls. A filed document does not change, so it
    is downloaded once."""
    held: dict[str, Path] = {}
    for pull_dir in finished_pulls(raw_root):
        for number, details in pull_documents(pull_dir).items():
            path = pull_dir / details["file"]
            if path.exists():
                held[number] = path
    return held


def _file_name(number: str, content: bytes) -> str:
    """Archives keep ``.zip``; anything else is kept as filed and is not read."""
    return f"{number}.zip" if zipfile.is_zipfile(io.BytesIO(content)) else f"{number}.bin"


def pull(raw_root: Path, crosswalk: pd.DataFrame) -> Path:
    """Save EPA's listing and the filed archive of every report by a matched facility.

    Documents held from an earlier pull are linked into the new folder, not downloaded again.
    A pull that fails part-way removes its folder.
    """
    manifest = PullManifest.start(
        SOURCE,
        RESULTS,
        {"report_type": REPORT_TYPE, "state": STATE, "part": PART, "subpart": SUBPART},
    )
    held = _held(raw_root)
    pull_dir = raw_root / SOURCE / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as client:
            page = search(client)
            listing = parse_listing(page)
            wanted = match(listing, crosswalk)
            (pull_dir / LISTING).write_text(page, encoding="utf-8")
            paths = [pull_dir / LISTING]
            documents = {}
            for row in wanted.itertuples():
                url = DOCUMENT.format(id=row.document_id)
                earlier = held.get(row.document_id)
                if earlier is not None:
                    path = pull_dir / earlier.name
                    try:
                        os.link(earlier, path)
                    except OSError:
                        shutil.copy2(earlier, path)
                else:
                    content = _send(client, "GET", url).content
                    path = pull_dir / _file_name(row.document_id, content)
                    path.write_bytes(content)
                paths.append(path)
                documents[row.document_id] = {
                    "file": path.name,
                    "site_id": row.site_id,
                    "facility": row.facility,
                    "submitted": row.submitted.isoformat(),
                    "file_name": row.file_name,
                    "url": url,
                    "carried_over": earlier is not None,
                }
    except BaseException:
        shutil.rmtree(pull_dir, ignore_errors=True)
        raise
    manifest.params |= {"reports_listed": len(listing), "documents": documents}
    manifest.finish(pull_dir, paths, n_records=len(documents))
    return pull_dir


def workbooks(path: Path) -> list[tuple[str, bytes]]:
    """The spreadsheets inside one filed archive, as (name, bytes). A filing that is itself a
    spreadsheet is returned whole. Nothing is unpacked to disk."""
    if not zipfile.is_zipfile(path):
        return []
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if "xl/workbook.xml" in names:
            return [(path.name, path.read_bytes())]
        found = []
        for info in archive.infolist():
            name = info.filename
            base = name.rsplit("/", 1)[-1]
            if not name.lower().endswith((".xlsx", ".xlsm")) or base.startswith("~$"):
                continue
            if info.file_size > MAX_MEMBER_BYTES:
                continue
            found.append((name, archive.read(info)))
    return found


def _sheet(sheet) -> pd.DataFrame:
    """The operator's rows of one template sheet, with EPA's field keys as columns."""
    keys: list | None = None
    at = 0
    rows = []
    for cells in sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True):
        if keys is None:
            if KEY in cells:
                at = cells.index(KEY)
                keys = [str(k).strip() if k is not None else "" for k in cells]
            continue
        first = cells[at] if at < len(cells) else None
        if first is None or str(first).strip() == "" or str(first).lstrip().startswith(EXAMPLE):
            continue
        rows.append({k: v for k, v in zip(keys, cells, strict=False) if k})
    columns = [k for k in (keys or []) if k]
    return pd.DataFrame(rows, columns=columns)


def read_template(content: bytes) -> dict | None:
    """EPA's report template in one spreadsheet: its version and the three sheets read here.

    Returns nothing for a spreadsheet that is not the template. A template without one of the
    sheets, or without a field read from it, raises: its layout is not the one this reads.
    """
    import openpyxl

    with warnings.catch_warnings():
        # openpyxl warns about the template's drop-down lists each time a sheet is opened
        warnings.simplefilter("ignore")
        book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        return _read_template(book)


def _read_template(book) -> dict | None:
    try:
        if "Welcome" not in book.sheetnames:
            return None
        facts = {}
        for cells in book["Welcome"].iter_rows(max_row=12, max_col=3, values_only=True):
            if cells and cells[0] is not None and len(cells) > 1:
                facts[str(cells[0]).strip()] = cells[1]
        if not str(facts.get("Template Name", "")).startswith(TEMPLATE):
            return None
        out: dict = {"version": str(facts.get("Template Version", "")).strip()}
        for name, needed in ((S_COMPANY, COMPANY_KEYS), (S_OVER, OVER_KEYS), (S_WELLS, WELL_KEYS)):
            if name not in book.sheetnames:
                raise ValueError(f"EPA's report template has no {name} sheet")
            table = _sheet(book[name])
            missing = [k for k in needed if k not in table.columns]
            if missing:
                raise ValueError(f"EPA's report template sheet {name} lacks {missing}")
            out[name] = table
        return out
    finally:
        book.close()


def _dates(values: pd.Series) -> pd.Series:
    """Dates as the operator entered them (a date cell, or text such as 3/2/2020), without the
    time of day. Unreadable entries become missing."""
    parsed = pd.to_datetime(values, errors="coerce", format="mixed")
    return parsed.dt.normalize()


def _clean(value: object) -> str | None:
    return None if value is None or str(value).strip() == "" else str(value).strip()


def _text(values: pd.Series) -> pd.Series:
    return values.map(_clean)


def limit_kind(parameter: object) -> str:
    """Which limit of the rule a listed reading is over, from the paragraph the operator chose."""
    text = str(parameter).replace(" ", "")
    for paragraph, kind in LIMITS.items():
        if paragraph in text:
            return kind
    return OTHER


def _position(text: object) -> tuple[float | None, float | None]:
    """Latitude and longitude from a cell such as "38.2133605, -121.9717294". A file name or a
    well name gives neither."""
    found = re.fullmatch(r"\s*(-?\d{1,2}\.\d+)\s*[,; ]\s*(-?\d{1,3}\.\d+)\s*", str(text or ""))
    if not found:
        return None, None
    return float(found.group(1)), float(found.group(2))


def read_filing(path: Path) -> list[dict]:
    """Every copy of EPA's template in one filed archive, each as its version and sheets."""
    found = []
    for name, content in workbooks(path):
        template = read_template(content)
        if template is not None:
            found.append({"workbook": name.rsplit("/", 1)[-1], **template})
    return found


FILING_COLUMNS = [
    "site_id",
    "confirmed",
    "document_id",
    "submitted",
    "url",
    "record_id",
    "has_template",
    "problem",
    "template_version",
    "workbook",
    "facility",
    "state_facility_id",
    "period_start",
    "period_end",
]


def read_listing(pull_dir: Path) -> pd.DataFrame:
    """EPA's listing as a pull saved it."""
    return parse_listing((pull_dir / LISTING).read_text(encoding="utf-8"))


def tables(pull_dir: Path, crosswalk: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The reports of one pull as three tables: ``filings`` (one row per reporting period in a
    filed report), ``over_limit`` (the readings and wellhead measurements listed as over a
    limit) and ``wells`` (wells and collection system expansions listed with a date).

    Reports are matched to sites from the saved listing and the crosswalk as it is now, so a
    corrected match needs no new download. Where a site has more than one report for the same
    period, the last one submitted stands and the earlier ones are marked ``superseded``; their
    rows are left out of the other two tables.
    """
    held = pull_documents(pull_dir)
    filings, over, wells = [], [], []
    for listed_report in match(read_listing(pull_dir), crosswalk).itertuples():
        number = listed_report.document_id
        if number not in held:
            continue
        details = held[number]
        base = {
            "site_id": listed_report.site_id,
            "confirmed": listed_report.confirmed,
            "document_id": number,
            "submitted": listed_report.submitted,
            "url": details["url"],
        }
        try:
            templates = read_filing(pull_dir / details["file"])
            problem = None if templates else "no copy of EPA's template in the filing"
        except ValueError as error:
            templates, problem = [], str(error)
        if not templates:
            filings.append({**base, "record_id": None, "has_template": False, "problem": problem})
            continue
        for template in templates:
            company = template[S_COMPANY]
            company = company.assign(
                record=company[KEY].astype(str).str.strip(),
                start=_dates(company["PeriodStartDate"]),
                end=_dates(company["PeriodEndDate"]),
            )
            for row in company.itertuples():
                filings.append(
                    {
                        **base,
                        "record_id": row.record,
                        "has_template": True,
                        "template_version": template["version"],
                        "workbook": template["workbook"],
                        "facility": _clean(row.CompanyName),
                        "state_facility_id": _clean(row.StateFacId),
                        "period_start": row.start,
                        "period_end": row.end,
                    }
                )
            listed = template[S_OVER]
            if len(listed):
                over.append(
                    pd.DataFrame(
                        {
                            "site_id": base["site_id"],
                            "document_id": number,
                            "record_id": listed[KEY].astype(str).str.strip(),
                            "kind": listed["ParameterLimitations_Ex"].map(limit_kind),
                            "limit": _text(listed["ParameterLimitations_Ex"]),
                            "unit_name": _text(listed["RegulatedOperation_Ex"]),
                            "start": _dates(listed["StartDate_Ex"]),
                            "end": _dates(listed["EndDate_Ex"]),
                            **{
                                name: pd.to_numeric(listed[key], errors="coerce")
                                if key in listed
                                else float("nan")
                                for name, key in OVER_NUMBERS.items()
                            },
                        }
                    )
                )
            added = template[S_WELLS]
            if len(added):
                positions = [_position(v) for v in added["Location_WE"]]
                wells.append(
                    pd.DataFrame(
                        {
                            "site_id": base["site_id"],
                            "document_id": number,
                            "record_id": added[KEY].astype(str).str.strip(),
                            "name": _text(added["Name_WE"]),
                            "installed": _dates(added["InstallDate_WE"]),
                            "location": _text(added["Location_WE"]),
                            "lat": [p[0] for p in positions],
                            "lon": [p[1] for p in positions],
                        }
                    )
                )
    filed = pd.DataFrame(filings, columns=FILING_COLUMNS)
    for column in ("period_start", "period_end"):
        filed[column] = pd.to_datetime(filed[column])
    filed["has_template"] = filed["has_template"].astype(bool)
    filed["confirmed"] = filed["confirmed"].astype(bool)
    filed["submitted"] = pd.to_datetime(filed["submitted"])
    filed = filed.sort_values(["site_id", "submitted", "document_id"]).reset_index(drop=True)
    period = ["site_id", "period_start", "period_end"]
    dated = filed["period_start"].notna() & filed["period_end"].notna()
    filed["superseded"] = dated & filed.duplicated(period, keep="last")
    standing = set(filed.loc[~filed["superseded"], "document_id"])

    def _joined(parts: list[pd.DataFrame], columns: list[str]) -> pd.DataFrame:
        if not parts:
            return pd.DataFrame(columns=columns)
        table = pd.concat(parts, ignore_index=True)
        return table[table["document_id"].isin(standing)].reset_index(drop=True)

    over_columns = [
        "site_id", "document_id", "record_id", "kind", "limit", "unit_name",
        "start", "end", "lat", "lon", "ppm",
    ]  # fmt: skip
    well_columns = [
        "site_id", "document_id", "record_id", "name", "installed", "location", "lat", "lon",
    ]  # fmt: skip
    return {
        "filings": filed,
        "over_limit": _joined(over, over_columns),
        "wells": _joined(wells, well_columns),
    }


def period_text(start: pd.Timestamp, end: pd.Timestamp) -> str:
    """A reporting period as the pages read it: both dates as the operator wrote them."""
    return f"{start:%Y-%m-%d}/{end:%Y-%m-%d}"


def measures(
    filings: pd.DataFrame, over_limit: pd.DataFrame, wells: pd.DataFrame, *, pull_id: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``site_metrics`` rows for a landfill's page: per report, how many rows of each kind the
    operator listed, under the report's own period.

    Only a report that stands, was read and gives one reporting period is counted. A kind the
    report lists nothing for is written as the words "none listed", never as zero: the count is
    of rows in EPA's spreadsheet, and the operator's attached documents are not read. A row is
    ``confirmed`` when its landfill's match is. Rows are counted as written, whatever their
    dates.

    Returns the rows and the reports left out, each with the reason.
    """
    periods = filings.groupby("document_id")["record_id"].transform("size")
    reason = pd.Series("", index=filings.index)
    reason[periods > 1] = "more than one reporting period in the report"
    reason[filings["period_start"].isna() | filings["period_end"].isna()] = "no reporting period"
    reason[filings["superseded"]] = "replaced by a later report for the same period"
    reason[~filings["has_template"]] = "not read"
    left_out = filings.loc[reason != "", ["site_id", "document_id"]].assign(reason=reason)
    left_out = left_out.drop_duplicates().reset_index(drop=True)
    kinds = over_limit.groupby(["document_id", "kind"]).size()
    added = wells.groupby("document_id").size()
    rows = []
    for filed in filings[reason == ""].itertuples():
        counts = {m: int(kinds.get((filed.document_id, kind), 0)) for kind, m in COUNTED.items()}
        counts[M_WELLS] = int(added.get(filed.document_id, 0))
        for metric_id, count in counts.items():
            rows.append(
                {
                    "site_id": filed.site_id,
                    "metric_id": metric_id,
                    "period": period_text(filed.period_start, filed.period_end),
                    "source": SOURCE,
                    "value": float(count) if count else None,
                    "value_text": None if count else NONE_LISTED,
                    "unit": UNIT,
                    "kind": "reported",
                    "confirmed": bool(filed.confirmed),
                    "source_id": filed.document_id,
                    "url": filed.url,
                    "pull_id": pull_id,
                }
            )
    out = pd.DataFrame(rows, columns=[*schemas.site_metrics.columns, "pull_id"])
    return schemas.site_metrics.validate(out), left_out
