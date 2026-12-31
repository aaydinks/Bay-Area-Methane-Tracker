"""Published flights that measured a landfill's whole methane emission (ADR 0058).

An aircraft with a gas analyser and a wind sensor flies closed loops around a landfill at rising
heights, and the balance of what enters and leaves the loops gives the emission of the whole
site on that day, with an uncertainty. That is a different quantity from this project's
estimate, which is methane above a floor seen by plume imagers. The flights are listed beside
the estimate. They are never a pass, a detection or an input of the model.

Four documents, each fetched and read on 2026-12-30:

- ``guha-2020``: Guha et al. 2020, Environ. Sci. Technol., doi 10.1021/acs.est.0c01212,
  Supporting Information, tables S3 (inventory figures) and S4 (34 flights at ten Bay Area
  landfills, 2016 to 2019). The publisher's record on figshare gives the licence CC BY-NC 4.0.
- ``16RD018``: Scientific Aviation's report to CARB under contract 16RD018 (flights September
  2017 to May 2019), tables 1 and 2.
- ``16ISD006``: the slides of the Cal Poly study for CalRecycle and CARB (contracts DRR16109 and
  16ISD006), "Results: Aerial Tests", shown on two slides.
- ``18RD032``: Scientific Aviation's report to CARB under agreement 18RD032 (flights November
  2019 to February 2021), table 1 and the text on each flight.

The three reports on CARB's site state no licence, so their figures stay in review copies and
none of them is written into this repository. Guha's table prints each landfill's name in a cell
that spans its rows, which the PDF's text loses, so the names are keyed by hand in
``data/registry/whole_site_flights_guha.csv`` and every keyed row is compared with the PDF.

**Units.** All four publish methane in kilograms an hour (written kg/h, kg/hr or kg h-1), so
the conversion to this project's kg/hr is a factor of 1.

**Checks.** Each reader refuses a layout it does not expect, and compares what it read with
something else the same document says: Guha's inventory column with its table S3; 16RD018's mean
and standard deviation of all landfill flights, and its mean for each landfill flown more than
once; 18RD032's stated number of flights and landfills, and the rate its text gives for each
flight; and the two copies of the Cal Poly table with each other. Flights that two publications
list must agree.
"""

from __future__ import annotations

import io
import json
import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest, finished_pulls

NAME = "whole-site-flights"  # the pull folder and the command
OPEN_SOURCE = "guha-2020-flights"  # keys of config/data_terms.yaml
CARB_SOURCE = "carb-flights"
LICENCE_RECORD = "https://api.figshare.com/v2/articles/12674546"
LICENCE = "CC BY-NC 4.0"
UNIT = "kg/hr"
KG_PER_HR = 1.0  # every publication gives kilograms an hour
MATCH_M = 1500.0  # CARB's points are rounded to 0.01 degree, about 1.1 km
CRS_M = "EPSG:32610"
AGREE = 1.0  # kg/hr: two publications of one flight differ by rounding only
GUHA_FILE = "whole_site_flights_guha.csv"
CROSSWALK_FILE = "whole_site_flights_crosswalk.csv"


@dataclass(frozen=True)
class Publication:
    key: str
    source: str
    url: str
    file: str
    label: str
    table: str


# In order of preference: where two publications list one flight, the first one's row is kept.
PUBLICATIONS = {
    p.key: p
    for p in (
        Publication(
            "guha-2020",
            OPEN_SOURCE,
            "https://ndownloader.figshare.com/files/23987261",
            "guha-2020-si.pdf",
            "Guha et al. 2020",
            "table S4",
        ),
        Publication(
            "16RD018",
            CARB_SOURCE,
            "https://ww2.arb.ca.gov/sites/default/files/classic/research/apr/past/16rd018.pdf",
            "carb-16rd018.pdf",
            "CARB report 16RD018",
            "table 1",
        ),
        Publication(
            "16ISD006",
            CARB_SOURCE,
            "https://ww2.arb.ca.gov/sites/default/files/2021-03/lfg-emissions-ppt-calpoly-16isd006.pdf",
            "calpoly-16isd006.pdf",
            "Cal Poly slides, contract 16ISD006",
            "Results: Aerial Tests",
        ),
        Publication(
            "18RD032",
            CARB_SOURCE,
            "https://ww2.arb.ca.gov/sites/default/files/2021-05/CARB%20Final%20Final%20Summary%20Report_2021_ADA.pdf",
            "carb-18rd032.pdf",
            "CARB report 18RD032",
            "table 1",
        ),
    )
}
SOURCES = {OPEN_SOURCE: "guha", CARB_SOURCE: "carb"}  # source -> prefix of its measure ids
LINK = {OPEN_SOURCE: "https://doi.org/10.1021/acs.est.0c01212.s001"}  # else the document's URL
SPAN = {OPEN_SOURCE: "2016 to 2019", CARB_SOURCE: "2017 to 2021"}  # the flights a source lists

