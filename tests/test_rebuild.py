"""The pass table rebuilt from saved downloads with the network forbidden (ADR 0046).

Scene lists come from the recorded EMIT and Sentinel-2 fixtures; the Carbon Mapper pull and the
Sen2Cor windows are small stand-ins. Nothing here opens a connection: the one test that tries
does so inside the guard, which refuses it.
"""

import json
import shutil
import socket
from datetime import UTC, date, datetime
from pathlib import Path

import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
import pytest
import rasterio
from shapely.geometry import box, mapping
from typer.testing import CliRunner

from methanewatch import config, offline, provenance, rebuild, refresh
from methanewatch.config import load_project
from methanewatch.ingest import carbonmapper, emit, pipeline
from methanewatch.provenance import PullManifest
from methanewatch.sentinel2 import search as s2
from methanewatch.sentinel2 import siteclear, sitecloud

FX = Path(__file__).parent / "fixtures"
LON, LAT = -121.9, 37.3  # inside the recorded Sentinel-2 tile and EMIT scenes
ULX, ULY = 499980.0, 4200000.0  # a tile grid for the stand-in Sen2Cor windows
HELD_BACK = "emit_scenes_not_searched"
TABLES = ("overpasses", "detections", "plumes_attributed", "unmatched_plumes", "s2_site_clear")


def project_on(tmp_path):
    """A project with one pilot site, its folders under ``tmp_path``."""
    reg = tmp_path / "registry"
    reg.mkdir()
    pd.DataFrame(
        {"site_id": ["a"], "county": "Santa Clara", "tier": "pilot", "status": [""],
         "polygon_source": ["permit map"]}
    ).to_csv(reg / "sites.csv", index=False)  # fmt: skip
    pd.DataFrame({"site_id": ["a"], "ghgrp_facility_id": ["1"]}).to_csv(
        reg / "operator_crosswalk.csv", index=False
    )
    gpd.GeoDataFrame(
        {"site_id": ["a"], "part": "boundary"},
        geometry=[box(LON - 0.005, LAT - 0.004, LON + 0.005, LAT + 0.004)],
        crs="EPSG:4326",
    ).to_file(reg / "sites.geojson", driver="GeoJSON")
    base = load_project()
    paths = base.paths.model_copy(
        update={"registry": reg, "raw": tmp_path / "raw", "interim": tmp_path / "interim",
                "datasets": tmp_path / "datasets", "reports": tmp_path / "reports"}
    )  # fmt: skip
    return base.model_copy(update={"paths": paths})


def s2_items():
    """The recorded Sentinel-2 scenes, each with a product name (the recording has none)."""
    items = json.loads((FX / "s2_items.json").read_text())
    for it in items:
        stamp = pd.Timestamp(it["properties"]["datetime"]).strftime("%Y%m%dT%H%M%S")
        it["properties"]["s2:product_uri"] = f"S2C_MSIL1C_{stamp}_N0511_R013_T10SEG_{stamp}.SAFE"
    return items


def cm_files(platform="tan", scene="tan20250612t190000", when="2025-06-12T19:00:00Z"):
    """One Carbon Mapper scene over the site with one plume on it, as the files of a pull."""
    plumes = pd.DataFrame(
        [{"plume_id": f"p-{scene}", "instrument": "tan", "platform": "Tanager",
          "plume_longitude": LON, "plume_latitude": LAT, "emission_auto": 400.0,
          "emission_uncertainty_auto": 80.0, "emission_version": "v3e",
          "ipcc_sector": "Solid Waste (6A)", "datetime": when, "modified": when}]
    )  # fmt: skip
    item = {
        "id": scene,
        "geometry": mapping(box(LON - 0.1, LAT - 0.1, LON + 0.1, LAT + 0.1)),
        "properties": {"datetime": when, "platform": platform, "version": "v3e"},
    }
    return {
        "plumes_all-sectors.csv": plumes.to_csv(index=False),
        "scenes_l2b-ch4-mfa-v3e.json": json.dumps([item]),
    }


def save_pull(raw, folder, pull_id, files):
    """A finished pull with a real manifest (file hashes) and an id of our choosing."""
    d = raw / folder / pull_id
    d.mkdir(parents=True)
    for name, text in files.items():
        (d / name).write_text(text)
    man = PullManifest(pull_id, folder, "fixture", {}, started_at="2026-10-01T00:00:00+00:00")
    man.finish(d, [d / name for name in files], n_records=0)
    return d


