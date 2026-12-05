"""The Bay Area Air District's public table of the notices it has issued (ADR 0032).

Checked live on 2026-12-04:

- The page is https://www.baaqmd.gov/Rules-and-Compliance/Compliance-Assistance/Notices-of-Violations/NOVs-Issued
  and says the table holds every notice the air district issued "over the past five years".
  The oldest row on that day was issued on 2021-12-06.
- The table is drawn by the page's own script, which names the page, its data source and a
  rendering key in a ``new TableBlock(...)`` call. Its "download" button is the address
  ``/admin/tableutils/CsvExportUnfiltered`` with those three values; it returns the whole
  table as one CSV of about 1 MB (5,832 rows on that day). The JSON file the page once read
  directly (over 16 MiB) is no longer served to the public. The three values are read from
  the page on every pull, never written into the code.
- Each row gives the date issued, the notice number, the facility's name, city, county and
  address as the district lists them, its facility number and site number, the status with
  the date it was set, the section of the district's rules the notice cites, and a penalty.
  There is no date of what the notice concerns. The penalty is not read.

A notice is the air district's statement that it believes one of its rules was broken. The
operator can contest it, and it can be corrected, cancelled or settled. It is not a finding
by this project. Pages call it a notice, never by the district's own longer name.
"""

from __future__ import annotations

import base64
import re
import shutil
from datetime import date
from pathlib import Path

import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest

SOURCE = "baaqmd-notices"
PAGE = (
    "https://www.baaqmd.gov/Rules-and-Compliance/Compliance-Assistance/"
    "Notices-of-Violations/NOVs-Issued"
)
EXPORT = "https://www.baaqmd.gov/admin/tableutils/CsvExportUnfiltered"
PAGE_FILE = "page.html"
TABLE_FILE = "notices.csv"
DISTRICT = "Bay Area"  # CARB's name for the district, as checks.csv's regulator column uses it

# The table's columns, in order, as its export writes them. The second is the notice number.
COLUMNS = {
    "Issuance Date": "issued",
    "Violation": "notice_number",
    "Name": "name",
    "City": "city",
    "County": "county",
    "Status": "status_text",
    "Applicable Regulation": "section",
    "Facility": "district_facility",
    "Site": "district_site",
    "Address": "address",
    "Penalty Amount": None,  # not read
}
# What the page says each status means (read 2026-12-04)
STATUSES = ("Pending", "Resolved", "Cancelled", "No Further Action")
CANCELLED = "Cancelled"  # "Further investigation showed no violations occurred"
# The district's rule for landfill gas: Regulation 8 (organic compounds), Rule 34
LANDFILL_GAS_RULE = ("8", "34")
FIVE_YEARS = 5
# A year is counted only once the pull is this long after it ends, so late postings are in
POSTING_MARGIN_DAYS = 31

M_NOTICES = "district_notices"
M_LANDFILL_GAS = "district_notices_landfill_gas"
MEASURES = (M_NOTICES, M_LANDFILL_GAS)
UNIT = "count"

_TABLE_BLOCK = re.compile(
    r'new TableBlock\(\s*"([^"]+)"\s*,\s*"[^"]*"\s*,\s*"([^"]+)"\s*,\s*(-?\d+)'
)


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _get(client: httpx.Client, url: str, **kwargs) -> httpx.Response:
    r = client.get(url, timeout=120, **kwargs)
    r.raise_for_status()
    return r


