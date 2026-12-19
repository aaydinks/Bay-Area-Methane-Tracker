"""CalRecycle SWIS: each landfill's inspection records and its landfill details (ADR 0051).

Checked live on 2026-12-19. Everything below is public, with no login, on
``https://www2.calrecycle.ca.gov/SolidWaste``. The table addresses are the ones SWIS's own pages
read their tables from. Each answer took about 20 seconds on that day, whatever its size.

- ``POST /Site/_GridRead`` with ``filter=SWISNumber~eq~'<number>'`` (several joined by
  ``~or~``): the sites SWIS lists under those SWIS numbers, each with SWIS's internal site id
  (``ID``). The registry holds SWIS numbers; the internal id is looked up on every pull and
  never written into the code.
- ``POST /SiteActivity/_GridRead`` with ``siteID``: the site's activities, each with its own id.
- ``GET /SiteActivity/Details/<activity id>?siteID=<site id>``: the landfill activity's page,
  with its statuses, permitted throughput, capacity, acreage and the date operation ceased or
  is expected to cease.
- ``POST /SiteInspection/_GridRead`` with ``siteID``: one row per inspection, with its date,
  the activity inspected, the agency that inspected, and two yes-or-no columns: whether the
  inspector noted a state standard as not met, and whether an area of concern was noted. It
  takes a ``filter`` on activity, status and date. SWIS fails (a server error after about 30
  seconds) when asked for rows far down a long list, so only the years counted are listed,
  and the number on file with the oldest and newest are read with two one-row calls.
- ``POST /SiteInspection/_SiteInspectionViolationsGridRead`` and
  ``.../_SiteInspectionAreasofConcernGridRead`` with ``id=<inspection id>``: the items an
  inspector noted at one inspection, each with the state standard it falls under
  (``Regulation``, a section of the California Code of Regulations or of the Public Resources
  Code) and that standard's title (``Title``).

These are the records of the local enforcement agency (most often a county or city office)
that inspects the landfill under the state's solid waste standards. Its gas standards concern
landfill gas moving underground to the landfill's boundary and into buildings, read at probes,
and the landfill's gas control system; an inspection is not a survey of methane at the
landfill's surface. An item is an inspector's note on the day of the inspection. It is not a
finding by this project. Pages never use SWIS's own heading for the first kind of item; they
say the inspector noted a state standard as not met.

The inspector's name and the free text of an item stay in the raw pull and are never read into
a table.
"""

from __future__ import annotations

import html
import json
import re
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest, pull_time
from methanewatch.provenance import finished_pulls as _finished

SOURCE = "calrecycle-inspections"  # this pull's raw folder, and the source of the yearly counts
DETAILS_SOURCE = "calrecycle-site-details"  # the source of the landfill details
# The three facts about the inspections on file are counted from the local agencies' reports,
# so they follow those reports' terms, apart from CalRecycle's own landfill details.
ON_FILE_SOURCE = "calrecycle-inspections-on-file"
BASE = "https://www2.calrecycle.ca.gov/SolidWaste"
SITE_GRID = "/Site/_GridRead"
ACTIVITY_GRID = "/SiteActivity/_GridRead"
ACTIVITY_PAGE = "/SiteActivity/Details/{activity}?siteID={site}"
INSPECTION_GRID = "/SiteInspection/_GridRead"
INSPECTION_LIST = "/SiteInspection/Index/{site}"
NOT_MET_GRID = "/SiteInspection/_SiteInspectionViolationsGridRead"
CONCERN_GRID = "/SiteInspection/_SiteInspectionAreasofConcernGridRead"
LANDFILL = "Solid Waste Landfill"
PAGE_SIZE = 100  # the page size SWIS's own inspection table asks for
LOOKUP_BATCH = 20  # SWIS numbers asked for in one site lookup
PACIFIC = ZoneInfo("America/Los_Angeles")
SITES_DIR = "sites"  # one JSON file per landfill in a pull
PAGES_DIR = "activity"  # one stored activity page per landfill in a pull

