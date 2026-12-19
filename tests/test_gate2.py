"""Gate 2, the Sentinel-2 cross-check (decision record 0048).

No network. The published example runs on small recorded crops of real Sentinel-2 scenes
(tests/fixtures/gate2/README.md); everything about Carbon Mapper plumes is made up.
"""

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
from shapely.geometry import box
from typer.testing import CliRunner

from methanewatch import config
from methanewatch.sentinel2 import column, siteclear
from methanewatch.sentinel2 import crosscheck as cc
from methanewatch.sentinel2 import sitecloud as sc
from methanewatch.validate import gate2
from methanewatch.wind import geosfp

FIXTURES = Path(__file__).parent / "fixtures" / "gate2"
S2 = config.load_sentinel2()
CFG = S2.crosscheck

# --- signal to column ----------------------------------------------------------------------


def test_the_published_point_comes_back_at_its_own_geometry():
    """A doubled column at the paper's geometry gives the paper's signal, per satellite."""
    for platform, m in S2.column.m_at_doubling.items():
        col = column.column_mol_m2(m, platform, S2.column.reference_sza_deg, 0.0)
        assert col == pytest.approx(S2.column.background_mol_m2)


def test_a_longer_light_path_means_less_methane_for_the_same_signal():
    high = column.column_mol_m2(-0.02, "sentinel-2a", 20.0)
    low = column.column_mol_m2(-0.02, "sentinel-2a", 60.0)
    assert 0 < low < high
    assert column.air_mass_factor(0, 0) == pytest.approx(2.0)


def test_a_satellite_with_no_published_point_gets_no_column():
    assert not column.has_conversion("sentinel-2c")
    with pytest.raises(column.NoColumnConversionError, match="sentinel-2c"):
        column.sensitivity("sentinel-2c")


def test_the_conversion_stays_unconfirmed_and_no_table_is_configured():
    assert S2.column.confirmed is False
    assert S2.crosscheck.limit_kg_hr.confirmed is False
    assert S2.ppb_lookup_table is None


# --- wind and angles from recorded answers -------------------------------------------------


def test_geosfp_positions_and_recorded_answer():
    when = pd.Timestamp("2019-11-20T10:22:06Z")
    assert geosfp.indices(5.9053, 31.6585, when) == (17266, 487, 595)
    text = (FIXTURES / "geosfp_answer.txt").read_text()
    u, v = geosfp.parse_ascii(text, "u10m"), geosfp.parse_ascii(text, "v10m")
    assert (u, v) == pytest.approx((-0.5020765, 0.7296369))
    with pytest.raises(ValueError, match="start on"):
        geosfp.indices(0, 0, pd.Timestamp("2017-01-01T00:00Z"))


def test_geosfp_reads_its_cache_without_the_network(tmp_path, monkeypatch):
    monkeypatch.setattr(geosfp, "_fetch", lambda url: (FIXTURES / "geosfp_answer.txt").read_text())
    provider = geosfp.GeosFpProvider(tmp_path)
    first = provider.get(5.9053, 31.6585, pd.Timestamp("2019-11-20T10:22:06Z"))
    monkeypatch.setattr(geosfp, "_fetch", lambda url: pytest.fail("asked the network twice"))
    again = provider.get(5.9053, 31.6585, pd.Timestamp("2019-11-20T10:40:00Z"))
    assert first.speed == pytest.approx(again.speed) == pytest.approx(0.8857, abs=1e-4)


def test_angles_are_read_from_the_scene_metadata():
    got = cc.parse_angles((FIXTURES / "mtd_tl_angles.xml").read_text())
    assert got["sun_zenith_deg"] == pytest.approx(53.5026850820105)
    assert got["view_zenith_deg"] == pytest.approx(7.35535091091207)
    assert cc.platform_of("S2B_MSIL1C_20240101T000000_N0510_R113_T10SEG_x.SAFE") == "sentinel-2b"
    assert cc.relative_orbit("S2B_MSIL1C_20240101T000000_N0510_R113_T10SEG_x.SAFE") == 113


# --- the published example, on recorded crops ----------------------------------------------


def example_crops():
    return [cc.load_crop(FIXTURES / f"example_{n}.tif") for n in ("target", "reference", "second")]


