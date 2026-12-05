"""Reported air pollutants (ADR 0033): CARB's inventory exports, the match to the registry, the
Air District check and the measures written for each landfill's page.

``fixtures/pollutants/`` holds made-up files in the exact layout of CARB's Facility Search Tool
exports as they were on 2026-12-04: the same header lines and quoting, PM, PM10 and PM2.5
sharing one pollutant id, names with a trailing space. Names, ids and figures are invented:
CARB's terms of reuse are not confirmed, so no real figure is kept here. The blank toxics export
of a record that lists no toxic substance, and the Air District's workbook, are written by the
tests themselves.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import httpx
import openpyxl
import pandas as pd
import pytest

from methanewatch import config, schemas
from methanewatch.config import load_data_terms
from methanewatch.ingest import pipeline, pollutants
from methanewatch.report.lint import check_text
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

FIXTURE = Path(__file__).parent / "fixtures" / "pollutants"
BLANK = "\n" * 7  # what CARB sends for a record that lists no toxic substance
CROSSWALK_ROWS = [
    # site_id, county, basin, district, id, confirmed
    ("newby-island", "43", "SF", "BA", "9001", "true"),
    ("shoreline", "43", "SF", "BA", "9002", "false"),
    ("acme-fill", "", "", "", "", "false"),
]


def _crosswalk_csv(path: Path, rows=CROSSWALK_ROWS) -> Path:
    pd.DataFrame(
        [(*r, "made-up note") for r in rows],
        columns=[
            "site_id",
            "carb_county",
            "carb_air_basin",
            "carb_district",
            "carb_facility_id",
            "confirmed",
            "notes",
        ],
    ).to_csv(path, index=False)
    return path


def _crosswalk(tmp_path: Path, rows=CROSSWALK_ROWS) -> pd.DataFrame:
    return pollutants.read_crosswalk(_crosswalk_csv(tmp_path / "xw.csv", rows))


def _pull_dir(tmp_path: Path, year: int = 2024) -> Path:
    pull_dir = tmp_path / "raw" / pollutants.CARB_RAW / "carb-inventory-20261204T000000Z"
    shutil.copytree(FIXTURE / "list", pull_dir / "list")
    shutil.copytree(FIXTURE / "detail", pull_dir / "detail")
    (pull_dir / "detail" / "BA-9002-toxics.csv").write_text(BLANK)
    (pull_dir / "manifest.json").write_text(json.dumps({"params": {"database_year": year}}))
    return pull_dir


def _got(tmp_path: Path) -> dict[str, pd.DataFrame]:
    return pollutants.tables(_pull_dir(tmp_path), _crosswalk(tmp_path))


def _measured(tmp_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    return pollutants.measures(_got(tmp_path), pull_id="carb-inventory-20261204T000000Z")


def _row(rows: pd.DataFrame, site: str, metric: str) -> pd.Series:
    one = rows[(rows["site_id"] == site) & (rows["metric_id"] == metric)]
    assert len(one) == 1, f"{site} {metric}: {len(one)} rows"
    return one.iloc[0]


def _workbook(path: Path, rows: list[tuple], year: int = 2024) -> Path:
    """A workbook in the Air District's layout: notes, then title rows above the header row."""
    wb = openpyxl.Workbook()
    notes = wb.active
    notes.title = "Release Notes"
    notes.append(["Release Notes"])
    sheet = wb.create_sheet(f"{year} TAC Inventory")
    for _ in range(9):
        sheet.append([None, None, None, None, f"TOXIC INVENTORY {year}"])
    sheet.append(list(pollutants.DISTRICT_HEADER))
    for r in rows:
        sheet.append(list(r))
    wb.save(path)
    return path


def _district_rows(figures: dict[int, float]) -> list[tuple]:
    return [
        (
            "Santa Clara",
            "Milpitas",
            "Example Disposal Co",
            9001,
            "100 Sample Rd",
            95035,
            4953,
            -121.9,
            37.4,
            code,
            f"substance {code}",
            lb,
        )
        for code, lb in figures.items()
    ]


CARB_9001 = {
    71556: 4.5,
    71432: 210.25,
    7783064: 15000.5,
    108883: 2100,
    75014: 0.0000463,
    1330207: 2050.75,
    100414: 900,
    127184: 0,
    7664417: 50000,
}


