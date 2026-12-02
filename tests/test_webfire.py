"""EPA WebFIRE landfill reports (ADR 0028): the listing, the match to sites, the template reader
and the three tables.

``fixtures/webfire/listing_sample.html`` is eleven rows cut from EPA's results page as it stood on
2026-12-01, with the page's own headings. The spreadsheets are built here in the layout of EPA's
template, with made-up rows.
"""

from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import openpyxl
import pandas as pd
import pytest

from methanewatch import config, provenance, schemas
from methanewatch.config import load_data_terms
from methanewatch.ingest import pipeline, webfire
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

FIXTURE = Path(__file__).parent / "fixtures" / "webfire" / "listing_sample.html"
REPO = Path(__file__).parents[1]
NEWBY = "NEWBY ISLAND SANITARY LANDFILL AND RECYCLERY INTERNATIONAL DISPOSAL CORP OF CALIFORNIA (NEWBY ISLAND LANDFILL)"  # noqa: E501
SURFACE = "§63.1958(d) Operate the collection system so methane <500 ppm above background"
PRESSURE = "§63.1958(b) Operate the collection system with negative pressure"
TEMPERATURE = "§63.1958(c)(1) Operate each interior wellhead at <62.8 °C"


def _crosswalk(tmp_path: Path, rows: list[tuple]) -> pd.DataFrame:
    path = tmp_path / "webfire_crosswalk.csv"
    table = pd.DataFrame(
        rows, columns=["site_id", "webfire_facility", "webfire_city", "confirmed", "notes"]
    )
    table.to_csv(path, index=False)
    return webfire.read_crosswalk(path)


def _usual_crosswalk(tmp_path: Path) -> pd.DataFrame:
    return _crosswalk(
        tmp_path,
        [
            ("newby-island", NEWBY, "MILPITAS", "true", "checked"),
            ("potrero-hills", "POTRERO HILLS LANDFILL", "SUISUN CITY", "false", ""),
            ("vasco-road", "VASCO ROAD SANITARY LANDFILL", "LIVERMORE", "false", ""),
            ("vasco-road", "VASCO ROAD LANDFILL", "LIVERMORE", "false", ""),
            ("shoreline", "", "", "false", "left unmatched"),
        ],
    )


def _sheet(book, name: str, keys: list[str], rows: list[list]) -> None:
    """One sheet laid out as EPA's template: titles, a row of field keys starting in column B,
    EPA's example rows, then the operator's rows."""
    sheet = book.create_sheet(name)
    sheet.append([None, "DO NOT REMOVE OR EDIT INFORMATION IN THIS ROW"])
    sheet.append([None, "Company Record No.", *[f"Heading for {k}" for k in keys[1:]]])
    sheet.append([None, *keys])
    sheet.append([None, "e.g.: 1", *["e.g.: example" for _ in keys[1:]]])
    sheet.append([None, "e.g.:", *["e.g.:" for _ in keys[1:]]])
    for row in rows:
        sheet.append([None, *row])


