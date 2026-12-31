"""Which EMIT scenes become passes: collection version, plume-search cut-off, duplicates (ADR 0057).

``emit_ch4enh_v003.json`` holds two version 003 records from NASA's catalogue, recorded
2026-12-30. The one of 2026-10-11 covers the test site under 3% cloud, so only the cut-off
keeps it from being a usable pass.
"""

import copy
import json
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
import yaml
from shapely.geometry import box

from methanewatch import config, datasets
from methanewatch.coverage.overpasses import from_footprints
from methanewatch.ingest import emit, pipeline
from methanewatch.provenance import PullManifest

FX = Path(__file__).parent / "fixtures"
CUT_OFF = date(2026, 8, 31)
CLEAR = "EMIT_L2B_CH4ENH_003_20261011T214928"
LON, LAT = -121.9, 37.3
BOX = (-123.64, 36.74, -120.05, 38.93)


def recorded(name):
    return json.loads((FX / name).read_text())


def redated(record, day, version, name):
    """A copy of a recorded granule under another day, version and name."""
    r = copy.deepcopy(record)
    u = r["umm"]
    u["GranuleUR"] = name
    u["CollectionReference"]["Version"] = version
    span = u["TemporalExtent"]["RangeDateTime"]
    span.update({k: day + v[10:] for k, v in span.items()})
    return r


def names(records):
    return [r["umm"]["GranuleUR"] for r in records]


def project_on(tmp_path, **ingest):
    base = config.load_project()
    paths = {k: tmp_path / k for k in ("raw", "interim")}
    return base.model_copy(
        update={
            "paths": base.paths.model_copy(update=paths),
            "ingest": base.ingest.model_copy(update=ingest),
        }
    )


def save(raw, short_name, stamp, records):
    man = PullManifest.start(f"emit-{short_name.lower()}", "fixture", {})
    man.pull_id = f"emit-{short_name.lower()}-{stamp}"
    d = raw / "emit" / man.pull_id
    d.mkdir(parents=True)
    (d / "granules.json").write_text(json.dumps(records))
    man.finish(d, [d / "granules.json"], n_records=len(records))


def passes(tmp_path, project):
    site = gpd.GeoDataFrame(
        {"site_id": ["a"]},
        geometry=[box(LON - 0.005, LAT - 0.004, LON + 0.005, LAT + 0.004)],
        crs="EPSG:4326",
    )
    fp = gpd.read_parquet(tmp_path / "interim" / "footprints" / "emit.parquet")
    return from_footprints(
        fp, site, project.coverage, source="cmr-granule", metric_crs=project.crs_metric
    )


# --- The config value --------------------------------------------------------------------


def test_the_cut_off_is_in_config_and_must_be_a_date_inside_the_window():
    assert config.load_project().ingest.emit_plume_search_through == CUT_OFF
    raw = yaml.safe_load((config.CONFIG_DIR / "project.yaml").read_text())
    raw["ingest"]["emit_plume_search_through"] = "2022-01-01"
    with pytest.raises(ValueError, match=r"emit_plume_search_through is before ingest\.start"):
        config.ProjectConfig.model_validate(raw)
    del raw["ingest"]["emit_plume_search_through"]
    with pytest.raises(ValueError, match="emit_plume_search_through"):
        config.ProjectConfig.model_validate(raw)


# --- Which version is asked for which days -----------------------------------------------


@pytest.mark.parametrize(
    ("start", "end", "asked"),
    [
        ("2022-08-01", "2026-08-31", [("002", "2022-08-01")]),
        ("2022-08-01", "2026-12-30", [("002", "2022-08-01"), ("003", "2026-09-01")]),
        ("2026-10-01", "2026-12-30", [("002", "2026-10-01"), ("003", "2026-10-01")]),
    ],
)
def test_version_003_is_asked_only_for_days_after_version_002(
    tmp_path, monkeypatch, start, end, asked
):
    calls = []

    def search(short_name, bbox, first, last, version="002"):
        calls.append((version, first.isoformat()))
        return recorded("emit_ch4enh_v003.json" if version == "003" else "emit_ch4enh.json")

    monkeypatch.setattr(emit, "search_granules", search)
    pull = emit.pull(emit.ENH, BOX, date.fromisoformat(start), date.fromisoformat(end), tmp_path)
    assert calls == asked
    params = json.loads((pull / "manifest.json").read_text())["params"]
    assert params["version"] == "002"
    assert params.get("version_003_start") == (asked[1][1] if len(asked) > 1 else None)
    # One file holds both answers. A scene from before the first day asked for is dropped.
    later = [n for n in names(emit.load_pull(pull)) if "_003_" in n]
    assert (CLEAR in later) == (len(asked) > 1)
    assert len(later) == {"2022-08-01": 2, "2026-10-01": 1}[start] * (len(asked) - 1)


def test_the_plume_product_is_asked_at_version_002_only(tmp_path, monkeypatch):
    calls = []

    def search(short_name, bbox, first, last, version="002"):
        calls.append(version)
        return []

    monkeypatch.setattr(emit, "search_granules", search)
    emit.pull(emit.PLM, BOX, date(2022, 8, 1), date(2026, 12, 30), tmp_path)
    assert calls == ["002"]