# --- requests and exports


def test_the_newest_year_is_the_one_the_form_selects():
    assert pollutants.newest_year((FIXTURE / "facinfo.html").read_text()) == 2024
    with pytest.raises(ValueError, match="one selected database year"):
        pollutants.newest_year("<option value=2024 selected><option value=2023 selected>")


def test_a_record_is_requested_with_its_county_basin_and_district():
    url = httpx.URL(pollutants.detail_url(2024, "43", "SF", "BA", "9001", "T"))
    assert url.path.endswith("/facdet_output.csv")
    q = dict(url.params)
    assert (q["dbyr"], q["co_"], q["ab_"], q["dis_"], q["facid_"], q["sort"]) == (
        "2024", "43", "SF", "BA", "9001", "T",
    )  # fmt: skip
    page = httpx.URL(pollutants.page_url(2024, "43", "SF", "BA", "9001"))
    assert page.path.endswith("/facdet.php") and dict(page.params)["facid_"] == "9001"


def test_an_export_without_its_header_is_refused_and_only_toxics_may_be_blank():
    with pytest.raises(ValueError, match="usual header"):
        pollutants._check("<html>CEIDARS is down</html>", pollutants.CRITERIA_HEADER, "criteria")
    with pytest.raises(ValueError, match="usual header"):
        pollutants._check(BLANK, pollutants.CRITERIA_HEADER, "criteria")
    assert pollutants._check(BLANK, pollutants.TOXICS_HEADER, "toxics", may_be_empty=True) == BLANK
    with pytest.raises(ValueError, match="usual header"):
        pollutants._check("<html></html>", pollutants.TOXICS_HEADER, "toxics", may_be_empty=True)


# --- the match


def test_one_record_belongs_to_one_site_and_needs_its_district(tmp_path):
    twice = [*CROSSWALK_ROWS, ("sonoma-central", "49", "SF", "BA", "9001", "false")]
    with pytest.raises(ValueError, match="more than one site"):
        _crosswalk(tmp_path, twice)
    partial = [("newby-island", "43", "SF", "", "9001", "true")]
    with pytest.raises(ValueError, match="county, basin or district"):
        _crosswalk(tmp_path, partial)
    # the same id in another district is another record
    other = [*CROSSWALK_ROWS, ("kiefer", "34", "SV", "SAC", "9001", "true")]
    assert len(pollutants.matched(_crosswalk(tmp_path, other))) == 3


def test_every_registry_site_has_a_line_in_the_match_list():
    project = config.load_project()
    registry = project.resolve(project.paths.registry)
    sites = pd.read_csv(registry / "sites.csv", dtype=str)
    xw = pollutants.read_crosswalk(registry / "carb_facility_crosswalk.csv")
    assert sorted(xw["site_id"]) == sorted(sites["site_id"])
    assert xw["notes"].str.len().gt(0).all()  # each line says why
    matched = pollutants.matched(xw)
    assert set(matched["carb_district"]) <= {"BA", "YS", "SAC", "SJU"}
    # a match marked confirmed names its record; an unmatched line is never confirmed
    assert not xw.loc[xw["carb_facility_id"] == "", "confirmed"].any()
    confirmed = set(matched.loc[matched["confirmed"], "site_id"])
    assert {"newby-island", "acme-fill", "sonoma-central", "potrero-hills"} <= confirmed
    assert "shoreline" not in confirmed  # CARB's address is not the one on file


# --- the tables


