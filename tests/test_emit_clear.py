"""The clear share over each landfill on EMIT passes (ADR 0062). Synthetic rasters, no network."""

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
import requests
from shapely.geometry import box
from tenacity import wait_none

from methanewatch import offline
from methanewatch.config import load_project
from methanewatch.coverage import build as coverage
from methanewatch.coverage.overpasses import apply_emit_clear
from methanewatch.ingest import emit_clear as ec
from methanewatch.provenance import PullChanged, PullManifest

LON, LAT = -121.94, 37.46
PX = 0.0005422  # an EMIT pixel in degrees
NODATA = -9999.0
OUTLINE = box(LON - 0.006, LAT - 0.005, LON + 0.006, LAT + 0.005)
# Two scenes of one day, then one scene each on two other days
ONE, TWO, THREE, FOUR = (
    f"EMIT_L2B_CH4ENH_002_{t}_1_001"
    for t in ("20250105T180000", "20250105T180012", "20250110T180000", "20250115T180000")
)


@pytest.fixture
def project(tmp_path):
    base = load_project()
    interim = tmp_path / "interim"
    (interim / "footprints").mkdir(parents=True)
    paths = base.paths.model_copy(
        update={"raw": tmp_path / "raw", "interim": interim, "datasets": tmp_path / "datasets"}
    )
    gpd.GeoDataFrame({"site_id": ["a"]}, geometry=[OUTLINE], crs="EPSG:4326").to_parquet(
        interim / "sites.parquet"
    )
    gpd.GeoDataFrame(
        {
            "scene_id": [ONE, TWO, THREE, FOUR],
            "instrument": "emit",
            "acquired_utc": pd.to_datetime(
                [s.split("_")[4] for s in (ONE, TWO, THREE, FOUR)], format="%Y%m%dT%H%M%S", utc=True
            ),
            "valid_frac": [0.2, 0.2, 0.4, 0.9],
        },
        geometry=[box(LON - 0.3, LAT - 0.3, LON + 0.3, LAT + 0.3)] * 4,
        crs="EPSG:4326",
    ).to_parquet(interim / "footprints" / "emit.parquet")
    save_scene_list(tmp_path / "raw")
    return base.model_copy(update={"paths": paths})


def save_scene_list(raw):
    d = raw / "emit" / "emit-emitl2bch4enh-20261001T000000Z"
    d.mkdir(parents=True)
    records = [
        {"umm": {"GranuleUR": s, "RelatedUrls": [
            {"Type": "GET DATA", "URL": f"https://example.invalid/{s}.tif"}]}}
        for s in (ONE, TWO, THREE, FOUR)
    ]  # fmt: skip
    (d / "granules.json").write_text(json.dumps(records))
    man = PullManifest(d.name, "emit", "fixture", {}, started_at="2026-10-01T00:00:00+00:00")
    man.finish(d, [d / "granules.json"], 4)


def raster(path, clear, half=60):
    """A scene file around the landfill; ``clear`` is "all", "none", "west" or "east"."""
    data = np.full((2 * half, 2 * half), 12.0, "float32")
    if clear == "none":
        data[:] = NODATA
    elif clear == "west":
        data[:, half:] = NODATA
    elif clear == "east":
        data[:, :half] = NODATA
    transform = rasterio.transform.from_origin(LON - half * PX, LAT + half * PX, PX, PX)
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {"driver": "GTiff", "height": 2 * half, "width": 2 * half, "count": 1}
    profile |= {"dtype": "float32", "crs": "EPSG:4326", "transform": transform, "nodata": NODATA}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)
    return path


def reader(tmp_path, clear, fail=None):
    """Stands in for ``read_scene``: cuts windows from local files. ``asked`` lists the scenes."""

    def read(record, boxes, out, session):
        scene = record["umm"]["GranuleUR"]
        read.asked.append(scene)
        if fail and scene in fail:
            raise fail[scene]
        with rasterio.open(raster(tmp_path / "scenes" / f"{scene}.tif", clear[scene])) as src:
            return [
                ec.cut_window(src, b, ec.window_file(out, s, scene), {}) for s, b in boxes.items()
            ]

    read.asked = []
    return read