def save_windows(project, pull_id="s2scl-20261001T000500Z", skip=()):
    """A clear Sen2Cor window for every Sentinel-2 pass the saved scene lists give."""
    from methanewatch.sites import registry

    registry.build_project_registry(project)
    pipeline.write_sentinel2(project)
    passes = siteclear.passes_from_footprints(project)
    d = project.resolve(project.paths.raw) / siteclear.SOURCE / pull_id
    files = []
    for r in passes.itertuples():
        if r.product_uri in skip:
            continue
        bounds = np.array(sitecloud.snapped_bounds(ULX, ULY, r.x, r.y))
        clear = np.full((sitecloud.WINDOW_PX, sitecloud.WINDOW_PX), 4, np.uint8)
        window = siteclear.SclWindow(clear, bounds, {"collection": "c", "item": r.product_uri})
        files.append(window.save(siteclear.cache_file(d, r.site_id, r.product_uri)))
    man = PullManifest(pull_id, siteclear.SOURCE, "fixture", {}, started_at="2026-10-01")
    man.finish(d, files, n_records=len(files))
    shutil.rmtree(project.resolve(project.paths.interim))  # the rebuild starts from nothing
    return passes


def saved_downloads(tmp_path, *, windows=True):
    """A project whose ``data/raw`` holds one finished pull of every source, and no tables."""
    project = project_on(tmp_path)
    raw = tmp_path / "raw"
    enh, plm = (FX / "emit_ch4enh.json").read_text(), (FX / "emit_ch4plm.json").read_text()
    save_pull(raw, "emit", "emit-emitl2bch4enh-20261001T000000Z", {"granules.json": enh})
    save_pull(raw, "emit", "emit-emitl2bch4plm-20261001T000001Z", {"granules.json": plm})
    scenes = {"items.json": json.dumps(s2_items())}
    save_pull(raw, "sentinel2", "sentinel2-20261001T000002Z", scenes)
    save_pull(raw, "carbonmapper", "carbonmapper-20261001T000003Z", cm_files())
    if windows:
        save_windows(project)
    return project


def files_under(path):
    return {str(p.relative_to(path)): p.stat().st_mtime_ns for p in path.rglob("*") if p.is_file()}


# --- The guard ---------------------------------------------------------------------------


def test_the_guard_refuses_every_connection_and_names_the_step():
    lookup = socket.getaddrinfo
    with offline.no_network("emit") as guard:
        with pytest.raises(offline.NetworkForbidden, match="step 'emit' tried to use the network"):
            socket.create_connection(("192.0.2.1", 80), timeout=1)
        guard.step = "coverage"
        with (
            socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock,
            pytest.raises(offline.NetworkForbidden, match=r"'coverage'.*connection to"),
        ):
            sock.connect(("192.0.2.1", 80))
        # HTTP libraries turn an OSError into "source is down"; this must reach the caller as is
        with pytest.raises(offline.NetworkForbidden), httpx.Client(trust_env=False) as client:
            client.get("https://example.invalid/x")
        # GDAL reads remote rasters with its own network code, so the path is refused first
        with pytest.raises(offline.NetworkForbidden, match="remote raster"):
            rasterio.open("/vsicurl/https://example.invalid/scl.tif")
    # and it leaves nothing behind
    assert socket.getaddrinfo is lookup
    assert "connect" not in vars(socket.socket) and "connect_ex" not in vars(socket.socket)
    assert rasterio.open.__module__.startswith("rasterio")


def test_the_guard_lets_local_files_and_local_sockets_through(tmp_path):
    path = tmp_path / "local.tif"
    profile = {"driver": "GTiff", "height": 2, "width": 2, "count": 1, "dtype": "uint8"}
    profile |= {"crs": "EPSG:32610", "transform": rasterio.transform.from_origin(0, 2, 1, 1)}
    with offline.no_network("local"):
        with rasterio.open(path, "w", **profile) as dst:
            dst.write(np.ones((1, 2, 2), np.uint8))
        with rasterio.open(path) as src:
            assert src.read().sum() == 4
        a, b = socket.socketpair()
        a.sendall(b"x")
        assert b.recv(1) == b"x"
        a.close()
        b.close()


