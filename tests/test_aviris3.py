"""The AVIRIS-3 step (decision record 0063), on tiny made-up rasters. No network, no token."""

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import MultiPoint, Point, box

from methanewatch import aviris3 as search
from methanewatch.config import load_aviris3, load_project
from methanewatch.ingest import aviris3 as av3
from methanewatch.validate import aviris3 as check

CRS = "EPSG:32610"
CFG = load_aviris3()
PX = 5.0
ND = av3.NODATA


def window(plume_at=None, amount=3000.0, n=200, noise=100.0, seed=0, extent=(12, 4)):
    """A window of pure noise, with a smooth plume stretching east from ``plume_at``."""
    rng = np.random.default_rng(seed)
    enh = rng.normal(0, noise, (n, n))
    if plume_at:
        r0, c0 = plume_at
        rr, cc = np.mgrid[:n, :n]
        blob = np.exp(-(((rr - r0) / extent[1]) ** 2) - ((cc - c0) / extent[0]) ** 2)
        enh += amount * np.where(cc >= c0, blob, 0)
    xy = np.arange(n) * PX + PX / 2
    return search.from_arrays(enh, np.full((n, n), noise), np.ones((n, n)), xy, xy[::-1])


# --- the search ---------------------------------------------------------------------------


def test_noise_alone_gives_no_candidate():
    for seed in range(5):
        assert search.candidates(window(seed=seed), (3.0, 0.0)) == []


def test_a_plume_is_found_and_starts_at_its_upwind_end():
    w = window(plume_at=(100, 80))
    (c,) = search.candidates(w, (3.0, 0.0))
    assert c.origin_x == pytest.approx(w.x[80], abs=2 * PX)
    assert c.origin_y == pytest.approx(w.y[100], abs=10 * PX)
    # With the wind reversed the other end is the start
    (back,) = search.candidates(w, (-3.0, 0.0))
    assert back.origin_x > c.origin_x + 8 * PX
    # Turned upside down, the same map holds nothing
    assert search.candidates(w, (3.0, 0.0), sign=-1) == []


def test_scattered_strong_pixels_do_not_add_up():
    # Five strong pixels on a path of weaker ones: joined only through the weak ones
    n = 40
    enh = np.random.default_rng(1).normal(0, 100, (n, n)).clip(-150, 150)
    enh[20, 5:15] = 250
    enh[20, 5:15:2] = 400
    xy = np.arange(n) * PX
    w = search.from_arrays(enh, np.full((n, n), 100.0), np.ones((n, n)), xy, xy[::-1])
    assert search.candidates(w, (1.0, 0.0)) == []


def test_the_products_uncertainty_raises_the_bar():
    w = window(plume_at=(100, 80), amount=900)
    assert search.candidates(w, (3.0, 0.0))
    loud = search.from_arrays(
        w.enhancement, np.full(w.enhancement.shape, 500.0), np.ones(w.enhancement.shape), w.x, w.y
    )
    assert search.candidates(loud, (3.0, 0.0)) == []


def test_nodata_and_flares_are_masked_in_every_layer():
    enh, unc, sns = (np.full((4, 4), v) for v in (10.0, 5.0, 1.0))
    enh[0, 0], unc[0, 1], sns[0, 2], unc[0, 3], sns[1, 0] = ND, ND, ND, -1, -1
    w = search.from_arrays(enh, unc, sns, np.arange(4.0), np.arange(4.0))
    assert (~w.valid).sum() == 5
    assert np.isnan(w.uncertainty[~w.valid]).all()


def test_an_empty_window_gives_nothing():
    a = np.full((10, 10), ND)
    w = search.from_arrays(a, a, a, np.arange(10.0), np.arange(10.0))
    assert search.candidates(w, (1.0, 0.0)) == []


# --- the rate -----------------------------------------------------------------------------


def test_ppm_m_to_mass():
    # Methane at 15 C and one atmosphere weighs about 0.678 kg/m3
    assert search.ppm_m_to_kg_m2(101325, 288.15) == pytest.approx(0.678e-6, rel=0.002)


def test_longest_extent():
    m = np.zeros((20, 20), bool)
    m[3, 2:12] = True
    assert search.longest_extent_m(m, 5.0) == pytest.approx(50.0)
    m[3:9, 2:10] = True
    assert search.longest_extent_m(m, 5.0) == pytest.approx((np.hypot(5, 9) + 1) * 5)


