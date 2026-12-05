"""Agency records at the landfills (ADR 0032): the air district's table of notices and ECHO's
Clean Air Act file.

Every row here is made up, in the layout each source used on 2026-12-04. The air district's
terms of reuse are not confirmed, so no real row of its table is kept in the repository.
"""

from __future__ import annotations

import json
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from methanewatch import config, schemas
from methanewatch.config import load_data_terms, load_metrics
from methanewatch.ingest import echo, notices, pipeline
from methanewatch.report.lint import check_text

REPO = Path(__file__).parents[1]
HEADER = (
    "Issuance Date,Violation,Name,City,County,Status,Applicable Regulation,Facility,Site,"
    "Address,Penalty Amount"
)
ROWS = [
    # site A1 (landfill a, confirmed): a gas-rule notice, another rule, and one cancelled
    "3/2/2022 12:00:00 AM,N0001A,Example Landfill Co,Townville,Alpha,Pending  3/2/2022,"
    '8-34-301.1,101,A1,"1 Dump Rd  Townville, CA 90000","$1,000"',
    "3/9/2022 12:00:00 AM,N0002A,Example Landfill Co,Townville,Alpha,Resolved  5/1/2023,"
    '2-6-307,101,A1,"1 Dump Rd  Townville, CA 90000",',
    "7/1/2024 12:00:00 AM,N0003A,Example Landfill Co,Townville,Alpha,Cancelled  8/1/2024,"
    '8-34-303,101,A1,"1 Dump Rd  Townville, CA 90000",',
    # site B7 (landfill b, not confirmed), a status with words, a section that is not a rule
    "6/5/2023 12:00:00 AM,N0004A,Other Disposal Site,Elsewhere,Beta,No Further Action  6/9/2023,"
    'California Health & Safety Code CCR Title 17 Section 94016,202,B7,"2 Pit Ln  Elsewhere, CA",',
    # an unmatched facility that looks like a landfill, and a house
    "1/5/2022 12:00:00 AM,N0005A,Somewhere Sanitary Landfill,Faraway,Gamma,Pending  1/5/2022,"
    '8-34-301.2,303,C3,"3 Hill Rd  Faraway, CA",',
    "12/6/2021 12:00:00 AM,N0006A,A Person,Townville,Alpha,Resolved  1/1/2022,11-2-303,N/A,"
    'S9,"4 Home St  Townville, CA",',
    # a slip: dated after the pull
    "12/29/2026 12:00:00 AM,N0007A,Example Landfill Co,Townville,Alpha,Pending  12/3/2026,"
    '8-34-303,101,A1,"1 Dump Rd  Townville, CA 90000",',
]
PAGE = (
    '<script>const tb = new TableBlock("page-guid", "tbl1", '
    '"https://example.blob.core.windows.net/external/Data.json", -123, renderingParams, '
    'strings, "en");</script>'
)
PULLED = date(2026, 12, 5)