# Suffix of each measure id -> its unit. A flight's own rows carry its date as their period, and
# the summary rows carry the source's span of years.
SUMMARY_UNITS = {
    "flights": "count",
    "flight_years": "years",
    "ch4_median": UNIT,
    "ch4_low": UNIT,
    "ch4_high": UNIT,
}
FLIGHT_UNITS = {"flight_ch4": UNIT, "flight_ch4_pm": UNIT, "flight_report": "publication"}
UNITS = {
    f"{prefix}_{suffix}": unit
    for prefix in SOURCES.values()
    for suffix, unit in {**SUMMARY_UNITS, **FLIGHT_UNITS}.items()
} | {"carb_flights_unusable": "count"}


class LayoutError(ValueError):
    """A document is not laid out as this step reads it, or disagrees with itself."""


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


def check_licence(record: dict) -> None:
    """The publisher's record must still give the licence the open source is listed under."""
    found = (record.get("license") or {}).get("name")
    if found != LICENCE:
        raise ValueError(f"the publisher's record gives the licence {found!r}, not {LICENCE!r}")
    if not any(str(f.get("id")) == "23987261" for f in record.get("files") or []):
        raise ValueError("the publisher's record no longer lists the file this step reads")


def pull(raw_root: Path, client: httpx.Client | None = None) -> Path:
    """Download the four documents and the publisher's licence record, with a manifest.

    Everything is fetched and read before the folder is made, so a document that has moved or
    changed its layout leaves nothing behind.
    """
    with client or httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as c:
        record = json.loads(_get(c, LICENCE_RECORD))
        check_licence(record)
        documents = {p.key: _get(c, p.url) for p in PUBLICATIONS.values()}
    n = 0
    for key, body in documents.items():
        if not body.startswith(b"%PDF-"):
            raise LayoutError(f"{PUBLICATIONS[key].url} did not return a PDF")
        n += len(READERS[key](page_texts(body)))
    manifest = PullManifest.start(
        NAME,
        LICENCE_RECORD,
        {"documents": {p.file: p.url for p in PUBLICATIONS.values()}, "licence_of_guha": LICENCE},
    )
    pull_dir = raw_root / NAME / manifest.pull_id
    pull_dir.mkdir(parents=True)
    paths = []
    for key, body in documents.items():
        path = pull_dir / PUBLICATIONS[key].file
        path.write_bytes(body)
        paths.append(path)
    path = pull_dir / "guha-2020-licence-record.json"
    path.write_text(json.dumps(record, indent=1, sort_keys=True))
    manifest.finish(pull_dir, [*paths, path], n_records=n)
    return pull_dir


def pulls(raw_root: Path) -> list[Path]:
    """Finished pulls, oldest first."""
    return finished_pulls(raw_root / NAME, f"{NAME}-")


# ---- read the documents ---------------------------------------------------------------------


def page_texts(pdf: bytes) -> list[str]:
    """The text of each page, in the order the PDF draws it."""
    from pypdf import PdfReader

    return [page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages]


def _only_page(pages: Sequence[str], *phrases: str) -> int:
    hits = [i for i, text in enumerate(pages) if all(p in text for p in phrases)]
    if len(hits) != 1:
        raise LayoutError(f"expected one page with {phrases}, found {len(hits)}")
    return hits[0]


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def _row(landfill: str, date: pd.Timestamp, ch4: float | None, pm: float | None, **more) -> dict:
    return {
        "landfill": landfill,
        "flight_date": date.date().isoformat(),
        "ch4_published": ch4,
        "uncertainty_published": pm,
        "usable": True,
        "note": None,
        "lat": None,
        "lon": None,
        **more,
    }


