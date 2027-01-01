"""The published table of landfill plume flights (ADR 0066).

The workbook is made here, laid out as the real one, with made-up figures: none of the real
table's figures may be in this repository.
"""

import io
import json
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd
import pytest
from shapely.geometry import Point

from methanewatch import config
from methanewatch.config import load_data_terms
from methanewatch.ingest import pipeline
from methanewatch.ingest import published_flights as pf
from methanewatch.report.lint import check_text
from methanewatch.validate import published_flights as check
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

REGISTRY = Path(__file__).parents[1] / "data" / "registry"
CRS_M = "EPSG:32610"
POINTS = {"newby-island": (-121.94, 37.46), "guadalupe": (-121.90, 37.21)}
CROSSWALK = """site_id,ghgrp_facility_id,epa_name,epa_address,confirmed,notes
newby-island,1006179,NEWBY ISLAND LANDFILL,"1 Made Up Road, MILPITAS",true,Same address.
guadalupe,1007837,Guadalupe,"2 Made Up Road, SAN JOSE",false,Matched by name.
"""
# facility, average, its uncertainty, reported, days flown, days with a plume. Newby Island:
# daily 100 and 300 on two of four days. 9999001 is far away.
LANDFILLS = [
    (1006179, 100.0, 30.0, 5000, 4, 2),
    (1007837, None, None, 4000, 3, 1),
    (9999001, 50.0, 5.0, 3000, 1, 1),
]
DAYS = [
    (1006179, "2018-03-04", 100.0, 40.0),
    (1006179, "2020-05-06", 300.0, 80.0),
    (1007837, "2019-02-03", None, None),
    (9999001, "2021-07-08", 50.0, 5.0),
]
PLUMES = [
    (1006179, 37.46, -121.94, "ang20180304t180000-A", 100.0, 40.0),
    (1006179, 37.46, -121.94, "GAO20200506t180000p0000-A", 200.0, 60.0),
    (1006179, 37.461, -121.94, "GAO20200506t180000p0000-B", 400.0, 100.0),
    (7837, 37.21, -121.90, "ang20190203t190000-A", None, None),
    (9999001, 30.0, -90.0, "GAO20210708t170000p0000-A", 50.0, 5.0),
]


def _workbook(landfills=LANDFILLS, days=DAYS, plumes=PLUMES, rename=None) -> bytes:
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as book:
        for name, rows in ((pf.LANDFILLS, landfills), (pf.DAYS, days), (pf.PLUMES, plumes)):
            df = pd.DataFrame(rows, columns=list(pf.COLUMNS[name]))
            if name == pf.DAYS:
                df["Observation Date"] = pd.to_datetime(df["Observation Date"])
            df.rename(columns=rename or {}).to_excel(book, sheet_name=name, index=False)
    return out.getvalue()


def _sites(points=POINTS) -> gpd.GeoDataFrame:
    df = gpd.GeoDataFrame(
        {"site_id": list(points), "name": list(points)},
        geometry=[Point(p) for p in points.values()],
        crs="EPSG:4326",
    ).to_crs(CRS_M)
    df["geometry"] = df.buffer(300)
    return df.to_crs("EPSG:4326")


def _crosswalk(tmp_path, text=CROSSWALK) -> pd.DataFrame:
    path = tmp_path / pf.CROSSWALK_FILE
    path.write_text(text)
    return pf.read_crosswalk(path)


def _match(tmp_path, body=None, crosswalk=CROSSWALK, sites=None):
    return pf.match(
        pf.read_workbook(body or _workbook()),
        _crosswalk(tmp_path, crosswalk),
        _sites() if sites is None else sites,
        buffer_m=500,
        metric_crs=CRS_M,
    )


# ---- the workbook


def test_the_three_sheets_are_read_and_the_misprinted_number_is_put_right():
    sheets = pf.read_workbook(_workbook())
    assert {k: len(v) for k, v in sheets.items()} == {
        pf.LANDFILLS: 3,
        pf.DAYS: 4,
        pf.PLUMES: 5,
    }
    assert 7837 not in set(sheets[pf.PLUMES]["facility_id"])
    assert sheets[pf.PLUMES]["day"].tolist()[:2] == ["2018-03-04", "2020-05-06"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"rename": {"Number of days landfill was flown": "Flights"}}, "has the columns"),
        ({"rename": {"Instantaneous Emission Rate (kg/h)": "Rate (t/h)"}}, "has the columns"),
        ({"days": DAYS[1:]}, "sheets differ"),
        ({"plumes": [(1006179, 37.4, -121.9, "plume-1", 1.0, 1.0)]}, "holds no date"),
        ({"landfills": [*LANDFILLS, LANDFILLS[0]]}, "listed twice"),
        ({"landfills": [(1006179, 1.0, 1.0, 1, 4, 3), *LANDFILLS[1:]]}, "do not match"),
    ],
)
def test_a_workbook_laid_out_otherwise_is_refused(change, message):
    with pytest.raises(pf.LayoutError, match=message):
        pf.read_workbook(_workbook(**change))