# --- Which pulls are read ----------------------------------------------------------------


def test_pulls_are_chosen_by_their_start_time_and_need_a_manifest(tmp_path):
    for name in ("x-20261001T000000Z", "x-20261101T000000Z"):
        save_pull(tmp_path, "x", name, {"f.json": "[]"})
    (tmp_path / "x" / "x-20261201T000000Z").mkdir()  # never finished: no manifest
    names = [p.name for p in provenance.finished_pulls(tmp_path / "x", "x-")]
    assert names == ["x-20261001T000000Z", "x-20261101T000000Z"]
    cut = datetime(2026, 10, 31, 23, 59, 59, tzinfo=UTC)
    assert [p.name for p in provenance.finished_pulls(tmp_path / "x", "x-", cut)] == names[:1]
    assert provenance.pull_time("refresh-20261207T160008Z-2") == datetime(
        2026, 12, 7, 16, 0, 8, tzinfo=UTC
    )
    with pytest.raises(ValueError, match="no start time"):
        provenance.pull_time("boundaries")


def test_a_pull_is_checked_against_the_hashes_in_its_manifest(tmp_path):
    d = save_pull(tmp_path, "x", "x-20261001T000000Z", {"a.json": "[1]", "b.json": "[2]"})
    assert provenance.verify_pull(d) == 2
    assert provenance.verify_files([d / "a.json"]) == 1
    (d / "a.json").write_text("[1, 2]")
    with pytest.raises(provenance.PullChanged, match=r"a\.json differs from the hash"):
        provenance.verify_pull(d)
    (d / "b.json").unlink()
    with pytest.raises(provenance.PullChanged, match=r"b\.json is listed in the manifest but"):
        provenance.verify_pull(d, ["b.json"])
    (d / "c.json").write_text("[]")
    with pytest.raises(provenance.PullChanged, match=r"c\.json is not listed"):
        provenance.verify_files([d / "c.json"])


# --- The rebuild -------------------------------------------------------------------------


def test_rebuild_makes_the_pass_table_from_saved_downloads_and_leaves_them_untouched(tmp_path):
    project = saved_downloads(tmp_path)
    interim, raw = tmp_path / "interim", tmp_path / "raw"
    before = files_under(raw)

    m = rebuild.run(project)

    assert m["ok"] and rebuild.exit_code(m) == 0, m["steps"]
    assert m["network"] == "forbidden" and m["through"] is None
    assert list(m["steps"]) == [
        "sites", "emit", "sentinel2", "carbonmapper", "s2_site_clear", "emit_site_clear",
        "coverage", "features",
    ]  # fmt: skip
    steps = m["steps"]
    assert steps["emit"]["pulls"] == 2 and steps["emit"]["files_checked"] == 2
    assert steps["emit"]["emit_scenes"] == 3 and steps["emit"]["emit_plume_complexes"] == 1
    assert steps["sentinel2"]["sentinel2_scenes"] == 2
    assert steps["carbonmapper"]["newest_pull"] == "carbonmapper-20261001T000003Z"
    assert steps["carbonmapper"]["files_checked"] == 2
    assert steps["s2_site_clear"] == {
        "outcome": "ok", "passes": 2, "files_checked": 2, siteclear.SITE: 2,
    }  # fmt: skip
    assert files_under(raw) == before  # nothing written to, or changed in, the downloads

    ov = pd.read_parquet(interim / "overpasses.parquet")
    by_instrument = ov.groupby("instrument")["usable"].agg(["size", "sum"])
    # Two Sentinel-2 days, both usable on Sen2Cor's share (their tile figures are under 0.7);
    # one Tanager scene; and the recorded EMIT scenes that cover the site
    assert by_instrument.loc["sentinel2"].tolist() == [2, 2]
    assert by_instrument.loc["tanager1"].tolist() == [1, 1]
    assert by_instrument.loc["emit", "size"] == steps["coverage"]["overpasses"] - 3 >= 1
    det = pd.read_parquet(interim / "detections.parquet")
    assert det.loc[det["detected"], "overpass_id"].tolist() == ["a:tanager1:2025-06-12"]
    assert (interim / "site_features.parquet").exists()  # the repeat check reads it
    latest = json.loads((interim / "rebuild" / "latest.json").read_text())
    assert latest["run_id"] == m["run_id"] and latest["kind"] == "rebuild"

    # A second rebuild gives the same tables, row for row
    first = {t: pd.read_parquet(interim / f"{t}.parquet") for t in TABLES}
    again = rebuild.run(project)
    assert again["ok"] and again["run_id"] != m["run_id"]
    for name, table in first.items():
        pd.testing.assert_frame_equal(table, pd.read_parquet(interim / f"{name}.parquet"))


