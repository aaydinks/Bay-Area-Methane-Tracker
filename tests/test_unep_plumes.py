"""UNEP's plume list (decision record 0059), on made-up rows in the layout of the real file.

``fixtures/unep/plumes.csv`` has invented plumes around the two landfills of the fixture project:
a (rows 1 to 8 and 10), the margin b shares with a compost heap (row 9) and a place far away
(row 11). No row, rate or place comes from UNEP's list.
"""

import io
import json
import re
import zipfile
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd
import pytest
from shapely.geometry import box

from methanewatch import config, schemas
from methanewatch.config import load_data_terms, load_instruments, load_project
from methanewatch.coverage import build
from methanewatch.ingest import pipeline
from methanewatch.ingest import unep_plumes as unep
from methanewatch.publish import validation
from methanewatch.report import lint
from methanewatch.validate import unep_plumes as check
from tests.test_carbonmapper_history import _digests, _lonlat
from tests.test_pipeline import fixture_project
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

UTM = "EPSG:32610"
FIXTURE = Path(__file__).parent / "fixtures" / "unep" / "plumes.csv"
LICENCE = b"Attribution-NonCommercial-ShareAlike 4.0 International\n\nmade-up rest\n"
WIDE = (585000, 4140000, 605000, 4150000)


def _zip(**extra):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(unep.PLUME_FILE, FIXTURE.read_bytes())
        zf.writestr(unep.LICENCE_FILE, LICENCE)
        for name, data in extra.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _pull(tmp_path, monkeypatch, blob=None):
    blob = _zip() if blob is None else blob

    def answer(request):
        assert str(request.url) == unep.URL
        return httpx.Response(
            200, content=blob, headers={"ETag": "made-up", "Last-Modified": "a day"}
        )

    real = httpx.Client
    monkeypatch.setattr(
        unep.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(answer), **kw)
    )
    return unep.pull(tmp_path / "raw")


def _cm_plume(plume_id, when, rate, x=590500, y=4146500, sector="Solid Waste (6A)"):
    lon, lat = _lonlat(x, y)
    return {
        "plume_id": plume_id,
        "source": "carbonmapper",
        "instrument": "emit",
        "acquired_utc": pd.Timestamp(when),
        "origin_lon": lon,
        "origin_lat": lat,
        "q_kg_hr": rate,
        "q_sigma_kg_hr": None if rate is None else rate / 4,
        "data_version": "v",
        "ipcc_sector": sector,
    }


def _outline(column, name, when, bounds=WIDE):
    return gpd.GeoDataFrame(
        {column: [name], "acquired_utc": [pd.Timestamp(when)]},
        geometry=gpd.GeoSeries([box(*bounds)], crs=UTM).to_crs("EPSG:4326"),
    )


def _project(tmp_path):
    """The fixture project with NASA-style scene names, two Carbon Mapper plumes on EMIT (one
    with no rate), one NASA outline and one held-back scene."""
    project, _reg, interim, _days = fixture_project(tmp_path)
    paths = project.paths.model_copy(update={"raw": tmp_path / "raw"})
    project = project.model_copy(update={"paths": paths})
    path = interim / "footprints" / "emit.parquet"
    scenes = gpd.read_parquet(path)
    names = scenes["acquired_utc"].dt.strftime("EMIT_L2B_CH4ENH_002_%Y%m%dT%H%M%S_0000000_001")
    scenes.assign(scene_id=names).to_parquet(path)
    plumes = pd.DataFrame(
        [
            _cm_plume("cm-1", "2025-01-05T18:00Z", 600.0),
            _cm_plume("cm-2", "2025-01-19T18:00Z", None),
        ]
    ).astype({"q_kg_hr": float, "q_sigma_kg_hr": float})
    plumes.to_parquet(interim / "plumes" / "carbonmapper.parquet")
    _outline("plume_id", "nasa-1", "2025-02-02T18:00Z").to_parquet(
        interim / "emit_plume_outlines.parquet"
    )
    _outline("scene_id", "EMIT_L2B_CH4ENH_003_20260926T203921", "2026-09-26T20:39:21Z").to_parquet(
        interim / "emit_scenes_not_searched.parquet"
    )
    build.build(project)
    return project, interim