def test_the_tables_keep_each_record_and_its_rows_as_carb_wrote_them(tmp_path):
    got = _got(tmp_path)
    records = got["records"].set_index("site_id")
    assert list(records.index) == ["newby-island", "shoreline"]  # acme-fill is not matched
    newby = records.loc["newby-island"]
    assert (newby["name"], newby["street"], newby["sic"]) == (
        "EXAMPLE DISPOSAL  CO",
        "100 SAMPLE RD",
        "4953",
    )
    assert newby["year"] == 2024 and bool(newby["confirmed"])
    assert newby["url"] == pollutants.page_url(2024, "43", "SF", "BA", "9001")
    # a separate record at the same address (9003) is not taken in
    assert "9003" not in set(got["criteria"]["facility_id"]) | set(records["facility_id"])
    # no risk or prioritisation column is carried, and the list's totals are not kept
    for df in got.values():
        assert not {"TS", "HRA", "CHINDEX", "AHINDEX", "TOGT"} & set(df.columns)
    crit = got["criteria"][got["criteria"]["site_id"] == "newby-island"]
    # PM, PM10 and PM2.5 share one id; the name tells them apart, without its trailing space
    assert list(crit.loc[crit["pollutant_id"] == "11101", "pollutant"]) == ["PM", "PM10", "PM2.5"]
    assert got["toxics"]["site_id"].unique().tolist() == ["newby-island"]  # Shoreline's is blank
    schemas.carb_toxics.validate(got["toxics"])


def test_a_record_the_lists_no_longer_hold_is_named(tmp_path):
    rows = [*CROSSWALK_ROWS, ("redwood", "21", "SF", "BA", "1179", "true")]
    xw = _crosswalk(tmp_path, rows)
    pull_dir = _pull_dir(tmp_path)
    for part in ("criteria", "toxics"):
        (pull_dir / "detail" / f"BA-1179-{part}.csv").write_text(BLANK)
    got = pollutants.tables(pull_dir, xw)
    assert pollutants.missing_records(got, xw) == ["redwood"]


# --- the measures


def test_each_record_gets_its_name_seven_criteria_pollutants_and_eight_substances(tmp_path):
    rows, gone = _measured(tmp_path)
    assert gone.empty
    newby = rows[rows["site_id"] == "newby-island"]
    criteria = newby[newby["source"] == pollutants.CRITERIA_SOURCE]
    assert set(criteria["metric_id"]) == {pollutants.RECORD, *pollutants.CRITERIA}
    assert set(criteria.loc[criteria["metric_id"] != pollutants.RECORD, "unit"]) == {
        "short tons/yr"
    }
    record = _row(rows, "newby-island", pollutants.RECORD)
    assert (
        record["value_text"]
        == "EXAMPLE DISPOSAL CO, 100 SAMPLE RD, MILPITAS (facility 9001, BAY AREA AQMD)"
    )
    assert _row(rows, "newby-island", "carb_tog")["value"] == pytest.approx(1234.5)
    assert _row(rows, "newby-island", "carb_pm10")["value"] == 1.25  # not PM, not PM2.5
    assert _row(rows, "newby-island", "carb_pm25")["value"] == 0.625
    toxics = newby[newby["source"] == pollutants.TOXICS_SOURCE]
    # hexane is not listed, so it has no row; 1,1,1-TCA and ammonia are not among the eight
    assert set(toxics["metric_id"]) == set(pollutants.TOXICS) - {"carb_hexane"}
    assert set(toxics["unit"]) == {"lb/yr"}
    assert _row(rows, "newby-island", "carb_vinyl_chloride")["value"] == pytest.approx(4.63e-5)
    assert _row(rows, "newby-island", "carb_perc")["value"] == 0  # a listed 0 stays 0
    assert set(rows["period"]) == {"2024"} and set(rows["kind"]) == {"reported"}
    assert set(rows["source_id"]) == {"BA-9001", "BA-9002"}


def test_a_row_is_confirmed_only_when_its_match_is_and_a_blank_export_gives_no_row(tmp_path):
    rows, _ = _measured(tmp_path)
    shoreline = rows[rows["site_id"] == "shoreline"]
    assert (
        not shoreline["confirmed"].any()
        and rows[rows["site_id"] == "newby-island"]["confirmed"].all()
    )
    assert set(shoreline["source"]) == {pollutants.CRITERIA_SOURCE}  # no toxic row at all
    # Shoreline's record lists no PM figures, so those read "not listed"; its CO of 0 stays 0
    assert not {"carb_pm10", "carb_pm25"} & set(shoreline["metric_id"])
    assert _row(rows, "shoreline", "carb_co")["value"] == 0