_GUHA_ROW = re.compile(
    r"(?:BAAQMD|ARB|CalRecycle) (\d{1,2}/\d{1,2}/20\d\d) (\d+) (\d+) (\d+) (\d+)(?!\d)"
)
_GUHA_INVENTORY = re.compile(r"^(.+?) (\d+) (\d+) (\d+)\s*$")
# Table S4's name for a landfill -> how the line of table S3 for the same landfill starts.
_GUHA_IN_S3 = {
    "Altamont": "Waste Management of Alameda County (Altamont)",
    "Vasco": "Republic Services Vasco Road",
    "Keller Canyon": "Keller Canyon Landfill Company",
    "Newby Island": "International Disposal Corp of CA (Newby Island)",
    "Potrero Hills": "Potrero Hills Landfill",
    "Redwood": "Redwood Landfill Inc",
    "Sonoma County": "Republic Services of Sonoma County",
    "Kirby Canyon": "Kirby Canyon Recycling and Disposal Facility",
    "Guadalupe": "Guadalupe Rubbish Disposal",
    "Half Moon Bay (Ox Mountain)": "Browning-Ferris Industries of CA, Inc (Ox Mountain)",
}


def read_guha(pages: Sequence[str]) -> list[dict]:
    """Table S4's rows in the order printed, without the landfill's name, which the PDF's text
    puts out of order. ``guha_flights`` adds the names keyed by hand."""
    first = _only_page(pages, "Table S4: Summary of airplane-measured", "GHGRP")
    if "(kg/h)" not in pages[first]:
        raise LayoutError("Guha table S4 no longer gives its unit as kg/h")
    rows = []
    for page in (first, first + 1):  # the table runs onto the next page
        for m in _GUHA_ROW.finditer(pages[page]):
            date, ch4, pm, inventory, _ = m.groups()
            rows.append(
                _row(
                    "",
                    pd.to_datetime(date, format="%m/%d/%Y"),
                    float(ch4),
                    float(pm),
                    page=page + 1,
                    inventory=int(inventory),
                )
            )
        dates = len(re.findall(r"\d{1,2}/\d{1,2}/20\d\d", pages[page]))
        if dates != sum(r["page"] == page + 1 for r in rows):
            raise LayoutError(f"Guha table S4: page {page + 1} has a dated line that was not read")
    if not rows:
        raise LayoutError("Guha table S4 has no rows")
    return rows


def _guha_inventory(pages: Sequence[str]) -> dict[str, dict[int, int]]:
    """Table S3: metric tons of methane a year for each landfill of table S4."""
    text = pages[_only_page(pages, "Table S3: List of SFBA", "Methane emissions")]
    if "(metric tons)" not in text or "2016 2017 2018" not in text:
        raise LayoutError("Guha table S3 is not in metric tons for 2016 to 2018")
    lines = [m.groups() for line in text.splitlines() if (m := _GUHA_INVENTORY.match(line))]
    out = {}
    for name, start in _GUHA_IN_S3.items():
        mine = [line for line in lines if line[0].startswith(start)]
        if len(mine) != 1:
            raise LayoutError(f"Guha table S3 has {len(mine)} lines for {name}")
        out[name] = dict(zip((2016, 2017, 2018), map(int, mine[0][1:]), strict=True))
    return out


def guha_flights(pages: Sequence[str], keyed: pd.DataFrame) -> list[dict]:
    """Table S4 with the names keyed by hand, refused unless every keyed row is the PDF's.

    The keyed rows must be the PDF's rows, in order. Each name is then checked with the table's
    own inventory column, which is table S3's tonnes a year over 8,760 hours (a 2019 flight
    carries the 2018 figure).
    """
    rows = read_guha(pages)
    inventory = _guha_inventory(pages)
    if len(rows) != len(keyed):
        raise LayoutError(f"Guha table S4 has {len(rows)} rows; {GUHA_FILE} has {len(keyed)}")
    for row, key in zip(rows, keyed.itertuples(), strict=True):
        pdf = (row["flight_date"], row["ch4_published"], row["uncertainty_published"])
        if pdf != (key.flight_date, key.ch4_kg_h, key.uncertainty_kg_h):
            raise LayoutError(f"{GUHA_FILE}: {key.landfill} {key.flight_date} differs from the PDF")
        year = min(int(key.flight_date[:4]), 2018)
        if key.landfill not in inventory:
            raise LayoutError(f"{GUHA_FILE}: {key.landfill!r} is not a landfill of table S4")
        if abs(inventory[key.landfill][year] * 1000 / 8760 - row["inventory"]) > 1:
            raise LayoutError(
                f"{GUHA_FILE}: {key.landfill} {key.flight_date} carries another landfill's "
                "inventory figure in the PDF"
            )
        row["landfill"] = key.landfill
        row["checked"] = bool(key.confirmed)
    return rows