def test_the_recorded_crops_are_the_configured_scenes():
    target, ref, second = example_crops()
    assert target.product_uri == S2.example.target
    assert ref.product_uri == S2.example.reference
    assert second.product_uri == S2.example.second_reference
    assert {c.platform for c in (target, ref, second)} == {"sentinel-2a"}


def test_the_published_plume_is_reproduced_with_a_rate_in_the_published_range():
    target, ref, second = example_crops()
    res = gate2.example_from_crops(S2.example, CFG, target, ref, second, u10_ms=0.8857)
    assert res.done and res.reason == "reproduced"
    assert res.detected and res.repeat_detected
    # The plume stands far above every control, including the pair of no-plume days
    assert res.score > 10 * res.largest_control
    assert res.score_repeat > 10 * res.largest_control
    published = S2.example.published_rate_t_hr
    assert res.rate_lo_t_hr < published < res.rate_hi_t_hr
    assert res.overlaps_published
    # Same order as the paper's 0.13 mol/m2, and coarser: the conversion is a straight line
    assert 0.1 < res.precision_mol_m2 < 0.3


def test_no_plume_is_found_when_the_no_plume_day_is_the_target():
    target, ref, second = example_crops()
    res = gate2.example_from_crops(S2.example, CFG, ref, target, second, u10_ms=0.8857)
    assert not res.done
    assert not res.detected


# --- matching, on made-up tables -----------------------------------------------------------

SITE = "test-fill"
T_URI = "S2A_MSIL1C_20250610T185921_N0511_R113_T10SEG_20250610T204525.SAFE"
R1_URI = "S2A_MSIL1C_20250531T185921_N0511_R113_T10SEG_20250531T204525.SAFE"
R2_URI = "S2A_MSIL1C_20250521T185921_N0511_R113_T10SEG_20250521T204525.SAFE"
CLOUDY_URI = "S2B_MSIL1C_20250702T185921_N0511_R113_T10SEG_20250702T204525.SAFE"
OTHER_ORBIT = "S2A_MSIL1C_20250607T184921_N0511_R070_T10SEG_20250607T204525.SAFE"


def scenes():
    rows = []
    for uri, cloud in [(T_URI, 1), (R1_URI, 2), (R2_URI, 3), (CLOUDY_URI, 80), (OTHER_ORBIT, 0)]:
        rows.append(
            {
                "site_id": SITE,
                "scene_id": uri[:40],
                "product_uri": uri,
                "acquired_utc": cc.sensing_time(uri).isoformat(),
                "platform": cc.platform_of(uri),
                "relative_orbit": cc.relative_orbit(uri),
                "tile_cloud_pct": float(cloud),
                "covers": True,
            }
        )
    return gate2.scene_table(pd.DataFrame(rows))


def plumes(q_big=5000.0):
    """Four made-up plumes: a large and a small one on a clear scene's day, one whose only
    scene is cloudy, and one with no scene near its day."""
    rows = [
        ("p-big", "2025-06-10T20:10:00Z", -121.9990, 37.4510, q_big, 0.3 * q_big, "inside"),
        ("p-small", "2025-06-11T19:00:00Z", -121.9830, 37.4410, 300.0, 90.0, "buffer"),
        ("p-cloudy", "2025-07-02T20:00:00Z", -121.9990, 37.4510, 2500.0, 700.0, "inside"),
        ("p-alone", "2025-08-20T20:00:00Z", -121.9990, 37.4510, np.nan, np.nan, "inside"),
        ("p-elsewhere", "2025-06-10T20:10:00Z", -121.9, 37.4, 9000.0, 100.0, "nearby"),
    ]
    cols = ["plume_id", "acquired_utc", "origin_lon", "origin_lat", "q_kg_hr", "q_sigma_kg_hr"]
    df = pd.DataFrame(rows, columns=[*cols, "attribution"])
    df["acquired_utc"] = pd.to_datetime(df["acquired_utc"], utc=True)
    return df.assign(site_id=SITE, instrument="aircraft")


def test_only_plumes_attributed_to_a_landfill_are_checked():
    assert list(gate2.attributed_plumes(plumes())["plume_id"]) == [
        "p-big",
        "p-small",
        "p-cloudy",
        "p-alone",
    ]