def test_rate_is_mass_over_length_times_wind():
    n = 100
    enh = np.zeros((n, n))
    enh[50, 20:40] = 1000.0
    xy = np.arange(n) * PX
    w = search.from_arrays(enh, np.full((n, n), 1.0), np.ones((n, n)), xy, xy[::-1])
    mask = enh > 0
    c = search.Candidate(outline=mask, score=99, n_strong=20, origin_x=0, origin_y=0)
    q = search.rate(w, [c], 4.0)
    mass = 20 * 1000 * search.ppm_m_to_kg_m2(101325, 288.15) * PX**2
    assert q.median_kg_hr == pytest.approx(mass / (20 * PX) * 4.0 * 3600, rel=0.05)
    assert q.lo_kg_hr < q.median_kg_hr < q.hi_kg_hr
    two = search.rate(w, [c, c], 4.0)
    assert two.median_kg_hr == pytest.approx(2 * q.median_kg_hr, rel=0.02)
    assert search.rate(w, [], 4.0) is None


# --- windows cut from granules -------------------------------------------------------------


def granule(folder, name, left, top, shape, value, crs=CRS, px=PX):
    paths = {}
    for i, part in enumerate(av3.LAYERS):
        p = folder / f"{name}_{part}.tif"
        with rasterio.open(p, "w", driver="GTiff", height=shape[0], width=shape[1], count=1,
                           dtype="float32", crs=crs, nodata=ND,
                           transform=from_origin(left, top, px, px)) as dst:  # fmt: skip
            dst.write(np.full(shape, value + i, "float32"), 1)
        paths[part] = str(p)
    return paths


def test_two_pieces_of_a_line_make_one_window(tmp_path):
    a = granule(tmp_path, "a", 600000, 4150000, (100, 100), 10)
    b = granule(tmp_path, "b", 600000, 4149500, (100, 100), 20)
    bounds = (600100, 4149300, 600300, 4149700)
    pieces = [av3.read_piece(p, bounds, CRS) for p in (a, b)]
    data, grid = av3.mosaic(pieces, bounds, CRS)
    assert data.shape == (3, 80, 40)
    assert (grid.c, grid.f, grid.a) == (600100, 4149700, PX)
    assert (data[0, :40] == 10).all() and (data[0, 40:] == 20).all()
    assert (data[2, 40:] == 22).all()


def test_a_window_past_the_edge_is_empty_there(tmp_path):
    a = granule(tmp_path, "a", 600000, 4150000, (100, 100), 10)
    bounds = (599900, 4149800, 600100, 4149900)
    data, _ = av3.mosaic([av3.read_piece(a, bounds, CRS)], bounds, CRS)
    assert (data[0, :, :20] == ND).all() and (data[0, :, 20:] == 10).all()
    far = (700000, 4149800, 700100, 4149900)
    assert av3.read_piece(a, far, CRS) is None
    with pytest.raises(ValueError, match="no piece"):
        av3.mosaic([], bounds, CRS)


def test_another_nodata_value_stops_the_read(tmp_path):
    p = granule(tmp_path, "a", 600000, 4150000, (10, 10), 1)
    with rasterio.open(p["CH4_ORT"], "r+") as dst:
        dst.nodata = 0
    with pytest.raises(ValueError, match="nodata"):
        av3.read_piece(p, (600000, 4149960, 600040, 4150000), CRS)


# --- the login -----------------------------------------------------------------------------


class Refusing:
    def get(self, url, **kw):
        class R:
            status_code, text, url = 401, '{"error":"invalid_token"}', "x"

            def close(self):
                pass

        return R()


def test_a_refused_or_missing_token_is_said_plainly(monkeypatch):
    with pytest.raises(av3.TokenError, match="invalid_token"):
        av3.signed_url(Refusing(), "https://example.test/a.tif")
    monkeypatch.delenv("EARTHDATA_TOKEN", raising=False)
    with pytest.raises(av3.TokenError, match="EARTHDATA_TOKEN"):
        av3.token_session()


# --- which flight lines --------------------------------------------------------------------


def record(ur, line, day, outline, files="https://x.test/"):
    ring = [{"Longitude": x, "Latitude": y} for x, y in outline.exterior.coords]
    return {
        "umm": {
            "GranuleUR": ur,
            "AdditionalAttributes": [
                {"Name": "FLIGHTLINE", "Values": [line]},
                {"Name": "Campaign", "Values": ["Test"]},
            ],
            "PGEVersionClass": {"PGEVersion": "v1.0.0"},
            "TemporalExtent": {"RangeDateTime": {"BeginningDateTime": f"{day}T20:00:00Z"}},
            "SpatialExtent": {
                "HorizontalSpatialDomain": {
                    "Geometry": {"GPolygons": [{"Boundary": {"Points": ring}}]}
                }
            },
            "RelatedUrls": [
                {"URL": f"{files}{ur}_{p}.tif", "Type": "GET DATA"}
                for p in ("CH4_ORT", "CH4_UNC_ORT", "CH4_SNS_ORT", "CO2_ORT", "CO2_UNC_ORT")
            ],
        }
    }