def test_a_page_in_place_of_the_workbook_is_refused():
    with pytest.raises(pf.LayoutError, match="did not return a workbook"):
        pf.read_workbook(b"<html>")


# ---- the match


def test_only_the_registrys_landfills_are_kept(tmp_path):
    landfills, days, plumes = _match(tmp_path)
    assert set(landfills["site_id"]) == set(POINTS)
    assert len(days) == 3 and len(plumes) == 4
    assert "reported_t_co2e" not in landfills


def test_an_average_not_made_from_the_daily_rates_stops_the_step(tmp_path):
    for row, column in (((1006179, 200.0, 30.0, 5000, 4, 2), "rate_kg_hr"),
                        ((1006179, 100.0, 60.0, 5000, 4, 2), "uncertainty_kg_hr")):  # fmt: skip
        with pytest.raises(pf.LayoutError, match=f"{column}: the average is not made"):
            _match(tmp_path, _workbook(landfills=[row, *LANDFILLS[1:]]))
    over = [(1006179, 400.0, 120.0, 5000, 1, 2), *LANDFILLS[1:]]
    with pytest.raises(pf.LayoutError, match="more days with a plume"):
        _match(tmp_path, _workbook(landfills=over))


def test_the_plumes_own_points_check_the_match_both_ways(tmp_path):
    without = "\n".join(CROSSWALK.splitlines()[:2]) + "\n"
    with pytest.raises(ValueError, match=r"leaves out facilities with a plume here: \[1007837\]"):
        _match(tmp_path, crosswalk=without)
    far = _sites({**POINTS, "newby-island": (-121.5, 37.9)})
    with pytest.raises(ValueError, match="matched to newby-island start elsewhere"):
        _match(tmp_path, sites=far)
    with pytest.raises(ValueError, match="not in the site table"):
        _match(tmp_path, sites=_sites({"guadalupe": POINTS["guadalupe"]}))
    with pytest.raises(ValueError, match="does not hold"):
        _match(tmp_path, crosswalk=CROSSWALK.replace("1006179", "1006178"))


def test_a_crosswalk_that_repeats_a_number_is_refused(tmp_path):
    with pytest.raises(ValueError, match="twice"):
        _crosswalk(tmp_path, CROSSWALK.replace("1007837", "1006179"))


def test_the_registry_file_names_known_landfills_and_agrees_with_the_operator_crosswalk():
    ours = pf.read_crosswalk(REGISTRY / pf.CROSSWALK_FILE)
    assert len(ours) == 12 and ours["confirmed"].all()
    assert set(ours["site_id"]) <= set(pd.read_csv(REGISTRY / "sites.csv")["site_id"])
    other = pd.read_csv(REGISTRY / "operator_crosswalk.csv", dtype=str)
    other = other.dropna(subset="ghgrp_facility_id")
    for key, value in (("site_id", "ghgrp_facility_id"), ("ghgrp_facility_id", "site_id")):
        both = ours.merge(other, on=key, suffixes=("", "_operator"))
        assert (both[value] == both[f"{value}_operator"]).all()


# ---- measures


def test_measures_give_days_and_the_average_and_leave_a_missing_rate_out(tmp_path):
    landfills, _, _ = _match(tmp_path)
    rows = pf.measures(landfills, _crosswalk(tmp_path), "pull-1")
    got = {(r.site_id, r.metric_id): r.value for r in rows.itertuples()}
    assert got == {
        ("newby-island", "cusworth_days_flown"): 4,
        ("newby-island", "cusworth_days_with_plume"): 2,
        ("newby-island", "cusworth_rate"): 100,
        ("newby-island", "cusworth_rate_pm"): 30,
        ("guadalupe", "cusworth_days_flown"): 3,
        ("guadalupe", "cusworth_days_with_plume"): 1,
    }
    assert rows.groupby("site_id")["confirmed"].all().to_dict() == {
        "guadalupe": False,
        "newby-island": True,
    }


