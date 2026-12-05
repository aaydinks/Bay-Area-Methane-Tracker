"""Proposed dated records from agency sources (ADR 0032): the air district's notices and the
inspections ECHO lists. Every row is made up (see ``tests/test_notices.py``).
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from methanewatch import config, schemas
from methanewatch.cli import app
from methanewatch.ingest import airdistrict, pipeline
from methanewatch.repair import propose, propose_agency, run
from methanewatch.report.lint import check_text
from tests.test_notices import _project, write_pulls

REPO = Path(__file__).parents[1]


def _proposals(tmp_path: Path) -> tuple[config.ProjectConfig, pd.DataFrame, pd.DataFrame]:
    project = _project(tmp_path)
    write_pulls(project)
    pipeline.write_notices(project)
    folder = project.resolve(project.paths.interim) / "notices"
    table = schemas.district_notices.validate(pd.read_parquet(folder / "district_notices.parquet"))
    events = schemas.echo_events.validate(pd.read_parquet(folder / "echo_events.parquet"))
    pulls = json.loads((folder / "pulls.json").read_text())
    out, left = propose_agency.propose(table, events, pulls, project)
    return project, out, left


def _left(left: pd.DataFrame, table: str, reason: str) -> int:
    hit = left[(left["table"] == table) & (left["reason"] == reason)]
    return int(hit["rows"].sum())


def test_notices_close_in_time_become_one_proposal_and_cancelled_ones_none(tmp_path):
    _, out, left = _proposals(tmp_path)
    notes = out[out["check_type"] == propose_agency.NOTICE].set_index("check_id")
    # N0001A (2022-03-02) and N0002A (2022-03-09) are 7 days apart: one proposal
    first = notes.loc["baaqmd-N0001A"]
    assert (first["date_start"], first["date_end"], first["records"]) == (
        "2022-03-02",
        "2022-03-09",
        2,
    )
    assert first["record_ids"] == "N0001A; N0002A"
    assert first["landfill_gas_rule_notices"] == 1
    assert first["regulator"] == "Bay Area"
    assert first["source_doc"] == "Bay Area Air District notices N0001A, N0002A"
    assert "landfill gas rule" in first["description"]
    other = notes.loc["baaqmd-N0004A"]
    assert "other than its landfill gas rule" in other["description"]
    assert not other["match_confirmed"]
    assert other["hand_check"].startswith("The landfill's match to this record is not confirmed")
    assert _left(left, "notices", propose_agency.R_CANCELLED) == 1
    assert _left(left, "notices", propose_agency.R_AFTER_PULL) == 1
    assert "baaqmd-N0003A" not in notes.index and "baaqmd-N0007A" not in notes.index


def test_inspections_at_the_landfill_are_proposed_by_who_did_them(tmp_path):
    _, out, left = _proposals(tmp_path)
    by_id = out.set_index("check_id")
    # two air district evaluations 9 days apart: one air-district-inspection
    local = by_id.loc["echo-1001"]
    assert (local["check_type"], local["regulator"]) == (propose_agency.INSPECTION, "Bay Area")
    assert (local["date_start"], local["date_end"], local["records"]) == (
        "2024-03-01",
        "2024-03-10",
        2,
    )
    assert local["source_url"] == "https://echo.epa.gov/detailed-facility-report?fid=110000000001"
    # the record id also covers a neighbouring plant: the proposal says to check it
    assert local["may_concern_neighbour"]
    assert "neighbouring plant" in local["hand_check"]
    # EPA's own inspection has no type of its own in checks.csv: it is proposed as other
    epa = by_id.loc["echo-1006"]
    assert (epa["check_type"], epa["regulator"]) == (propose_agency.OTHER, "US EPA")
    # the state's inspection likewise, with no regulator named
    state = by_id.loc["echo-1008"]
    assert state["check_type"] == propose_agency.OTHER and pd.isna(state["regulator"])
    assert _left(left, "echo", propose_agency.R_OFF_SITE) == 1
    assert _left(left, "echo", propose_agency.R_RECORDS) == 1
    assert _left(left, "echo", propose_agency.R_TOO_EARLY) == 1  # the 2010 evaluation
    assert _left(left, "echo", propose_agency.R_ECHO_NOTICE) == 1  # kept once, then left out
    assert _left(left, "echo", propose_agency.R_OTHER_ACTION) == 1  # the warning letter
    assert _left(left, "echo", propose_agency.R_FORMAL) == 1


def test_another_districts_notice_comes_from_echo_without_its_own_name(tmp_path):
    _, out, _ = _proposals(tmp_path)
    valley = out.set_index("check_id").loc["echo-2002"]
    assert valley["check_type"] == propose_agency.NOTICE
    assert valley["regulator"] == "San Joaquin Valley Unified"
    assert valley["date_start"] == "2025-04-04"
    assert "as EPA's ECHO service lists them" in valley["description"]
    assert pd.isna(valley["record_kinds"]) and pd.isna(valley["sections"])
    assert check_text(valley["description"]) == [] and check_text(valley["source_doc"]) == []


def test_pasted_columns_are_those_of_the_registry_and_pass_its_checks_and_the_wording_check(
    tmp_path,
):
    _, out, _ = _proposals(tmp_path)
    header = (REPO / "data" / "registry" / "checks.csv").read_text().splitlines()[0]
    assert list(out.columns) == header.split(",") + propose_agency.EVIDENCE_COLUMNS
    pasted = out[propose.CHECK_COLUMNS]
    assert len(run.load_checks(pasted)) == len(out)
    # every column a page may print passes the wording check, for every type of proposal
    for col in ("check_id", "description", "source_doc", "source_page", "regulator"):
        for text in pasted[col].dropna().unique():
            assert check_text(str(text)) == [], (col, text)
    assert pasted["source_doc_title"].isna().all()
    # an air district record names its district, so a pasted row passes the publish check
    sites = pd.DataFrame(
        {"site_id": ["site-a", "site-b", "site-v"], "air_district": ["Bay Area"] * 2 + [""]}
    )
    district_rows = pasted[pasted["check_type"].isin(airdistrict.AIR_DISTRICT_TYPES)]
    assert len(district_rows) and airdistrict.regulator_problems(district_rows, sites) == []


def test_a_table_of_proposals_is_never_loaded_as_checks(tmp_path):
    _, out, _ = _proposals(tmp_path)
    with pytest.raises(Exception, match="proposals, not checks"):
        run.load_checks(out)


def test_the_step_writes_proposals_and_leaves_the_registry_alone(tmp_path):
    project = _project(tmp_path)
    write_pulls(project)
    pipeline.write_notices(project)
    registry = project.resolve(project.paths.registry)
    before = {p.name: p.read_bytes() for p in registry.iterdir()}
    counts = propose_agency.write_proposals(project)
    assert {p.name: p.read_bytes() for p in registry.iterdir()} == before
    written = pd.read_csv(
        project.resolve(project.paths.interim) / "notices" / "proposed_checks.csv"
    )
    assert len(written) == counts["proposals"]
    assert (
        counts["air_district_notice"]
        + counts["air_district_inspection"]
        + counts["other (EPA or state inspections)"]
        == counts["proposals"]
    )


def test_the_command_runs_whichever_source_is_there_and_exits_2_with_neither(tmp_path, monkeypatch):
    project = _project(tmp_path)
    monkeypatch.setattr("methanewatch.config.load_project", lambda: project)
    result = CliRunner().invoke(app, ["repair", "propose"])
    assert result.exit_code == 2
    assert "mw ingest notices" in result.output and "mw ingest webfire" in result.output
    write_pulls(project)
    pipeline.write_notices(project)
    result = CliRunner().invoke(app, ["repair", "propose"])
    assert result.exit_code == 0, result.output
    assert "reports to EPA: skipped" in result.output
    assert "air_district_notice: 3" in result.output
    assert f"left out (notices): {propose_agency.R_CANCELLED}: 1" in result.output