# The two kinds of item an inspector can note, under this project's names. SWIS heads the
# first with a word the pages never print; pages say a state standard was noted as not met.
NOT_MET = "not-met"
CONCERN = "concern"
KINDS = (NOT_MET, CONCERN)
PUBLISHED = "Published"

# Yearly counts cover this many whole calendar years, newest first
YEARS = 5
# A year is counted only once the pull is this long after it ends, so that inspections the
# enforcement agency sent in late are in. See ADR 0051 for the delays seen in the first pull.
POSTING_MARGIN_DAYS = 90

M_INSPECTIONS = "swis_inspections"
M_NOT_MET = "swis_inspections_not_met"
M_CONCERN = "swis_inspections_concern"
M_GAS = "swis_inspections_gas_item"
MEASURES = (M_INSPECTIONS, M_NOT_MET, M_CONCERN, M_GAS)
UNIT = "count"
NONE_LISTED = "none listed"

# Landfill details, each with the unit config/metrics.yaml gives it
D_OPERATIONAL = "swis_operational_status"
D_REGULATORY = "swis_regulatory_status"
D_CEASE = "swis_cease_date"
D_CEASE_KIND = "swis_cease_date_kind"
D_FREQUENCY = "swis_inspection_frequency"
D_THROUGHPUT = "swis_permitted_throughput"
D_CAPACITY = "swis_permitted_capacity"
D_REMAINING = "swis_remaining_capacity"
D_REMAINING_DATE = "swis_remaining_capacity_date"
D_TOTAL_ACRES = "swis_total_acres"
D_DISPOSAL_ACRES = "swis_disposal_acres"
D_ON_FILE = "swis_inspections_on_file"
D_FIRST = "swis_first_inspection"
D_NEWEST = "swis_newest_inspection"
DETAIL_UNITS = {
    D_OPERATIONAL: "as listed",
    D_REGULATORY: "as listed",
    D_CEASE: "date",
    D_CEASE_KIND: "as listed",
    D_FREQUENCY: "as listed",
    D_THROUGHPUT: "as listed",
    D_CAPACITY: "as listed",
    D_REMAINING: "as listed",
    D_REMAINING_DATE: "date",
    D_TOTAL_ACRES: "acres",
    D_DISPOSAL_ACRES: "acres",
    D_ON_FILE: "count",
    D_FIRST: "date",
    D_NEWEST: "date",
}
ON_FILE = (D_ON_FILE, D_FIRST, D_NEWEST)
# The activity page's own labels for the fields read. A page without the first two is not the
# page this step knows, and stops the read.
L_ACTIVITY = "Activity"
L_OPERATIONAL = "Operational Status"
L_REGULATORY = "Regulatory Status"
L_CEASE = "Ceased Operation Date"
L_CEASE_KIND = "Closure Type"
L_FREQUENCY = "Inspection Frequency"
L_THROUGHPUT = "Max. Permitted Throughput"
L_THROUGHPUT_UNIT = "Volume Unit Type"
L_CAPACITY = "Max. Permit Capacity"
L_REMAINING = "Remaining Capacity"
L_REMAINING_DATE = "Remaining Capacity Date"
L_CAPACITY_UNIT = "Capacity Unit Type"
L_TOTAL_ACRES = "Total Acreage"
L_DISPOSAL_ACRES = "Disposal Acreage"

_FIELD = re.compile(
    r'<label for="[^"]*">([^<]*)</label></span>\s*<br\s*/?>\s*'
    r'<span class="form-display"[^>]*>(.*?)</span>',
    flags=re.S,
)
_MS = re.compile(r"/Date\((-?\d+)\)/")
# A standard is a gas standard when its title names gas (such as "Gas Monitoring and Control")
# or when it is a section of Title 27's article on landfill gas monitoring and control,
# sections 20917 to 20939 (ADR 0051 lists every pair seen in the first pull).
_GAS = re.compile(r"\bgas(es)?\b", flags=re.IGNORECASE)
_SECTION = re.compile(r"^27\s*CCR\s*(\d{5})\b", flags=re.IGNORECASE)
GAS_SECTIONS = range(20917, 20940)