def degrees(geom):
    return gpd.GeoSeries([geom], crs=CRS).to_crs(4326).iloc[0]


LANDFILL = box(600000, 4150000, 601000, 4151000)


def lines_over(records, passes=(), plumes=()):
    sites = gpd.GeoDataFrame({"site_id": ["a"]}, geometry=[LANDFILL], crs=CRS)
    ov = pd.DataFrame(
        list(passes), columns=["site_id", "instrument", "acquired_utc", "usable", "scene_ids"]
    )
    ov["acquired_utc"] = pd.to_datetime(ov["acquired_utc"], utc=True)
    pts = [degrees(Point(p)) for p in plumes]
    pl = pd.DataFrame({"origin_lon": [p.x for p in pts], "origin_lat": [p.y for p in pts]})
    return av3.landfill_lines(av3.scenes(records), sites, ov, pl, CRS)


def test_pieces_are_joined_before_coverage_is_judged():
    west = degrees(box(590000, 4140000, 600500, 4160000))
    east = degrees(box(600500, 4140000, 610000, 4160000))
    both = [
        record("g1", "AV320240101t200000", "2024-01-01", west),
        record("g2", "AV320240101t200000", "2024-01-01", east),
    ]
    out = lines_over(both)
    assert out["line"].tolist() == ["av320240101t200000"]
    assert out["role"].tolist() == [av3.UNSEARCHED]
    assert out["coverage_frac"].iloc[0] == pytest.approx(1, abs=1e-3)
    assert lines_over(both[:1]).empty


def test_a_line_is_for_the_test_only_when_carbon_mapper_searched_it():
    g = [record("g", "AV320240101t200000", "2024-01-01", degrees(LANDFILL.buffer(9000)))]

    def role(usable, ids):
        return lines_over(g, [("a", "aircraft", "2024-01-01T19:00Z", usable, ids)])["role"].iloc[0]

    assert role(True, ["av320240101t200000", "GAO1"]) == av3.TEST
    assert role(True, ["GAO1"]) == av3.OTHER_LINE
    assert role(False, ["av320240101t200000"]) == av3.NOT_USABLE
    # Another instrument's pass that day is not a search of this flight
    emit = [("a", "emit", "2024-01-01T19:00Z", True, ["e"])]
    assert lines_over(g, emit)["role"].iloc[0] == av3.UNSEARCHED


def test_a_control_place_keeps_away_from_landfills_and_plumes():
    line = LANDFILL.buffer(9000)
    need = CFG.window.min_line_coverage
    dx, dy = av3.control_offset(LANDFILL, line, LANDFILL, MultiPoint(), CFG.controls, need)
    assert np.hypot(dx, dy) == 4000  # 3 km clear of an outline 1 km across
    plume = MultiPoint([Point(LANDFILL.centroid.x + dx, LANDFILL.centroid.y + dy)])
    moved = av3.control_offset(LANDFILL, line, LANDFILL, plume, CFG.controls, need)
    assert moved != (dx, dy)
    assert av3.control_offset(LANDFILL, LANDFILL, LANDFILL, plume, CFG.controls, need) is None


# --- the test itself -----------------------------------------------------------------------


def plume_rows(*rows):
    cols = ["plume_id", "site_id", "attribution", "q_kg_hr", "q_sigma_kg_hr"]
    return pd.DataFrame(rows, columns=cols).assign(
        source="carbonmapper", acquired_utc=pd.Timestamp("2024-01-01T20:00Z")
    )


def test_listed_plumes_come_from_the_same_flight_line_with_or_without_a_rate():
    out = check.listed_plumes(
        plume_rows(
            ("av3x-A", "a", "inside", 100.0, 30.0),
            ("av3x-B", "a", "buffer", 200.0, 40.0),
            ("GAOy-A", "a", "inside", 900.0, 90.0),
            ("av3z-A", "a", "inside", np.nan, np.nan),
            ("av3w-A", "a", "ambiguous", 50.0, 5.0),
            ("av3v-A", "a", "nearby", 50.0, 5.0),
            ("av3u-A", "a", "inside", 70.0, 7.0),
            ("av3u-B", "a", "ambiguous", 50.0, 5.0),
        )
    ).set_index("line")
    # Beside an ambiguous plume the two sums would not be of the same plumes
    assert out.loc["av3u", "label"] == "listed" and np.isnan(out.loc["av3u", "cm_q"])
    assert out.loc["av3x", ["label", "cm_q", "cm_sigma"]].tolist() == ["listed", 300.0, 50.0]
    assert out.loc["av3z", "label"] == "listed" and np.isnan(out.loc["av3z", "cm_q"])
    assert out.loc["av3w", "label"] == "unclear"
    assert "av3v" not in out.index


