"""CalRecycle SWIS records at the landfills (ADR 0051): inspections, the items inspectors noted,
and each landfill activity's details.

Every row here is made up, in the layout SWIS used on 2026-12-19. No inspector's name and no
item text is kept in the repository: the inspection records' terms of reuse are not confirmed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pandas as pd
import pytest

from methanewatch import config
from methanewatch.config import load_data_terms, load_metrics
from methanewatch.ingest import pipeline
from methanewatch.ingest import swis_records as swis
from methanewatch.report.lint import check_text

PULL_ID = "calrecycle-inspections-20261219T084709Z"


def _ms(day: str) -> str:
    """A date as SWIS's tables write it: midnight in California, in milliseconds."""
    stamp = pd.Timestamp(day).tz_localize("America/Los_Angeles").tz_convert("UTC")
    return f"/Date({int(stamp.timestamp() * 1000)})/"


def _field(label: str, value: str) -> str:
    return (
        f'<div class="form-group"><span class="control-label"><label for="x">{label}</label>'
        f'</span><br/><span class="form-display" id="x">{value}</span></div>'
    )


def activity_page(**fields: str) -> str:
    base = {
        "Activity": "Solid Waste Landfill",
        "Operational Status": "Active",
        "Regulatory Status": "Permitted",
        "Ceased Operation Date": "12/31/2050",
        "Closure Type": "Estimate",
        "Inspection Frequency": "Monthly",
        "Max. Permitted Throughput": "1,200",
        "Volume Unit Type": "Tons per day",
        "Remaining Capacity": "5,000,000",
        "Remaining Capacity Date": "5/1/2024",
        "Max. Permit Capacity": "9,000,000",
        "Capacity Unit Type": "Cubic Yards",
        "Total Acreage": "300.50",
        "Disposal Acreage": "--",
    }
    base.update(fields)
    return "<html><body>" + "".join(_field(k, v) for k, v in base.items()) + "</body></html>"


def _inspection(
    iid: int,
    site: int,
    day: str,
    *,
    activity="Solid Waste Landfill",
    not_met=False,
    concern=False,
    status="Published",
) -> dict:
    return {
        "Activity": activity,
        "CalRecycleReceivedOn": _ms(day),
        "HasAreasofConcern": "Yes" if concern else "No",
        "HasAttachments": "No",
        "HasViolation": "Yes" if not_met else "No",
        "ID": iid,
        "InspectionDate": _ms(day),
        "InspectionProgram": None,
        "InspectionStatus": status,
        "InspectionType": "Periodic",
        "Inspector": "Example Inspector",
        "ResponsibleAgency": "Example County",
        "SiteID": site,
    }


def _item(item_id: int, inspection: int, regulation: str, title: str, type_id: int) -> dict:
    return {
        "Comment": "made-up text",
        "DocumentID": 0,
        "ID": item_id,
        "InspectionID": inspection,
        "Regulation": regulation,
        "SiteID": None,
        "StorageKey": "00000000-0000-0000-0000-000000000000",
        "Title": title,
        "Type": None,
        "TypeID": type_id,
    }


SITE_A = {
    "County": "Alpha",
    "EnforcementAgency": "Example County",
    "ID": 11,
    "Name": "A Landfill",
    "RegulatoryStatus": "Permitted",
    "SiteOperationalStatus": "Active",
    "SWISNumber": "01-AA-0001",
}
SITE_B = {**SITE_A, "ID": 22, "Name": "B Transfer", "SWISNumber": "02-AA-0002"}
ACTIVITY_A = {
    "Activity": "Solid Waste Landfill",
    "ID": 101,
    "OperationalStatus": "Active",
    "RegulatoryStatus": "Permitted",
    "SiteID": 11,
}
ACTIVITY_B = {
    **ACTIVITY_A,
    "Activity": "Large Volume Transfer/Processing Facility",
    "ID": 202,
    "SiteID": 22,
}
INSPECTIONS_A = [
    _inspection(1, 11, "2021-03-04", not_met=True),  # a gas item, by its section
    _inspection(2, 11, "2021-07-01", concern=True),  # a gas item, by its title
    _inspection(3, 11, "2022-02-02", not_met=True),  # an item about something else
    _inspection(4, 11, "2023-12-31"),  # a year with one plain inspection
    _inspection(5, 11, "2024-05-05", status="Draft"),  # not published: not counted
    _inspection(6, 11, "2024-06-06", activity="Composting Facility (Other)", not_met=True),
    _inspection(7, 11, "2026-08-08", not_met=True),  # after the years counted: items not read
    _inspection(8, 11, "2019-01-01", concern=True),  # before them: items not read
]
ITEMS = {
    "1": {swis.NOT_MET: [_item(901, 1, "27 CCR   20921(a)(2)", "Perimeter Monitoring", 1)]},
    "2": {swis.CONCERN: [_item(902, 2, "PRC 44014(b)", "Landfill Gas Control", 2)]},
    "3": {swis.NOT_MET: [_item(903, 3, "27 CCR 20820", "Drainage and Erosion Control", 1)]},
}