def _template(
    *,
    version: str = "v3.00",
    period: tuple[str, str] = ("2026-02-01", "2026-07-31"),
    over: list[list] | None = None,
    wells: list[list] | None = None,
    concentration: bool = True,
    name: str = "63.1981(h) Semiannual Report (Spreadsheet Template)",
    leave_out: str | None = None,
) -> bytes:
    book = openpyxl.Workbook()
    welcome = book.active
    welcome.title = "Welcome"
    welcome.append(["DO NOT REMOVE OR EDIT INFORMATION IN THIS ROW"])
    welcome.append(["Template Name", name])
    welcome.append(["Template Version", version])
    start, end = (datetime.fromisoformat(d) for d in period)
    company_keys = ["RecordId", "CompanyName", "CityName", "StateFacId", "PeriodStartDate"]
    _sheet(
        book,
        "Company_Information",
        [*company_keys, "PeriodEndDate"],
        [[1, "Example Landfill", "Exampleville", "A0001", start, end]],
    )
    over_keys = [
        "RecordId",
        "RegulatedOperation_Ex",
        "ParameterLimitations_Ex",
        "StartDate_Ex",
        "EndDate_Ex",
        "Latitude_Ex",
        "Longitude_Ex",
    ]
    if concentration:
        over_keys.append("Concentration_Ex")
    if leave_out != "Exceedances":
        _sheet(book, "Exceedances", over_keys, over or [])
    _sheet(
        book,
        "Well_Expansion",
        ["RecordId", "Name_WE", "InstallDate_WE", "Location_WE"],
        wells or [],
    )
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _archive(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return out.getvalue()


def _pull_dir(tmp_path: Path, files: dict[str, bytes]) -> Path:
    """A finished pull holding the sample listing and one file per document number."""
    pull_dir = tmp_path / "raw" / webfire.SOURCE / f"{webfire.SOURCE}-20261201T000000Z"
    pull_dir.mkdir(parents=True)
    (pull_dir / webfire.LISTING).write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    documents = {}
    for file_name, content in files.items():
        (pull_dir / file_name).write_bytes(content)
        number = file_name.split(".")[0]
        documents[number] = {"file": file_name, "url": webfire.DOCUMENT.format(id=number)}
    (pull_dir / "manifest.json").write_text(json.dumps({"params": {"documents": documents}}))
    return pull_dir


def _project(tmp_path: Path) -> config.ProjectConfig:
    """The project with every folder the step touches under ``tmp_path``."""
    base = config.load_project()
    folders = {
        "raw": tmp_path / "raw",
        "interim": tmp_path / "interim",
        "registry": tmp_path / "registry",
    }
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)})


# --- the listing


def test_the_listing_gives_one_row_per_report_with_its_document_number():
    listing = webfire.parse_listing(FIXTURE.read_text(encoding="utf-8"))
    assert len(listing) == 11
    assert listing["document_id"].is_unique
    newest = listing.set_index("document_id").loc["87334530"]
    assert newest["facility"] == NEWBY
    assert newest["city"] == "MILPITAS"
    assert newest["submitted"] == pd.Timestamp("2026-08-31 19:46:53.611")
    assert newest["file_name"] == "63.1981_h-semiannual-report - Newby.zip"


@pytest.mark.parametrize(
    "page",
    [
        "<html><body><p>No reports found.</p></body></html>",
        "<table><thead><tr><th>Organization</th><th>Plant</th></tr></thead></table>",
    ],
)
def test_a_page_without_the_expected_table_stops_the_step(page):
    with pytest.raises(ValueError, match="expected headings"):
        webfire.parse_listing(page)


def test_a_county_is_read_without_the_word_county():
    assert webfire.county_name("SANTA CLARA COUNTY") == "SANTA CLARA"
    assert webfire.county_name("SAN BERNARDINO COUNT") == "SAN BERNARDINO"
    assert webfire.county_name("Alameda") == "ALAMEDA"
    assert webfire.county_name("not provided") == ""
    assert webfire.county_name("UNITED STATES") == ""


# --- matching


def test_reports_are_matched_by_facility_and_city_under_every_name_on_file(tmp_path):
    listing = webfire.parse_listing(FIXTURE.read_text(encoding="utf-8"))
    matched = webfire.match(listing, _usual_crosswalk(tmp_path))
    assert matched.groupby("site_id")["document_id"].count().to_dict() == {
        "newby-island": 3,
        "potrero-hills": 1,
        "vasco-road": 2,
    }
    assert matched["submitted"].is_monotonic_increasing
    assert matched.loc[matched["site_id"] == "newby-island", "confirmed"].all()
    assert not matched.loc[matched["site_id"] == "vasco-road", "confirmed"].any()


def test_a_facility_matched_twice_stops_the_step(tmp_path):
    with pytest.raises(ValueError, match="matched more than once"):
        _crosswalk(
            tmp_path,
            [
                ("vasco-road", "VASCO ROAD LANDFILL", "LIVERMORE", "false", ""),
                ("altamont", "Vasco Road Landfill", "Livermore", "false", ""),
            ],
        )


