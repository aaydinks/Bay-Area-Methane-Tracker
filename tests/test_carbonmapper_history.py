"""Carbon Mapper's older aircraft passes as yearly counts (ADR 0035), on made-up rows.

The plumes and scenes below follow the shape of the API's real answers (the plume list's columns
and STAC items), with invented places, days and ids. No rate from the real lists appears here.
"""

import hashlib
import json
from datetime import date

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box, mapping

from methanewatch import config, schemas
from methanewatch.config import load_data_terms, load_project
from methanewatch.coverage import build
from methanewatch.ingest import carbonmapper, carbonmapper_history, pipeline
from methanewatch.scheduled import detections_drift
from tests.test_carbonmapper_co2 import _Response
from tests.test_pipeline import fixture_project
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

UTM = "EPSG:32610"
hist = carbonmapper_history
WIDE = (585000, 4140000, 605000, 4150000)  # covers both landfills of the fixture project
END = date(2022, 7, 31)


def _lonlat(x, y):
    p = gpd.GeoSeries(gpd.points_from_xy([x], [y]), crs=UTM).to_crs("EPSG:4326").iloc[0]
    return p.x, p.y


def _plumes(points, **over):
    """Plume rows in the layout of Carbon Mapper's list: (x, y, when, flight line, sector)."""
    lonlat = [_lonlat(x, y) for x, y, *_ in points]
    rows = pd.DataFrame(
        {
            "plume_id": [f"{line}-{chr(65 + i)}" for i, (*_, line, _s) in enumerate(points)],
            "plume_latitude": [p[1] for p in lonlat],
            "plume_longitude": [p[0] for p in lonlat],
            "datetime": [when for _, _, when, *_ in points],
            "ipcc_sector": [sector for *_, sector in points],
            "gas": "CH4",
            "instrument": "ang",
            "platform": "AVIRIS-NG",
            "provider": "NASA-JPL AVIRIS-NG",
            "emission_version": "jpl",
            "emission_auto": 1.0,  # placeholder: never read, never written onward
            "emission_uncertainty_auto": 1.0,
            "modified": "2025-03-25T00:00:00Z",
        }
    )
    return rows.assign(**over)


def _scene(scene_id, when, bounds, platform="ang"):
    geom = gpd.GeoSeries([box(*bounds)], crs=UTM).to_crs("EPSG:4326").iloc[0]
    return {
        "type": "Feature",
        "id": scene_id,
        "geometry": mapping(geom),
        "properties": {"datetime": when, "platform": platform, "version": "v1", "gsd": 3.0},
    }


WASTE = "Solid Waste (6A)"


def _project(tmp_path):
    project, _reg, interim, _days = fixture_project(tmp_path)
    paths = project.paths.model_copy(update={"raw": tmp_path / "raw"})
    return project.model_copy(update={"paths": paths}), interim


def _fake_api(monkeypatch, plumes, scenes_by_collection, calls):
    """The plume list, the collection list with time spans, and one page per collection."""

    def get(client, path, params):
        calls.append((path, list(params)))
        if path == "/catalog/plume-csv":
            return _Response(text=plumes.to_csv(index=False))
        if path == "/stac/collections":
            spans = {c: "2016-09-10T18:57:02Z" for c in scenes_by_collection}
            spans |= {"l2b-ch4-mfa-v3e": "2022-08-10T03:41:03Z", "l2c-ch4-jpl": "2017-08-11T00:00Z"}
            return _Response(
                payload={
                    "collections": [
                        {"id": c, "extent": {"temporal": {"interval": [[s, None]]}}}
                        for c, s in spans.items()
                    ]
                }
            )
        items = scenes_by_collection[dict(params)["collections"]]
        return _Response(payload={"features": items, "numberMatched": len(items)})

    monkeypatch.setattr(carbonmapper, "_get", get)


def _pull(tmp_path, monkeypatch, plumes, scenes=None, calls=None):
    scenes = (
        scenes
        if scenes is not None
        else {
            "l2b-ch4-mf-v1": [
                _scene("ang20170618t182621", "2017-06-18T18:26:21Z", WIDE),
                _scene("gao20200901t190000", "2020-09-01T19:00:00Z", WIDE, platform="gao"),
            ],
            "l2b-ch4-mf-v3": [],
        }
    )
    _fake_api(monkeypatch, plumes, scenes, calls if calls is not None else [])
    return hist.pull((-122.0, 37.0, -121.0, 38.0), date(2014, 1, 1), END, tmp_path / "raw")