def test_a_scene_matches_within_one_utc_day_and_the_closest_clear_one_is_picked():
    pairs = gate2.match(gate2.attributed_plumes(plumes()), scenes(), max_days=1)
    got = {(r.plume_id, r.product_uri): r.day_gap for r in pairs.itertuples()}
    assert got == {("p-big", T_URI): 0, ("p-small", T_URI): -1, ("p-cloudy", CLOUDY_URI): 0}
    clear = pd.Series(
        {(SITE, T_URI): 0.98, (SITE, CLOUDY_URI): 0.2}, name="valid_frac_site"
    ).rename_axis(["site_id", "product_uri"])
    chosen = gate2.pick_scene(pairs, clear, min_clear=0.7)
    assert set(chosen["plume_id"]) == {"p-big", "p-small"}


def test_a_pass_listed_twice_is_one_scene_and_a_scene_must_hold_the_whole_window():
    row = {"site_id": SITE, "platform": "sentinel-2a", "relative_orbit": 113, "tile_cloud_pct": 0}
    row |= {"acquired_utc": "2025-06-10T18:59:21Z"}
    df = pd.DataFrame(
        [
            row | {"scene_id": "b", "product_uri": "B.SAFE", "covers": True},
            row | {"scene_id": "a", "product_uri": "A.SAFE", "covers": False},
            row | {"scene_id": "c", "product_uri": "C.SAFE", "covers": True},
        ]
    )
    assert list(gate2.scene_table(df)["scene_id"]) == ["b"]


def test_a_reference_is_earlier_same_satellite_same_track_clear_and_quiet():
    sc_ = scenes()
    target = sc_[sc_["product_uri"] == T_URI].iloc[0]
    days = pd.Series(pd.to_datetime(["2025-06-10", "2025-06-11"], utc=True))
    got = gate2.reference_candidates(target, sc_, days, CFG)
    assert list(got["product_uri"]) == [R1_URI, R2_URI]  # newest first; other track left out
    # A known plume two days from the newer reference rules it out
    days = pd.Series(pd.to_datetime(["2025-06-10", "2025-06-02"], utc=True))
    got = gate2.reference_candidates(target, sc_, days, CFG)
    assert list(got["product_uri"]) == [R2_URI]


def test_intervals_and_the_bar():
    lo, hi = gate2.carbon_mapper_interval(1000.0, 200.0)
    assert (lo, hi) == pytest.approx((1000 - 1.6449 * 200, 1000 + 1.6449 * 200))
    assert gate2.carbon_mapper_interval(1000.0, np.nan) == (1000.0, 1000.0)
    assert gate2.carbon_mapper_interval(100.0, 200.0)[0] == 0.0
    assert gate2.intervals_overlap(1, 3, 3, 5)
    assert not gate2.intervals_overlap(1, 2, 3, 5)
    assert gate2.threshold(np.arange(101.0), 0.95) == pytest.approx(95.0)
    assert gate2.threshold(np.array([]), 0.95) == float("inf")


# --- the whole check, offline, on a made-up landfill ---------------------------------------

N = sc.WINDOW_PX
ULX, ULY = 499980.0, 4200000.0