_D = r"(-?[\d,]+|--)"
_16RD018_ROW = re.compile(
    rf"^(?:(.+?) )?(\d{{1,2}}/\d{{1,2}}/\d{{4}}) (\d\d\.\d\d) (-\d{{3}}\.\d\d) "
    rf"([\d,]+) {_D} {_D} {_D} {_D} (\d+) (\d+) ([\d.]+)$"
)


def read_16rd018(pages: Sequence[str]) -> list[dict]:
    """The landfills of 16RD018's table 1, checked against the averages in its table 2."""
    page = _only_page(
        pages, "Table 1. Summary of individual results sorted by source type.", "\nLandfills"
    )
    head, _, body = pages[page].partition("\nLandfills")
    if not re.search(r"CH4 Em\. .*\(m\) \(kg/hr\) Uncertainty \(kg/hr\) CO2 Em\.", head):
        raise LayoutError("16RD018 table 1 has other columns")
    rows, name = [], ""
    for line in (re.sub(r"\s+", " ", x).strip() for x in body.splitlines()):
        if not line:
            continue
        m = _16RD018_ROW.match(line)
        if not m:  # the first part of a name that wraps onto the row's own line
            if name or re.search(r"\d", line):
                raise LayoutError(f"16RD018 table 1: cannot read {line!r}")
            name = line
            continue
        landfill = " ".join(x for x in (name, m[1]) if x)
        if not landfill:
            raise LayoutError("16RD018 table 1 has a row with no landfill")
        rows.append(
            _row(
                landfill,
                pd.to_datetime(m[2], format="%m/%d/%Y"),
                _number(m[6]),
                _number(m[7]),
                lat=float(m[3]),
                lon=float(m[4]),
                page=page + 1,
            )
        )
        name = ""
    if name:
        raise LayoutError(f"16RD018 table 1 ends with {name!r}")
    _check_16rd018(rows, pages[_only_page(pages, "All Landfill Measurements")])
    return rows


def _check_16rd018(rows: list[dict], text: str) -> None:
    section = text.partition("All Landfill Measurements")[2].partition("\nDairies")[0]
    total = re.match(r" (\d+) ([\d.]+) ([\d.]+) ", section)
    if not total:
        raise LayoutError("16RD018 table 2 has no line for all landfills")
    rates = [r["ch4_published"] for r in rows]
    n, mean, sd = int(total[1]), float(total[2]), float(total[3])
    if (
        len(rates) != n
        or abs(statistics.mean(rates) - mean) > 1
        or abs(statistics.stdev(rates) - sd) > 1
    ):
        raise LayoutError("16RD018: table 1's landfills do not give table 2's average")
    means = re.findall(r"^([A-Z][A-Za-z ]+?) (\d+) ([\d.]+) ([\d.]+) [\d.]+%\s*$", section, re.M)
    by_name: dict[str, list[float]] = {}
    for r in rows:
        by_name.setdefault(r["landfill"].replace("Potrero", "Portrero"), []).append(
            r["ch4_published"]
        )
    repeated = {k for k, v in by_name.items() if len(v) > 1}
    if {name for name, *_ in means} != repeated:
        raise LayoutError("16RD018: table 2 averages other landfills than table 1 repeats")
    for name, count, mean, _ in means:
        if (
            len(by_name[name]) != int(count)
            or abs(statistics.mean(by_name[name]) - float(mean)) > 2
        ):  # the two tables of the report differ by up to 1.8 kg/hr
            raise LayoutError(f"16RD018: table 1 does not give table 2's average for {name}")


_CALPOLY_ROW = re.compile(
    r"^(.+?) (\d{1,2}/\d{1,2}/\d\d) (-?[\d.]+)(\*?) ([\d.]+) (\d+) (\d+) ([\d.]+) (\d+) (\d+)"
    r"(?: \d+)?$"  # the slide's number, on the last row
)