def _some_plumes():
    return _plumes(
        [
            (590500, 4146500, "2017-06-18T18:26:21Z", "ang20170618t182621", WASTE),  # in a
            (590600, 4146500, "2017-06-18T18:26:21Z", "ang20170618t182621", WASTE),  # a again
            (600500, 4146500, "2018-09-20T18:37:22Z", "ang20180920t183722", WASTE),  # b, no scene
            (601300, 4146100, "2017-06-18T18:26:21Z", "ang20170618t182621", WASTE),  # b/compost
            (590500, 4146700, "2017-06-18T18:26:21Z", "ang20170618t182621", "Wastewater (6B)"),
        ]
    )


def test_the_pull_keeps_to_its_own_folder_and_its_window(tmp_path, monkeypatch):
    calls = []
    pull_dir = _pull(tmp_path, monkeypatch, _some_plumes(), calls=calls)

    assert pull_dir.parent == tmp_path / "raw" / "carbonmapper-history"
    plume_call = dict(next(p for path, p in calls if path == "/catalog/plume-csv"))
    assert plume_call["plume_gas"] == "CH4"
    assert plume_call["datetime"] == "2014-01-01T00:00:00Z/2022-07-31T23:59:59Z"
    # scene-level methane collections only, and none whose span starts after the window
    searched = sorted(dict(p)["collections"] for path, p in calls if path == "/stac/search")
    assert searched == ["l2b-ch4-mf-v1", "l2b-ch4-mf-v3"]

    manifest = json.loads((pull_dir / "manifest.json").read_text())
    assert manifest["source"] == "carbonmapper-history"
    assert manifest["params"]["scene_collections"] == searched
    assert manifest["params"]["end"] == "2022-07-31"
    assert sorted(manifest["files"]) == [
        "plumes_ch4.csv",
        "scenes_l2b-ch4-mf-v1.json",
        "scenes_l2b-ch4-mf-v3.json",
    ]
    assert hist.finished_pulls(tmp_path / "raw") == [pull_dir]
    # the methane steps and the committed datasets look in raw/carbonmapper only
    assert carbonmapper.finished_pulls(tmp_path / "raw") == []
    with pytest.raises(FileNotFoundError):
        carbonmapper.latest_pull(tmp_path / "raw")


def test_anything_inside_the_model_window_stops_the_pull_and_leaves_nothing(tmp_path, monkeypatch):
    late = _plumes([(590500, 4146500, "2022-08-10T18:00:00Z", "ang20220810t180000", WASTE)])
    with pytest.raises(ValueError, match="model's window"):
        _pull(tmp_path, monkeypatch, late)
    scenes = {"l2b-ch4-mf-v1": [_scene("x", "2022-08-02T19:00:00Z", WIDE)]}
    with pytest.raises(ValueError, match="model's window"):
        _pull(tmp_path, monkeypatch, _some_plumes(), scenes=scenes)
    assert not (tmp_path / "raw" / "carbonmapper-history").exists()


def test_the_step_refuses_an_end_inside_the_model_window(tmp_path):
    project, _ = _project(tmp_path)
    assert hist.window_end(project.ingest.start) == date(2022, 7, 31)
    with pytest.raises(ValueError, match="model's window"):
        pipeline.ingest_carbonmapper_history(
            project, (-122.0, 37.0, -121.0, 38.0), date(2016, 1, 1), project.ingest.start
        )


def test_the_plume_table_keeps_no_rate_and_names_instruments_as_carbon_mapper_does():
    raw = _some_plumes().assign(pull_id="p")
    raw.loc[0, "instrument"] = "GAO"
    table = hist.plume_table(raw)
    assert not {c for c in table.columns if "emission" in c or "wind" in c}
    assert set(table["platform"]) == {"AVIRIS-NG", "Global Airborne Observatory"}
    assert table["flight_line"].iloc[0] == "ang20170618t182621"
    # never the model's instrument keys
    assert not set(table.columns) & {"instrument", "q_kg_hr"}
    with pytest.raises(ValueError, match="does not know"):
        hist.plume_table(raw.assign(instrument="tan"))