def test_rebuild_gives_the_tables_a_refresh_made_from_the_same_downloads(tmp_path, monkeypatch):
    # The refresh downloads (here: from fixtures) and builds; the rebuild must then get the
    # same tables from what the refresh saved, without calling any of the download code.
    import pystac_client

    project = project_on(tmp_path)
    interim, raw = tmp_path / "interim", tmp_path / "raw"
    recorded = {emit.ENH: "emit_ch4enh.json", emit.PLM: "emit_ch4plm.json"}
    calls = []

    def granules(short_name, bbox, start, end, version="002"):
        calls.append("emit")
        name = "emit_ch4enh_v003.json" if version == "003" else recorded[short_name]
        return json.loads((FX / name).read_text())

    def scenes(bbox, start, end, *, max_cloud=100.0):
        calls.append("sentinel2")
        return s2_items()

    def carbonmapper_pull(bbox, start, end, raw_root):
        calls.append("carbonmapper")
        return save_pull(raw_root, "carbonmapper", "carbonmapper-20261001T000003Z", cm_files())

    def window(product_uri, x, y, client):
        calls.append("window")
        bounds = np.array(sitecloud.snapped_bounds(ULX, ULY, x, y))
        clear = np.full((sitecloud.WINDOW_PX, sitecloud.WINDOW_PX), 4, np.uint8)
        clear[:150] = 9  # cloud over part of the scored area, so the share is not a round 1.0
        return siteclear.SclWindow(clear, bounds, {"collection": "c", "item": product_uri})

    monkeypatch.setattr(emit, "search_granules", granules)
    monkeypatch.setattr(s2, "search_scenes", scenes)
    monkeypatch.setattr(carbonmapper, "pull", carbonmapper_pull)
    monkeypatch.setattr(siteclear, "fetch", window)
    monkeypatch.setattr(pystac_client.Client, "open", staticmethod(lambda url: object()))

    refreshed = refresh.run(project, end=date(2026, 10, 1), csv=False)
    assert refreshed["ok"], refreshed["steps"]
    downloads = len(calls)
    assert {"emit", "sentinel2", "carbonmapper", "window"} <= set(calls)
    want = {t: pd.read_parquet(interim / f"{t}.parquet") for t in (*TABLES, HELD_BACK)}
    assert len(want[HELD_BACK]) == 2  # the version 003 scenes the refresh also asked for
    shutil.rmtree(interim)

    m = rebuild.run(project)

    assert m["ok"], m["steps"]
    assert len(calls) == downloads  # no download code ran
    for name, table in want.items():
        got = pd.read_parquet(interim / f"{name}.parquet")
        if name == "s2_site_clear":  # how each window was come by differs: read then, saved now
            assert set(table["fetch"]) == {"new"} and set(got["fetch"]) == {"cached"}
            table, got = table.drop(columns="fetch"), got.drop(columns="fetch")
        pd.testing.assert_frame_equal(got, table)
    share = want["s2_site_clear"]["valid_frac_site"]
    assert ((share > 0) & (share < 1)).all()
    assert len(list((raw / siteclear.SOURCE).iterdir())) == 1  # the rebuild wrote no pull