def write_crop(path: Path, uri: str, x: float, y: float, absorption: np.ndarray | None, seed: int):
    """A synthetic crop in the file layout ``crosscheck.fetch_crop`` writes."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:N, 0:N]
    base = 0.25 + 0.05 * np.sin(yy / 17) * np.cos(xx / 23)
    b11 = base * 1.1 * (1 + rng.normal(0, 0.002, base.shape))
    b12 = base * 0.85 * (1 + rng.normal(0, 0.002, base.shape))
    if absorption is not None:
        b12 = b12 * (1 - absorption)
    bands = {"B02": np.full_like(base, 0.1), "B03": np.full_like(base, 0.1)}
    bands |= {"B08": np.full_like(base, 0.3), "B11": b11, "B12": b12}
    dn = np.stack([np.round(bands[b] * 10000 + 1000) for b in cc.crops.BANDS]).astype("uint16")
    path.parent.mkdir(parents=True, exist_ok=True)
    half = sc.WINDOW_M / 2
    profile = {"driver": "GTiff", "height": N, "width": N, "count": 5, "dtype": "uint16"}
    profile |= {"crs": "EPSG:32610", "nodata": 0}
    profile |= {"transform": rasterio.transform.from_origin(x - half, y + half, 20, 20)}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(dn)
        for i, b in enumerate(cc.crops.BANDS, start=1):
            dst.set_band_description(i, b)
        tags = {f"offset_{b}": "-1000.0" for b in cc.crops.BANDS}
        tags |= {"product_uri": uri, "quantification": "10000.0"}
        dst.update_tags(sun_zenith_deg="30.0", view_zenith_deg="5.0", **tags)


def gaussian(x0: float, y0: float, x: float, y: float, peak: float) -> np.ndarray:
    """A plume-shaped absorption centred on (x, y) of a crop centred on (x0, y0)."""
    half = sc.WINDOW_M / 2
    xs = x0 - half + 20 * (np.arange(N) + 0.5)
    ys = y0 + half - 20 * (np.arange(N) + 0.5)
    xx, yy = np.meshgrid(xs, ys)
    return peak * np.exp(-((xx - x) ** 2) / (2 * 200**2) - ((yy - y - 150) ** 2) / (2 * 120**2))


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A project in ``tmp_path`` with one landfill, saved scenes, clear shares and crops."""
    base = config.load_project()
    paths = {k: tmp_path / k for k in ("raw", "interim", "processed", "reports")}
    for p in paths.values():
        p.mkdir()
    project = base.model_copy(update={"paths": base.paths.model_copy(update=paths)})
    site = gpd.GeoDataFrame(
        {"site_id": [SITE]}, geometry=[box(-122.004, 37.446, -121.994, 37.456)], crs=4326
    )
    site.to_parquet(paths["interim"] / "sites.parquet")
    centre = sc.site_centres(site).iloc[0]
    x, y = round(centre.x / 20) * 20, round(centre.y / 20) * 20

    pull = paths["raw"] / gate2.SOURCE / f"{gate2.SOURCE}-20260101T000000Z"
    pull.mkdir(parents=True)
    scenes().to_parquet(pull / "scenes.parquet")
    span = {"start": "2020-01-01", "end": "2030-01-01", "sites": [SITE]}
    (pull / "scenes.json").write_text(json.dumps(span))
    for uri, cls in [(T_URI, 4), (R1_URI, 4), (R2_URI, 5), (CLOUDY_URI, 9), (OTHER_ORBIT, 4)]:
        win = siteclear.SclWindow(
            np.full((N, N), cls, np.uint8),
            np.array(sc.snapped_bounds(ULX, ULY, centre.x, centre.y)),
            {"collection": "sentinel-2-c1-l2a", "item": uri[:30]},
        )
        win.save(siteclear.cache_file(pull / "scl", SITE, uri))

    from pyproj import Transformer

    to_xy = Transformer.from_crs(4326, 32610, always_xy=True)
    big = plumes().iloc[0]
    px, py = to_xy.transform(big.origin_lon, big.origin_lat)
    crops = pull / "crops"
    write_crop(cc.crop_file(crops, SITE, T_URI), T_URI, x, y, gaussian(x, y, px, py, 0.08), 1)
    write_crop(cc.crop_file(crops, SITE, R1_URI), R1_URI, x, y, None, 2)
    write_crop(cc.crop_file(crops, SITE, R2_URI), R2_URI, x, y, None, 3)
    monkeypatch.setattr(gate2, "wind_speed", lambda *a, **k: 3.0)
    return project, paths


def run(world, q_big=5000.0, **kwargs):
    project, paths = world
    plumes(q_big).to_parquet(paths["interim"] / "plumes_attributed.parquet")
    return gate2.run(
        project, paths["reports"] / "validation", offline=True, skip_example=True, **kwargs
    )


def test_the_check_counts_each_step_and_recovers_only_the_large_plume(world):
    _, paths = world
    res = run(world)
    c = res.counts
    assert c["plumes"] == 4 and c["landfills"] == 1
    assert c["with_scene"] == 3 and c["same_day_scene"] == 2
    assert c["with_clear_scene"] == 2 and c["tested"] == 2
    assert c["above_limit"] == 2 and c["above_limit_with_clear_scene"] == 1
    assert c["untested"] == {gate2.NOT_CLEAR: 1, gate2.NO_SCENE: 1}
    got = res.plumes.set_index("plume_id")
    assert bool(got.loc["p-big", "recovered"]) and not bool(got.loc["p-small", "recovered"])
    assert c["recovered"] == 1 and c["recovered_above_limit"] == 1
    assert c["recovered_with_rate"] == 1
    assert got.loc["p-big", "s2_lo_kg_hr"] < got.loc["p-big", "s2_rate_kg_hr"]
    assert got.loc["p-big", "reference_uri"] == R1_URI
    # Offline with everything cached, the run downloads nothing and writes no pull
    assert len(list((paths["raw"] / gate2.SOURCE).iterdir())) == 1