CLEAR = {ONE: "west", TWO: "east", THREE: "all", FOUR: "none"}


def pull(project, tmp_path, clear=CLEAR, fail=None):
    read = reader(tmp_path, clear, fail)
    return ec.pull(project, workers=1, session=object(), read=read), read


def http_error(code):
    response = requests.Response()
    response.status_code = code
    return requests.HTTPError(response=response)


# --- One share ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("clear", "share"), [(["all"], 1.0), (["none"], 0.0), (["west"], 0.5), (["west", "east"], 1.0)]
)
def test_share_is_the_part_of_the_outline_any_scene_shows(tmp_path, clear, share):
    outline = gpd.GeoSeries([OUTLINE], crs="EPSG:4326").to_crs("EPSG:32610").iloc[0]
    files = [raster(tmp_path / f"{i}.tif", c) for i, c in enumerate(clear)]
    clear = ec.clear_points(ec.outline_points(outline, "EPSG:32610"), files)
    assert clear.mean() == pytest.approx(share, abs=0.02)


def test_water_inside_an_outline_is_not_scored_but_cloud_is():
    """Half the points are water, blank on most passes; three passes in ten are cloudy."""
    clear = np.ones((10, 8), bool)
    clear[:7, 4:] = False  # water, with data on three passes only
    clear[7:, :] = False  # cloud over everything
    clear[7:9, 4:] = True  # haze that the file does not blank over water
    assert ec.ground(clear).tolist() == [True] * 4 + [False] * 4
    assert ec.ground(clear[:3]).all()  # too few passes to tell water from cloud
    assert ec.ground(np.zeros((10, 8), bool)).all()  # never seen: every pass scores 0


def test_a_window_past_the_edge_of_the_file_is_no_data(tmp_path):
    with rasterio.open(raster(tmp_path / "scene.tif", "all", half=5)) as src:
        out = ec.cut_window(src, OUTLINE.bounds, tmp_path / "w" / "s.tif", {"granule_ur": "s"})
        far = ec.cut_window(src, (-120, 38, -119.99, 38.01), tmp_path / "w" / "far.tif", {})
    with rasterio.open(out) as w:
        assert w.nodata == NODATA and w.tags()["granule_ur"] == "s"
        assert (w.read(1) == 12.0).sum() == 100  # the 10 x 10 pixels the file has
        assert w.bounds.left <= OUTLINE.bounds[0] and w.bounds.right >= OUTLINE.bounds[2]
    with rasterio.open(far) as w:
        assert (w.read(1) == NODATA).all()


# --- The pull and the pass table ---------------------------------------------------------


def test_a_finished_pull_judges_passes_by_the_cloud_over_the_landfill(project, tmp_path):
    before = coverage.build(project)
    assert before["usable"] == 1 and before["emit_site_share"] == 0

    counts, read = pull(project, tmp_path)
    assert counts["new_windows"] == 4 and counts[ec.SITE] == 3
    assert sorted(read.asked) == [ONE, TWO, THREE, FOUR]

    after = coverage.build(project)
    assert after["usable"] == 2 and after["emit_site_share"] == 3
    ov = pd.read_parquet(tmp_path / "interim" / "overpasses.parquet").set_index("overpass_id")
    assert (ov["valid_frac_source"] == "site-emit").all()
    pair = ov.loc["a:emit:2025-01-05"]  # half shown by each scene of the day
    assert pair["valid_frac"] == pytest.approx(1, abs=0.02) and pair["valid_frac_scene"] == 0.2
    assert pair["usable"] and ov.loc["a:emit:2025-01-10", "usable"]
    assert not ov.loc["a:emit:2025-01-15", "usable"]  # clear scene, cloud over the landfill

    again, read = pull(project, tmp_path)
    assert again["new_windows"] == 0 and read.asked == []