def test_the_catalogue_describes_the_measures_as_the_step_writes_them():
    measures = config.load_metrics().measures
    assert {m for m, e in measures.items() if e.source == pf.SOURCE} == set(pf.UNITS)
    for metric_id, unit in pf.UNITS.items():
        entry = measures[metric_id]
        assert (entry.unit, entry.kind) == (unit, "context")
        assert check_text(entry.label) == [] and check_text(entry.caveat or "") == []
    assert "not the landfill's total" in measures["cusworth_rate"].caveat


def test_the_rows_are_held_back_while_the_terms_are_not_settled(tmp_path):
    term = load_data_terms().sources[pf.SOURCE]
    assert term.restricted and not term.confirmed and not term.display_only
    assert term.instruments == ()  # the same flights as carbonmapper-history, never new passes
    rows = pf.measures(_match(tmp_path)[0], _crosswalk(tmp_path), "pull-1")
    _write_inputs(tmp_path)
    _write(tmp_path, rows[rows["site_id"] == "newby-island"], name=pf.SOURCE)
    got = _build(tmp_path).tables["site_metrics"]
    assert len(got[got["source"] == pf.SOURCE]) == 4
    assert got.loc[got["source"] == pf.SOURCE, "restricted"].all()


# ---- the steps


def _client(body: bytes) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body)))


def _project(tmp_path):
    base = config.load_project()
    folders = {n: tmp_path / n for n in ("raw", "interim", "registry", "processed", "reports")}
    for folder in folders.values():
        folder.mkdir()
    (folders["registry"] / pf.CROSSWALK_FILE).write_text(CROSSWALK)
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)}), folders


def test_the_step_keeps_the_workbook_and_touches_no_pass(tmp_path, monkeypatch):
    project, folders = _project(tmp_path)
    with pytest.raises(FileNotFoundError, match="mw sites build"):
        pipeline.ingest_published_flights(project)
    _sites().to_parquet(folders["interim"] / "sites.parquet")
    with pytest.raises(FileNotFoundError, match="mw ingest published-flights"):
        pipeline.write_published_flights(project)
    real = pf.pull
    with pytest.raises(pf.LayoutError):
        real(folders["raw"], client=_client(b"<html>"))
    assert list(folders["raw"].iterdir()) == []  # a file that cannot be read leaves nothing

    monkeypatch.setattr(pf, "pull", lambda raw: real(raw, client=_client(_workbook())))
    counts = pipeline.ingest_published_flights(project)
    assert (counts["matched_to_the_registry"], counts["of_these_with_no_rate"]) == (2, 1)
    manifest = json.loads((pf.pulls(folders["raw"])[0] / "manifest.json").read_text())
    assert list(manifest["files"]) == [pf.FILE] and manifest["endpoint"] == pf.URL
    written = {str(p.relative_to(folders["interim"])) for p in folders["interim"].rglob("*.*")}
    assert written == {
        "sites.parquet",
        "published_flights/landfills.parquet",
        "published_flights/days.parquet",
        "published_flights/plumes.parquet",
        "site_metrics/cusworth-2024-flights.parquet",
    }
    assert pipeline.write_published_flights(project) == counts


# ---- the comparison


def _times(days):
    return pd.to_datetime([f"{d} 18:00" for d in days], utc=True)


def _older():
    """The project's own record of the same flights: one plume day fewer, one scene short."""
    passes = pd.DataFrame(
        {
            "site_id": "newby-island",
            "acquired_utc": _times(["2018-03-04", "2020-05-06", "2020-05-08"]),
            "usable": [True, True, False],
        }
    )
    plumes = pd.DataFrame(
        {
            "plume_id": ["ang20180304t180000-A", "GAO20200506t180000p0000-A", "ang20200509t1-A"],
            "acquired_utc": _times(["2018-03-04", "2020-05-06", "2020-05-09"]),
            "origin_lon": [-121.94, -121.95, -121.94],  # the second is another plume
            "origin_lat": 37.46,
            "data_version": ["v1", "jpl", "jpl"],
            "site_id": "newby-island",
            "attribution": ["inside", "nearby", "buffer"],
        }
    )
    return passes, plumes


def test_days_are_compared_by_date_and_both_ways(tmp_path):
    landfills, days, _ = _match(tmp_path)
    got = check.compare_days(landfills, days, *_older()).set_index("site_id").loc["newby-island"]
    assert (got["days_flown"], got["project_days_any_scene"], got["project_days_counted"]) == (
        4,
        3,
        2,
    )
    assert got["plume_days_in_both"] == 1
    assert got["plume_days_only_in_table"] == "2020-05-06"  # ours lies outside the landfill
    assert got["plume_days_only_in_project"] == "2020-05-09"