def read_calpoly(pages: Sequence[str]) -> list[dict]:
    """The Cal Poly table, which two slides show: the second marks rates below detection."""
    hits = [i for i, t in enumerate(pages) if "Results: Aerial Tests" in t and "Site Date" in t]
    if len(hits) != 2:
        raise LayoutError(f"expected the Cal Poly table on two slides, found {len(hits)}")
    tables = []
    for i in hits:
        if "CH4 Emission (kg/hr) UC1 (kg/hr)" not in re.sub(r"\s+", " ", pages[i]):
            raise LayoutError("the Cal Poly table has other columns")
        table = []
        for line in (re.sub(r"\s+", " ", x).strip() for x in pages[i].splitlines()):
            m = _CALPOLY_ROW.match(line)
            if m:
                table.append((m[1], m[2], float(m[3]), float(m[5]), m[4] == "*"))
            elif re.search(r"\d/\d{1,2}/\d\d ", line):
                raise LayoutError(f"the Cal Poly table: cannot read {line!r}")
        tables.append(table)
    first, second = ([row[:4] for row in t] for t in tables)
    if not first or first != second:
        raise LayoutError("the two slides of the Cal Poly table differ")
    return [
        _row(
            name,
            pd.to_datetime(date, format="%m/%d/%y"),
            ch4,
            pm,
            note="below the method's detection limit" if below else None,
            page=hits[1] + 1,
        )
        for name, date, ch4, pm, below in tables[1]
    ]


_18RD032_ROW = re.compile(
    r"^(?:(.+?))?(\*{0,2}) (\d\d/\d\d/\d\d) (\d\d\.\d\d) (-\d{3}\.\d\d) "
    r"(?:(-?\d+) ± (\d+)(?: -?\d+ ± \d+){1,2}|(attempted- not successful) -?\d+ \d+) "
    r"\d+ \d+ [\d.]+ (\d+)$"
)
_18RD032_HEADING = re.compile(
    r"(?<!\d)(\d{1,3})\. ([A-Z][A-Za-z&.' /*-]{2,60}?),? ?(\d\d-\d\d-\d\d)(?!\d)"
)


def read_18rd032(pages: Sequence[str]) -> list[dict]:
    """The landfills of 18RD032's table 1, checked against its counts and its text.

    One asterisk means the flight "was attempted but was not completed and should not be used
    for quantitative purposes". Two mean that some species was below its detection limit, most
    often ethane, and the methane figure stands.
    """
    first = _only_page(pages, "Table 1. Summary of individual results sorted by source type.")
    intro = re.sub(r"\s+", " ", pages[first])
    if "*indicates that the measurement was attempted but was not completed" not in intro:
        raise LayoutError("18RD032 no longer explains its asterisks as this step reads them")
    stated = re.search(r"(\d+) landfills \((\d+) total measurements\)", intro)
    if not stated:
        raise LayoutError("18RD032 does not state its number of landfills and flights")
    rows, page = [], first
    while re.search(r"^Landfills", pages[page], re.M):
        body = re.split(r"^Landfills(?: cont\.)?\s*$", pages[page], maxsplit=1, flags=re.M)[1]
        body, end, _ = body.partition("CH4 Em.")
        if not end or "(kg h-1)" not in pages[page]:
            raise LayoutError(f"18RD032 table 1, page {page + 1}: the unit row is missing")
        name = ""
        for line in (re.sub(r"\s+", " ", x).strip() for x in body.splitlines()):
            if not line or line.startswith("Site Date Lat. Lon. Laps"):
                continue
            m = _18RD032_ROW.match(line)
            if not m:
                if name or re.search(r"\d", line):
                    raise LayoutError(f"18RD032 table 1: cannot read {line!r}")
                name = line
                continue
            landfill = " ".join(x for x in (name, m[1]) if x)
            if not landfill:
                raise LayoutError("18RD032 table 1 has a row with no landfill")
            if m[8] and m[2] != "*":
                raise LayoutError(f"18RD032: {landfill} {m[3]} has no rate and no flag")
            note = None
            if m[2] == "*":
                note = "flagged by the report as not for quantitative use"
            rows.append(
                _row(
                    landfill,
                    pd.to_datetime(m[3], format="%m/%d/%y"),
                    float(m[6]) if m[6] else None,
                    float(m[7]) if m[7] else None,
                    usable=m[2] != "*",
                    note=note,
                    lat=float(m[4]),
                    lon=float(m[5]),
                    page=page + 1,
                )
            )
            name = ""
        if name:
            raise LayoutError(f"18RD032 table 1, page {page + 1} ends with {name!r}")
        page += 1
    n_sites = len({r["landfill"] for r in rows})
    if (n_sites, len(rows)) != (int(stated[1]), int(stated[2])):
        raise LayoutError(
            f"18RD032: read {len(rows)} flights at {n_sites} landfills; it states "
            f"{stated[2]} at {stated[1]}"
        )
    _check_18rd032(rows, pages[page:])
    return rows