@retry(stop=stop_after_attempt(8), wait=wait_exponential(multiplier=5, max=300))
def _request(client: httpx.Client, method: str, path: str, **kw) -> httpx.Response:
    r = client.request(method, f"{BASE}{path}", timeout=300, **kw)
    r.raise_for_status()
    return r


def _grid(client: httpx.Client, path: str, pause_s: float, **params) -> list[dict]:
    """Every row of one of SWIS's tables, read a page at a time as the site's own pages do."""
    rows: list[dict] = []
    page = 1
    while True:
        data = {"page": page, "pageSize": PAGE_SIZE, **params}
        body = _request(client, "POST", path, data=data).json()
        time.sleep(pause_s)
        if body.get("Errors"):
            raise ValueError(f"SWIS answered {path} with an error: {body['Errors']}")
        rows += body["Data"]
        if len(rows) >= body["Total"] or not body["Data"]:
            return rows
        page += 1


def swis_date(value: str | None) -> date | None:
    """A date as SWIS's tables write it (``/Date(<milliseconds>)/``, midnight in California)."""
    found = _MS.fullmatch(value or "")
    if found is None:
        return None
    return datetime.fromtimestamp(int(found.group(1)) / 1000, tz=UTC).astimezone(PACIFIC).date()


def covered_years(pulled: date) -> list[int]:
    """The calendar years counted for pages: the ``YEARS`` newest whole years that ended at
    least ``POSTING_MARGIN_DAYS`` before the pull, oldest first."""
    newest = pulled.year - 1
    if (pulled - date(newest, 12, 31)).days < POSTING_MARGIN_DAYS:
        newest -= 1
    return list(range(newest - YEARS + 1, newest + 1))


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    return _finished(raw_root / SOURCE, f"{SOURCE}-")


def unfinished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories without a manifest: pulls that stopped part way, oldest first."""
    found = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in found if p.is_dir() and not (p / "manifest.json").exists()]


def pull_date(pull_dir: Path) -> date:
    """The day (UTC) a pull was started, from its id."""
    return pull_time(pull_dir.name).date()


def _swis_datetime(day: date) -> str:
    return f"datetime'{day:%Y-%m-%d}T00-00-00'"


def inspection_filter(start: date | None = None, end: date | None = None) -> str:
    """The filter SWIS's inspection table takes for the landfill activity's published
    inspections, from a day before ``start`` to a day after ``end`` (exclusive) when given."""
    parts = [f"Activity~eq~'{LANDFILL}'", f"InspectionStatus~eq~'{PUBLISHED}'"]
    if start is not None:
        parts.append(f"InspectionDate~gte~{_swis_datetime(start - timedelta(days=1))}")
    if end is not None:
        parts.append(f"InspectionDate~lt~{_swis_datetime(end + timedelta(days=1))}")
    return "(" + "~and~".join(parts) + ")"


def lookup_filter(numbers: list[str]) -> str:
    """The filter SWIS's site table takes for several SWIS numbers at once."""
    for number in numbers:
        if not re.fullmatch(r"\d{2}-[A-Z]{2}-\d{4}", number):
            raise ValueError(f"not a SWIS number: {number!r}")
    return "(" + "~or~".join(f"SWISNumber~eq~'{n}'" for n in numbers) + ")"