def write_pull(raw: Path) -> Path:
    """A made-up finished pull, as `mw ingest swis-records` leaves it on disk."""
    pull_dir = raw / swis.SOURCE / PULL_ID
    (pull_dir / swis.SITES_DIR).mkdir(parents=True)
    (pull_dir / swis.PAGES_DIR).mkdir()
    sites = {
        "site-a": {
            "swis_number": "01-AA-0001",
            "matches": [SITE_A],
            "activities": [ACTIVITY_A],
            "inspections": INSPECTIONS_A,
            "on_file": {"total": 6, "oldest": INSPECTIONS_A[7], "newest": INSPECTIONS_A[6]},
            "items": ITEMS,
        },
        "site-b": {"swis_number": "02-AA-0002", "matches": [SITE_B], "activities": [ACTIVITY_B]},
        "site-c": {"swis_number": "03-AA-0003", "matches": []},
    }
    for site_id, got in sites.items():
        (pull_dir / swis.SITES_DIR / f"{site_id}.json").write_text(json.dumps(got))
    (pull_dir / swis.PAGES_DIR / "site-a-101.html").write_text(activity_page())
    (pull_dir / "manifest.json").write_text(json.dumps({"pull_id": PULL_ID}))
    return pull_dir


# --- reading a pull


def test_dates_are_read_as_the_day_in_california():
    assert str(swis.swis_date("/Date(1784617200000)/")) == "2026-07-21"
    assert swis.swis_date(None) is None


def test_the_years_counted_leave_room_for_late_postings():
    assert swis.covered_years(pd.Timestamp("2026-12-19").date()) == [2021, 2022, 2023, 2024, 2025]
    # under 90 days after a year ends, that year is not counted yet
    assert swis.covered_years(pd.Timestamp("2026-03-01").date())[-1] == 2024


def test_the_pull_date_comes_from_the_pull_id():
    assert str(swis.pull_date(Path(PULL_ID))) == "2026-12-19"


def test_sites_say_what_swis_lists_under_each_number(tmp_path):
    sites = swis.read_sites(write_pull(tmp_path)).set_index("site_id")
    assert sites.loc["site-a", "swis_site_id"] == 11
    assert sites.loc["site-a", "landfill_activities"] == 1
    assert sites.loc["site-b", "landfill_activities"] == 0
    assert sites.loc["site-c", "listed"] == 0 and pd.isna(sites.loc["site-c", "swis_site_id"])


def test_inspections_keep_no_inspector_name(tmp_path):
    rows = swis.read_inspections(write_pull(tmp_path))
    assert len(rows) == len(INSPECTIONS_A)
    assert "Example Inspector" not in rows.to_string()
    assert rows.set_index("inspection_id").loc[1, "items_read"]


def test_items_keep_the_standard_and_never_the_text(tmp_path):
    items = swis.read_items(write_pull(tmp_path)).set_index("item_id")
    assert "made-up text" not in items.to_string()
    assert items.loc[901, "regulation"] == "27 CCR 20921(a)(2)"  # spaces squeezed
    assert items.loc[901, "gas_related"]  # by its section
    assert items.loc[902, "gas_related"]  # by its title
    assert not items.loc[903, "gas_related"]


@pytest.mark.parametrize(
    ("regulation", "title", "gas"),
    [
        ("27 CCR 20919", "", True),
        ("27 CCR 20939", "Control", True),
        ("27 CCR 20940", "Something", False),
        ("27 CCR 20916", "Something", False),
        ("17 CCR 95464", "Gas Collection and Control System", True),
        ("PRC 44014(b)", "Operator Complies with Terms & Conditions", False),
        (None, None, False),
    ],
)
def test_a_gas_standard_is_read_from_its_title_or_its_section(regulation, title, gas):
    assert swis.gas_related(regulation, title) is gas


