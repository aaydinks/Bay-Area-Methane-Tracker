"""CARB's satellite plume notices (ADR 0034), on made-up rows in the real file's shape.

Every row here is made up: event numbers, places, notes' order and the provider's columns (rate,
wind, plume name, links). No real figure from the file is used.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box
from typer.testing import CliRunner

from methanewatch import config, schemas
from methanewatch.cli import app
from methanewatch.config import load_data_terms, load_metrics
from methanewatch.ingest import airdistrict, calsmp, pipeline
from methanewatch.repair import propose, propose_calsmp, run
from methanewatch.report.lint import check_text

REPO = Path(__file__).parents[1]
UTM = "EPSG:32610"
PULL_ID = f"{calsmp.SOURCE}-20261205T011438Z"
PULLED = date(2026, 12, 5)
ADDRESS = "https://ww2.arb.ca.gov/sites/default/files/classic/CalSMP/calsmp_dashboard_2026-11-30_000000.csv"
# A made-up rate that must never reach any table this step writes
FAKE_RATE = "4321.5"

N = "CARB notified operator."
REPAIRED = f"{N} Operator monitored and repaired."
NONE_FOUND_TEMP = (
    f"{N} Operator monitored and reported that no exceedance was found. Operator reported "
    "suspected cause due to temporary activity on the date of the plume observation."
)


def _lonlat(x: float, y: float) -> tuple[float, float]:
    p = gpd.GeoSeries(gpd.points_from_xy([x], [y]), crs=UTM).to_crs("EPSG:4326").iloc[0]
    return round(p.x, 7), round(p.y, 7)


def _sites() -> gpd.GeoDataFrame:
    """Two landfills 1 km square, 400 m apart, so one place can lie beside both."""
    return gpd.GeoDataFrame(
        {"site_id": ["site-a", "site-b"]},
        geometry=[box(590000, 4146000, 591000, 4147000), box(591400, 4146000, 592400, 4147000)],
        crs=UTM,
    ).to_crs("EPSG:4326")


# (event id, Pacific time, status, note, sector, metric x, y)
EVENTS = [
    (11, "6/2/2025 12:00", "Resolved", REPAIRED, "Waste", 590500, 4146500),  # site-a
    (12, "6/2/2025 12:00", "Open", N, "Waste", 590600, 4146500),  # site-a, same pass
    (13, "9/10/2025 11:30", "Resolved", NONE_FOUND_TEMP, "Waste", 590400, 4146400),  # site-a
    (14, "7/7/2025 12:10", "Open", N, "Waste", 591200, 4146500),  # between a and b: ambiguous
    (15, "8/8/2025 12:20", "Open", N, "Energy", 591900, 4146500),  # on b, not waste: ambiguous
    (16, "8/9/2025 12:20", "Open", N, "Waste", 650000, 4146500),  # far from both
    (17, "3/1/2026 13:00", "Open", N, "Waste", 590500, 4146600),  # site-a, 2026
    (18, "1/15/2026 12:40", "Resolved", REPAIRED, "Waste", 591900, 4146600),  # site-b, 2026
]


def _row(event_id, when, status, note, sector, x, y) -> list[str]:
    lon, lat = _lonlat(x, y)
    name = f"fake{event_id:04d}-A"
    return [
        when,
        str(event_id),
        f"Operator Notified - {status}",
        note,
        FAKE_RATE,
        "99",
        "2.5",
        "180",
        f"Made-up Facility {event_id}",
        "Made-up Operator",
        sector,
        "Landfill" if sector == "Waste" else "Oil and Gas",
        str(900 + event_id),
        str(lon),
        str(lat),
        str(7000 + event_id),
        name,
        f"https://example.org/plume?plume_id={name}",
        f"https://example.org/{name}.tif",
    ]


def _csv(path: Path, events=EVENTS, header=None) -> Path:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header or list(calsmp.COLUMNS))
    for e in events:
        w.writerow(_row(*e))
    path.write_text(buf.getvalue(), encoding="utf-8")
    return path


def _workbook(*addresses: str) -> bytes:
    text = "<workbook>" + "".join(f"<zone param='{a}' w='1' />" for a in addresses) + "</workbook>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("CalSMP Dashboard.twb", text)
        zf.writestr("Data/Data/calsmp_dashboard.hyper", b"\x00")
    return buf.getvalue()


# --- reading the file


def test_the_file_address_is_read_from_the_workbook_and_must_be_one():
    assert calsmp.csv_address(_workbook(ADDRESS, ADDRESS)) == ADDRESS
    with pytest.raises(ValueError, match="names 0 CSV files"):
        calsmp.csv_address(_workbook())
    other = ADDRESS.replace("000000", "111111")
    with pytest.raises(ValueError, match="names 2 CSV files"):
        calsmp.csv_address(_workbook(ADDRESS, other))


def test_the_file_is_read_without_the_providers_values_and_in_utc(tmp_path):
    table = calsmp.read_table(_csv(tmp_path / "f.csv"))
    for col in table.columns:
        assert not any(word in col for word in ("rate", "wind", "plume", "tiff", "link")), col
    assert FAKE_RATE not in table.to_csv()
    first = table.set_index("event_id").loc[11]
    assert first["observed_local"] == pd.Timestamp("2025-06-02 12:00")
    assert first["observed_utc"] == pd.Timestamp("2025-06-02 19:00")  # Pacific daylight time
    assert first[calsmp.REPAIR] and not first[calsmp.NO_ANSWER]
    third = table.set_index("event_id").loc[13]
    assert third[calsmp.NO_EXCEEDANCE] and third[calsmp.TEMPORARY] and not third[calsmp.REPAIR]
    assert table.set_index("event_id").loc[12, calsmp.NO_ANSWER]


def test_a_new_column_status_or_note_stops_the_read_rather_than_guessing(tmp_path):
    header = [*list(calsmp.COLUMNS)[:-1], "Something New"]
    with pytest.raises(ValueError, match="columns changed"):
        calsmp.read_table(_csv(tmp_path / "a.csv", header=header))
    with pytest.raises(ValueError, match="statuses not seen before"):
        calsmp.read_table(
            _csv(tmp_path / "b.csv", [(1, "6/2/2025 12:00", "Closed", N, "Waste", 590500, 4146500)])
        )
    with pytest.raises(ValueError, match="notes in words not seen before"):
        calsmp.read_table(
            _csv(
                tmp_path / "c.csv",
                [(1, "6/2/2025 12:00", "Open", f"{N} Something else.", "Waste", 590500, 4146500)],
            )
        )


def test_every_set_phrase_is_grouped_and_no_answer_stands_alone():
    for note, groups in calsmp.NOTES.items():
        assert set(groups) <= set(calsmp.GROUPS), note
        assert (calsmp.NO_ANSWER in groups) == (note == N), note


def _events(tmp_path: Path) -> pd.DataFrame:
    table = calsmp.read_table(_csv(tmp_path / "f.csv"))
    return calsmp.attribute(
        table, _sites(), _sites().iloc[0:0], buffer_m=500, search_radius_m=5000, metric_crs=UTM
    )


def test_events_are_placed_by_the_projects_own_rule_for_plumes(tmp_path):
    placed = _events(tmp_path).set_index("event_id")
    assert list(placed.loc[[11, 12, 13, 17], "site_id"]) == ["site-a"] * 4
    assert set(placed.loc[[11, 12, 13, 17, 18], "attribution"]) == {"inside"}
    assert placed.loc[14, "attribution"] == "ambiguous"  # beside both landfills
    assert placed.loc[15, "attribution"] == "ambiguous"  # on a landfill, but not waste
    assert placed.loc[16, "attribution"] == "none"


def test_only_years_that_ended_a_month_before_the_pull_are_counted(tmp_path):
    events = _events(tmp_path)
    assert calsmp.covered_years(events, PULLED) == [
        2025
    ]  # no earlier year: the list starts in 2025
    assert calsmp.covered_years(events, date(2027, 1, 15)) == [2025]
    assert calsmp.covered_years(events, date(2027, 2, 1)) == [2025, 2026]


def test_page_counts_give_a_true_zero_only_at_landfills_the_file_lists(tmp_path):
    rows = calsmp.measures(_events(tmp_path), [2025], pull_id=PULL_ID)
    table = rows.pivot_table(index="site_id", columns="metric_id", values="value")
    a = table.loc["site-a"]
    assert a[calsmp.M_EVENTS] == 3  # 11 and 12 (one pass) and 13; 17 is in 2026
    assert (a[calsmp.M_REPAIR], a[calsmp.M_NO_EXCEEDANCE], a[calsmp.M_TEMPORARY]) == (1, 1, 1)
    assert a[calsmp.M_NO_ANSWER] == 1
    # site-b has an event only in 2026, so its 2025 counts are a true 0
    assert (table.loc["site-b"] == 0).all()
    assert set(rows["period"]) == {"2025"} and set(rows["metric_id"]) == set(calsmp.MEASURES)
    assert (rows["kind"] == "reported").all() and (rows["source"] == calsmp.SOURCE).all()
    assert (rows["url"] == calsmp.DASHBOARD).all()


def test_the_published_text_for_this_source_passes_the_wording_check():
    term = load_data_terms().sources[calsmp.SOURCE]
    assert not term.confirmed  # terms of reuse not confirmed: review copies only
    for text in (term.display_name, term.credit_line):
        assert check_text(text) == [], text
    measures = load_metrics().measures
    for metric_id in calsmp.MEASURES:
        entry = measures[metric_id]
        assert entry.source == calsmp.SOURCE and entry.unit == calsmp.UNIT
        assert entry.kind == "reported"
        for text in (entry.label, entry.caveat):
            assert check_text(text) == [], text
    # whose statement the answers are is said beside them
    assert "operator's own statement" in measures[calsmp.M_REPAIR].caveat


# --- the step, end to end from a made-up pull


def _project(tmp_path: Path) -> config.ProjectConfig:
    base = config.load_project()
    folders = {
        "raw": tmp_path / "raw",
        "interim": tmp_path / "interim",
        "registry": tmp_path / "registry",
    }
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)})


def write_pull(project: config.ProjectConfig) -> None:
    """A made-up pull as `mw ingest plume-notices` leaves it on disk, and the site table."""
    raw = project.resolve(project.paths.raw) / calsmp.SOURCE / PULL_ID
    raw.mkdir(parents=True)
    _csv(raw / calsmp.TABLE_FILE)
    (raw / calsmp.WORKBOOK_FILE).write_bytes(_workbook(ADDRESS))
    (raw / "manifest.json").write_text(json.dumps({"pull_id": PULL_ID, "params": {"csv": ADDRESS}}))
    interim = project.resolve(project.paths.interim)
    interim.mkdir(parents=True, exist_ok=True)
    _sites().to_parquet(interim / "sites.parquet")


def test_the_offline_rebuild_writes_the_events_and_the_page_counts_with_no_rate(tmp_path):
    project = _project(tmp_path)
    write_pull(project)
    counts = pipeline.write_calsmp(project)
    interim = project.resolve(project.paths.interim)
    events = pd.read_parquet(interim / "calsmp" / "events.parquet")
    rows = pd.read_parquet(interim / "site_metrics" / f"{calsmp.SOURCE}.parquet")
    for table in (events, rows):
        assert FAKE_RATE not in table.to_csv()
        assert not any("fake" in str(v) for v in table.to_numpy().ravel())  # no plume names
    assert json.loads((interim / "calsmp" / "pulls.json").read_text())["csv"] == ADDRESS
    assert counts["events_in_file"] == len(EVENTS)
    assert counts["events_at_registry_landfills"] == 5
    assert counts["landfills_with_events"] == 2
    assert counts["events_ambiguous"] == 2
    assert counts["years_counted_for_pages"] == "2025"
    assert counts["of_the_landfill_events_in_the_project_plume_table"].startswith("not checked")


def test_the_offline_rebuild_says_what_to_run_when_nothing_was_pulled(tmp_path):
    with pytest.raises(FileNotFoundError, match="mw ingest plume-notices"):
        pipeline.write_calsmp(_project(tmp_path))


def test_the_pull_date_comes_from_the_pull_id():
    assert calsmp.pull_date(Path(PULL_ID)) == PULLED


def test_events_are_checked_against_the_projects_own_plume_table_by_place_and_day(tmp_path):
    events = _events(tmp_path)
    plumes = pd.DataFrame(
        {
            "site_id": ["site-a", "site-a"],
            "attribution": ["inside", "inside"],
            # the same UTC day as events 11 and 12, and a day with no event
            "acquired_utc": pd.to_datetime(["2025-06-02T19:00:30Z", "2025-06-20T19:00:00Z"]),
        }
    )
    assert calsmp.in_plume_table(events, plumes) == 2


# --- proposals


def _proposals(tmp_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    project = _project(tmp_path)
    write_pull(project)
    pipeline.write_calsmp(project)
    folder = project.resolve(project.paths.interim) / "calsmp"
    events = schemas.calsmp_events.validate(pd.read_parquet(folder / "events.parquet"))
    pulls = json.loads((folder / "pulls.json").read_text())
    return propose_calsmp.propose(events, pulls, project)


def test_each_plume_at_a_landfill_is_proposed_dated_by_the_day_it_was_seen(tmp_path):
    out, left = _proposals(tmp_path)
    by_id = out.set_index("check_id")
    # 11 and 12 were seen in one pass: one proposal
    first = by_id.loc["carb-calsmp-11"]
    assert (first["date_start"], first["date_end"], first["records"]) == (
        "2025-06-02",
        "2025-06-02",
        2,
    )
    assert first["record_ids"] == "11; 12"
    assert first["check_type"] == "carb-plume-notice" and first["regulator"] == "CARB"
    assert first["date_confidence"] == "week"  # the notice followed on a day the file does not give
    assert first["source_url"] == calsmp.DASHBOARD
    assert first["source_doc"] == "CARB satellite methane dashboard, emission events 11, 12"
    assert "the notices followed" in first["description"]
    assert first["answers"] == "no answer listed; repair reported, done or under way"
    assert set(by_id.index) == {
        "carb-calsmp-11",
        "carb-calsmp-13",
        "carb-calsmp-17",
        "carb-calsmp-18",
    }
    tally = left.set_index("reason")["rows"]
    assert tally[propose_calsmp.R_AMBIGUOUS] == 2
    assert tally[propose_calsmp.R_NOT_PLACED] == 1


def test_no_value_from_the_satellite_provider_reaches_a_proposal(tmp_path):
    out, _ = _proposals(tmp_path)
    text = out.to_csv()
    assert FAKE_RATE not in text
    assert "fake" not in text and "example.org" not in text


def test_pasted_columns_are_those_of_the_registry_and_pass_its_checks_and_the_wording_check(
    tmp_path,
):
    out, _ = _proposals(tmp_path)
    header = (REPO / "data" / "registry" / "checks.csv").read_text().splitlines()[0]
    assert list(out.columns) == header.split(",") + propose_calsmp.EVIDENCE_COLUMNS
    pasted = out[propose.CHECK_COLUMNS]
    assert len(run.load_checks(pasted)) == len(out)
    for col in ("check_id", "description", "source_doc", "source_page", "regulator"):
        for text in pasted[col].dropna().unique():
            assert check_text(str(text)) == [], (col, text)
    sites = pd.DataFrame({"site_id": ["site-a", "site-b"], "air_district": ["Bay Area"] * 2})
    assert airdistrict.regulator_problems(pasted, sites) == []
    with pytest.raises(Exception, match="proposals, not checks"):
        run.load_checks(out)


def test_the_command_proposes_from_this_source_alone_and_exits_2_with_none(tmp_path, monkeypatch):
    project = _project(tmp_path)
    monkeypatch.setattr("methanewatch.config.load_project", lambda: project)
    result = CliRunner().invoke(app, ["repair", "propose"])
    assert result.exit_code == 2
    assert "mw ingest plume-notices" in result.output
    write_pull(project)
    pipeline.write_calsmp(project)
    registry = project.resolve(project.paths.registry)
    registry.mkdir(parents=True, exist_ok=True)
    result = CliRunner().invoke(app, ["repair", "propose"])
    assert result.exit_code == 0, result.output
    assert "agency records: skipped" in result.output
    assert "carb_plume_notice: 4" in result.output
    assert not list(registry.iterdir())  # the registry is never written