def test_unmatched_facilities_in_the_projects_counties_are_listed_for_a_hand_check(tmp_path):
    listing = webfire.parse_listing(FIXTURE.read_text(encoding="utf-8"))
    left = webfire.unmatched(listing, _usual_crosswalk(tmp_path), ["Santa Clara", "San Joaquin"])
    by_name = left.set_index("facility")
    # in a project county, or with no county given; never one in another county
    assert set(by_name.index) == {
        "SHORELINE AMPHITHEATRE",
        "KIRBY CANYON RECYCLING & DISPOSAL",
        "FORWARD INC LANDFILL",
        "COLD CANYON LANDFILL, INC",
    }
    assert by_name.loc["FORWARD INC LANDFILL", "county"] == ""
    assert "CHIQUITA CANYON LANDFILL" not in by_name.index


def test_the_registry_crosswalk_names_only_registry_sites_and_real_listing_rows():
    crosswalk = webfire.read_crosswalk(REPO / "data" / "registry" / "webfire_crosswalk.csv")
    sites = set(pd.read_csv(REPO / "data" / "registry" / "sites.csv")["site_id"])
    assert set(crosswalk["site_id"]) <= sites
    assert crosswalk["notes"].str.len().gt(0).all()
    listing = webfire.parse_listing(FIXTURE.read_text(encoding="utf-8"))
    matched = webfire.match(listing, crosswalk)
    assert {"newby-island", "potrero-hills", "vasco-road", "forward", "kirby-canyon"} <= set(
        matched["site_id"]
    )
    # the amphitheatre's reports are not the landfill's until a person says so
    assert "shoreline" not in set(matched["site_id"])


# --- the template


def test_the_operators_rows_are_read_and_epas_examples_are_not():
    content = _template(
        over=[
            [1, "SEM", SURFACE, datetime(2026, 2, 2), datetime(2026, 2, 12), 38.21, -121.97, 573],
            [1, "Well 7", PRESSURE, "3/2/2026", None, None, None, None],
        ],
        wells=[[1, "W-1", datetime(2026, 3, 9), "38.2133605, -121.9717294"]],
    )
    template = webfire.read_template(content)
    assert template["version"] == "v3.00"
    assert len(template[webfire.S_COMPANY]) == 1
    assert list(template[webfire.S_OVER]["RegulatedOperation_Ex"]) == ["SEM", "Well 7"]
    assert list(template[webfire.S_WELLS]["Name_WE"]) == ["W-1"]


def test_a_spreadsheet_that_is_not_the_template_is_passed_over():
    assert webfire.read_template(_template(name="Some other workbook")) is None
    plain = openpyxl.Workbook()
    out = io.BytesIO()
    plain.save(out)
    assert webfire.read_template(out.getvalue()) is None


def test_a_template_without_a_sheet_it_should_have_is_refused():
    with pytest.raises(ValueError, match="no Exceedances sheet"):
        webfire.read_template(_template(leave_out="Exceedances"))


def test_the_limit_is_told_from_the_paragraph_the_operator_chose():
    assert webfire.limit_kind(SURFACE) == "surface"
    assert webfire.limit_kind(PRESSURE) == "wellhead-pressure"
    assert webfire.limit_kind(TEMPERATURE) == "wellhead-temperature"
    assert webfire.limit_kind("§ 63.1958 (d) surface methane") == "surface"
    assert webfire.limit_kind("something else") == "other"
    assert set(webfire.LIMITS.values()) | {webfire.OTHER} == set(schemas.WEBFIRE_LIMIT_KINDS)


def test_an_archive_gives_its_spreadsheets_and_nothing_is_unpacked(tmp_path):
    book = _template()
    packed = tmp_path / "1.zip"
    packed.write_bytes(
        _archive({"report.pdf": b"%PDF", "sub/CA_report.xlsx": book, "~$lock.xlsx": b""})
    )
    assert [name for name, _ in webfire.workbooks(packed)] == ["sub/CA_report.xlsx"]
    bare = tmp_path / "2.zip"
    bare.write_bytes(book)  # a filing that is itself the spreadsheet
    assert [name for name, _ in webfire.workbooks(bare)] == ["2.zip"]
    other = tmp_path / "3.bin"
    other.write_bytes(b"not an archive")
    assert webfire.workbooks(other) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["1.zip", "2.zip", "3.bin"]


# --- the tables