def _pull_site(
    client: httpx.Client,
    site_id: str,
    number: str,
    matches: list[dict],
    pull_dir: Path,
    years: list[int],
    pause_s: float,
) -> dict:
    """Everything SWIS lists for one landfill, written to the pull as it is read."""
    got: dict = {"swis_number": number, "matches": matches}
    if len(matches) != 1:
        return got
    swis_id = matches[0]["ID"]
    got["activities"] = _grid(client, ACTIVITY_GRID, pause_s, siteID=swis_id)
    landfill = [a for a in got["activities"] if a["Activity"] == LANDFILL]
    if not landfill:
        return got
    # SWIS has listed one landfill activity per site at every landfill seen; a second would be
    # read too and stop the build until someone decides which one the pages show.
    for activity in landfill:
        address = ACTIVITY_PAGE.format(activity=activity["ID"], site=swis_id)
        page = _request(client, "GET", address).text
        (pull_dir / PAGES_DIR / f"{site_id}-{activity['ID']}.html").write_text(
            page, encoding="utf-8"
        )
        time.sleep(pause_s)
    # Only the landfill's published inspections in the years counted are listed: SWIS fails
    # (a server error after about 30 seconds) when asked for rows far down a long list, and
    # some sites list well over a thousand inspections. The filter has a day's margin at each
    # end; the exact years are kept when the pull is read.
    got["inspections"] = _grid(
        client,
        INSPECTION_GRID,
        pause_s,
        siteID=swis_id,
        sort="InspectionDate-desc",
        filter=inspection_filter(date(years[0], 1, 1), date(years[-1] + 1, 1, 1)),
    )
    # What is on file in every year: how many, and the oldest and newest, each one short call
    got["on_file"] = {}
    for key, order in (("oldest", "asc"), ("newest", "desc")):
        body = _request(
            client,
            "POST",
            INSPECTION_GRID,
            data={
                "page": 1,
                "pageSize": 1,
                "siteID": swis_id,
                "sort": f"InspectionDate-{order}",
                "filter": inspection_filter(),
            },
        ).json()
        time.sleep(pause_s)
        if body.get("Errors"):
            raise ValueError(f"SWIS answered {INSPECTION_GRID} with an error: {body['Errors']}")
        got["on_file"]["total"] = body["Total"]
        got["on_file"][key] = body["Data"][0] if body["Data"] else None
    first, last = date(years[0], 1, 1), date(years[-1], 12, 31)
    items: dict[str, dict] = {}
    for row in got["inspections"]:
        when = swis_date(row["InspectionDate"])
        if row["Activity"] != LANDFILL or when is None or not first <= when <= last:
            continue
        noted = {}
        if row["HasViolation"] == "Yes":
            noted[NOT_MET] = _grid(client, NOT_MET_GRID, pause_s, id=row["ID"])
        if row["HasAreasofConcern"] == "Yes":
            noted[CONCERN] = _grid(client, CONCERN_GRID, pause_s, id=row["ID"])
        if noted:
            items[str(row["ID"])] = noted
    got["items"] = items
    return got