def test_rates_are_compared_only_for_one_plume_at_one_point(tmp_path):
    _, days, table = _match(tmp_path)
    _, plumes = _older()
    rates = pd.DataFrame({"plume_id": plumes["plume_id"], "q_kg_hr": [200.0, 200.0, 9.0]})
    got = check.compare_plumes(table, plumes, rates, CRS_M)
    assert got["same_point"].tolist() == [True, False]
    assert got["ratio"].iloc[0] == 2.0
    detections = pd.DataFrame(
        {
            "site_id": "newby-island",
            "acquired_utc": _times(["2018-03-04", "2020-05-06"]),
            "q_obs_kg_hr": [150.0, None],
        }
    )
    assert check.compare_daily(days, detections).tolist() == [1.5]


def test_the_fit_is_compared_as_share_times_rate_and_only_where_it_has_an_estimate(tmp_path):
    landfills, _, _ = _match(tmp_path)
    landfills.loc[landfills["site_id"] == "guadalupe", "rate_kg_hr"] = 10.0
    est = pd.DataFrame(
        {
            "site_id": ["newby-island", "guadalupe"],
            "status": ["provisional", "insufficient_data"],
            "f_med": 0.8, "f_lo": 0.6, "f_hi": 0.9,
            "E_t_yr_med": 1752.0, "E_t_yr_lo": 876.0, "E_t_yr_hi": 3504.0,
        }
    )  # fmt: skip
    got = check.compare_fit(landfills, est)
    assert got["site_id"].tolist() == ["newby-island"]
    row = got.iloc[0]
    assert (row["fit_rate_med"], row["fit_rate_lo"]) == (200, 100)  # 8.76 t/yr is 1 kg/hr
    assert row["rate_place"] == "inside the range" and row["table_share"] == 0.5
    assert row["share_place"] == "below the range"


def test_the_comparison_is_printed_and_never_written_under_reports(tmp_path, monkeypatch):
    project, folders = _project(tmp_path)
    interim = folders["interim"]
    with pytest.raises(FileNotFoundError, match="mw ingest published-flights"):
        check.run(project)
    _sites().to_parquet(interim / "sites.parquet")
    real = pf.pull
    monkeypatch.setattr(pf, "pull", lambda raw: real(raw, client=_client(_workbook())))
    pipeline.ingest_published_flights(project)
    with pytest.raises(FileNotFoundError, match="carbonmapper-history --offline"):
        check.run(project)
    passes, plumes = _older()
    older = interim / "carbonmapper_history"
    older.mkdir()
    passes.to_parquet(older / "overpasses.parquet")
    plumes.to_parquet(older / "plumes.parquet")
    passes.iloc[:2].assign(q_obs_kg_hr=[150.0, 450.0]).to_parquet(older / "detections.parquet")
    monkeypatch.setattr(check.hist, "finished_pulls", lambda raw: [])
    monkeypatch.setattr(check.hist, "merged_plumes", lambda pulls: pd.DataFrame())
    monkeypatch.setattr(
        check.hist,
        "plume_rates",
        lambda m: pd.DataFrame({"plume_id": plumes["plume_id"], "q_kg_hr": [200.0, 200.0, 9.0]}),
    )
    run_id = "fit-older"
    publish = project.publish.model_copy(update={"earlier_model_run": run_id})
    project = project.model_copy(update={"publish": publish})
    for name in ("runs", "site_estimates"):
        (folders["processed"] / name).mkdir()
    manifest = folders["processed"] / "runs" / f"{run_id}.json"
    manifest.write_text(json.dumps({"period": "current"}))
    with pytest.raises(ValueError, match="not a fit of the earlier period"):
        check.run(project)
    manifest.write_text(json.dumps({"period": "earlier"}))
    pd.DataFrame(
        {
            "site_id": ["newby-island"],
            "status": ["provisional"],
            "n_usable_overpasses": [9],
            "n_detections": [5],
            "f_med": 0.8, "f_lo": 0.4, "f_hi": 0.9,
            "E_t_yr_med": 1752.0, "E_t_yr_lo": 876.0, "E_t_yr_hi": 3504.0,
        }
    ).to_parquet(folders["processed"] / "site_estimates" / f"{run_id}.parquet")  # fmt: skip
    text = check.run(project)
    assert "version v1: 1 compared, 0 the same to within 2%, middle ratio 2.00" in text
    assert "**newby-island:** average 100 kg/hr in the table; 200 (100 to 400)" in text
    assert (interim / "published_flights" / check.REPORT_FILE).exists()
    assert list(folders["reports"].iterdir()) == []