def test_a_pass_in_a_very_cloudy_scene_keeps_the_scene_figure():
    """A scene listed above the limit may never have been searched for plumes, so a clear
    landfill in it is not a look that saw nothing. A scene at the limit still counts."""
    ids = ["a:emit:1", "a:emit:2", "a:emit:3"]
    ov = pd.DataFrame(
        {
            "overpass_id": ids,
            "site_id": "a",
            "instrument": "emit",
            "acquired_utc": pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03"], utc=True),
            "coverage_frac": 1.0,
            "valid_frac": [0.10, 0.15, 0.50],  # scenes listed at 90%, 85% and 50% cloud
            "valid_frac_source": "scene",
            "usable": False,
            "coverage_source": "cmr-granule",
        }
    )
    clear = pd.DataFrame({"overpass_id": ids, "valid_frac_site": [1.0, 1.0, 1.0]})
    limit = load_project().coverage.model_copy(update={"emit_max_scene_cloud": 0.85})
    out = apply_emit_clear(ov, clear, limit).set_index("overpass_id")
    assert out["usable"].tolist() == [False, True, True]
    assert out["valid_frac_source"].tolist() == ["scene", "site-emit", "site-emit"]
    assert out.loc["a:emit:1", "valid_frac"] == 0.10  # untouched
    assert out["valid_frac_scene"].tolist() == [0.10, 0.15, 0.50]

    no_limit = limit.model_copy(update={"emit_max_scene_cloud": 1.0})
    assert apply_emit_clear(ov, clear, no_limit)["usable"].all()


def test_with_no_pull_the_pass_table_is_unchanged(project, tmp_path):
    coverage.build(project)
    path = tmp_path / "interim" / "overpasses.parquet"
    before = path.read_bytes()
    (tmp_path / "interim" / ec.TABLE).write_bytes(b"left over")
    assert ec.build(project)["pulls"] == 0
    assert not (tmp_path / "interim" / ec.TABLE).exists()
    coverage.build(project)
    assert path.read_bytes() == before
    assert set(pd.read_parquet(path)["valid_frac_source"]) == {"scene"}


def test_the_table_is_rebuilt_offline_and_checked(project, tmp_path):
    pull(project, tmp_path)
    table = tmp_path / "interim" / ec.TABLE
    first = pd.read_parquet(table)
    table.unlink()
    with offline.no_network("emit_site_clear"):
        counts = ec.build(project, verify=True)
    assert counts["files_checked"] == 4
    pd.testing.assert_frame_equal(first, pd.read_parquet(table))

    [pull_dir] = (tmp_path / "raw" / ec.SOURCE).iterdir()
    started = pd.Timestamp(pull_dir.name[-16:]).to_pydatetime()
    assert ec.build(project, through=started - pd.Timedelta(seconds=1))["pulls"] == 0

    with ec.window_file(pull_dir, "a", THREE).open("ab") as fh:
        fh.write(b"x")
    with pytest.raises(PullChanged):
        ec.build(project, verify=True)


def test_a_pass_with_one_of_its_scenes_unsaved_stops_the_step(project, tmp_path):
    pull(project, tmp_path)
    [pull_dir] = (tmp_path / "raw" / ec.SOURCE).iterdir()
    ec.window_file(pull_dir, "a", TWO).unlink()
    before = (tmp_path / "interim" / ec.TABLE).read_bytes()
    with pytest.raises(ec.WindowsNotSaved, match=r"1 of 3 EMIT passes.*a:emit:2025-01-05"):
        ec.build(project)
    assert (tmp_path / "interim" / ec.TABLE).read_bytes() == before


def test_a_scene_missing_from_the_server_leaves_its_pass_on_the_scene_figure(project, tmp_path):
    counts, _ = pull(project, tmp_path, fail={TWO: http_error(404)})
    assert counts[ec.NOT_ON_SERVER] == 1 and counts["new_windows"] == 3
    coverage.build(project)
    ov = pd.read_parquet(tmp_path / "interim" / "overpasses.parquet").set_index("overpass_id")
    pair = ov.loc["a:emit:2025-01-05"]
    assert pair["valid_frac"] == 0.2 and pair["valid_frac_source"] == "scene"
    _, read = pull(project, tmp_path)
    assert read.asked == []  # the answer is saved, so it is not asked again