def test_the_gate_passes_only_when_the_two_rate_intervals_overlap(world):
    far = run(world, q_big=1e7)
    assert far.status == "fail" and not far.passed
    assert far.counts["recovered_above_limit"] == 1 and far.counts["intervals_overlap"] == 0
    s2_rate = float(far.plumes.set_index("plume_id").loc["p-big", "s2_rate_kg_hr"])
    assert s2_rate >= CFG.limit_kg_hr.value  # the made-up plume is a large one
    near = run(world, q_big=s2_rate)
    assert near.counts["above_limit_intervals_overlap"] == 1
    assert near.status == "pass" and near.passed


def test_the_report_has_overall_counts_and_no_plume_or_landfill_names(world):
    from methanewatch.publish.validation import validation_rows

    _, paths = world
    res = run(world, q_big=1e7)
    (md,) = (paths["reports"] / "validation" / "gate2").glob("*.md")
    text = md.read_text()
    assert text.startswith("# Gate 2: Sentinel-2 cross-check (gate2-")
    assert "**Result: FAIL**" in text
    for private in ("p-big", "p-small", SITE, T_URI, "10000000"):
        assert private not in text
    manifest = json.loads(text.split("```json\n")[1].split("\n```")[0])
    assert manifest["gate2"]["status"] == res.status
    assert manifest["gate2"]["plumes"] == 4
    # Per-plume rows go to the folder that is never committed
    (rows,) = (paths["processed"] / "validation" / "gate2").glob("*/plumes.parquet")
    assert len(pd.read_parquet(rows)) == 4
    (row,) = validation_rows(paths["reports"])
    assert row["gate"] == "gate2" and row["result"] == "fail"
    assert row["metrics"]["plumes"] == 4 and row["metrics"]["recovered"] == 1
    assert "Provisional" in row["note"]


def test_a_met_fallback_is_reported_as_such(world, monkeypatch):
    from methanewatch.publish.validation import validation_rows

    project, paths = world
    target, ref, second = example_crops()
    done = gate2.example_from_crops(S2.example, CFG, target, ref, second, u10_ms=0.8857)
    monkeypatch.setattr(gate2, "run_example", lambda store: done)
    plumes(1e7).to_parquet(paths["interim"] / "plumes_attributed.parquet")
    res = gate2.run(project, paths["reports"] / "validation", offline=True)
    assert res.status == "fallback" and res.passed
    text = next((paths["reports"] / "validation" / "gate2").glob("*.md")).read_text()
    assert "**Result: FALLBACK**" in text and "## The published example" in text
    assert "**Reproduced.**" in text
    (row,) = validation_rows(paths["reports"])
    assert row["result"] == "dry-run" and "fallback" in row["note"]


def test_missing_inputs_are_named(world, tmp_path):
    project, paths = world
    with pytest.raises(gate2.MissingInputError, match="plumes_attributed"):
        gate2.run(project, paths["reports"] / "validation", offline=True)
    plumes().to_parquet(paths["interim"] / "plumes_attributed.parquet")
    for p in (paths["raw"] / gate2.SOURCE).rglob("scenes.*"):
        p.unlink()
    with pytest.raises(gate2.MissingInputError, match="scene list"):
        gate2.run(project, paths["reports"] / "validation", offline=True)


def test_the_command_exits_2_when_an_input_is_missing(monkeypatch):
    from methanewatch.cli import app
    from methanewatch.validate import gates

    def missing(**kwargs):
        raise gate2.MissingInputError("run `mw coverage build` first; missing plumes")

    monkeypatch.setattr(gates, "gate2_s2_reproduction", missing)
    result = CliRunner().invoke(app, ["validate", "gate2", "--offline"])
    assert result.exit_code == 2
    assert "mw coverage build" in result.output