def pull(
    raw_root: Path,
    sites: dict[str, str],
    *,
    pause_s: float = 1.0,
    client: httpx.Client | None = None,
    log=None,
) -> Path:
    """Save what SWIS lists for each landfill: its site record and activities, its landfill
    activity's page, its published inspections in the years counted with the number on file, and
    the items noted at those inspections in
    the years counted for pages.

    ``sites`` maps each registry ``site_id`` to its SWIS number. A number SWIS does not list
    exactly once is recorded with what SWIS answered and read no further. One call at a time,
    with ``pause_s`` between calls. Each landfill is written to disk as soon as it is read, so
    a pull that stops part way (SWIS can be slow) is picked up where it stopped by the next
    run; only a pull with a manifest is ever read.
    """
    say = log or (lambda _msg: None)
    resume = unfinished_pulls(raw_root)
    if resume:
        pull_dir = resume[-1]
        manifest = PullManifest(**json.loads((pull_dir / "started.json").read_text()))
        say(f"picking up {pull_dir.name}")
    else:
        manifest = PullManifest.start(
            SOURCE,
            "; ".join(
                f"{BASE}{p}"
                for p in (
                    SITE_GRID,
                    ACTIVITY_GRID,
                    "/SiteActivity/Details",
                    INSPECTION_GRID,
                    NOT_MET_GRID,
                    CONCERN_GRID,
                )
            ),
            {"swis_numbers": sorted(sites.values()), "activity": LANDFILL},
        )
        pull_dir = raw_root / SOURCE / manifest.pull_id
    years = covered_years(pull_date(pull_dir))
    manifest.params["item_years"] = f"{years[0]}-{years[-1]}"
    (pull_dir / SITES_DIR).mkdir(parents=True, exist_ok=True)
    (pull_dir / PAGES_DIR).mkdir(parents=True, exist_ok=True)
    (pull_dir / "started.json").write_text(json.dumps(manifest.__dict__, indent=1))
    own_client = client is None
    # A plain client name: nothing about the project or its owner goes out with a request
    client = client or httpx.Client(headers={"User-Agent": "python-httpx"}, follow_redirects=True)
    try:
        todo = {
            s: n
            for s, n in sorted(sites.items())
            if not (pull_dir / SITES_DIR / f"{s}.json").exists()
        }
        numbers = sorted(set(todo.values()))
        listed: dict[str, list[dict]] = {n: [] for n in numbers}
        for i in range(0, len(numbers), LOOKUP_BATCH):
            batch = numbers[i : i + LOOKUP_BATCH]
            for row in _grid(client, SITE_GRID, pause_s, filter=lookup_filter(batch)):
                listed.setdefault(row["SWISNumber"], []).append(row)
        for n, (site_id, number) in enumerate(todo.items(), 1):
            got = _pull_site(
                client, site_id, number, listed.get(number, []), pull_dir, years, pause_s
            )
            path = pull_dir / SITES_DIR / f"{site_id}.json"
            path.write_text(json.dumps(got, indent=1))
            say(f"{n}/{len(todo)} {site_id}: {len(got.get('inspections', []))} inspections")
    finally:
        if own_client:
            client.close()
    (pull_dir / "started.json").unlink()
    files = sorted(p for p in pull_dir.rglob("*") if p.is_file())
    n_records = sum(
        len(json.loads(p.read_text()).get("inspections", []))
        for p in (pull_dir / SITES_DIR).glob("*.json")
    )
    manifest.finish(pull_dir, files, n_records=n_records)
    return pull_dir


def _site_files(pull_dir: Path) -> dict[str, dict]:
    return {
        p.stem: json.loads(p.read_text()) for p in sorted((pull_dir / SITES_DIR).glob("*.json"))
    }


def read_sites(pull_dir: Path) -> pd.DataFrame:
    """One row per landfill asked for: what SWIS lists under its SWIS number.

    ``swis_site_id`` is blank when SWIS did not list the number exactly once; ``listed`` says
    how many sites it gave. ``landfill_activities`` counts the site's activities SWIS names
    "Solid Waste Landfill"; only those are counted for pages.
    """
    rows = []
    for site_id, got in _site_files(pull_dir).items():
        one = got["matches"][0] if len(got["matches"]) == 1 else {}
        activities = got.get("activities", [])
        rows.append(
            {
                "site_id": site_id,
                "swis_number": got["swis_number"],
                "listed": len(got["matches"]),
                "swis_site_id": one.get("ID"),
                "swis_name": one.get("Name"),
                "swis_number_listed": one.get("SWISNumber"),
                "site_status": one.get("SiteOperationalStatus"),
                "activities": "; ".join(a["Activity"] for a in activities) or None,
                "landfill_activities": sum(a["Activity"] == LANDFILL for a in activities),
            }
        )
    out = pd.DataFrame(rows, columns=list(schemas.swis_sites.columns))
    return schemas.swis_sites.validate(out)