def test_the_tables_keep_what_the_operator_wrote(tmp_path):
    report = _template(
        over=[
            [
                1,
                "SEM",
                SURFACE,
                datetime(2026, 2, 2, 10, 30),
                datetime(2026, 2, 12),
                38.21,
                -121.97,
                573,
            ],
            [1, "SEM", SURFACE, "2/3/2026", None, "38.22", "-121.98", "1,2oo"],
            [
                1,
                "Well 7",
                TEMPERATURE,
                datetime(2026, 3, 1),
                datetime(2026, 3, 8),
                None,
                None,
                None,
            ],
        ],
        wells=[
            [1, "W-1", datetime(2026, 3, 9), "38.2133605, -121.9717294"],
            [1, None, "not a date", "map.pdf"],
        ],
    )
    pull_dir = _pull_dir(tmp_path, {"87334530.zip": _archive({"CA_report.xlsx": report})})
    got = webfire.tables(pull_dir, _usual_crosswalk(tmp_path))
    filings = schemas.webfire_filings.validate(got["filings"])
    over = schemas.webfire_over_limit.validate(got["over_limit"])
    wells = schemas.webfire_wells.validate(got["wells"])

    filing = filings.iloc[0]
    assert (filing["site_id"], filing["document_id"]) == ("newby-island", "87334530")
    assert bool(filing["confirmed"]) and bool(filing["has_template"])
    assert filing["period_start"] == pd.Timestamp("2026-02-01")
    assert filing["period_end"] == pd.Timestamp("2026-07-31")
    assert filing["state_facility_id"] == "A0001"
    assert filing["url"].endswith("ID=87334530")

    assert list(over["kind"]) == ["surface", "surface", "wellhead-temperature"]
    # the time of day is dropped; a date typed as text is read; an unreadable number is missing
    assert list(over["start"]) == [
        pd.Timestamp(d) for d in ("2026-02-02", "2026-02-03", "2026-03-01")
    ]
    assert over["end"].isna().tolist() == [False, True, False]
    assert over["ppm"].iloc[0] == 573
    assert pd.isna(over["ppm"].iloc[1])
    assert over["lat"].iloc[1] == pytest.approx(38.22)

    assert wells["installed"].iloc[0] == pd.Timestamp("2026-03-09")
    assert wells["lat"].iloc[0] == pytest.approx(38.2133605)
    assert wells["lon"].iloc[0] == pytest.approx(-121.9717294)
    assert pd.isna(wells["installed"].iloc[1])
    assert pd.isna(wells["lat"].iloc[1])
    assert wells["location"].iloc[1] == "map.pdf"


def test_an_older_template_without_a_concentration_is_still_read(tmp_path):
    report = _template(
        version="v2.00",
        concentration=False,
        over=[[1, "SEM", SURFACE, datetime(2024, 8, 26), datetime(2024, 8, 27), 37.39, -120.5]],
    )
    pull_dir = _pull_dir(tmp_path, {"86185774.zip": _archive({"CA_report.xlsx": report})})
    got = webfire.tables(pull_dir, _usual_crosswalk(tmp_path))
    assert got["filings"]["template_version"].iloc[0] == "v2.00"
    over = schemas.webfire_over_limit.validate(got["over_limit"])
    assert over["ppm"].isna().all()
    assert over["lat"].iloc[0] == pytest.approx(37.39)


def test_a_second_report_for_the_same_period_replaces_the_first(tmp_path):
    first = _template(
        period=("2025-02-01", "2025-07-31"),
        over=[[1, "SEM", SURFACE, datetime(2025, 3, 1), None, 37.46, -121.94, 600]],
    )
    second = _template(
        period=("2025-02-01", "2025-07-31"),
        over=[
            [1, "SEM", SURFACE, datetime(2025, 3, 1), datetime(2025, 3, 9), 37.46, -121.94, 600],
            [1, "SEM", SURFACE, datetime(2025, 5, 1), datetime(2025, 5, 9), 37.46, -121.94, 700],
        ],
    )
    later = _template(period=("2026-02-01", "2026-07-31"))
    pull_dir = _pull_dir(
        tmp_path,
        {
            "86438867.zip": _archive({"r.xlsx": first}),  # submitted 2025-08-29 21:00
            "86438887.zip": _archive({"r.xlsx": second}),  # submitted 2025-08-29 22:03
            "87334530.zip": _archive({"r.xlsx": later}),
        },
    )
    got = webfire.tables(pull_dir, _usual_crosswalk(tmp_path))
    superseded = got["filings"].set_index("document_id")["superseded"].to_dict()
    assert superseded == {"86438867": True, "86438887": False, "87334530": False}
    assert set(got["over_limit"]["document_id"]) == {"86438887"}
    assert len(got["over_limit"]) == 2