def test_a_later_pull_the_build_cannot_read_stops_it_and_through_leaves_that_pull_out(tmp_path):
    # As on 2026-12-17, when "tan-2" first arrived: a pull with a platform code the build
    # does not know
    project = saved_downloads(tmp_path)
    interim = tmp_path / "interim"
    later = cm_files(platform="tan-9", scene="tan20261012t185439", when="2026-10-12T18:54:39Z")
    save_pull(tmp_path / "raw", "carbonmapper", "carbonmapper-20261218T014302Z", later)

    m = rebuild.run(project)

    assert not m["ok"] and rebuild.exit_code(m) == 1
    assert m["steps"]["carbonmapper"]["outcome"] == rebuild.FAILED
    assert "unknown Carbon Mapper platform codes" in m["steps"]["carbonmapper"]["error"]
    assert m["steps"]["coverage"] == {"outcome": rebuild.NOT_RUN, "error": "needs carbonmapper"}
    assert not (interim / "overpasses.parquet").exists()  # no table without that source
    assert m["steps"]["emit"]["outcome"] == rebuild.OK  # the other sources were still tried

    cut = datetime(2026, 12, 17, 23, 59, 59, tzinfo=UTC)
    m = rebuild.run(project, through=cut)

    assert m["ok"] and m["through"] == "2026-12-17T23:59:59+00:00"
    assert m["steps"]["carbonmapper"]["pulls"] == 1
    assert m["steps"]["carbonmapper"]["newest_pull"] == "carbonmapper-20261001T000003Z"
    ov = pd.read_parquet(interim / "overpasses.parquet")
    assert (ov["instrument"] == "tanager1").sum() == 1


def test_a_source_with_no_saved_download_is_reported_missing_and_no_table_is_written(tmp_path):
    project = saved_downloads(tmp_path)
    shutil.rmtree(tmp_path / "raw" / "sentinel2")

    m = rebuild.run(project)

    assert not m["ok"] and rebuild.exit_code(m) == 2
    s2_step = m["steps"]["sentinel2"]
    assert s2_step["outcome"] == rebuild.MISSING
    assert "no saved Sentinel-2 scene search under data/raw/sentinel2" in s2_step["error"]
    assert "mw s2 search" in s2_step["error"]
    assert m["steps"]["s2_site_clear"]["outcome"] == rebuild.NOT_RUN
    assert m["steps"]["coverage"]["error"] == "needs sentinel2, s2_site_clear"
    assert not (tmp_path / "interim" / "overpasses.parquet").exists()

    # The same with a cut-off before the first pull: every source is missing, by name
    m = rebuild.run(project, through=datetime(2026, 1, 1, tzinfo=UTC))
    missing = {k for k, v in m["steps"].items() if v["outcome"] == rebuild.MISSING}
    assert missing == {"emit", "sentinel2", "carbonmapper"} and rebuild.exit_code(m) == 2
    assert "started by 2026-01-01 00:00:00 UTC" in m["steps"]["emit"]["error"]


def test_a_step_that_tries_to_connect_fails_by_name_and_nothing_falls_back(tmp_path, monkeypatch):
    project = saved_downloads(tmp_path)

    def downloads_first(project, **kwargs):
        with httpx.Client(trust_env=False) as client:
            client.get("https://example.invalid/granules")
        raise AssertionError("the request went out")

    monkeypatch.setattr(pipeline, "write_emit", downloads_first)

    m = rebuild.run(project)

    step = m["steps"]["emit"]
    assert step["outcome"] == rebuild.NETWORK and rebuild.exit_code(m) == 1
    assert "step 'emit' tried to use the network" in step["error"]
    assert m["steps"]["coverage"]["outcome"] == rebuild.NOT_RUN
    assert not (tmp_path / "interim" / "overpasses.parquet").exists()


def test_a_saved_download_that_changed_since_it_was_made_stops_the_build(tmp_path):
    project = saved_downloads(tmp_path)
    items = tmp_path / "raw" / "sentinel2" / "sentinel2-20261001T000002Z" / "items.json"
    items.write_text(json.dumps(s2_items()[:1]))

    m = rebuild.run(project)

    step = m["steps"]["sentinel2"]
    assert step["outcome"] == rebuild.FAILED and rebuild.exit_code(m) == 1
    assert "items.json differs from the hash in its manifest" in step["error"]


# --- Sen2Cor windows without the network -------------------------------------------------


def test_a_pass_with_no_saved_window_is_missing_not_given_the_tile_figure(tmp_path):
    project = saved_downloads(tmp_path, windows=False)
    passes = save_windows(project, skip=(s2_items()[0]["properties"]["s2:product_uri"],))
    assert len(passes) == 2

    m = rebuild.run(project)

    step = m["steps"]["s2_site_clear"]
    assert step["outcome"] == rebuild.MISSING and rebuild.exit_code(m) == 2
    assert "1 of 2 Sentinel-2 passes have no usable saved Sen2Cor window" in step["error"]
    assert "a:sentinel2:" in step["error"] and "mw s2 site-clear" in step["error"]
    assert m["steps"]["coverage"]["outcome"] == rebuild.NOT_RUN
    assert not (tmp_path / "interim" / siteclear.TABLE).exists()