def read_inspections(pull_dir: Path) -> pd.DataFrame:
    """One row per inspection read for a landfill: its landfill activity's published
    inspections in the years counted, with a day's margin at each end.

    The date is the day in California. ``items_read`` is true when the pull asked SWIS for the
    inspection's items. The inspector's name is not read.
    """
    rows = []
    for site_id, got in _site_files(pull_dir).items():
        noted = got.get("items", {})
        for row in got.get("inspections", []):
            rows.append(
                {
                    "site_id": site_id,
                    "swis_number": got["swis_number"],
                    "swis_site_id": int(row["SiteID"]),
                    "inspection_id": int(row["ID"]),
                    "date": swis_date(row["InspectionDate"]),
                    "received": swis_date(row["CalRecycleReceivedOn"]),
                    "activity": row["Activity"],
                    "landfill": row["Activity"] == LANDFILL,
                    "inspected_by": (row["ResponsibleAgency"] or "").strip() or None,
                    "inspection_type": row["InspectionType"],
                    "status": row["InspectionStatus"],
                    "not_met": row["HasViolation"] == "Yes",
                    "concern": row["HasAreasofConcern"] == "Yes",
                    "items_read": str(row["ID"]) in noted,
                }
            )
    out = pd.DataFrame(rows, columns=list(schemas.swis_inspections.columns))
    for column in ("date", "received"):
        out[column] = pd.to_datetime(out[column])
    out = out.sort_values(["site_id", "date", "inspection_id"]).reset_index(drop=True)
    return schemas.swis_inspections.validate(out)


def read_on_file(pull_dir: Path) -> pd.DataFrame:
    """One row per landfill with a landfill activity: how many published inspections of it
    SWIS has on file in every year, and the dates of the oldest and newest."""
    rows = []
    for site_id, got in _site_files(pull_dir).items():
        if "on_file" not in got:
            continue
        oldest, newest = got["on_file"].get("oldest"), got["on_file"].get("newest")
        rows.append(
            {
                "site_id": site_id,
                "on_file": int(got["on_file"]["total"]),
                "oldest": swis_date(oldest["InspectionDate"]) if oldest else None,
                "newest": swis_date(newest["InspectionDate"]) if newest else None,
            }
        )
    out = pd.DataFrame(rows, columns=["site_id", "on_file", "oldest", "newest"])
    for column in ("oldest", "newest"):
        out[column] = pd.to_datetime(out[column])
    return out


def gas_related(regulation: str | None, title: str | None) -> bool:
    """Whether the state standard an item falls under is about landfill gas: its title names
    gas, or it is a section of Title 27's article on gas monitoring and control."""
    if _GAS.search(title or ""):
        return True
    found = _SECTION.match(regulation or "")
    return bool(found) and int(found.group(1)) in GAS_SECTIONS


def read_items(pull_dir: Path) -> pd.DataFrame:
    """One row per item an inspector noted, for the inspections whose items were read: the
    kind of item, the section of the regulations and its title. The free text is not read."""
    rows = []
    for site_id, got in _site_files(pull_dir).items():
        for inspection_id, kinds in sorted(got.get("items", {}).items(), key=lambda kv: int(kv[0])):
            for kind in KINDS:
                for item in kinds.get(kind, []):
                    if int(item["InspectionID"]) != int(inspection_id):
                        raise ValueError(
                            f"SWIS answered inspection {inspection_id} with an item of "
                            f"inspection {item['InspectionID']}"
                        )
                    regulation = re.sub(r"\s+", " ", item["Regulation"] or "").strip() or None
                    title = re.sub(r"\s+", " ", item["Title"] or "").strip() or None
                    rows.append(
                        {
                            "site_id": site_id,
                            "inspection_id": int(inspection_id),
                            "item_id": int(item["ID"]),
                            "kind": kind,
                            "regulation": regulation,
                            "title": title,
                            "gas_related": gas_related(regulation, title),
                        }
                    )
    out = pd.DataFrame(rows, columns=list(schemas.swis_inspection_items.columns))
    out = out.sort_values(["site_id", "inspection_id", "kind", "item_id"]).reset_index(drop=True)
    return schemas.swis_inspection_items.validate(out)


def parse_activity(page: str) -> dict[str, str]:
    """The labelled fields of a SWIS activity page, as the page writes them. A field the page
    leaves blank is left out."""
    fields = {}
    for label, value in _FIELD.findall(page):
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()
        if text and text != "--":
            fields[html.unescape(label).strip()] = text
    if L_ACTIVITY not in fields or L_OPERATIONAL not in fields:
        raise ValueError("a SWIS activity page no longer lists its fields the way it did")
    return fields