def test_a_filing_that_cannot_be_read_is_recorded_not_dropped(tmp_path):
    pull_dir = _pull_dir(
        tmp_path,
        {
            "87334530.zip": _archive({"report.pdf": b"%PDF"}),
            "86438887.zip": _archive({"r.xlsx": _template(leave_out="Exceedances")}),
            "86185774.bin": b"not an archive",
        },
    )
    got = webfire.tables(pull_dir, _usual_crosswalk(tmp_path))
    filings = schemas.webfire_filings.validate(got["filings"]).set_index("document_id")
    assert not filings["has_template"].any()
    assert "no copy of EPA's template" in filings.loc["87334530", "problem"]
    assert "no Exceedances sheet" in filings.loc["86438887", "problem"]
    assert not filings["superseded"].any()
    assert len(got["over_limit"]) == 0 and len(got["wells"]) == 0
    schemas.webfire_over_limit.validate(got["over_limit"])
    schemas.webfire_wells.validate(got["wells"])


def test_a_corrected_match_needs_no_new_download(tmp_path):
    pull_dir = _pull_dir(tmp_path, {"87175277.zip": _archive({"r.xlsx": _template()})})
    assert webfire.tables(pull_dir, _usual_crosswalk(tmp_path))["filings"].empty
    matched_now = _crosswalk(
        tmp_path, [("shoreline", "SHORELINE AMPHITHEATRE", "MOUNTAIN VIEW", "true", "checked")]
    )
    filings = webfire.tables(pull_dir, matched_now)["filings"]
    assert list(filings["site_id"]) == ["shoreline"]


# --- the pull


def _fake_send(files: dict[str, bytes], seen: list):
    page = FIXTURE.read_text(encoding="utf-8")

    def send(client, method, url, **kwargs):
        seen.append((method, url))
        request = httpx.Request(method, url)
        if url == webfire.RESULTS:
            assert kwargs["data"]["state"] == "CA"
            assert kwargs["data"]["CFRSubpart"] == "Subpart AAAA"
            return httpx.Response(200, text=page, request=request)
        if "ID=" in url:
            number = url.split("ID=")[1]
            if number not in files:
                raise httpx.HTTPStatusError("gone", request=request, response=httpx.Response(500))
            return httpx.Response(200, content=files[number], request=request)
        return httpx.Response(200, text="<html></html>", request=request)

    return send


def _filed() -> dict[str, bytes]:
    return {
        number: _archive({"r.xlsx": _template(period=period)})
        for number, period in {
            "86438867": ("2025-02-01", "2025-07-31"),
            "86438887": ("2025-02-01", "2025-07-31"),
            "87334530": ("2026-02-01", "2026-07-31"),
            "86185774": ("2024-08-01", "2025-01-31"),
        }.items()
    }