def test_a_zero_is_written_only_for_a_year_flown_over():
    days = pd.to_datetime(["2017-06-18", "2017-06-20", "2020-09-01"], utc=True)
    passes = pd.DataFrame({"site_id": ["a", "a", "b"], "day": days, "year": days.year})
    found_days = pd.to_datetime(["2017-06-18", "2018-09-20"], utc=True)
    found = pd.DataFrame({"site_id": ["a", "b"], "day": found_days, "year": found_days.year})
    rows = hist.yearly_counts(passes, found, "carbonmapper-history-test")
    schemas.site_metrics.validate(rows)
    got = {(r.site_id, r.period, r.metric_id): r.value for r in rows.itertuples()}
    assert got == {
        ("a", "2017", "cm_history_passes"): 2.0,
        ("a", "2017", "cm_history_plume_days"): 1.0,
        ("b", "2020", "cm_history_passes"): 1.0,
        ("b", "2020", "cm_history_plume_days"): 0.0,  # flown over, no plume listed
        # a plume day with no counted pass keeps its count, with no pass count beside it
        ("b", "2018", "cm_history_plume_days"): 1.0,
    }
    assert (rows["source"] == "carbonmapper-history").all() and (rows["kind"] == "observed").all()


def _digests(interim):
    """Every table the model, the hold-out and repair tests and the scheduled run read."""
    files = sorted((interim / "footprints").glob("*.parquet"))
    files += sorted((interim / "plumes").glob("*.parquet"))
    files += [
        interim / n
        for n in (
            "overpasses.parquet",
            "detections.parquet",
            "plumes_attributed.parquet",
            "unmatched_plumes.parquet",
        )
    ]
    return {
        f.relative_to(interim).as_posix(): hashlib.sha256(f.read_bytes()).digest() for f in files
    }


def _methane_pull(raw):
    """A finished methane pull: one plume inside landfill a and one scene over both."""
    pull_dir = raw / "carbonmapper" / "carbonmapper-20260101T000000Z"
    pull_dir.mkdir(parents=True)
    lon, lat = _lonlat(590500, 4146500)
    pd.DataFrame(
        {
            "plume_id": ["tan20250301t190000-A"],
            "datetime": ["2025-03-01T19:00:00Z"],
            "instrument": ["tan"],
            "platform": ["Tanager"],
            "plume_longitude": [lon],
            "plume_latitude": [lat],
            "emission_auto": [450.0],
            "emission_uncertainty_auto": [120.0],
            "emission_version": ["v3e"],
            "ipcc_sector": [WASTE],
            "gas": ["CH4"],
            "modified": ["2026-01-01T00:00:00Z"],
        }
    ).to_csv(pull_dir / "plumes_all-sectors.csv", index=False)
    (pull_dir / "scenes_l2b-ch4-mfa-v3e.json").write_text(
        json.dumps([_scene("m1", "2025-03-01T19:00:00Z", WIDE, platform="tan")])
    )
    (pull_dir / "manifest.json").write_text("{}")


def test_the_older_passes_change_nothing_the_model_or_the_scheduled_run_reads(
    tmp_path, monkeypatch
):
    project, interim = _project(tmp_path)
    _methane_pull(tmp_path / "raw")
    before_counts = pipeline.write_carbonmapper(project)
    build.build(project)
    before = _digests(interim)
    detections_before = pd.read_parquet(interim / "detections.parquet")
    assert len(before) == 7  # emit and carbonmapper footprints, one plume table, four outputs
    listed = {p.relative_to(interim).as_posix() for p in interim.rglob("*.parquet")}

    _pull(tmp_path, monkeypatch, _some_plumes())
    pipeline.write_carbonmapper_history(project)
    # rerun the methane steps, as the scheduled run's refresh would
    assert pipeline.write_carbonmapper(project) == before_counts
    build.build(project)

    assert _digests(interim) == before
    now = pd.read_parquet(interim / "detections.parquet")
    assert detections_drift(detections_before, now, sorted(set(now["instrument"]))) == {}
    assert set(now["instrument"]) == {"emit", "tanager1"}  # nothing from the older aircraft
    assert carbonmapper.latest_pull(tmp_path / "raw").name == "carbonmapper-20260101T000000Z"
    added = sorted(
        p.relative_to(interim).as_posix()
        for p in interim.rglob("*.parquet")
        if p.relative_to(interim).as_posix() not in listed
    )
    assert added == [
        "carbonmapper_history/detections.parquet",
        "carbonmapper_history/overpasses.parquet",
        "carbonmapper_history/plumes.parquet",
        "carbonmapper_history/scenes.parquet",
        "site_metrics/carbonmapper-history.parquet",
    ]