def export_params(page: str) -> dict[str, str]:
    """The three values the table's own download button sends, read from the page."""
    found = _TABLE_BLOCK.search(page)
    if found is None:
        raise ValueError("the notices page no longer draws its table the way it did on 2026-12-04")
    page_id, data_source, rendering = found.groups()
    return {
        "pageId": page_id,
        "dataSourceId": base64.b64encode(data_source.encode()).decode(),
        "renderingParamsHash": rendering,
    }


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    pulls = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def pull(raw_root: Path) -> Path:
    """Save the page and the whole table as the page's download button gives it."""
    manifest = PullManifest.start(SOURCE, PAGE, {})
    pull_dir = raw_root / SOURCE / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as client:
            page = _get(client, PAGE).text
            params = export_params(page)
            table = _get(client, EXPORT, params=params).content
        (pull_dir / PAGE_FILE).write_text(page, encoding="utf-8")
        (pull_dir / TABLE_FILE).write_bytes(table)
        rows = read_table(pull_dir / TABLE_FILE)
    except BaseException:
        shutil.rmtree(pull_dir, ignore_errors=True)
        raise
    manifest.params = {"export": EXPORT, **params}
    manifest.finish(pull_dir, [pull_dir / PAGE_FILE, pull_dir / TABLE_FILE], n_records=len(rows))
    return pull_dir


def pull_date(pull_dir: Path) -> date:
    """The day (UTC) a pull was made, from its id."""
    stamp = pull_dir.name.removeprefix(f"{SOURCE}-")
    return pd.Timestamp(stamp[:8]).date()