def test_an_unexpected_version_stops_the_build():
    clear = recorded("emit_ch4enh_v003.json")[1]
    unknown = redated(clear, "2026-10-11", "004", "x4")
    early = redated(clear, "2026-08-31", "003", "x3")
    for read in (emit.footprints, lambda r: emit.split_scenes(r, CUT_OFF)):
        with pytest.raises(ValueError, match="version 004: x4"):
            read([unknown])
        with pytest.raises(ValueError, match=r"version 003 dated 2026-08-31.*from version 002: x3"):
            read([early])


# --- The cut-off -------------------------------------------------------------------------


def test_scenes_after_the_cut_off_are_held_back_whatever_their_version():
    old, new = recorded("emit_ch4enh.json"), recorded("emit_ch4enh_v003.json")
    last_day = redated(old[0], "2026-08-31", "002", "last-day")
    day_after = redated(old[0], "2026-09-01", "002", "day-after")
    searched, held = emit.split_scenes([*old, last_day, day_after, *new], CUT_OFF)
    assert names(searched) == [*names(old), "last-day"]
    assert names(held) == ["day-after", *names(new)]


def test_a_scene_in_both_versions_is_counted_once_from_version_002():
    clear = recorded("emit_ch4enh_v003.json")[1]
    twin = redated(clear, "2026-10-11", "002", "EMIT_L2B_CH4ENH_002_20261011T214928_2628414_001")
    for order in ([twin, clear], [clear, twin]):
        assert names(emit.split_scenes(order, CUT_OFF)[1]) == names([twin])
        assert names(emit.split_scenes(order, date(2026, 12, 31))[0]) == names([twin])


def test_a_version_003_scene_after_the_cut_off_never_becomes_a_pass(tmp_path):
    raw = tmp_path / "raw"
    old, new = recorded("emit_ch4enh.json"), recorded("emit_ch4enh_v003.json")
    save(raw, emit.PLM, "20261001T000000Z", recorded("emit_ch4plm.json"))
    save(raw, emit.ENH, "20261001T000000Z", old)  # saved before version 003 was read

    project = project_on(tmp_path)
    interim = tmp_path / "interim"
    held_table = interim / "emit_scenes_not_searched.parquet"
    counts = pipeline.write_emit(project, verify=True)
    assert (counts["emit_scenes"], counts["emit_scenes_held_back"]) == (3, 0)
    assert "held_back_because" not in counts
    assert len(gpd.read_parquet(held_table)) == 0
    before = gpd.read_parquet(interim / "footprints" / "emit.parquet")
    passes_before = passes(tmp_path, project)

    save(raw, emit.ENH, "20261230T000000Z", old + new)
    counts = pipeline.write_emit(project, verify=True)
    assert (counts["emit_scenes"], counts["emit_scenes_held_back"]) == (3, 2)
    assert counts["held_back_because"] == "no plume search covers scenes after 2026-08-31"
    held = gpd.read_parquet(held_table)
    assert held["scene_id"].tolist() == names(new)
    # The footprints the pass table is built from are untouched, row for row
    pd.testing.assert_frame_equal(gpd.read_parquet(interim / "footprints" / "emit.parquet"), before)
    pd.testing.assert_frame_equal(passes(tmp_path, project), passes_before)

    # Only the cut-off keeps the clear scene out: with a later one it is a usable pass
    later = project_on(tmp_path, emit_plume_search_through=date(2026, 12, 31))
    assert pipeline.write_emit(later)["emit_scenes_held_back"] == 0
    assert len(gpd.read_parquet(held_table)) == 0  # not left over from the run before
    ov = passes(tmp_path, later)
    new_pass = ov[ov["acquired_utc"] > pd.Timestamp("2026-09-01", tz="UTC")]
    assert new_pass["usable"].tolist() == [True]
    assert list(new_pass["scene_ids"].iloc[0]) == [CLEAR]


def test_the_ingest_step_reports_what_was_held_back(tmp_path, monkeypatch):
    def search(short_name, bbox, first, last, version="002"):
        if short_name == emit.PLM:
            return recorded("emit_ch4plm.json")
        return recorded("emit_ch4enh_v003.json" if version == "003" else "emit_ch4enh.json")

    monkeypatch.setattr(emit, "search_granules", search)
    counts = pipeline.ingest_emit(project_on(tmp_path), BOX, date(2022, 8, 1), date(2026, 12, 30))
    assert counts == {
        "emit_scenes": 3,
        "emit_scenes_held_back": 2,
        "held_back_because": "no plume search covers scenes after 2026-08-31",
        "emit_plume_complexes": 1,
        "emit_complexes_withdrawn": 0,
    }


def test_the_committed_scene_list_leaves_held_back_scenes_out(tmp_path):
    raw = tmp_path / "raw"
    old = recorded("emit_ch4enh.json")
    save(raw, emit.PLM, "20261230T000000Z", recorded("emit_ch4plm.json"))
    save(raw, emit.ENH, "20261230T000000Z", old + recorded("emit_ch4enh_v003.json"))
    counts = datasets.build_emit(raw, tmp_path / "emit")
    assert counts == {"emit_scenes_held_back": 2, "emit_scenes": 3, "emit_plume_complexes": 1}
    scenes = gpd.read_file(tmp_path / "emit" / "scenes.geojson")
    assert sorted(scenes["scene_id"]) == sorted(names(old))