def test_the_pull_takes_only_the_expected_files_out_of_the_zip(tmp_path, monkeypatch):
    blob = _zip(**{"../outside.txt": b"no", "json.py": b"no"})
    pull_dir = _pull(tmp_path, monkeypatch, blob)
    assert pull_dir.parent == tmp_path / "raw" / "unep-plumes"
    found = {p.relative_to(tmp_path / "raw").as_posix() for p in (tmp_path / "raw").rglob("*.*")}
    assert not [f for f in found if "outside" in f or "json.py" in f]
    manifest = json.loads((pull_dir / "manifest.json").read_text())
    assert sorted(manifest["files"]) == [
        f"contents/{unep.LICENCE_FILE}",
        f"contents/{unep.PLUME_FILE}",
        unep.ZIP_FILE,
    ]
    assert manifest["params"] == {
        "etag": "made-up",
        "last_modified": "a day",
        "licence_in_zip": "Attribution-NonCommercial-ShareAlike 4.0 International",
    }
    assert manifest["n_records"] == 11
    assert unep.finished_pulls(tmp_path / "raw") == [pull_dir]


def test_a_zip_that_changed_leaves_nothing_behind(tmp_path, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("other.csv", b"x")
    with pytest.raises(ValueError, match="no longer holds"):
        _pull(tmp_path, monkeypatch, buf.getvalue())
    assert not (tmp_path / "raw").exists()


def test_an_unknown_satellite_or_a_missing_column_stops_the_read(tmp_path):
    raw = pd.read_csv(FIXTURE)
    changed = tmp_path / "changed.csv"
    raw.assign(satellite="NewSat - X").to_csv(changed, index=False)
    with pytest.raises(ValueError, match="NewSat"):
        unep.read_table(changed)
    raw.drop(columns="detection_institution").to_csv(changed, index=False)
    with pytest.raises(ValueError, match="detection_institution"):
        unep.read_table(changed)
    assert not set(unep.KEPT) & set(unep.TOO_COARSE)


def test_plumes_follow_the_projects_attribution_rule(tmp_path, monkeypatch):
    project, interim = _project(tmp_path)
    _pull(tmp_path, monkeypatch)
    counts = pipeline.write_unep_plumes(project)
    placed = pd.read_parquet(interim / "unep_plumes" / "plumes.parquet").set_index("plume_id")

    # the far one is outside the box and the TROPOMI one is too coarse
    assert sorted(placed.index) == [f"made-up-{i:02d}" for i in range(1, 10)]
    assert counts["left_out_as_too_coarse"] == {"Sentinel-5P/TROPOMI - ESA": 1}
    # UNEP's word for landfills is "Waste": it is not read as another sector
    assert placed.loc["made-up-01", ["site_id", "attribution"]].tolist() == ["a", "inside"]
    # an oil and gas plume on the landfill, and one beside b and the compost heap, are ambiguous
    assert placed.loc["made-up-08", "attribution"] == "ambiguous"
    assert placed.loc["made-up-09", "attribution"] == "ambiguous"
    assert counts["at_a_landfill_ambiguous"] == 2
    # the platforms are never keys of the model's instruments
    assert not set(placed["platform"]) & set(load_instruments().instruments)
    # the plume credited to Carbon Mapper is placed but not counted
    assert placed.loc["made-up-07", "attribution"] == "inside"
    assert counts["at_a_landfill"] == 6 and counts["landfill_days"] == 5


def test_the_counts_are_of_days_and_never_say_zero_for_a_day_nobody_may_have_looked(
    tmp_path, monkeypatch
):
    project, interim = _project(tmp_path)
    _pull(tmp_path, monkeypatch)
    pipeline.write_unep_plumes(project)
    rows = pd.read_parquet(interim / "site_metrics" / "unep-plumes.parquet")
    schemas.site_metrics.validate(rows)
    got = {(r.site_id, r.period, r.metric_id): r.value for r in rows.itertuples()}
    assert got == {
        ("a", "2024", "unep_plume_days"): 1.0,
        ("a", "2024", "unep_plume_days_enmap"): 1.0,  # and no EMIT row: not a 0
        ("a", "2024", "unep_plume_days_not_in_cm"): 1.0,
        # two plumes on one day are one day
        ("a", "2025", "unep_plume_days"): 3.0,
        ("a", "2025", "unep_plume_days_emit"): 3.0,
        # Carbon Mapper lists one on two of the three, one of them with no rate
        ("a", "2025", "unep_plume_days_not_in_cm"): 1.0,
        ("a", "2026", "unep_plume_days"): 1.0,
        ("a", "2026", "unep_plume_days_emit"): 1.0,
        ("a", "2026", "unep_plume_days_not_in_cm"): 1.0,
    }
    assert (rows["kind"] == "observed").all() and not [c for c in rows if "rate" in c]


def test_the_only_zero_is_a_year_whose_days_carbon_mapper_lists_too():
    day = pd.Timestamp("2025-01-05", tz="UTC")
    days = pd.DataFrame({"site_id": ["a"], "day": [day], "platform": ["EMIT"]})
    rows = unep.yearly_counts(days, days[["site_id", "day"]], "p").set_index("metric_id")["value"]
    assert rows.to_dict() == {
        "unep_plume_days": 1.0,
        "unep_plume_days_emit": 1.0,
        "unep_plume_days_not_in_cm": 0.0,
    }
    none = unep.yearly_counts(days.iloc[:0], days[["site_id", "day"]], "p")
    assert none.empty


def test_the_list_changes_nothing_the_model_or_the_scheduled_run_reads(tmp_path, monkeypatch):
    project, interim = _project(tmp_path)
    before = _digests(interim)
    listed = {p.relative_to(interim).as_posix() for p in interim.rglob("*") if p.is_file()}
    _pull(tmp_path, monkeypatch)
    pipeline.write_unep_plumes(project)
    check.run(project, tmp_path / "reports" / "validation")
    build.build(project)
    assert _digests(interim) == before
    now = {p.relative_to(interim).as_posix() for p in interim.rglob("*") if p.is_file()}
    assert sorted(now - listed) == [
        "site_metrics/unep-plumes.parquet",
        "unep_plumes/cross_check.csv",
        "unep_plumes/plumes.parquet",
    ]


def _add_sentinel2_pass(interim):
    """A usable Sentinel-2 pass over a on 2025-02-02, which no plume search has covered."""
    for name, extra in (
        ("overpasses", {"scene_ids": ["s2"]}),
        ("detections", {"detected": False}),
    ):
        path = interim / f"{name}.parquet"
        table = pd.read_parquet(path)
        on_day = table["acquired_utc"].dt.strftime("%Y-%m-%d") == "2025-02-02"
        row = table[(table["site_id"] == "a") & on_day].iloc[[0]].copy()
        row["instrument"], row["overpass_id"] = "sentinel2", "a:sentinel2:2025-02-02"
        for key, value in extra.items():
            row[key] = [value]
        pd.concat([table, row], ignore_index=True).to_parquet(path)


def test_each_day_is_set_beside_what_the_project_holds(tmp_path, monkeypatch):
    project, interim = _project(tmp_path)
    _add_sentinel2_pass(interim)
    _pull(tmp_path, monkeypatch)
    pipeline.write_unep_plumes(project)
    path = check.run(project, tmp_path / "reports" / "validation")
    rows = pd.read_csv(interim / "unep_plumes" / "cross_check.csv").set_index("day")

    assert rows["outcome"].to_dict() == {
        "2024-06-11": check.NO_INSTRUMENT,
        "2025-01-05": check.RECORDED,
        "2025-01-19": check.RECORDED,  # Carbon Mapper's plume that day has no rate (0064)
        "2025-02-02": check.NO_PLUME,
        "2026-09-26": check.HELD_BACK,
    }
    assert rows["carbon_mapper_no_rate"].to_dict()["2025-01-19"]
    assert rows["carbon_mapper"].sum() == 2 and rows["nasa_outline"].sum() == 1
    # matched on the start time, also where UNEP joins two scene names
    assert (rows["same_scene"].dropna().astype(str) == "True").all()
    # a Sentinel-2 pass nobody searched is not a pass with no plume (decision record 0016)
    assert rows["other_passes_with_no_plume"].isna().all()

    summary = json.loads(re.search(r"```json\n(.*)\n```", path.read_text(), re.S)[1])["summary"]
    missed = summary["possible_missed"]
    assert missed["days"] == 1 and missed["by_pass_instrument"] == {"emit": 1}
    assert (missed["carbon_mapper"], missed["nasa_only"], missed["neither"]) == (0, 1, 0)
    assert missed["credited_to_nasa_by_unep"] == 0 and missed["carbon_mapper_with_no_rate"] == 0
    assert "gives no rate" not in path.read_text()
    assert summary["held_back"]["days"] == 1
    # the fixture has ten passes over each of two landfills; two have a plume
    assert summary["project_emit"]["usable_passes"] == 20
    assert summary["project_emit"]["of_these_in_unep"] == 2


def test_another_scene_on_the_same_day_is_told_apart(tmp_path, monkeypatch):
    project, _ = _project(tmp_path)
    _pull(tmp_path, monkeypatch)
    pipeline.write_unep_plumes(project)
    days, tables = check.load(project)
    days["scenes"] = [["20250105T210000"]] * len(days)
    rows = check.cross_check(days, tables, buffer_m=500, metric_crs=UTM)
    got = rows.set_index(rows["day"].astype(str))
    assert not got.loc["2025-01-05", "same_scene"]
    assert got.loc["2026-09-26", "outcome"] == check.NO_PASS  # not the held-back scene


def test_the_report_names_no_landfill_and_no_single_value(tmp_path, monkeypatch):
    project, _ = _project(tmp_path)
    _pull(tmp_path, monkeypatch)
    pipeline.write_unep_plumes(project)
    path = check.run(project, tmp_path / "reports" / "validation")
    text = path.read_text()
    assert path.parent.name == "unep-plumes"
    for word in ("made-up-", "2025-01-05", "2025-01-19", "2,000 kg", "cm-1"):
        assert word not in text
    assert lint.check_text(text) == []
    # and the website never lists it, while the terms are unconfirmed
    assert validation.validation_rows(tmp_path / "reports") == []


def test_counting_needs_a_pull_a_site_table_and_the_plume_table(tmp_path, monkeypatch):
    base = load_project()
    paths = base.paths.model_copy(update={"raw": tmp_path / "raw", "interim": tmp_path / "i"})
    project = base.model_copy(update={"paths": paths})
    with pytest.raises(FileNotFoundError, match="mw ingest unep-plumes"):
        pipeline.write_unep_plumes(project)
    with pytest.raises(FileNotFoundError, match="mw ingest unep-plumes"):
        check.run(project, tmp_path / "reports")
    _pull(tmp_path, monkeypatch)
    with pytest.raises(FileNotFoundError, match="mw sites build"):
        pipeline.write_unep_plumes(project)
    ready, interim = _project(tmp_path)
    (interim / "plumes_attributed.parquet").unlink()
    with pytest.raises(FileNotFoundError, match="mw coverage build"):
        pipeline.write_unep_plumes(ready)


def test_the_catalogue_describes_the_counts_as_the_step_writes_them():
    measures = config.load_metrics().measures
    ids = [unep.DAYS, *unep.DAYS_BY_PLATFORM.values(), unep.DAYS_NEW]
    assert [m for m, e in measures.items() if e.source == unep.SOURCE] == ids
    for metric_id in ids:
        assert (measures[metric_id].unit, measures[metric_id].kind) == (unep.UNIT, "observed")
    margin = load_project().attribution.buffer_m
    assert f"within {margin:g} m" in measures[unep.DAYS].caveat
    for platform, metric_id in unep.DAYS_BY_PLATFORM.items():
        assert platform in measures[metric_id].label


def test_the_website_never_says_an_unlisted_year_was_not_searched():
    web = Path(__file__).resolve().parents[1] / "web" / "src" / "config.ts"
    block = re.search(r"export const DETECTIONS_ONLY.*?\n\};", web.read_text(), re.S)
    assert block and f"'{unep.SOURCE}'" in block.group(0)


def test_the_counts_are_held_back_until_the_terms_are_settled(tmp_path):
    term = load_data_terms().sources[unep.SOURCE]
    assert term.restricted and not term.display_only and term.instruments == ()
    day = pd.Timestamp("2025-01-05", tz="UTC")
    days = pd.DataFrame({"site_id": ["newby-island"], "day": [day], "platform": ["EMIT"]})
    _write_inputs(tmp_path)
    _write(tmp_path, unep.yearly_counts(days, days.iloc[:0, :2], "p"), name="unep-plumes")
    got = _build(tmp_path).tables["site_metrics"]
    assert len(got) == 3
    assert got["restricted"].all() and not got["display_only"].any()


def test_the_fixture_is_made_up():
    raw = pd.read_csv(FIXTURE)
    assert raw["id_plume"].str.startswith("made-up-").all() and (raw["country"] == "Made-up").all()