def test_a_substance_listed_twice_or_a_figure_that_is_no_number_gives_no_row(tmp_path):
    pull_dir = _pull_dir(tmp_path)
    path = pull_dir / "detail" / "BA-9001-toxics.csv"
    path.write_text(
        path.read_text()
        + '9001,43,"SF","BA",71432,"Benzene",11\n9001,43,"SF","BA",110543,"Hexane",n/a\n'
    )
    rows, gone = pollutants.measures(pollutants.tables(pull_dir, _crosswalk(tmp_path)), pull_id="x")
    assert "carb_benzene" not in set(rows["metric_id"]) and "carb_hexane" not in set(
        rows["metric_id"]
    )
    assert gone.to_dict("records") == [
        {"metric_id": "carb_benzene", "reason": "listed more than once", "rows": 2},
        {"metric_id": "carb_hexane", "reason": "not a number", "rows": 1},
    ]


# --- the Air District check


def test_carbs_toxic_figures_are_checked_against_the_districts_inventory(tmp_path):
    got = _got(tmp_path)
    xw = _crosswalk(tmp_path)
    same = pollutants.district_toxics(
        _workbook(tmp_path / "same.xlsx", _district_rows(CARB_9001)), xw
    )
    assert set(same["site_id"]) == {"newby-island"} and len(same) == len(CARB_9001)
    check = pollutants.check_toxics(got["toxics"], same)
    assert check.to_dict("records") == [
        {"site_id": "newby-island", "facility_id": "9001", "carb_substances": 9,
         "district_substances": 9, "same_figures": 9, "agree": True},
    ]  # fmt: skip
    differ = pollutants.district_toxics(
        _workbook(tmp_path / "differ.xlsx", _district_rows({**CARB_9001, 71432: 99.0})), xw
    )
    assert not pollutants.check_toxics(got["toxics"], differ)["agree"].any()


def test_a_workbook_with_another_layout_is_refused(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = "2024 TAC Inventory"
    wb.active.append(["Facility", "Pollutant", "Pounds"])
    wb.save(tmp_path / "w.xlsx")
    with pytest.raises(ValueError, match="layout has changed"):
        pollutants.read_district_workbook(tmp_path / "w.xlsx")


# --- catalogue, terms and publishing


def test_the_catalogue_describes_the_measures_as_the_step_writes_them():
    measures = config.load_metrics().measures
    ids = list(measures)
    first = ids.index(pollutants.RECORD)
    expected = [pollutants.RECORD, *pollutants.CRITERIA, *pollutants.TOXICS]
    assert ids[first : first + len(expected)] == expected  # the pages list them in this order
    assert measures[pollutants.RECORD].source == pollutants.CRITERIA_SOURCE
    for metric_id in pollutants.CRITERIA:
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == (
            "short tons/yr",
            "reported",
            "carb-criteria",
        )
    for metric_id in pollutants.TOXICS:
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == ("lb/yr", "reported", "carb-toxics")
    assert "Methane is included" in measures["carb_tog"].caveat
    for metric_id in expected:
        entry = measures[metric_id]
        assert check_text(entry.label) == [] and check_text(entry.caveat or "") == []


def test_no_source_is_open_until_its_terms_are_confirmed():
    terms = load_data_terms().sources
    for source in (
        pollutants.CRITERIA_SOURCE,
        pollutants.TOXICS_SOURCE,
        pollutants.DISTRICT_SOURCE,
    ):
        term = terms[source]
        assert term.restricted and not term.confirmed and not term.display_only
        assert term.terms_url and term.checked_on and term.instruments == ()


def test_published_rows_stay_restricted(tmp_path):
    rows, _ = _measured(tmp_path)
    _write_inputs(tmp_path)
    for source in (pollutants.CRITERIA_SOURCE, pollutants.TOXICS_SOURCE):
        _write(tmp_path, rows[rows["source"] == source], name=source)
    got = _build(tmp_path).tables["site_metrics"]
    got = got[got["source"].str.startswith("carb-")]
    assert len(got) and got["restricted"].all() and not got["display_only"].any()


# --- the step


def _fake_carb(seen: list[str]) -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        path, q = request.url.path, dict(request.url.params)
        if path.endswith("facinfo.php"):
            return httpx.Response(200, text=(FIXTURE / "facinfo.html").read_text())
        if path.endswith("faccrit_output.csv"):
            return httpx.Response(
                200, content=(FIXTURE / "list" / f"county-{q['co_']}.csv").read_bytes()
            )
        if path.endswith("facdet_output.csv"):
            part = {"C": "criteria", "T": "toxics"}[q["sort"]]
            file = FIXTURE / "detail" / f"{q['dis_']}-{q['facid_']}-{part}.csv"
            return httpx.Response(
                200, content=file.read_bytes() if file.exists() else BLANK.encode()
            )
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(answer))