def test_an_item_filed_under_another_inspection_stops_the_read(tmp_path):
    pull_dir = write_pull(tmp_path)
    path = pull_dir / swis.SITES_DIR / "site-a.json"
    got = json.loads(path.read_text())
    got["items"]["1"][swis.NOT_MET][0]["InspectionID"] = 2
    path.write_text(json.dumps(got))
    with pytest.raises(ValueError, match="an item of inspection 2"):
        swis.read_items(pull_dir)


def test_an_activity_page_that_changed_its_layout_stops_the_read():
    with pytest.raises(ValueError, match="no longer lists its fields"):
        swis.parse_activity("<html>nothing here</html>")
    fields = swis.parse_activity(activity_page())
    assert fields["Total Acreage"] == "300.50"
    assert "Disposal Acreage" not in fields  # "--" is a blank


# --- figures for the landfill's page


def test_yearly_counts_say_none_listed_never_zero(tmp_path):
    pull_dir = write_pull(tmp_path)
    inspections = swis.read_inspections(pull_dir)
    items = swis.read_items(pull_dir)
    years = [2021, 2022, 2023, 2024, 2025]
    rows = swis.measures(pull_dir, inspections, items, years)
    assert set(rows["site_id"]) == {"site-a"}  # no landfill activity, or not listed: no rows
    assert len(rows) == len(years) * len(swis.MEASURES)
    got = rows.set_index(["period", "metric_id"])
    assert got.loc[("2021", swis.M_INSPECTIONS), "value"] == 2
    assert got.loc[("2021", swis.M_NOT_MET), "value"] == 1
    assert got.loc[("2021", swis.M_CONCERN), "value"] == 1
    assert got.loc[("2021", swis.M_GAS), "value"] == 2
    assert got.loc[("2022", swis.M_GAS), "value_text"] == swis.NONE_LISTED
    assert got.loc[("2023", swis.M_INSPECTIONS), "value"] == 1
    # the draft and the other activity's inspection are not counted
    assert got.loc[("2024", swis.M_INSPECTIONS), "value_text"] == swis.NONE_LISTED
    assert (rows["value"].fillna(1) > 0).all()  # never a 0
    assert rows["url"].str.endswith("/SiteInspection/Index/11").all()


def test_an_inspection_whose_items_were_not_read_stops_the_counts(tmp_path):
    pull_dir = write_pull(tmp_path)
    inspections = swis.read_inspections(pull_dir)
    items = swis.read_items(pull_dir)
    with pytest.raises(ValueError, match="items not read"):
        swis.measures(pull_dir, inspections, items, [2025, 2026])


def test_details_are_facts_as_of_the_day_read_with_their_units(tmp_path):
    pull_dir = write_pull(tmp_path)
    rows = swis.detail_measures(pull_dir)
    assert set(rows["period"]) == {"2026-12-19"}
    got = rows.set_index("metric_id")
    assert got.loc[swis.D_THROUGHPUT, "value_text"] == "1,200 tons per day"
    assert got.loc[swis.D_REMAINING, "value_text"] == "5,000,000 cubic yards"
    assert got.loc[swis.D_REMAINING_DATE, "value_text"] == "2024-05-01"
    assert got.loc[swis.D_CEASE, "value_text"] == "2050-12-31"
    assert got.loc[swis.D_TOTAL_ACRES, "value"] == 300.5
    assert swis.D_DISPOSAL_ACRES not in got.index  # blank on the page: no row
    assert got.loc[swis.D_ON_FILE, "value"] == 6  # published inspections of the landfill
    assert got.loc[swis.D_FIRST, "value_text"] == "2019-01-01"
    assert got.loc[swis.D_NEWEST, "value_text"] == "2026-08-08"
    own = got["source"] == swis.DETAILS_SOURCE
    assert got.loc[own, "url"].str.endswith("/SiteActivity/Details/101?siteID=11").all()
    # the facts counted from the inspections follow the inspections' terms, not the details'
    on_file = got.loc[list(swis.ON_FILE)]
    assert (on_file["source"] == swis.ON_FILE_SOURCE).all()
    assert on_file["url"].str.endswith("/SiteInspection/Index/11").all()


def test_a_figure_with_no_unit_listed_is_left_out(tmp_path):
    pull_dir = write_pull(tmp_path)
    page = pull_dir / swis.PAGES_DIR / "site-a-101.html"
    page.write_text(activity_page(**{"Volume Unit Type": "--"}))
    rows = swis.detail_measures(pull_dir)
    assert swis.D_THROUGHPUT not in set(rows["metric_id"])