def image_rows(*rows):
    base = {"site_id": "a", "day": "2024-01-01", "found": True, "q": 1.0, "q_lo": 1.0,
            "q_hi": 1.0, "cm_q": np.nan, "cm_sigma": np.nan}  # fmt: skip
    return pd.DataFrame([base | {"status": s, "label": label} for s, label in rows])


@pytest.mark.parametrize(
    ("rows", "known", "label"),
    [
        ([("tested", "none")], False, "none"),
        ([("tested", "none")], True, "unclear"),  # another aircraft or satellite lists one
        ([("tested", "none"), ("tested", "listed")], True, "listed"),
        ([("tested", "none"), (check.MASKED, "listed")], True, "unclear"),
        ([("tested", "unclear")], True, "unclear"),
    ],
)
def test_a_day_is_plume_free_only_when_nothing_lists_a_plume(rows, known, label):
    seen = {("a", "2024-01-01")} if known else set()
    assert check.by_day(image_rows(*rows), seen)["label"].tolist() == [label]


def test_a_day_with_no_tested_image_is_not_counted():
    assert check.by_day(image_rows((check.MASKED, "listed")), set()).empty


def test_a_moved_control_place_is_read_again():
    assert av3.control_file("a", "l", 1000, -4000) != av3.control_file("a", "l", 1000, 4000)


def days(listed=20, found=20, none=18, false=0, overlap=20, ratio=1.0):
    rows = [
        {"site_id": "a", "day": str(i), "label": "listed", "found": i < found,
         "q": 100 * ratio if i < found else np.nan, "cm_q": 100.0 if i < found else np.nan,
         "overlap": (i < overlap) if i < found else None}
        for i in range(listed)
    ]  # fmt: skip
    rows += [
        {"site_id": "b", "day": str(i), "label": "none", "found": i < false, "q": np.nan,
         "cm_q": np.nan, "overlap": None}
        for i in range(none)
    ]  # fmt: skip
    return pd.DataFrame(rows)


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({}, "pass"),
        ({"found": 16}, "pass"),
        ({"found": 15}, "fail"),
        ({"false": 1}, "pass"),
        ({"false": 2}, "fail"),
        ({"overlap": 15}, "fail"),
        ({"ratio": 1.6}, "fail"),
        ({"ratio": 0.6}, "fail"),
        ({"none": 14}, "not judged"),
        ({"listed": 14, "found": 14}, "not judged"),
    ],
)
def test_the_rule(change, status):
    assert check.judge(days(**change), 70, CFG).status == status


def test_too_few_controls_or_rates_is_never_a_pass():
    assert check.judge(days(), CFG.controls.min_controls - 1, CFG).status == "not judged"
    few = days()
    few.loc[few.index[9:], "overlap"] = None
    assert check.judge(few, 70, CFG).status == "fail"


def test_a_plume_from_a_neighbour_is_not_the_landfills():
    w = window(plume_at=(100, 80))
    outline = box(0, 0, w.x[-1], w.y[0])
    ours = check.test_image(w, outline, (3, 0), lambda x, y: "inside", CFG, 0.8)
    assert len(ours.owned) == 1 and ours.score > 10 and ours.flipped == 0
    other = check.test_image(w, outline, (3, 0), lambda x, y: "none", CFG, 0.8)
    assert other.owned == () and other.score == 0
    unclear = check.test_image(w, outline, (3, 0), lambda x, y: "ambiguous", CFG, 0.8)
    assert unclear.owned == () and unclear.ambiguous == 1
    past = box(0, 0, 3 * w.x[-1], w.y[0]).buffer(1)
    assert check.test_image(w, past, (3, 0), lambda x, y: "inside", CFG, 0.8).status == "tested"


def test_a_masked_landfill_is_not_tested_and_a_loud_control_is_dropped():
    w = window()
    outline = box(100, 100, 400, 400)
    holes = w.enhancement.copy()
    holes[w.inside(outline)] = ND
    ones = np.ones(holes.shape)
    masked = search.from_arrays(holes, 100 * ones, ones, w.x, w.y)
    res = check.test_image(masked, outline, (3, 0), lambda x, y: "inside", CFG, 0.8)
    assert res.status == check.MASKED
    args = dict(buffer_m=500, min_valid=0.8)
    assert check.control_score(w, outline, (3, 0), 100.0, CFG, **args) == 0
    assert np.isnan(check.control_score(w, outline, (3, 0), 40.0, CFG, **args))
    assert np.isnan(check.control_score(masked, outline, (3, 0), 100.0, CFG, **args))