def read_details(pull_dir: Path) -> pd.DataFrame:
    """One row per landfill activity page: the page's labelled fields as text."""
    rows = []
    for path in sorted((pull_dir / PAGES_DIR).glob("*.html")):
        site_id, _, activity_id = path.stem.rpartition("-")
        fields = parse_activity(path.read_text(encoding="utf-8"))
        if fields[L_ACTIVITY] != LANDFILL:
            raise ValueError(f"{path.name} is the page of a {fields[L_ACTIVITY]!r} activity")
        rows.append({"site_id": site_id, "activity_id": int(activity_id), **fields})
    out = pd.DataFrame(rows)
    if len(out) and out["site_id"].duplicated().any():
        twice = sorted(set(out.loc[out["site_id"].duplicated(), "site_id"]))
        raise ValueError(f"SWIS lists more than one landfill activity at: {twice}; choose one")
    return out


def _page_date(text: str | None) -> str | None:
    """A date the activity page writes as month/day/year, as ``YYYY-MM-DD``."""
    if not text:
        return None
    when = pd.to_datetime(text, format="%m/%d/%Y", errors="coerce")
    return None if pd.isna(when) else str(when.date())


def _number(text: str | None) -> float | None:
    if not text:
        return None
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def _amount(text: str | None, unit: str | None) -> str | None:
    """A figure with the unit SWIS lists beside it, as one piece of text. A figure with no unit
    listed is left out: its unit is never guessed."""
    if _number(text) is None or not unit:
        return None
    return f"{text} {unit.lower()}"


def detail_measures(pull_dir: Path) -> pd.DataFrame:
    """``site_metrics`` rows of each landfill's details, under the day SWIS was read.

    Statuses, dates and frequencies are written as SWIS lists them. Throughput and capacity are
    written with SWIS's own unit beside the figure, because the unit differs between landfills.
    A field SWIS leaves blank gives no row, which a page reads as "not listed". The three
    inspection facts are about the landfill activity's published inspections on file; they are
    written under ``ON_FILE_SOURCE``, whose terms are those of the inspection reports.
    """
    period = str(pull_date(pull_dir))
    swis = read_sites(pull_dir).set_index("site_id")
    rows = []

    def add(site_id: str, metric_id: str, url: str, value=None, text=None) -> None:
        if value is None and text is None:
            return
        rows.append(
            {
                "site_id": site_id,
                "metric_id": metric_id,
                "period": period,
                "source": ON_FILE_SOURCE if metric_id in ON_FILE else DETAILS_SOURCE,
                "value": value,
                "value_text": text,
                "unit": DETAIL_UNITS[metric_id],
                "kind": "reported",
                "confirmed": True,
                "source_id": swis.loc[site_id, "swis_number"],
                "url": url,
                "pull_id": pull_dir.name,
            }
        )

    on_file = read_on_file(pull_dir).set_index("site_id")
    for d in read_details(pull_dir).to_dict("records"):
        site_id = d["site_id"]
        url = BASE + ACTIVITY_PAGE.format(
            activity=d["activity_id"], site=int(swis.loc[site_id, "swis_site_id"])
        )
        d = {k: v for k, v in d.items() if isinstance(v, str)}
        add(site_id, D_OPERATIONAL, url, text=d.get(L_OPERATIONAL))
        add(site_id, D_REGULATORY, url, text=d.get(L_REGULATORY))
        cease = _page_date(d.get(L_CEASE))
        add(site_id, D_CEASE, url, text=cease)
        if cease:
            add(site_id, D_CEASE_KIND, url, text=d.get(L_CEASE_KIND))
        add(site_id, D_FREQUENCY, url, text=d.get(L_FREQUENCY))
        add(site_id, D_THROUGHPUT, url, text=_amount(d.get(L_THROUGHPUT), d.get(L_THROUGHPUT_UNIT)))
        add(site_id, D_CAPACITY, url, text=_amount(d.get(L_CAPACITY), d.get(L_CAPACITY_UNIT)))
        remaining = _amount(d.get(L_REMAINING), d.get(L_CAPACITY_UNIT))
        add(site_id, D_REMAINING, url, text=remaining)
        if remaining:
            add(site_id, D_REMAINING_DATE, url, text=_page_date(d.get(L_REMAINING_DATE)))
        add(site_id, D_TOTAL_ACRES, url, _number(d.get(L_TOTAL_ACRES)))
        add(site_id, D_DISPOSAL_ACRES, url, _number(d.get(L_DISPOSAL_ACRES)))
        if site_id in on_file.index and on_file.loc[site_id, "on_file"] > 0:
            got = on_file.loc[site_id]
            listing = BASE + INSPECTION_LIST.format(site=int(swis.loc[site_id, "swis_site_id"]))
            add(site_id, D_ON_FILE, listing, float(got["on_file"]))
            if pd.notna(got["oldest"]):
                add(site_id, D_FIRST, listing, text=str(got["oldest"].date()))
            if pd.notna(got["newest"]):
                add(site_id, D_NEWEST, listing, text=str(got["newest"].date()))
    out = pd.DataFrame(rows, columns=[*schemas.site_metrics.columns, "pull_id"])
    return schemas.site_metrics.validate(out)