def test_counts_follow_the_methane_attribution_rule(tmp_path, monkeypatch):
    project, interim = _project(tmp_path)
    _pull(tmp_path, monkeypatch, _some_plumes())
    counts = pipeline.write_carbonmapper_history(project)

    # two plumes in a on one day; the plume beside b and the compost heap, and the plume tagged
    # wastewater, are ambiguous and never counted; b's 2018 plume has no listed flight line
    assert counts["plumes"] == 5 and counts["plumes_assigned"] == 3
    assert counts["plumes_ambiguous"] == 2
    assert counts["ambiguous_by_sector"] == {WASTE: 1, "Wastewater (6B)": 1}
    assert counts["plumes_whose_flight_line_is_not_listed"] == 1
    assert counts["sites_with_a_pass"] == 2 and counts["site_days_flown"] == 4
    assert counts["plume_days"] == 2 and counts["plume_days_without_a_counted_pass"] == 1
    assert counts["scenes_by_instrument"] == {"AVIRIS-NG": 1, "Global Airborne Observatory": 1}
    assert (counts["first_day"], counts["last_day"]) == ("2017-06-18", "2020-09-01")

    rows = pd.read_parquet(interim / "site_metrics" / "carbonmapper-history.parquet")
    got = {(r.site_id, r.period, r.metric_id): r.value for r in rows.itertuples()}
    assert got == {
        ("a", "2017", "cm_history_passes"): 1.0,
        ("a", "2017", "cm_history_plume_days"): 1.0,
        ("a", "2020", "cm_history_passes"): 1.0,
        ("a", "2020", "cm_history_plume_days"): 0.0,
        ("b", "2017", "cm_history_passes"): 1.0,
        ("b", "2017", "cm_history_plume_days"): 0.0,
        ("b", "2020", "cm_history_passes"): 1.0,
        ("b", "2020", "cm_history_plume_days"): 0.0,
        ("b", "2018", "cm_history_plume_days"): 1.0,
    }
    kept = pd.read_parquet(interim / "carbonmapper_history" / "plumes.parquet")
    assert not {c for c in kept.columns if "emission" in c or c.startswith("q_")}


def test_counting_needs_a_pull_and_a_site_table(tmp_path, monkeypatch):
    base = load_project()
    paths = base.paths.model_copy(update={"raw": tmp_path / "raw", "interim": tmp_path / "i"})
    project = base.model_copy(update={"paths": paths})
    with pytest.raises(FileNotFoundError, match="mw ingest carbonmapper-history"):
        pipeline.write_carbonmapper_history(project)
    _pull(tmp_path, monkeypatch, _some_plumes())
    with pytest.raises(FileNotFoundError, match="mw sites build"):
        pipeline.write_carbonmapper_history(project)


def test_the_catalogue_describes_the_counts_as_the_step_writes_them():
    measures = config.load_metrics().measures
    for metric_id in (hist.PASSES, hist.PLUME_DAYS):
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == (hist.UNIT, "observed", hist.SOURCE)
    project = load_project()
    # the rules the page states are the rules the count uses
    share = round(project.coverage.min_coverage_frac * 100)
    assert f"at least {share}% of the landfill's outline" in measures[hist.PASSES].caveat
    assert f"within {project.attribution.buffer_m:g} m" in measures[hist.PLUME_DAYS].caveat
    assert "not part of it" in measures[hist.PASSES].caveat
    for name in hist.PLATFORMS.values():
        assert name in measures[hist.PASSES].caveat


def test_the_older_passes_are_held_back_until_their_terms_are_settled():
    terms = load_data_terms()
    term = terms.sources[hist.SOURCE]
    assert term.restricted and not term.display_only
    assert term.instruments == ()  # no instrument of the methane model belongs to this source
    for code in hist.PLATFORMS:
        assert terms.source_for_instrument(code) is None


def test_published_counts_are_restricted_and_never_display_only(tmp_path):
    days = pd.to_datetime(["2017-06-18"], utc=True)
    rows = hist.yearly_counts(
        pd.DataFrame({"site_id": ["newby-island"], "day": days, "year": days.year}),
        pd.DataFrame(columns=["site_id", "day", "year"]),
        "carbonmapper-history-test",
    )
    _write_inputs(tmp_path)
    _write(tmp_path, rows, name="carbonmapper-history")
    got = _build(tmp_path).tables["site_metrics"]
    assert len(got) == 2
    assert got["restricted"].all() and not got["display_only"].any()
    assert got.set_index("metric_id")["value"].to_dict() == {
        "cm_history_passes": 1.0,
        "cm_history_plume_days": 0.0,
    }