def _csv(tmp_path: Path, rows: list[str] = ROWS) -> Path:
    path = tmp_path / "notices.csv"
    path.write_text("﻿" + HEADER + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def _crosswalk(tmp_path: Path) -> pd.DataFrame:
    path = tmp_path / "notices_crosswalk.csv"
    pd.DataFrame(
        {
            "site_id": ["site-a", "site-b", "site-c"],
            "district_site": ["A1", "B7", ""],
            "district_name": ["Example Landfill Co", "Other Disposal Site", ""],
            "district_address": ["", "", ""],
            "confirmed": ["true", "false", "false"],
            "notes": ["", "", "No notice in the table."],
        }
    ).to_csv(path, index=False)
    return notices.read_crosswalk(path)


# --- the air district's table


def test_the_download_address_is_read_from_the_page_not_written_in_the_code():
    params = notices.export_params(PAGE)
    assert params["pageId"] == "page-guid"
    assert params["renderingParamsHash"] == "-123"
    # the data source is sent the way the page's script sends it, base64-encoded
    assert (
        params["dataSourceId"]
        == "aHR0cHM6Ly9leGFtcGxlLmJsb2IuY29yZS53aW5kb3dzLm5ldC9leHRlcm5hbC9EYXRhLmpzb24="
    )
    with pytest.raises(ValueError, match="no longer draws its table"):
        notices.export_params("<html></html>")


def test_the_table_is_read_with_its_status_split_and_its_rule_section_parsed(tmp_path):
    table = notices.read_table(_csv(tmp_path))
    assert len(table) == len(ROWS)
    assert "Penalty Amount" not in table.columns and "penalty" not in " ".join(table.columns)
    first = table.loc[table["notice_number"] == "N0001A"].iloc[0]
    assert first["issued"] == pd.Timestamp("2022-03-02")
    assert (first["status"], first["status_date"]) == ("Pending", pd.Timestamp("2022-03-02"))
    assert (first["regulation"], first["rule"], first["landfill_gas_rule"]) == ("8", "34", True)
    worded = table.loc[table["notice_number"] == "N0004A"].iloc[0]
    assert worded["status"] == "No Further Action"
    assert pd.isna(worded["regulation"]) and not worded["landfill_gas_rule"]
    house = table.loc[table["notice_number"] == "N0006A"].iloc[0]
    assert house["district_facility"] is None


def test_a_change_in_the_table_stops_the_read_rather_than_guessing(tmp_path):
    with pytest.raises(ValueError, match="columns changed"):
        notices.read_table(_bad_header(tmp_path))
    odd = ROWS[0].replace("Pending  3/2/2022", "Withdrawn  3/2/2022")
    with pytest.raises(ValueError, match="statuses not seen before"):
        notices.read_table(_csv(tmp_path, [odd]))


def _bad_header(tmp_path: Path) -> Path:
    path = tmp_path / "bad.csv"
    path.write_text(HEADER.replace("Status", "State") + "\n" + ROWS[0] + "\n", encoding="utf-8")
    return path


def test_a_site_number_is_matched_to_one_landfill_only(tmp_path):
    path = tmp_path / "xw.csv"
    pd.DataFrame(
        {
            "site_id": ["a", "b"],
            "district_site": ["A1", "A1"],
            "district_name": ["", ""],
            "district_address": ["", ""],
            "confirmed": ["true", "true"],
            "notes": ["", ""],
        }
    ).to_csv(path, index=False)
    with pytest.raises(ValueError, match="matched more than once"):
        notices.read_crosswalk(path)


def test_matching_keeps_only_matched_site_numbers_and_lists_likely_landfills_left_over(tmp_path):
    table = notices.read_table(_csv(tmp_path))
    xw = _crosswalk(tmp_path)
    matched = schemas.district_notices.validate(notices.match(table, xw))
    assert set(matched["district_site"]) == {"A1", "B7"}
    assert matched.set_index("notice_number").loc["N0004A", "confirmed"] == False  # noqa: E712
    left = notices.unmatched(table, xw)
    assert list(left["district_site"]) == ["C3"]  # the landfill-like name; the house is not listed


def test_only_years_the_table_covers_whole_are_counted():
    table = pd.DataFrame(
        {"issued": pd.to_datetime(["2021-12-06", "2023-05-01", "2026-12-03", "2026-12-29"])}
    )
    # oldest notice 2021-12-06, pulled 2026-12-05: 2021 starts before the table, 2026 is not over,
    # and the notice dated 2026-12-29 is a slip that does not move either end
    assert notices.covered_years(table, PULLED) == [2022, 2023, 2024, 2025]
    # a year counts only once late postings are in
    assert notices.covered_years(table, date(2026, 1, 20)) == [2022, 2023, 2024]
    assert notices.covered_years(table, date(2026, 2, 1)) == [2022, 2023, 2024, 2025]
    # the window rolls: a year before the five years shown is no longer whole
    rolled = pd.DataFrame({"issued": pd.to_datetime(["2022-02-20", "2025-01-01"])})
    assert notices.covered_years(rolled, date(2027, 2, 15)) == [2023, 2024, 2025, 2026]


def test_a_covered_year_with_no_notice_is_a_true_zero_and_cancelled_notices_are_left_out(tmp_path):
    table = notices.read_table(_csv(tmp_path))
    xw = _crosswalk(tmp_path)
    matched = notices.match(table, xw)
    years = notices.covered_years(table, PULLED)
    rows = notices.measures(matched, xw, years, pull_id="baaqmd-notices-20261205T000000Z")
    got = rows.set_index(["site_id", "period", "metric_id"])["value"]
    assert got[("site-a", "2022", notices.M_NOTICES)] == 2
    assert got[("site-a", "2022", notices.M_LANDFILL_GAS)] == 1
    assert got[("site-a", "2023", notices.M_NOTICES)] == 0  # covered, none issued
    assert got[("site-a", "2024", notices.M_NOTICES)] == 0  # the only notice was cancelled
    assert got[("site-b", "2023", notices.M_NOTICES)] == 1
    assert "2026" not in set(rows["period"]) and "2021" not in set(rows["period"])
    assert "site-c" not in set(rows["site_id"])  # not matched: no row, never a zero
    assert not rows.loc[rows["site_id"] == "site-b", "confirmed"].any()
    assert rows.loc[rows["site_id"] == "site-a", "confirmed"].all()
    assert set(rows["source"]) == {notices.SOURCE} and set(rows["kind"]) == {"reported"}
    assert rows["value_text"].isna().all()


def test_the_published_text_for_this_source_passes_the_wording_check():
    """The source's own name for its notices uses words the website never prints. Nothing this
    step publishes may carry them; a link's address may."""
    term = load_data_terms().sources[notices.SOURCE]
    assert not term.confirmed  # terms of reuse not confirmed: review copies only
    for text in (term.display_name, term.credit_line):
        assert check_text(text) == [], text
    measures = load_metrics().measures
    for metric_id in notices.MEASURES:
        entry = measures[metric_id]
        assert entry.source == notices.SOURCE and entry.unit == notices.UNIT
        for text in (entry.label, entry.caveat):
            assert check_text(text) == [], text


# --- ECHO's Clean Air Act file

FAC = (
    "PGM_SYS_ID,REGISTRY_ID,FACILITY_NAME,STREET_ADDRESS,CITY,COUNTY_NAME,STATE,ZIP_CODE,"
    "EPA_REGION,SIC_CODES,NAICS_CODES,FACILITY_TYPE_CODE,AIR_POLLUTANT_CLASS_CODE,"
    "AIR_POLLUTANT_CLASS_DESC,AIR_OPERATING_STATUS_CODE,AIR_OPERATING_STATUS_DESC,CURRENT_HPV,"
    "LOCAL_CONTROL_REGION_CODE,LOCAL_CONTROL_REGION_NAME\n"
    "CABAA0000600XA1,110000000001,EXAMPLE LANDFILL,1 DUMP RD,TOWNVILLE,Alpha,CA,90000,09,4953,"
    "562212,,,,OPR,Operating,,BAA,Bay Area Air Quality Management District (Grantee)\n"
    "CABAA0000600XA2,110000000001,EXAMPLE RECYCLERY,1 DUMP RD,TOWNVILLE,Alpha,CA,90000,09,2875,"
    "325314,,,,OPR,Operating,,BAA,Bay Area Air Quality Management District (Grantee)\n"
    "09000000EPA1,110000000002,EXAMPLE CO,1 DUMP RD,TOWNVILLE,Alpha,CA,90000,09,,562111,,,,,,,,\n"
    "CASJV0000600XN9,110000000003,VALLEY LANDFILL,9 FAR RD,VALLEYTOWN,Delta,CA,95000,09,4953,"
    "562212,,,,OPR,Operating,,SJV,San Joaquin Valley Air Pollution Control District (Grantee)\n"
)
EVAL = (
    "PGM_SYS_ID,ACTIVITY_ID,STATE_EPA_FLAG,ACTIVITY_TYPE_CODE,ACTIVITY_TYPE_DESC,"
    "COMP_MONITOR_TYPE_CODE,COMP_MONITOR_TYPE_DESC,ACTUAL_END_DATE,PROGRAM_CODES,"
    "ACTIVITY_PURPOSE_DESC\n"
    "CABAA0000600XA1,1001,L,INS,Inspection/Evaluation,FOO,FCE On-Site,03-01-2024,CAATVP,\n"
    "CABAA0000600XA1,1001,L,INS,Inspection/Evaluation,FOO,FCE On-Site,03-01-2024,CAATVP,\n"
    "CABAA0000600XA1,1002,L,INS,Inspection/Evaluation,FOO,FCE On-Site,03-10-2024,CAATVP,\n"
    "CABAA0000600XA1,1003,L,INS,Inspection/Evaluation,PFF,PCE Off-Site,06-01-2024,CAATVP,\n"
    "CABAA0000600XA1,1004,L,INS,Inspection/Evaluation,FOO,FCE On-Site,05-05-2010,CAATVP,\n"
    "CABAA0000600XA2,1005,L,INS,Inspection/Evaluation,FOO,FCE On-Site,04-01-2024,CAATVP,\n"
    "09000000EPA1,1006,E,INS,Inspection/Evaluation,FOO,FCE On-Site,06-23-2022,CAANSPS,For Cause\n"
    "CASJV0000600XN9,1007,L,INS,Inspection/Evaluation,PRR,PCE On-Site Record/Report Review,"
    "02-02-2025,CAATVP,\n"
    "CASJV0000600XN9,1008,S,INS,Inspection/Evaluation,FOO,PCE On-Site,08-08-2025,CAATVP,\n"
)
# ECHO's own name for the informal action that is a notice
NOTICE_KIND = "Notice of " + "Violation"
INFORMAL = (
    "PGM_SYS_ID,ACTIVITY_ID,ENF_IDENTIFIER,ACTIVITY_TYPE_CODE,ACTIVITY_TYPE_DESC,STATE_EPA_FLAG,"
    "ENF_TYPE_CODE,ENF_TYPE_DESC,ACHIEVED_DATE,OFFICIAL_FLG\n"
    # ECHO's copy of a Bay Area notice, listed twice; another district's notice; a letter
    f"CABAA0000600XA1,2001,X1,AIF,Administrative - Informal,L,NOV,{NOTICE_KIND},02/19/2026,Y\n"
    f"CABAA0000600XA1,2001,X1,AIF,Administrative - Informal,L,NOV,{NOTICE_KIND},02/19/2026,Y\n"
    f"CASJV0000600XN9,2002,X3,AIF,Administrative - Informal,L,NOV,{NOTICE_KIND},04/04/2025,Y\n"
    "CASJV0000600XN9,2003,X4,AIF,Administrative - Informal,L,WL,Warning Letter,04/20/2025,Y\n"
)
FORMAL = (
    "PGM_SYS_ID,ACTIVITY_ID,ENF_IDENTIFIER,ACTIVITY_TYPE_CODE,ACTIVITY_TYPE_DESC,STATE_EPA_FLAG,"
    "ENF_TYPE_CODE,ENF_TYPE_DESC,SETTLEMENT_ENTERED_DATE,PENALTY_AMOUNT\n"
    "CABAA0000600XA1,3001,X2,AFR,Administrative - Formal,L,SCAAAO,Administrative Order,"
    "11/07/2022,5000\n"
)


def _archive(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(echo.F_FACILITIES, FAC)
        z.writestr(echo.F_EVALUATIONS, EVAL)
        z.writestr(echo.F_INFORMAL, INFORMAL)
        z.writestr(echo.F_FORMAL, FORMAL)
    return path


def _echo_crosswalk(tmp_path: Path) -> pd.DataFrame:
    path = tmp_path / "echo_crosswalk.csv"
    pd.DataFrame(
        {
            "site_id": ["site-a", "site-a", "site-v", "site-c"],
            "air_id": ["CABAA0000600XA1", "09000000EPA1", "CASJV0000600XN9", ""],
            "registry_id": ["110000000001", "110000000002", "110000000003", ""],
            "echo_name": ["", "", "", ""],
            "echo_address": ["", "", "", ""],
            "confirmed": ["true", "true", "false", "false"],
            "shared": ["true", "true", "false", "false"],
            "notes": ["", "", "", "No record."],
        }
    ).to_csv(path, index=False)
    return echo.read_crosswalk(path)


def test_echo_records_are_matched_by_programme_id_so_a_neighbours_records_stay_out(tmp_path):
    archive = _archive(tmp_path / echo.ARCHIVE)
    xw = _echo_crosswalk(tmp_path)
    fac = echo.facilities(archive)
    assert echo.check_crosswalk(xw, fac) == []
    events = schemas.echo_events.validate(echo.events(archive, xw, fac))
    # the recyclery shares the landfill's registry id but has its own programme id: left out
    assert "1005" not in set(events["activity_id"])
    # rows repeated in ECHO's files are kept once
    assert events["activity_id"].is_unique
    one = events.set_index("activity_id")
    assert one.loc["1001", "date"] == pd.Timestamp("2024-03-01")  # 03-01-2024
    assert one.loc["2001", "date"] == pd.Timestamp("2026-02-19")  # 02/19/2026
    assert (one.loc["1001", "agency"], one.loc["1001", "regulator"]) == ("local", "Bay Area")
    assert one.loc["1006", "agency"] == "epa" and pd.isna(one.loc["1006", "regulator"])
    assert one.loc["1008", "agency"] == "state" and pd.isna(one.loc["1008", "regulator"])
    assert one.loc["1007", "regulator"] == "San Joaquin Valley Unified"
    assert not one.loc["1003", "on_site"] and one.loc["1001", "on_site"]
    assert one.loc["1001", "shared"] and not one.loc["1007", "shared"]
    # nothing about compliance status or penalties is kept
    assert not {c for c in events.columns if "penalty" in c.lower() or "hpv" in c.lower()}


def test_a_programme_id_echo_moved_or_dropped_is_reported(tmp_path):
    fac = echo.facilities(_archive(tmp_path / echo.ARCHIVE))
    xw = _echo_crosswalk(tmp_path)
    xw.loc[0, "registry_id"] = "110000000099"
    xw.loc[2, "air_id"] = "CASJV0000600XGONE"
    problems = echo.check_crosswalk(xw, fac)
    assert any("now under registry id 110000000001" in p for p in problems)
    assert any("no longer lists CASJV0000600XGONE" in p for p in problems)


def test_the_real_crosswalks_parse_and_mark_neighbours():
    registry = REPO / "data" / "registry"
    xw = notices.read_crosswalk(registry / "notices_crosswalk.csv")
    exw = echo.read_crosswalk(registry / "echo_crosswalk.csv")
    sites = set(pd.read_csv(registry / "sites.csv")["site_id"])
    assert set(xw["site_id"]) <= sites and set(exw["site_id"]) <= sites
    assert set(exw["site_id"]) == sites  # ECHO can cover every landfill: each has a row
    for frame in (xw, exw):
        assert (frame["notes"] != "").all()  # every row says why
    # a shared id says which neighbour in its notes
    shared = exw[exw["shared"]]
    assert len(shared) and shared["notes"].str.contains("not matched|recyclery").all()
    # an air district site number on both files names the same landfill
    tail = exw.assign(site=exw["air_id"].str.extract(r"CABAA\d+(A\d+|B\d+)$")[0]).dropna()
    both = tail.merge(xw, left_on="site", right_on="district_site", suffixes=("", "_d"))
    assert (both["site_id"] == both["site_id_d"]).all()


# --- the step, end to end from made-up pulls


def _project(tmp_path: Path) -> config.ProjectConfig:
    base = config.load_project()
    folders = {
        "raw": tmp_path / "raw",
        "interim": tmp_path / "interim",
        "registry": tmp_path / "registry",
    }
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)})