def test_a_no_match_answer_is_saved_once_and_read_back_without_the_network(tmp_path, monkeypatch):
    import pystac_client

    project = saved_downloads(tmp_path, windows=False)
    interim, root = tmp_path / "interim", tmp_path / "raw" / siteclear.SOURCE
    none = s2_items()[0]["properties"]["s2:product_uri"]

    def fetch(product_uri, x, y, client):
        if product_uri == none:
            return None  # Earth Search has no L2A granule for this pass
        bounds = np.array(sitecloud.snapped_bounds(ULX, ULY, x, y))
        clear = np.full((sitecloud.WINDOW_PX, sitecloud.WINDOW_PX), 4, np.uint8)
        return siteclear.SclWindow(clear, bounds, {"collection": "c", "item": product_uri})

    monkeypatch.setattr(siteclear, "fetch", fetch)
    monkeypatch.setattr(pystac_client.Client, "open", staticmethod(lambda url: object()))
    from methanewatch.sites import registry

    registry.build_project_registry(project)
    pipeline.write_sentinel2(project)

    counts = siteclear.pull(project, workers=1)
    assert counts[siteclear.NO_L2A] == 1 and counts["new_windows"] == 1
    pull_dir = root / counts["pull_id"]
    [row] = json.loads((pull_dir / siteclear.NO_L2A_FILE).read_text())
    assert row["product_uri"] == none and row["site_id"] == "a"
    assert siteclear.NO_L2A_FILE in json.loads((pull_dir / "manifest.json").read_text())["files"]
    # The same answer again writes nothing new
    again = siteclear.pull(project, workers=1)
    assert again["pull_id"] is None and len(list(root.iterdir())) == 1
    online = pd.read_parquet(interim / siteclear.TABLE)
    shutil.rmtree(interim)

    m = rebuild.run(project)

    assert m["ok"], m["steps"]
    assert m["steps"]["s2_site_clear"][siteclear.NO_L2A] == 1
    offline_table = pd.read_parquet(interim / siteclear.TABLE)
    cols = ["overpass_id", "site_source", "valid_frac", "valid_frac_site"]
    pd.testing.assert_frame_equal(offline_table[cols], online[cols])
    ov = pd.read_parquet(interim / "overpasses.parquet").set_index("overpass_id")
    kept = ov[(ov["instrument"] == "sentinel2") & (ov["valid_frac_source"] == "tile")]
    assert len(kept) == 1 and not kept["usable"].iloc[0]  # the tile figure, marked as such
    assert m["steps"]["coverage"]["s2_tile_fallback"] == 1


# --- The command -------------------------------------------------------------------------


def test_the_command_exits_2_and_says_what_is_missing(tmp_path, monkeypatch):
    project = saved_downloads(tmp_path)
    shutil.rmtree(tmp_path / "raw" / "carbonmapper")
    monkeypatch.setattr(config, "load_project", lambda: project)
    from methanewatch.cli import app

    result = CliRunner().invoke(app, ["rebuild"])

    assert result.exit_code == 2
    assert "carbonmapper: MISSING" in result.output
    assert "no saved Carbon Mapper pull under data/raw/carbonmapper" in result.output
    assert "coverage: not run: needs carbonmapper" in result.output
    assert "emit: ok" in result.output


def test_the_command_takes_a_date_or_a_time_for_through(tmp_path, monkeypatch):
    from methanewatch import cli

    assert cli._through(None) is None
    assert cli._through("2026-12-17") == datetime(2026, 12, 17, 23, 59, 59, tzinfo=UTC)
    assert cli._through("2026-12-17T16:05:26Z") == datetime(2026, 12, 17, 16, 5, 26, tzinfo=UTC)
    project = saved_downloads(tmp_path)
    monkeypatch.setattr(config, "load_project", lambda: project)
    assert CliRunner().invoke(cli.app, ["rebuild", "--through", "soon"]).exit_code == 2
    result = CliRunner().invoke(cli.app, ["rebuild", "--through", "2026-10-01"])
    assert result.exit_code == 0, result.output
    assert "coverage: ok overpasses=" in result.output