def test_every_measure_is_in_the_catalogue_with_its_unit_and_source():
    metrics = load_metrics().measures
    for metric_id in swis.MEASURES:
        assert metrics[metric_id].source == swis.SOURCE and metrics[metric_id].unit == swis.UNIT
    for metric_id, unit in swis.DETAIL_UNITS.items():
        source = swis.ON_FILE_SOURCE if metric_id in swis.ON_FILE else swis.DETAILS_SOURCE
        assert metrics[metric_id].source == source and metrics[metric_id].unit == unit


def test_the_inspection_counts_stay_restricted_until_their_terms_are_confirmed():
    terms = load_data_terms().sources
    for name in (swis.SOURCE, swis.ON_FILE_SOURCE):
        assert terms[name].restricted and not terms[name].confirmed
        assert not terms[name].display_only
    assert not terms[swis.DETAILS_SOURCE].restricted


def test_the_published_text_for_these_sources_passes_the_wording_check():
    metrics = load_metrics().measures
    terms = load_data_terms().sources
    texts = [swis.NONE_LISTED, *swis.DETAIL_UNITS.values()]
    for m in metrics.values():
        if m.source in (swis.SOURCE, swis.DETAILS_SOURCE, swis.ON_FILE_SOURCE):
            texts += [m.label, m.unit, m.caveat or ""]
    for name in (swis.SOURCE, swis.DETAILS_SOURCE, swis.ON_FILE_SOURCE):
        texts += [terms[name].display_name, terms[name].credit_line or ""]
    for text in texts:
        assert check_text(text) == [], text


# --- the pull, against a made-up SWIS


def _filtered(rows: list[dict], text: str) -> list[dict]:
    """What SWIS's inspection table gives for the filters this step sends."""
    assert f"Activity~eq~'{swis.LANDFILL}'" in text and "InspectionStatus~eq~'Published'" in text
    keep = [
        r for r in rows if r["Activity"] == swis.LANDFILL and r["InspectionStatus"] == "Published"
    ]
    for op, day in re.findall(r"InspectionDate~(gte|lt)~datetime'(\d{4}-\d{2}-\d{2})T", text):
        bound = _ms(day)
        keep = [r for r in keep if (_n(r["InspectionDate"]) >= _n(bound)) == (op == "gte")]
    return keep


def _n(stamp: str) -> int:
    return int(stamp[6:-2])


def _fake_swis(calls: list[tuple[str, dict]]):
    def handler(request: httpx.Request) -> httpx.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        path = request.url.path.removeprefix("/SolidWaste")
        calls.append((path, form))
        assert request.headers["user-agent"] == "python-httpx"
        if path == swis.SITE_GRID:
            rows = [s for s in (SITE_A, SITE_B) if f"'{s['SWISNumber']}'" in form["filter"]]
        elif path == swis.ACTIVITY_GRID:
            rows = [ACTIVITY_A] if form["siteID"] == "11" else [ACTIVITY_B]
        elif path == swis.INSPECTION_GRID:
            assert form["siteID"] == "11"
            page, size = int(form["page"]), int(form["pageSize"])
            listed = _filtered(INSPECTIONS_A, form["filter"])
            listed.sort(key=lambda r: r["InspectionDate"], reverse=form["sort"].endswith("desc"))
            rows = listed[(page - 1) * size : page * size]
            return httpx.Response(200, json={"Data": rows, "Total": len(listed), "Errors": None})
        elif path in (swis.NOT_MET_GRID, swis.CONCERN_GRID):
            kind = swis.NOT_MET if path == swis.NOT_MET_GRID else swis.CONCERN
            rows = ITEMS.get(form["id"], {}).get(kind, [])
        elif path.startswith("/SiteActivity/Details/"):
            return httpx.Response(200, text=activity_page())
        else:
            return httpx.Response(404)
        return httpx.Response(200, json={"Data": rows, "Total": len(rows), "Errors": None})

    return httpx.Client(
        transport=httpx.MockTransport(handler), headers={"User-Agent": "python-httpx"}
    )