def measures(
    pull_dir: Path, inspections: pd.DataFrame, items: pd.DataFrame, years: list[int]
) -> pd.DataFrame:
    """``site_metrics`` rows for a landfill's page: per year counted, how many inspections of
    the landfill SWIS lists, and at how many of them the inspector noted a state standard as
    not met, an area of concern, or an item under a gas standard.

    Only published inspections of the landfill activity are counted; inspections of another
    activity at the same site (a transfer station, a compost facility) are not. Every landfill
    SWIS lists with a landfill activity gets a row for every year counted; a site with no
    landfill activity gets none. A count of none is written as the words "none listed", never
    as zero.
    """
    swis = read_sites(pull_dir)
    swis = swis[swis["landfill_activities"] > 0].set_index("site_id")
    counted = inspections[inspections["landfill"] & (inspections["status"] == PUBLISHED)]
    counted = counted.assign(year=counted["date"].dt.year)
    unread = counted[(counted["not_met"] | counted["concern"]) & ~counted["items_read"]]
    unread = unread[unread["year"].isin(years)]
    if len(unread):
        raise ValueError(f"{len(unread)} inspections in the years counted have items not read")
    gas = set(items.loc[items["gas_related"], "inspection_id"])
    counted = counted.assign(gas=counted["inspection_id"].isin(gas))
    counts = counted.groupby(["site_id", "year"]).agg(
        **{
            M_INSPECTIONS: ("inspection_id", "size"),
            M_NOT_MET: ("not_met", "sum"),
            M_CONCERN: ("concern", "sum"),
            M_GAS: ("gas", "sum"),
        }
    )
    rows = []
    for site_id in sorted(swis.index):
        address = BASE + INSPECTION_LIST.format(site=int(swis.loc[site_id, "swis_site_id"]))
        for year in years:
            got = counts.loc[(site_id, year)] if (site_id, year) in counts.index else None
            for metric_id in MEASURES:
                count = int(got[metric_id]) if got is not None else 0
                rows.append(
                    {
                        "site_id": site_id,
                        "metric_id": metric_id,
                        "period": str(year),
                        "source": SOURCE,
                        "value": float(count) if count else None,
                        "value_text": None if count else NONE_LISTED,
                        "unit": UNIT,
                        "kind": "reported",
                        "confirmed": True,
                        "source_id": swis.loc[site_id, "swis_number"],
                        "url": address,
                        "pull_id": pull_dir.name,
                    }
                )
    out = pd.DataFrame(rows, columns=[*schemas.site_metrics.columns, "pull_id"])
    return schemas.site_metrics.validate(out)