def test_a_stopped_pull_counts_for_nothing_and_is_picked_up(project, tmp_path):
    with pytest.raises(ec.ScenesNotRead, match="1 of 4 EMIT scenes"):
        pull(project, tmp_path, fail={THREE: requests.Timeout("https://signed.invalid/secret")})
    [pull_dir] = (tmp_path / "raw" / ec.SOURCE).iterdir()
    assert not (pull_dir / "manifest.json").exists()
    assert ec.build(project)["pulls"] == 0

    counts, read = pull(project, tmp_path)
    assert read.asked == [THREE] and counts["pull_id"] == pull_dir.name
    assert len(json.loads((pull_dir / "manifest.json").read_text())["files"]) == 4


def test_a_refused_login_stops_the_run_at_once(project, tmp_path):
    read = reader(tmp_path, CLEAR, {ONE: ec.AccessRefused("HTTP 401")})
    with pytest.raises(ec.AccessRefused, match="EARTHDATA_TOKEN"):
        ec.pull(project, workers=1, session=object(), read=read)
    assert read.asked == [ONE]
    assert not (tmp_path / "raw" / ec.SOURCE).exists()


# --- Asking the server -------------------------------------------------------------------


class Session:
    """Answers every request with ``code``, or as if redirected to ``url``."""

    def __init__(self, code, url="https://example.invalid/x.tif"):
        self.code, self.url, self.calls = code, url, 0

    def get(self, *_, **__):
        self.calls += 1
        response = requests.Response()
        response.status_code, response.url = self.code, self.url
        response.raw = type("Raw", (), {"close": lambda s: None, "release_conn": lambda s: None})()
        return response


@pytest.mark.parametrize(
    ("session", "error", "calls"),
    [
        (Session(401), ec.AccessRefused, 1),
        (Session(403), ec.AccessRefused, 1),
        (Session(200, "https://urs.earthdata.nasa.gov/oauth/authorize"), ec.AccessRefused, 1),
        (Session(404), requests.HTTPError, 1),
        (Session(503), requests.HTTPError, 4),
        (Session(429), requests.HTTPError, 4),
    ],
)
def test_only_temporary_errors_are_tried_again(monkeypatch, tmp_path, session, error, calls):
    monkeypatch.setattr(ec.read_scene.retry, "wait", wait_none())
    url = "https://example.invalid/EMIT_L2B_CH4ENH_002_x.tif"
    record = {"umm": {"GranuleUR": ONE, "RelatedUrls": [{"Type": "GET DATA", "URL": url}]}}
    with pytest.raises(error):
        ec.read_scene(record, {"a": OUTLINE.bounds}, tmp_path, session)
    assert session.calls == calls


# --- What the rule changes ---------------------------------------------------------------


def test_compare_counts_changes_and_names_plume_passes_that_are_lost():
    df = pd.DataFrame(
        {
            "overpass_id": ["a:emit:1", "a:emit:2", "a:emit:3", "b:emit:1", "b:emit:2"],
            "site_id": ["a", "a", "a", "b", "b"],
            "valid_frac_scene": [0.2, 0.9, 0.5, 0.8, 0.1],
            "valid_frac_site": [1.0, 0.1, 0.9, 1.0, np.nan],
            "outline_scored": [1.0, 1.0, 1.0, 0.6, np.nan],
            "status": [ec.SITE] * 4 + [ec.NOT_ON_SERVER],
        }
    )
    out = ec.compare(df, 0.7, {"a:emit:2", "a:emit:3"})
    assert out["sites"].loc["a"].tolist() == [3, 1, 2, 2, 1, 1]
    assert out["total"]["passes"] == 4 and out["total"]["after"] == 3
    assert out["plume_passes_not_usable"] == ["a:emit:2"]
    assert out["cloudiest_scene_with_a_plume"] == pytest.approx(0.5)
    assert out["gained_in_cloudier_scenes"] == 1
    assert out["outlines_partly_left_out"] == {"b": 0.6}
    assert out["kept_on_the_scene_figure"] == 0

    limited = ec.compare(df, 0.7, {"a:emit:2", "a:emit:3"}, max_scene_cloud=0.6)
    # a:emit:1 is clear over the landfill in a scene listed at 80% cloud: not gained
    assert limited["sites"].loc["a"].tolist() == [3, 1, 1, 1, 1, 1]
    assert limited["kept_on_the_scene_figure"] == 1 and limited["max_scene_cloud"] == 0.6