def _status(text: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Split "Resolved  10/12/2026" into the status and the date it was set."""
    parts = text.str.strip().str.extract(r"^(.*?)\s+(\d{1,2}/\d{1,2}/\d{4})$")
    word = parts[0].fillna(text.str.strip()).str.strip()
    when = pd.to_datetime(parts[1], format="%m/%d/%Y", errors="coerce")
    return word, when


def read_table(path: Path) -> pd.DataFrame:
    """The export as a table with plain column names. Every notice in the district is kept;
    matching to landfills comes later. The penalty column is dropped."""
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if list(raw.columns) != list(COLUMNS):
        raise ValueError(f"the notices table's columns changed: {list(raw.columns)}")
    out = raw[[c for c, name in COLUMNS.items() if name]].rename(columns=COLUMNS)
    out = out.apply(lambda col: col.str.strip())
    out["issued"] = pd.to_datetime(out["issued"], format="%m/%d/%Y %I:%M:%S %p")
    out["status"], out["status_date"] = _status(out.pop("status_text"))
    unknown = sorted(set(out["status"]) - set(STATUSES))
    if unknown:
        raise ValueError(f"the notices table has statuses not seen before: {unknown}")
    parts = out["section"].str.extract(r"^(\d+)-(\d+)")
    out["regulation"] = parts[0]
    out["rule"] = parts[1]
    out["landfill_gas_rule"] = (parts[0] == LANDFILL_GAS_RULE[0]) & (
        parts[1] == LANDFILL_GAS_RULE[1]
    )
    for col in ("district_facility", "district_site", "section"):
        out[col] = out[col].replace({"N/A": None, "": None})
    return out


def read_crosswalk(path: Path) -> pd.DataFrame:
    """The hand-kept match of landfills to the site numbers the district lists them under.

    A landfill may have more than one site number; a site number belongs to one landfill. A
    landfill with no match has a blank site number and the reason in ``notes``.
    """
    xw = pd.read_csv(path, dtype=str, keep_default_na=False)
    xw["confirmed"] = xw["confirmed"].str.lower() == "true"
    matched = xw[xw["district_site"] != ""]
    repeated = sorted(set(matched.loc[matched["district_site"].duplicated(), "district_site"]))
    if repeated:
        raise ValueError(f"air district site numbers {repeated} are matched more than once")
    return xw


def match(table: pd.DataFrame, crosswalk: pd.DataFrame) -> pd.DataFrame:
    """The notices under a matched site number, with the landfill and whether the match has
    been checked by hand."""
    xw = crosswalk.loc[crosswalk["district_site"] != "", ["site_id", "district_site", "confirmed"]]
    out = table.merge(xw, on="district_site", how="inner")
    columns = list(schemas.district_notices.columns)
    return out[columns].sort_values(["site_id", "issued", "notice_number"]).reset_index(drop=True)


# Names and addresses that look like a landfill, for the list a person checks by hand
_LANDFILL_WORDS = re.compile(
    r"landfill|disposal|sanitary l|refuse|solid waste|dump\b", flags=re.IGNORECASE
)


def unmatched(table: pd.DataFrame, crosswalk: pd.DataFrame) -> pd.DataFrame:
    """Facilities in the table that look like a landfill and that no landfill is matched to,
    with how many notices each has: the list to check by hand when a landfill seems missing."""
    known = set(crosswalk["district_site"]) - {""}
    looks = table["name"].str.contains(_LANDFILL_WORDS) | table["address"].str.contains(
        _LANDFILL_WORDS
    )
    rest = table[looks & ~table["district_site"].isin(known)]
    return (
        rest.groupby(["district_site", "name", "city", "address"], dropna=False)
        .agg(notices=("notice_number", "size"), first=("issued", "min"), last=("issued", "max"))
        .reset_index()
        .sort_values(["city", "name"])
    )


def covered_years(table: pd.DataFrame, pulled: date) -> list[int]:
    """The calendar years the table covers whole, so that a year with no notice is a true zero.

    The page says the table holds the notices of the past five years. It covers a year whole
    when the year starts on or after both the oldest notice listed and the day five years
    before the pull, and ended at least ``POSTING_MARGIN_DAYS`` before the pull. Dates after
    the pull are slips and do not count as the oldest or newest notice.
    """
    pulled_ts = pd.Timestamp(pulled)
    dated = table.loc[table["issued"] <= pulled_ts, "issued"]
    if dated.empty:
        return []
    start = max(dated.min(), pulled_ts - pd.DateOffset(years=FIVE_YEARS))
    years = []
    for year in range(start.year, pulled_ts.year + 1):
        first, last = pd.Timestamp(year, 1, 1), pd.Timestamp(year, 12, 31)
        if first >= start and last + pd.Timedelta(days=POSTING_MARGIN_DAYS) <= pulled_ts:
            years.append(year)
    return years


def measures(
    notices: pd.DataFrame, crosswalk: pd.DataFrame, years: list[int], *, pull_id: str
) -> pd.DataFrame:
    """``site_metrics`` rows for a landfill's page: per year the table covers whole, how many
    notices the district issued under the landfill's site numbers, and how many of those cite
    its landfill gas rule.

    Every matched landfill gets a row for every covered year, so a year with none reads 0:
    the table holds every notice of those years. A year the table does not cover whole has no
    row. Notices the district later cancelled are not counted. A row is ``confirmed`` when
    every site number of its landfill is.
    """
    matched = crosswalk[crosswalk["district_site"] != ""]
    confirmed = matched.groupby("site_id")["confirmed"].all()
    kept = notices[notices["status"] != CANCELLED]
    kept = kept.assign(year=kept["issued"].dt.year)
    counts = kept.groupby(["site_id", "year"]).agg(
        all=("notice_number", "size"), gas=("landfill_gas_rule", "sum")
    )
    rows = []
    for site_id in sorted(confirmed.index):
        for year in years:
            got = counts.loc[(site_id, year)] if (site_id, year) in counts.index else None
            values = {
                M_NOTICES: int(got["all"]) if got is not None else 0,
                M_LANDFILL_GAS: int(got["gas"]) if got is not None else 0,
            }
            for metric_id, value in values.items():
                rows.append(
                    {
                        "site_id": site_id,
                        "metric_id": metric_id,
                        "period": str(year),
                        "source": SOURCE,
                        "value": float(value),
                        "value_text": None,
                        "unit": UNIT,
                        "kind": "reported",
                        "confirmed": bool(confirmed[site_id]),
                        "source_id": None,
                        "url": PAGE,
                        "pull_id": pull_id,
                    }
                )
    out = pd.DataFrame(rows, columns=[*schemas.site_metrics.columns, "pull_id"])
    return schemas.site_metrics.validate(out)