def _check_18rd032(rows: list[dict], pages: Sequence[str]) -> None:
    """Compare each row with the report's text on that flight, numbered in the table's order.

    The text gives the date, and for most flights the rate. A rate it calls an underestimate is
    noted on the row.
    """
    text = "\n".join(re.sub(r"\s+", " ", p) for p in pages)
    text = text.partition("V.I. Landfills")[2].partition("V.II.")[0]
    heads = list(_18RD032_HEADING.finditer(text))
    ends = [h.start() for h in heads[1:]] + [len(text)]
    sections = {int(h[1]): (h[3], text[h.end() : end]) for h, end in zip(heads, ends, strict=True)}
    if sorted(sections) != list(range(1, len(rows) + 1)) or len(heads) != len(rows):
        raise LayoutError(f"18RD032's text covers {len(sections)} of {len(rows)} landfill flights")
    for i, row in enumerate(rows, start=1):
        date, body = sections[i]
        row["in_text"] = False
        if pd.to_datetime(date, format="%m-%d-%y").date().isoformat() != row["flight_date"]:
            raise LayoutError(f"18RD032: flight {i} is dated {date} in the text")
        rate = re.search(r"(-?[\d,.]+) ?± ?([\d,.]+) kg", body)
        if rate:
            if row["ch4_published"] is None or abs(_number(rate[1]) - row["ch4_published"]) > 1:
                raise LayoutError(f"18RD032: the text gives another rate for flight {i}")
            row["in_text"] = True
        if row["usable"] and "underestimate" in body:
            row["note"] = "the report calls this figure a likely underestimate"


READERS = {
    "guha-2020": read_guha,
    "16RD018": read_16rd018,
    "16ISD006": read_calpoly,
    "18RD032": read_18rd032,
}


# ---- registry files -------------------------------------------------------------------------


def _flag(column: pd.Series, name: str) -> pd.Series:
    if not column.isin(["true", "false"]).all():
        raise ValueError(f"{name}: confirmed must be true or false")
    return column == "true"


def read_guha_keyed(path: Path) -> pd.DataFrame:
    """Table S4 as keyed by hand, in the order printed."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    columns = ["landfill", "flight_date", "ch4_kg_h", "uncertainty_kg_h", "page", "confirmed"]
    if list(df.columns) != columns:
        raise ValueError(f"{path.name} has columns {list(df.columns)}; expected {columns}")
    df["confirmed"] = _flag(df["confirmed"], path.name)
    return df.astype({"ch4_kg_h": float, "uncertainty_kg_h": float})


def read_crosswalk(path: Path) -> pd.DataFrame:
    """Each publication's name for a landfill -> ``site_id``, or blank with the reason."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    columns = ["publication", "landfill", "site_id", "confirmed", "notes"]
    if list(df.columns) != columns:
        raise ValueError(f"{path.name} has columns {list(df.columns)}; expected {columns}")
    unknown = sorted(set(df["publication"]) - set(PUBLICATIONS))
    if unknown:
        raise ValueError(f"{path.name} names unknown publications {unknown}")
    if df.duplicated(["publication", "landfill"]).any():
        raise ValueError(f"{path.name} lists a name twice for one publication")
    df["confirmed"] = _flag(df["confirmed"], path.name)
    if ((df["site_id"] == "") & (df["confirmed"] | (df["notes"] == ""))).any():
        raise ValueError(f"{path.name}: a name with no site_id needs a reason and no confirmation")
    return df