def test_the_whole_run_on_made_up_images(tmp_path, capsys):
    """Granule list to report: a landfill with a plume in the image and in Carbon Mapper's list."""
    project = load_project().model_copy(
        update={
            "paths": load_project().paths.model_copy(
                update={k: tmp_path / k for k in ("raw", "interim", "processed", "reports")}
            )
        }
    )
    interim, raw = tmp_path / "interim", tmp_path / "raw"
    interim.mkdir()
    sites = gpd.GeoDataFrame(
        {"site_id": ["a"]}, geometry=[box(600000, 4150000, 600500, 4150500)], crs=CRS
    )
    sites.to_crs(4326).to_parquet(interim / "sites.parquet")
    line = "AV320240101t200000"
    pd.DataFrame(
        {
            "site_id": ["a"], "instrument": ["aircraft"], "usable": [True],
            "acquired_utc": pd.to_datetime(["2024-01-01T20:00Z"]), "scene_ids": [[line.lower()]],
        }
    ).to_parquet(interim / "overpasses.parquet")  # fmt: skip
    o = degrees(Point(600200, 4150250))
    plume_rows((f"{line.lower()}-A", "a", "inside", 500.0, 150.0)).assign(
        origin_lon=o.x, origin_lat=o.y
    ).to_parquet(interim / "plumes_attributed.parquet")

    # One granule, 14 km across at 20 m, with a plume at the landfill
    left, top, n = 594000, 4157000, 700
    rng = np.random.default_rng(0)
    enh = rng.normal(0, 100, (n, n))
    r0, c0 = int((top - 4150250) / 20), int((600200 - left) / 20)
    rr, cc = np.mgrid[:n, :n]
    enh += np.where(cc >= c0, 4000 * np.exp(-(((rr - r0) / 2) ** 2) - ((cc - c0) / 8) ** 2), 0)
    files = tmp_path / "files"
    files.mkdir()
    paths = granule(files, "g", left, top, (n, n), 1.0, px=20)
    for part, values in (("CH4_ORT", enh), ("CH4_UNC_ORT", np.full((n, n), 90.0))):
        with rasterio.open(paths[part], "r+") as dst:
            dst.write(values.astype("float32"), 1)
    outline = degrees(box(left, top - n * 20, left + n * 20, top))
    folder = raw / "aviris3" / "aviris3-20260101T000000Z"
    folder.mkdir(parents=True)
    (folder / "granules.json").write_text(json.dumps([record("g", line, "2024-01-01", outline)]))
    (folder / "manifest.json").write_text("{}")

    counts = av3.write_tables(project)
    assert counts["landfill_days_for_the_test"] == counts["control_places"] == 1
    assert not (interim / "footprints").exists() and not (interim / "plumes").exists()
    lines = av3.read_lines(project)
    with pytest.raises(FileNotFoundError, match="no AVIRIS-3 image"):
        check.run(project, tmp_path / "reports")

    def refuse(url):
        raise av3.TokenError("refused")

    with pytest.raises(av3.TokenError):
        av3.fetch_windows(project, lines, resolve=refuse)
    assert not list((raw / av3.WINDOWS).rglob("manifest.json"))

    got = av3.fetch_windows(project, lines, resolve=lambda u: str(files / u.rsplit("/", 1)[-1]))
    assert got == {"windows": 2, "failed": 0}
    assert av3.planned(project, lines) == []  # nothing is read twice
    winds = raw / av3.WINDS / "aviris3-winds-20260101T000000Z"
    winds.mkdir(parents=True)
    row = {"site_id": "a", "line": line.lower(), "u10": 3.0, "v10": 0.0}
    (winds / "winds.json").write_text(json.dumps([row]))
    (winds / "manifest.json").write_text("{}")

    v = check.run(project, tmp_path / "reports")
    assert v.status == check.NOT_JUDGED  # one day is far too few
    assert (v.counts["days_listed"], v.counts["days_listed_found"]) == (1, 1)
    assert v.counts["days_rate"] == 1 and v.counts["controls"] == 1
    (report,) = (tmp_path / "reports" / "aviris3").glob("*.md")
    text = report.read_text()
    assert "NOT JUDGED" in text and "500" not in text  # no Carbon Mapper value in the report