def test_the_pull_saves_the_listing_and_only_matched_reports(tmp_path, monkeypatch):
    seen: list = []
    monkeypatch.setattr(webfire, "_send", _fake_send(_filed(), seen))
    crosswalk = _crosswalk(
        tmp_path,
        [
            ("newby-island", NEWBY, "MILPITAS", "true", "checked"),
            ("potrero-hills", "POTRERO HILLS LANDFILL", "SUISUN CITY", "false", ""),
        ],
    )
    pull_dir = webfire.pull(tmp_path / "raw", crosswalk)
    assert pull_dir.parent == tmp_path / "raw" / webfire.SOURCE
    assert sorted(p.name for p in pull_dir.iterdir()) == [
        "86185774.zip",
        "86438867.zip",
        "86438887.zip",
        "87334530.zip",
        "listing.html",
        "manifest.json",
    ]
    # the search is asked in the site's own order before any document
    assert [url for _, url in seen[:3]] == [webfire.SEARCH, webfire.CHOOSE, webfire.RESULTS]
    manifest = json.loads((pull_dir / "manifest.json").read_text())
    assert manifest["params"]["subpart"] == "Subpart AAAA"
    assert manifest["params"]["reports_listed"] == 11
    assert manifest["n_records"] == 4
    assert not any(d["carried_over"] for d in manifest["params"]["documents"].values())

    # a second pull, a minute later, downloads nothing it already holds
    later = provenance.utcnow() + timedelta(minutes=1)
    monkeypatch.setattr(provenance, "utcnow", lambda: later)
    seen.clear()
    again = webfire.pull(tmp_path / "raw", crosswalk)
    assert not any("ID=" in url for _, url in seen)
    documents = webfire.pull_documents(again)
    assert all(d["carried_over"] for d in documents.values())
    assert (again / "87334530.zip").read_bytes() == (pull_dir / "87334530.zip").read_bytes()


def test_a_pull_that_fails_part_way_leaves_nothing(tmp_path, monkeypatch):
    filed = _filed()
    del filed["87334530"]
    monkeypatch.setattr(webfire, "_send", _fake_send(filed, []))
    with pytest.raises(httpx.HTTPStatusError):
        webfire.pull(tmp_path / "raw", _usual_crosswalk(tmp_path))
    assert webfire.finished_pulls(tmp_path / "raw") == []
    assert list((tmp_path / "raw" / webfire.SOURCE).iterdir()) == []


def test_the_step_writes_the_three_tables_and_the_facilities_left_to_check(tmp_path, monkeypatch):
    monkeypatch.setattr(webfire, "_send", _fake_send(_filed(), []))
    project = _project(tmp_path)
    registry = project.resolve(project.paths.registry)
    registry.mkdir(parents=True)
    _usual_crosswalk(tmp_path)
    (tmp_path / "webfire_crosswalk.csv").rename(registry / "webfire_crosswalk.csv")
    filed = _filed()
    filed["86255991"] = filed["87334526"] = _archive({"report.pdf": b"%PDF"})
    monkeypatch.setattr(webfire, "_send", _fake_send(filed, []))

    counts = pipeline.ingest_webfire(project)
    out = project.resolve(project.paths.interim) / "webfire"
    assert sorted(p.name for p in out.iterdir()) == [
        "filings.parquet",
        "left_off_pages.csv",
        "over_limit.parquet",
        "unmatched.csv",
        "wells.parquet",
    ]
    measures = pd.read_parquet(out.parent / "site_metrics" / f"{webfire.SOURCE}.parquet")
    assert measures["source_id"].nunique() == counts["reports_counted_for_pages"] == 3
    assert counts["reports_left_off_pages"] == 3  # two not read, one replaced
    assert counts["readings_of_a_kind_not_counted"] == 0
    assert counts["california_reports_listed"] == 11
    assert counts["sites_with_a_report"] == 3
    assert counts["reports"] == 6
    assert counts["reports_not_read"] == 2
    assert counts["reports_superseded"] == 1
    assert counts["matches_checked_by_hand"] == 1
    assert counts["earliest_period_start"] == "2024-08-01"
    assert counts["latest_period_end"] == "2026-07-31"
    assert pipeline.write_webfire(project) == counts


# --- the counts a landfill's page shows