# ---- one table of flights -------------------------------------------------------------------


def _distances(flights: pd.DataFrame, sites: gpd.GeoDataFrame) -> pd.DataFrame:
    """Metres from each flight's point to the matched outline and to the nearest outline."""
    pts = gpd.GeoSeries(
        gpd.points_from_xy(flights["lon"], flights["lat"]), index=flights.index, crs="EPSG:4326"
    ).to_crs(CRS_M)
    outlines = sites.set_index("site_id").geometry.to_crs(CRS_M)
    rows = []
    for i, point in pts.items():
        if pd.isna(flights.loc[i, "lon"]):
            rows.append((None, None, None))
            continue
        d = outlines.distance(point)
        mine = flights.loc[i, "site_id"]
        rows.append((float(d[mine]) if mine in d.index else None, d.idxmin(), float(d.min())))
    return pd.DataFrame(rows, index=flights.index, columns=["match_m", "nearest", "nearest_m"])


def read_pull(
    pull_dir: Path, keyed: pd.DataFrame, crosswalk: pd.DataFrame, sites: gpd.GeoDataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Every flight the four publications list, and the names with no landfill in the registry."""
    documents = {
        key: page_texts((pull_dir / p.file).read_bytes()) for key, p in PUBLICATIONS.items()
    }
    return assemble(documents, keyed, crosswalk, sites, pull_id=pull_dir.name)


def assemble(
    documents: dict[str, Sequence[str]],
    keyed: pd.DataFrame,
    crosswalk: pd.DataFrame,
    sites: gpd.GeoDataFrame,
    *,
    pull_id: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The flights as one table, matched to landfills, with repeats marked.

    A name the crosswalk does not list stops the step: a new name is never guessed. A matched
    flight whose published point is more than ``MATCH_M`` from the landfill's outline stops it
    too. The same landfill on the same day in two publications is one flight: the row of the
    first publication in ``PUBLICATIONS`` is kept, and the two must give the same figures.
    """
    frames = []
    for key, pages in documents.items():
        rows = guha_flights(pages, keyed) if key == "guha-2020" else READERS[key](pages)
        frames.append(pd.DataFrame(rows).assign(publication=key))
    flights = pd.concat(frames, ignore_index=True)
    flights["checked"] = flights["checked"].fillna(True).astype(bool)
    flights["in_text"] = flights["in_text"].fillna(False).astype(bool)
    known = crosswalk.set_index(["publication", "landfill"])
    names = pd.MultiIndex.from_frame(flights[["publication", "landfill"]])
    missing = sorted(set(names) - set(known.index))
    if missing:
        raise ValueError(f"{CROSSWALK_FILE} does not list {missing}")
    gone = sorted(set(known.index) - set(names))
    if gone:
        raise ValueError(f"{CROSSWALK_FILE} lists names no publication uses: {gone}")
    unknown = sorted(set(crosswalk["site_id"]) - {""} - set(sites["site_id"]))
    if unknown:
        raise ValueError(f"{CROSSWALK_FILE} names landfills not in the site table: {unknown}")
    flights["site_id"] = known.loc[names, "site_id"].replace("", None).to_numpy()
    flights["confirmed"] = known.loc[names, "confirmed"].to_numpy() & flights["checked"].to_numpy()
    distance = _distances(flights, sites)
    far = distance["match_m"] > MATCH_M
    if far.any():
        raise ValueError(
            "flights published away from the landfill they are matched to: "
            f"{sorted(set(flights.loc[far, 'landfill']))}"
        )
    flights["ch4_kg_hr"] = flights["ch4_published"].astype(float) * KG_PER_HR
    flights["uncertainty_kg_hr"] = flights["uncertainty_published"].astype(float) * KG_PER_HR
    flights["repeat_of"] = _repeats(flights)
    flights["table_ref"] = [
        f"{PUBLICATIONS[p].table}, PDF page {int(n)}"
        for p, n in zip(flights["publication"], flights["page"], strict=True)
    ]
    flights["url"] = flights["publication"].map({p.key: p.url for p in PUBLICATIONS.values()})
    flights["pull_id"] = pull_id
    unmatched = flights[flights["site_id"].isna()].assign(
        nearest=distance["nearest"], nearest_m=distance["nearest_m"].round(0)
    )
    unmatched = (
        unmatched.groupby(["publication", "landfill"], as_index=False)
        .agg(
            flights=("flight_date", "size"),
            nearest=("nearest", "first"),
            nearest_m=("nearest_m", "min"),
        )
        .merge(crosswalk[["publication", "landfill", "notes"]], on=["publication", "landfill"])
    )
    columns = list(schemas.whole_site_flights.columns)
    return schemas.whole_site_flights.validate(flights[columns]), unmatched


def _repeats(flights: pd.DataFrame) -> list[str | None]:
    kept: dict[tuple[str, str], int] = {}
    order = {key: i for i, key in enumerate(PUBLICATIONS)}
    out: dict[int, str | None] = {}
    for i in sorted(flights.index, key=lambda i: (order[flights.loc[i, "publication"]], i)):
        row = flights.loc[i]
        out[i] = None
        if pd.isna(row["site_id"]):
            continue
        key = (row["site_id"], row["flight_date"])
        if key not in kept:
            kept[key] = i
            continue
        first = flights.loc[kept[key]]
        if first["publication"] == row["publication"]:
            raise LayoutError(f"{row['publication']} lists {key} twice")
        for column in ("ch4_kg_hr", "uncertainty_kg_hr"):
            if not abs(first[column] - row[column]) <= AGREE:
                raise LayoutError(
                    f"{first['publication']} and {row['publication']} give different figures "
                    f"for {key}"
                )
        out[i] = first["publication"]
    return [out[i] for i in flights.index]


# ---- measures -------------------------------------------------------------------------------


def measures(flights: pd.DataFrame) -> pd.DataFrame:
    """``site_metrics`` rows per landfill and source: each usable flight, and a summary.

    Repeats are left out. A flight its report flags as not for quantitative use is counted in
    ``carb_flights_unusable`` and gives no figure. A median and range are given from two flights
    up. The two sources are never combined, because their terms differ.
    """
    ours = flights[flights["site_id"].notna() & flights["repeat_of"].isna()]
    source = ours["publication"].map({p.key: p.source for p in PUBLICATIONS.values()})
    rows = []
    for (site_id, name), group in ours.groupby([ours["site_id"], source], sort=True):
        prefix = SOURCES[name]
        usable = group[group["usable"]].sort_values("flight_date")
        reports = list(dict.fromkeys(group.sort_values("flight_date")["publication"]))
        common = {
            "site_id": site_id,
            "source": name,
            "kind": "context",
            "confirmed": bool(group["confirmed"].all()),
        }
        url = LINK.get(name) or (group["url"].iloc[0] if len(reports) == 1 else None)

        def add(
            suffix, value=None, text=None, *, period, link, cited, common=common, prefix=prefix
        ):
            metric_id = f"{prefix}_{suffix}"
            rows.append(
                {
                    **common,
                    "metric_id": metric_id,
                    "period": period,
                    "value": value,
                    "value_text": text,
                    "unit": UNITS[metric_id],
                    "source_id": cited,
                    "url": link,
                }
            )

        summary = {"period": SPAN[name], "link": url, "cited": ", ".join(reports)}
        add("flights", float(len(usable)), **summary)
        if len(usable):
            years = sorted({d[:4] for d in usable["flight_date"]})
            add("flight_years", text=", ".join(years), **summary)
        if len(usable) > 1:
            rate = usable["ch4_kg_hr"]
            for suffix, value in (
                ("ch4_median", rate.median()),
                ("ch4_low", rate.min()),
                ("ch4_high", rate.max()),
            ):
                add(suffix, float(value), **summary)
        if name == CARB_SOURCE:
            add("flights_unusable", float((~group["usable"]).sum()), **summary)
        for f in usable.itertuples():
            flight = {
                "period": f.flight_date,
                "link": LINK.get(name, f.url),
                "cited": f"{f.publication}, {f.table_ref}",
            }
            label = PUBLICATIONS[f.publication].label
            add("flight_ch4", float(f.ch4_kg_hr), **flight)
            add("flight_ch4_pm", float(f.uncertainty_kg_hr), **flight)
            add("flight_report", text=f"{label}; {f.note}" if pd.notna(f.note) else label, **flight)
    return schemas.site_metrics.validate(
        pd.DataFrame(rows, columns=list(schemas.site_metrics.columns))
    )
