"""Proposed dated records from the landfills' reports to EPA (ADR 0030).

Every row here is made up. The guard tests make sure a proposal reaches the before/after test
only through the hand-entered ``data/registry/checks.csv``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from methanewatch import config, schemas
from methanewatch.cli import app
from methanewatch.config import load_data_terms, load_impact
from methanewatch.publish import snapshot as snap
from methanewatch.repair import propose, run
from methanewatch.report.lint import check_text
from tests.test_publish_snapshot import _project as _snapshot_project
from tests.test_publish_snapshot import _write_inputs

REPO = Path(__file__).parents[1]
WINDOWS = config.load_project().repair
URL = "https://cfpub.epa.gov/webfire/FIRE/view/dspERTDocumentDetails.cfm?ID={}"
T = pd.Timestamp


def _filing(doc: str, site: str, start: str, end: str, submitted: str, **kw) -> dict:
    row = {
        "site_id": site,
        "confirmed": False,
        "document_id": doc,
        "submitted": T(submitted),
        "url": URL.format(doc),
        "record_id": "1",
        "has_template": True,
        "problem": None,
        "template_version": "3.00",
        "workbook": f"report_{doc}.xlsx",
        "facility": "A LANDFILL",
        "state_facility_id": None,
        "period_start": T(start),
        "period_end": T(end),
        "superseded": False,
    }
    return {**row, **kw}


def _reading(doc: str, site: str, start: str, end: str | None, kind: str = "surface") -> dict:
    return {
        "site_id": site,
        "document_id": doc,
        "record_id": "1",
        "kind": kind,
        "limit": None,
        "unit_name": None,
        "start": T(start),
        "end": T(end) if end else pd.NaT,
        "lat": None,
        "lon": None,
        "ppm": None,
    }


def _well(doc: str, site: str, name: str, installed: str | None) -> dict:
    return {
        "site_id": site,
        "document_id": doc,
        "record_id": "1",
        "name": name,
        "installed": T(installed) if installed else pd.NaT,
        "location": None,
        "lat": None,
        "lon": None,
    }


def _tables(filings: list[dict], readings: list[dict], wells: list[dict]):
    return (
        schemas.webfire_filings.validate(pd.DataFrame(filings)),
        schemas.webfire_over_limit.validate(
            pd.DataFrame(readings, columns=list(schemas.webfire_over_limit.columns))
        ),
        schemas.webfire_wells.validate(
            pd.DataFrame(wells, columns=list(schemas.webfire_wells.columns))
        ),
    )


def _usual():
    """Two reports at one landfill and one at another, with made-up rows."""
    filings = [
        _filing("100", "site-a", "2025-01-01", "2025-06-30", "2025-07-30"),
        _filing("101", "site-a", "2025-07-01", "2025-12-31", "2026-01-30"),
        _filing("200", "site-b", "2025-01-01", "2025-06-30", "2025-07-30"),
    ]
    readings = [
        # one survey: found over three days, ended by 2025-02-20; one more found with no end
        _reading("100", "site-a", "2025-02-03", "2025-02-10"),
        _reading("100", "site-a", "2025-02-04", "2025-02-20"),
        _reading("100", "site-a", "2025-02-05", "2025-02-12"),
        _reading("100", "site-a", "2025-02-05", None),
        # the next survey, more than GAP_DAYS later
        _reading("100", "site-a", "2025-05-06", "2025-05-08"),
        # a survey with no end dates at all gives no proposal
        _reading("101", "site-a", "2025-08-01", None),
        _reading("101", "site-a", "2025-08-01", None),
        # wellhead rows are never proposed, even with an end date
        _reading("100", "site-a", "2025-03-01", "2025-03-05", kind="wellhead-pressure"),
        _reading("200", "site-b", "2025-03-01", "2025-03-09", kind="wellhead-temperature"),
    ]
    wells = [
        # one campaign: dates no more than GAP_DAYS apart, chained
        _well("100", "site-a", "W1", "2025-03-01"),
        _well("100", "site-a", "W2", "2025-03-10"),
        _well("100", "site-a", "W3", "2025-03-20"),
        _well("100", "site-a", "W3", "2025-03-20"),  # listed twice
        # a second campaign in the same report
        _well("100", "site-a", "W4", "2025-06-01"),
        # close in time to the last, but in the next report: its own proposal
        _well("101", "site-a", "W5", "2025-07-02"),
        _well("101", "site-a", "W6", None),  # no date
        _well("200", "site-b", "X1", "2025-04-15"),
    ]
    return _tables(filings, readings, wells)


def _left(left_out: pd.DataFrame, table: str, reason: str) -> int:
    hit = left_out[(left_out["table"] == table) & (left_out["reason"] == reason)]
    return int(hit["rows"].sum())


def test_wells_become_installation_campaigns_within_one_report():
    out, left = propose.propose(*_usual(), {"site-a": True, "site-b": False}, WINDOWS)
    wells = out[out["repair_kind"] == "well-field"].set_index("check_id")
    assert list(wells.index) == [
        "webfire-100-wells-20250301",
        "webfire-100-wells-20250601",
        "webfire-101-wells-20250702",
        "webfire-200-wells-20250415",
    ]
    first = wells.loc["webfire-100-wells-20250301"]
    assert (first["date_start"], first["date_end"]) == ("2025-03-01", "2025-03-20")
    assert first["report_rows"] == 3  # the well listed twice counts once
    assert (first["first_date"], first["last_date"]) == ("2025-03-01", "2025-03-20")
    assert first["source_page"] == "report_100.xlsx, sheet Well_Expansion"
    assert pd.isna(first["readings_without_end_date"])
    assert _left(left, "wells", propose.R_DUPLICATE) == 1
    assert _left(left, "wells", propose.R_NO_DATE) == 1


def test_a_survey_with_end_dates_becomes_one_leak_repair_dated_to_its_last_end():
    out, left = propose.propose(*_usual(), {"site-a": True}, WINDOWS)
    leaks = out[out["repair_kind"] == "leak-repair"].set_index("check_id")
    assert list(leaks.index) == ["webfire-100-leaks-20250203", "webfire-100-leaks-20250506"]
    survey = leaks.loc["webfire-100-leaks-20250203"]
    assert (survey["date_start"], survey["date_end"]) == ("2025-02-03", "2025-02-20")
    assert (survey["first_date"], survey["last_date"]) == ("2025-02-03", "2025-02-05")
    assert survey["report_rows"] == 3
    assert survey["readings_without_end_date"] == 1
    assert survey["check_type"] == "operator-repair" and survey["date_confidence"] == "exact"
    assert survey["source_doc"] == "EPA WebFIRE report 100"
    assert survey["source_url"] == survey["document_url"] == URL.format("100")
    assert survey["report_period"] == "2025-01-01/2025-06-30"
    # the test's after window: 14 days after the last end, then 12 months
    assert survey["after_window_ends"] == "2026-03-06"
    # found-on alone, and wellhead rows, give nothing
    assert _left(left, "over_limit", propose.R_NO_END) == 3
    assert _left(left, "over_limit", propose.R_WELLHEAD) == 2
    assert set(out.loc[out["document_id"] == "101", "repair_kind"]) == {"well-field"}


def test_dates_that_are_plainly_slips_are_left_out_and_counted():
    filings = [
        _filing("100", "site-a", "2025-01-01", "2025-06-30", "2025-07-30"),
        # a report whose own period ends before it starts
        _filing("300", "site-a", "2026-06-01", "2025-11-30", "2025-12-30"),
    ]
    readings = [
        _reading("100", "site-a", "2024-09-01", "2024-09-05"),  # 122 days before the period
        _reading("100", "site-a", "2024-10-15", "2024-10-20"),  # 78 days before: carried over
        _reading("100", "site-a", "2025-07-02", "2025-08-15"),  # ends after it was submitted
        _reading("100", "site-a", "2025-03-10", "2025-03-01"),  # ends before it starts
        _reading("300", "site-a", "2025-09-01", "2025-09-04"),  # judged by submission only
        _reading("300", "site-a", "2026-01-05", "2026-01-06"),  # after submission
    ]
    wells = [_well("100", "site-a", "W1", "2024-09-23")]  # 100 days before the period
    out, left = propose.propose(*_tables(filings, readings, wells), {}, WINDOWS)
    assert set(out["check_id"]) == {"webfire-100-leaks-20241015", "webfire-300-leaks-20250901"}
    assert _left(left, "over_limit", propose.R_OUTSIDE) == 1
    assert _left(left, "over_limit", propose.R_AFTER_SUBMITTED) == 2
    assert _left(left, "over_limit", propose.R_END_FIRST) == 1
    assert _left(left, "wells", propose.R_OUTSIDE) == 1
    notes = out.set_index("check_id")["period_note"]
    assert notes["webfire-300-leaks-20250901"] == propose.PERIOD_UNUSABLE
    assert pd.isna(notes["webfire-100-leaks-20241015"])


def test_rows_of_a_replaced_report_are_counted_not_proposed():
    filings = [
        _filing("100", "site-a", "2025-01-01", "2025-06-30", "2025-07-30", superseded=True),
        _filing("101", "site-a", "2025-01-01", "2025-06-30", "2025-08-30"),
    ]
    wells = [_well("100", "site-a", "W1", "2025-03-01"), _well("101", "site-a", "W1", "2025-03-01")]
    out, left = propose.propose(*_tables(filings, [], wells), {}, WINDOWS)
    assert list(out["document_id"]) == ["101"]
    assert _left(left, "wells", propose.R_NOT_STANDING) == 1


def test_a_proposal_from_an_unconfirmed_match_says_so(tmp_path):
    path = tmp_path / "webfire_crosswalk.csv"
    pd.DataFrame(
        {
            "site_id": ["site-a", "site-b", "site-b"],
            "webfire_facility": ["A", "B ONE", "B TWO"],
            "webfire_city": ["X", "Y", "Y"],
            "confirmed": ["true", "true", "false"],
            "notes": ["", "", ""],
        }
    ).to_csv(path, index=False)
    from methanewatch.ingest import webfire

    confirmed = propose.confirmed_sites(webfire.read_crosswalk(path))
    assert confirmed == {"site-a": True, "site-b": False}  # every name must be checked
    out, _ = propose.propose(*_usual(), confirmed, WINDOWS)
    by_site = out.groupby("site_id")
    assert by_site["match_confirmed"].all().to_dict() == {"site-a": True, "site-b": False}
    b = out[out["site_id"] == "site-b"].iloc[0]
    assert "not confirmed" in b[schemas.PROPOSAL_MARK]
    a = out[out["site_id"] == "site-a"].iloc[0]
    assert "not confirmed" not in a[schemas.PROPOSAL_MARK]


def test_the_first_columns_are_those_of_the_registry_file_and_pass_its_checks():
    header = (REPO / "data" / "registry" / "checks.csv").read_text().splitlines()[0]
    assert header.split(",") == propose.CHECK_COLUMNS
    out, _ = propose.propose(*_usual(), {"site-a": True}, WINDOWS)
    assert list(out.columns) == propose.CHECK_COLUMNS + propose.EVIDENCE_COLUMNS
    pasted = out[propose.CHECK_COLUMNS]
    loaded = run.load_checks(pasted)
    assert len(loaded) == len(out)
    assert {r.check_type for r in loaded} == {"operator-repair"}
    # nothing in the pasted columns carries a count, and the wording passes the page check
    for text in pd.concat([pasted["description"], pasted["source_doc"]]).unique():
        assert check_text(text) == []
        assert not any(ch.isdigit() for ch in text) or text.startswith("EPA WebFIRE report")
    assert pasted[["regulator", "source_doc_title", "entered_on"]].isna().all().all()


def test_a_table_of_proposals_is_never_loaded_as_checks():
    out, _ = propose.propose(*_usual(), {"site-a": True}, WINDOWS)
    with pytest.raises(Exception, match="proposals, not checks"):
        run.load_checks(out)
    with pytest.raises(Exception, match="proposals, not checks"):
        schemas.checks.validate(out)


def _project(tmp_path: Path) -> config.ProjectConfig:
    base = config.load_project()
    folders = {"interim": tmp_path / "interim", "registry": tmp_path / "registry"}
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)})


def _write_tables(project: config.ProjectConfig) -> Path:
    folder = project.resolve(project.paths.interim) / "webfire"
    folder.mkdir(parents=True)
    filings, over, wells = _usual()
    filings.to_parquet(folder / "filings.parquet")
    over.to_parquet(folder / "over_limit.parquet")
    wells.to_parquet(folder / "wells.parquet")
    return folder


def _registry(project: config.ProjectConfig) -> Path:
    registry = project.resolve(project.paths.registry)
    registry.mkdir(parents=True)
    pd.DataFrame(
        {
            "site_id": ["site-a", "site-b"],
            "webfire_facility": ["A", "B"],
            "webfire_city": ["X", "Y"],
            "confirmed": ["true", "false"],
            "notes": ["", ""],
        }
    ).to_csv(registry / "webfire_crosswalk.csv", index=False)
    # only the header, so the test does not depend on rows the owner has entered
    header = (REPO / "data" / "registry" / "checks.csv").read_text().splitlines()[0]
    (registry / "checks.csv").write_text(header + "\n")
    return registry


def test_the_step_writes_proposals_and_leaves_the_registry_alone(tmp_path):
    project = _project(tmp_path)
    folder = _write_tables(project)
    registry = _registry(project)
    before = {p.name: p.read_bytes() for p in registry.iterdir()}
    counts = propose.write_proposals(project)
    assert {p.name: p.read_bytes() for p in registry.iterdir()} == before
    written = pd.read_csv(folder / propose.OUT_FILE, dtype=str)
    assert len(written) == counts["proposals"] == 6
    assert (counts["well_field"], counts["leak_repair"], counts["landfills"]) == (4, 2, 2)
    assert counts["from_unconfirmed_matches"] == 1
    # with proposals on disk and no hand-entered row, the before/after test still has nothing
    with pytest.raises(FileNotFoundError, match="no checks in"):
        run.run_real(
            project, config.load_model(), config.load_instruments(), allow_unconfirmed=True
        )


def test_the_command_prints_counts_and_exits_2_without_the_report_tables(tmp_path, monkeypatch):
    project = _project(tmp_path)
    _registry(project)
    monkeypatch.setattr("methanewatch.config.load_project", lambda: project)
    result = CliRunner().invoke(app, ["repair", "propose"])
    assert result.exit_code == 2
    assert "mw ingest webfire" in result.output
    _write_tables(project)
    result = CliRunner().invoke(app, ["repair", "propose"])
    assert result.exit_code == 0, result.output
    assert "proposals: 6" in result.output
    assert f"{propose.R_NO_END}: 3" in result.output


def test_proposals_pasted_whole_into_the_registry_stop_the_publish_build(tmp_path):
    _write_inputs(tmp_path)
    checks = pd.read_csv(tmp_path / "registry" / "checks.csv")
    checks[schemas.PROPOSAL_MARK] = "Open the report"
    checks.to_csv(tmp_path / "registry" / "checks.csv", index=False)
    with pytest.raises(snap.RegulatorError, match="holds proposals"):
        snap.build(
            _snapshot_project(tmp_path),
            load_data_terms(),
            load_impact(),
            model_run_id="model-1",
            check_run_id="repairs-1",
        )