def _fake_district(path: Path) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=path.read_bytes())
        )
    )


def _project(tmp_path: Path) -> config.ProjectConfig:
    base = config.load_project()
    folders = {
        "raw": tmp_path / "raw",
        "interim": tmp_path / "interim",
        "registry": tmp_path / "registry",
    }
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)})


def test_the_step_pulls_each_matched_record_checks_it_and_writes_two_measure_files(
    tmp_path, monkeypatch
):
    project = _project(tmp_path)
    registry = project.resolve(project.paths.registry)
    registry.mkdir(parents=True)
    _crosswalk_csv(registry / "carb_facility_crosswalk.csv")
    workbook = _workbook(tmp_path / "district.xlsx", _district_rows(CARB_9001))
    seen: list[str] = []
    real_pull, real_district = pollutants.pull, pollutants.pull_district
    monkeypatch.setattr(
        pollutants, "pull", lambda xw, raw: real_pull(xw, raw, client=_fake_carb(seen))
    )
    monkeypatch.setattr(
        pollutants, "pull_district", lambda raw: real_district(raw, client=_fake_district(workbook))
    )

    counts = pipeline.ingest_pollutants(project)
    assert not any("factox" in url for url in seen)  # the risk export is never asked for
    raw = project.resolve(project.paths.raw)
    pull_dir = pollutants.finished_pulls(raw, pollutants.CARB_RAW)[-1]
    manifest = json.loads((pull_dir / "manifest.json").read_text())
    assert manifest["source"] == pollutants.CARB_RAW and manifest["params"]["database_year"] == 2024
    assert sorted(manifest["files"]) == [
        "detail/BA-9001-criteria.csv",
        "detail/BA-9001-toxics.csv",
        "detail/BA-9002-criteria.csv",
        "detail/BA-9002-toxics.csv",
        "list/county-43.csv",
    ]
    assert pollutants.finished_pulls(raw, pollutants.DISTRICT_SOURCE)
    interim = project.resolve(project.paths.interim)
    assert sorted(p.name for p in (interim / "pollutants").iterdir()) == [
        "carb_criteria.parquet",
        "carb_records.parquet",
        "carb_toxics.parquet",
        "district_toxics.parquet",
        "left_off_pages.csv",
        "records_not_listed.csv",
        "toxics_check.csv",
    ]
    criteria = pd.read_parquet(interim / "site_metrics" / "carb-criteria.parquet")
    toxics = pd.read_parquet(interim / "site_metrics" / "carb-toxics.parquet")
    assert set(criteria["source"]) == {"carb-criteria"} and set(toxics["source"]) == {"carb-toxics"}
    assert len(criteria) + len(toxics) == counts["measure_rows"] == 8 + 6 + 7
    assert counts["database_year"] == 2024
    assert (
        counts["records_matched"],
        counts["records_confirmed"],
        counts["records_not_listed"],
    ) == (2, 1, 0)
    assert (counts["bay_area_toxics_checked"], counts["bay_area_toxics_agree"]) == (1, 1)
    assert pipeline.write_pollutants(project) == counts


def test_a_tool_that_answers_with_an_error_page_leaves_nothing(tmp_path):
    def broken(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("facinfo.php"):
            return httpx.Response(200, text=(FIXTURE / "facinfo.html").read_text())
        return httpx.Response(
            200, text="<html>CEIDARS is currently experiencing technical difficulties</html>"
        )

    client = httpx.Client(transport=httpx.MockTransport(broken))
    with pytest.raises(ValueError, match="usual header"):
        pollutants.pull(_crosswalk(tmp_path), tmp_path / "raw", client=client)
    assert not (tmp_path / "raw").exists()


def test_the_step_says_what_to_run_when_no_pull_is_on_disk(tmp_path):
    with pytest.raises(FileNotFoundError, match="mw ingest pollutants"):
        pipeline.write_pollutants(_project(tmp_path))