def write_pulls(project: config.ProjectConfig) -> None:
    """Made-up pulls of both sources, as `mw ingest notices` leaves them on disk."""
    raw = project.resolve(project.paths.raw)
    district = raw / notices.SOURCE / f"{notices.SOURCE}-20261205T003346Z"
    district.mkdir(parents=True)
    _csv(district).rename(district / notices.TABLE_FILE)
    (district / notices.PAGE_FILE).write_text(PAGE)
    (district / "manifest.json").write_text(json.dumps({"pull_id": district.name}))
    pulled = raw / echo.SOURCE / f"{echo.SOURCE}-20261205T003349Z"
    pulled.mkdir(parents=True)
    _archive(pulled / echo.ARCHIVE)
    (pulled / "manifest.json").write_text(json.dumps({"pull_id": pulled.name}))
    registry = project.resolve(project.paths.registry)
    registry.mkdir(parents=True, exist_ok=True)
    _crosswalk(registry)
    _echo_crosswalk(registry)


def test_the_offline_rebuild_writes_the_tables_and_the_page_counts(tmp_path):
    project = _project(tmp_path)
    write_pulls(project)
    counts = pipeline.write_notices(project)
    interim = project.resolve(project.paths.interim)
    assert (interim / "notices" / "district_notices.parquet").exists()
    assert (interim / "notices" / "echo_events.parquet").exists()
    assert json.loads((interim / "notices" / "pulls.json").read_text())["district"]["pulled"] == (
        "2026-12-05"
    )
    rows = pd.read_parquet(interim / "site_metrics" / f"{notices.SOURCE}.parquet")
    assert set(rows["period"]) == {"2022", "2023", "2024", "2025"}
    assert counts["years_counted_for_pages"] == "2022, 2023, 2024, 2025"
    assert counts["notices_dated_after_the_pull"] == 1
    assert counts["landfills_with_an_echo_id"] == 2


def test_the_offline_rebuild_says_what_to_run_when_nothing_was_pulled(tmp_path):
    with pytest.raises(FileNotFoundError, match="mw ingest notices"):
        pipeline.write_notices(_project(tmp_path))


def test_the_pull_date_comes_from_the_pull_id():
    assert notices.pull_date(Path("baaqmd-notices-20261205T003346Z")) == PULLED
    assert echo.pull_date(Path("epa-echo-20261205T003349Z")) == PULLED