def _counted(tmp_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Newby Island with a replaced report, the report that replaced it and a later report
    that lists nothing, and Potrero Hills with a filing that holds no spreadsheet."""
    first = _template(
        period=("2025-02-01", "2025-07-31"),
        over=[[1, "SEM", SURFACE, datetime(2025, 3, 1), None, 37.46, -121.94, 600]],
    )
    second = _template(
        period=("2025-02-01", "2025-07-31"),
        over=[
            [1, "SEM", SURFACE, datetime(2025, 3, 1), datetime(2025, 3, 9), 37.46, -121.94, 600],
            [1, "SEM", SURFACE, datetime(2024, 5, 1), None, 37.46, -121.94, 700],  # an odd date
            [1, "Well 7", PRESSURE, datetime(2025, 4, 1), None, None, None, None],
            [1, "Flare", "§63.1958(e) Operate the control system", None, None, None, None, None],
        ],
        wells=[[1, "W-1", datetime(2025, 6, 9), "37.46, -121.94"], [1, "W-2", None, None]],
    )
    later = _template(period=("2026-02-01", "2026-07-31"))
    pull_dir = _pull_dir(
        tmp_path,
        {
            "86438867.zip": _archive({"r.xlsx": first}),
            "86438887.zip": _archive({"r.xlsx": second}),
            "87334530.zip": _archive({"r.xlsx": later}),
            "86185774.zip": _archive({"report.pdf": b"%PDF"}),
        },
    )
    got = webfire.tables(pull_dir, _usual_crosswalk(tmp_path))
    return webfire.measures(got["filings"], got["over_limit"], got["wells"], pull_id=pull_dir.name)


def test_a_page_gets_one_count_per_report_and_kind_under_the_reports_own_period(tmp_path):
    rows, _ = _counted(tmp_path)
    assert set(rows["site_id"]) == {"newby-island"}
    assert set(rows["metric_id"]) == set(webfire.MEASURES)
    assert (rows["kind"] == "reported").all() and (rows["unit"] == "count").all()
    assert rows["confirmed"].all()  # Newby Island's match is checked by address
    report = rows[rows["source_id"] == "86438887"].set_index("metric_id")
    assert set(report["period"]) == {"2025-02-01/2025-07-31"}
    # every row the operator listed is counted, whatever its date; a row under a limit that
    # is not one of the three is not
    assert report.loc[webfire.M_SURFACE, "value"] == 2
    assert report.loc[webfire.M_PRESSURE, "value"] == 1
    assert report.loc[webfire.M_WELLS, "value"] == 2
    assert set(report["url"]) == {webfire.DOCUMENT.format(id="86438887")}


def test_a_kind_the_report_lists_nothing_for_reads_none_listed_never_zero(tmp_path):
    rows, _ = _counted(tmp_path)
    nothing = rows[rows["value"].isna()]
    assert set(nothing["value_text"]) == {webfire.NONE_LISTED}
    assert not (rows["value"] == 0).any()
    later = rows[rows["source_id"] == "87334530"]
    assert len(later) == 4 and later["value"].isna().all()
    temperature = rows[(rows["source_id"] == "86438887")].set_index("metric_id")
    assert temperature.loc[webfire.M_TEMPERATURE, "value_text"] == webfire.NONE_LISTED


def test_a_replaced_report_and_one_that_was_not_read_give_no_counts(tmp_path):
    rows, left_out = _counted(tmp_path)
    assert set(rows["source_id"]) == {"86438887", "87334530"}
    assert left_out.set_index("document_id")["reason"].to_dict() == {
        "86438867": "replaced by a later report for the same period",
        "86185774": "not read",
    }


def test_the_catalogue_describes_the_counts_as_the_step_writes_them():
    measures = config.load_metrics().measures
    for metric_id in webfire.MEASURES:
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == (webfire.UNIT, "reported", webfire.SOURCE)
        assert "listed" in entry.label  # whose statement it is
    assert "not by itself a breach" in measures[webfire.M_SURFACE].caveat


def test_the_source_is_open_names_its_terms_and_keeps_the_filed_documents_back():
    term = load_data_terms().sources[webfire.SOURCE]
    assert term.confirmed and not term.restricted and not term.display_only
    assert term.terms_url and term.instruments == ()
    assert not term.raw_publishable


def test_published_counts_are_open(tmp_path):
    rows, _ = _counted(tmp_path)
    _write_inputs(tmp_path)
    _write(tmp_path, rows, name=webfire.SOURCE)
    got = _build(tmp_path).tables["site_metrics"]
    got = got[got["source"] == webfire.SOURCE]
    assert len(got) == 8 and not got["restricted"].any() and not got["display_only"].any()


def test_the_step_says_what_to_run_when_no_report_is_on_disk(tmp_path):
    with pytest.raises(FileNotFoundError, match="mw ingest webfire"):
        pipeline.write_webfire(_project(tmp_path))