def test_the_pull_asks_for_items_only_in_the_years_counted(tmp_path, monkeypatch):
    monkeypatch.setattr(swis, "PAGE_SIZE", 3)  # the inspection list comes in three pages
    calls: list[tuple[str, dict]] = []
    sites = {"site-a": "01-AA-0001", "site-b": "02-AA-0002", "site-c": "03-AA-0003"}
    pull_dir = swis.pull(tmp_path, sites, pause_s=0, client=_fake_swis(calls))
    assert (pull_dir / "manifest.json").exists() and not (pull_dir / "started.json").exists()
    lookups = [form for path, form in calls if path == swis.SITE_GRID]
    assert len(lookups) == 1 and "~or~" in lookups[0]["filter"]  # one lookup for all three
    asked = sorted(int(form["id"]) for path, form in calls if "Inspection" in path and "id" in form)
    assert asked == [1, 2, 3]  # not 6 (other activity), 7 (2026) or 8 (2019)
    # the years counted come in two pages of three; then one row each for the oldest and newest
    listing = [form for path, form in calls if path == swis.INSPECTION_GRID]
    assert len(listing) == 4
    assert "datetime'2020-12-31T00-00-00'" in listing[0]["filter"]
    assert "datetime'2026-01-02T00-00-00'" in listing[0]["filter"]
    on_file = swis.read_on_file(pull_dir).set_index("site_id")
    assert on_file.loc["site-a", "on_file"] == 6
    assert str(on_file.loc["site-a", "oldest"].date()) == "2019-01-01"
    assert str(on_file.loc["site-a", "newest"].date()) == "2026-08-08"
    sites_read = swis.read_sites(pull_dir).set_index("site_id")
    assert sites_read.loc["site-c", "listed"] == 0
    assert not any(
        form.get("siteID") == "22" for path, form in calls if path == swis.INSPECTION_GRID
    )


def test_a_stopped_pull_is_picked_up_where_it_stopped(tmp_path):
    calls: list[tuple[str, dict]] = []
    started = tmp_path / swis.SOURCE / PULL_ID
    (started / swis.SITES_DIR).mkdir(parents=True)
    (started / swis.PAGES_DIR).mkdir()
    manifest = {
        "pull_id": PULL_ID,
        "source": swis.SOURCE,
        "endpoint": "x",
        "params": {},
        "started_at": "2026-12-19T08:47:09+00:00",
    }
    (started / "started.json").write_text(json.dumps(manifest))
    (started / swis.SITES_DIR / "site-c.json").write_text(
        json.dumps({"swis_number": "03-AA-0003", "matches": []})
    )
    assert swis.finished_pulls(tmp_path) == []
    pull_dir = swis.pull(
        tmp_path,
        {"site-b": "02-AA-0002", "site-c": "03-AA-0003"},
        pause_s=0,
        client=_fake_swis(calls),
    )
    assert pull_dir == started
    lookup = next(form for path, form in calls if path == swis.SITE_GRID)
    assert "03-AA-0003" not in lookup["filter"]  # already read
    assert swis.finished_pulls(tmp_path) == [started]


def test_a_malformed_swis_number_is_refused_before_any_call():
    with pytest.raises(ValueError, match="not a SWIS number"):
        swis.lookup_filter(["01-AA-0001' or 1=1"])


# --- the step, end to end from a made-up pull


def _project(tmp_path: Path) -> config.ProjectConfig:
    base = config.load_project()
    folders = {"raw": tmp_path / "raw", "interim": tmp_path / "interim"}
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)})


def test_the_offline_rebuild_writes_the_tables_and_the_page_figures(tmp_path):
    project = _project(tmp_path)
    write_pull(project.resolve(project.paths.raw))
    counts = pipeline.write_swis_records(project)
    interim = project.resolve(project.paths.interim)
    for name in ("sites", "inspections", "items"):
        assert (interim / "swis_records" / f"{name}.parquet").exists()
    rows = pd.read_parquet(interim / "site_metrics" / f"{swis.SOURCE}.parquet")
    assert set(rows["period"]) == {"2021", "2022", "2023", "2024", "2025"}
    details = pd.read_parquet(interim / "site_metrics" / f"{swis.DETAILS_SOURCE}.parquet")
    assert set(details["site_id"]) == {"site-a"}
    assert set(details["source"]) == {swis.DETAILS_SOURCE}
    on_file = pd.read_parquet(interim / "site_metrics" / f"{swis.ON_FILE_SOURCE}.parquet")
    assert set(on_file["metric_id"]) == set(swis.ON_FILE)
    assert counts["not_listed_once"] == "site-c"
    assert counts["without_one"] == "site-b"
    assert counts["of_which_gas_item_noted"] == 2


def test_the_offline_rebuild_says_what_to_run_when_nothing_was_pulled(tmp_path):
    with pytest.raises(FileNotFoundError, match="mw ingest swis-records"):
        pipeline.write_swis_records(_project(tmp_path))
