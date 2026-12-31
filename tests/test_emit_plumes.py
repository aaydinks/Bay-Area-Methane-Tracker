"""NASA's EMIT plume complexes as detections (ADR 0061), with no network and no login.

``emit_ch4plm.json`` is one recorded catalogue record (complex 3416, 2024-08-07, over Newby
Island). ``emit_ch4plmmeta.json`` is a hand-made metadata file in the layout of NASA's: the
numbers in it are invented. The seven real files under ``datasets/emit/plume_metadata`` check
that the layout is NASA's own.
"""

import copy
import json
import math
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from methanewatch import config
from methanewatch.attribution import attribute_plumes, classify_outline
from methanewatch.coverage import build
from methanewatch.ingest import emit, pipeline
from methanewatch.provenance import PullManifest
from methanewatch.publish import snapshot

FX = Path(__file__).parent / "fixtures"
REAL = Path(__file__).parents[1] / "datasets" / "emit" / "plume_metadata"
UTM = "EPSG:32610"
WIDE = [-123.64, 36.74, -120.05, 38.93]
KW = {"buffer_m": 500, "search_radius_m": 5000}
# One square landfill and the day of each scene; every scene covers it
SITE = box(590000, 4146000, 591000, 4147000)
ON_SITE = box(590800, 4146000, 593000, 4147000)  # touches it; the middle is 900 m outside


def record(number, day, outline=ON_SITE, second="172838"):
    """The recorded catalogue record under another number, day and outline (UTM 10N)."""
    r = copy.deepcopy(json.loads((FX / "emit_ch4plm.json").read_text())[0])
    u = r["umm"]
    stamp = f"{day.replace('-', '')}T{second}"
    old, new = u["GranuleUR"], f"EMIT_L2B_CH4PLM_002_{stamp}_{number:06d}"
    u["GranuleUR"] = new
    u["TemporalExtent"] = {"SingleDateTime": f"{day}T{second[:2]}:{second[2:4]}:{second[4:]}Z"}
    for a in u["AdditionalAttributes"]:
        if a["Name"] == "PLUME_ID":
            a["Values"] = [str(number)]
    for link in u["RelatedUrls"]:
        link["URL"] = link["URL"].replace(old[-22:], new[-22:])
    ll = gpd.GeoSeries([outline], crs=UTM).to_crs("EPSG:4326").iloc[0]
    u["SpatialExtent"]["HorizontalSpatialDomain"]["Geometry"]["GPolygons"][0]["Boundary"] = {
        "Points": [{"Longitude": x, "Latitude": y} for x, y in ll.exterior.coords]
    }
    return r


def meta(number, q=1000.0, sigma=200.0):
    m = json.loads((FX / "emit_ch4plmmeta.json").read_text())
    m["features"][0]["properties"].update(
        {"Plume ID": f"CH4_PlumeComplex-{number}", emit.RATE: q, emit.RATE_SIGMA: sigma}
    )
    return m


def search(raw, stamp, records, bbox=WIDE, start="2022-08-01", end="2026-12-30", name=emit.PLM):
    man = PullManifest.start(
        f"emit-{name.lower()}", "fixture", {"bbox": bbox, "start": start, "end": end}
    )
    man.pull_id = f"emit-{name.lower()}-{stamp}"
    d = raw / "emit" / man.pull_id
    d.mkdir(parents=True)
    (d / "granules.json").write_text(json.dumps(records))
    man.finish(d, [d / "granules.json"], n_records=len(records))
    return d


class Answer:
    def __init__(self, status, body=None):
        self.status_code, self.text = status, json.dumps(body)

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise OSError(self.status_code)


class Session:
    """Answers by plume number: a metadata file, or an HTTP status."""

    def __init__(self, answers):
        self.answers = answers

    def get(self, url, timeout):
        a = self.answers[int(url.rsplit("_", 1)[-1].removesuffix(".json"))]
        return Answer(a) if isinstance(a, int) else Answer(200, a)


# --- Complexes NASA took back ---------------------------------------------------------------


def test_a_complex_missing_from_the_newest_search_is_kept_and_marked(tmp_path):
    a, b = record(1, "2024-08-07"), record(2, "2024-08-07")
    pulls = [
        search(tmp_path, "20261120T000000Z", [a, b]),
        search(tmp_path, "20261130T000000Z", [a, b]),
        search(tmp_path, "20261207T000000Z", [a]),
        search(tmp_path, "20261210T000000Z", [a]),
    ]
    out = emit.complexes(pulls).set_index("plume_id")
    kept, gone = out.loc["emit-1-2024-08-07"], out.loc["emit-2-2024-08-07"]
    assert (kept["listed"], kept["last_listed"]) == (True, "2026-12-10")
    assert pd.isna(kept["first_missing"])
    assert not gone["listed"]
    assert (gone["last_listed"], gone["first_missing"]) == ("2026-11-30", "2026-12-07")
    # The table as it stood before the change still lists both
    assert emit.complexes(pulls[:2])["listed"].all()
    # Only a listed complex becomes a plume
    assert emit.complex_plumes(emit.complexes(pulls), {}, UTM)["plume_id"].tolist() == [
        "emit-1-2024-08-07"
    ]


@pytest.mark.parametrize(
    "later",
    [
        {"bbox": [-122.8, 38.0, -121.8, 38.4]},  # a smaller area that leaves it out
        {"start": "2025-01-01"},
        {"end": "2024-08-07"},  # a search may stop at the start of its last day
    ],
)
def test_a_search_that_would_not_return_a_complex_does_not_withdraw_it(tmp_path, later):
    first = search(tmp_path, "20261130T000000Z", [record(1, "2024-08-07")])
    other = record(2, "2025-06-01")
    second = search(tmp_path, "20261207T000000Z", [other], **later)
    assert emit.complexes([first, second])["listed"].all()


def test_an_empty_answer_withdraws_nothing_and_a_complex_can_come_back(tmp_path):
    a, b = record(1, "2024-08-07"), record(2, "2024-08-07")
    pulls = [
        search(tmp_path, "20261130T000000Z", [a, b]),
        search(tmp_path, "20261207T000000Z", []),
    ]
    assert emit.complexes(pulls)["listed"].all()
    pulls.append(search(tmp_path, "20261208T000000Z", [a]))
    pulls.append(search(tmp_path, "20261209T000000Z", [a, b]))
    assert emit.complexes(pulls[:3])["listed"].tolist() == [True, False]
    assert emit.complexes(pulls)["listed"].all()


# --- NASA's metadata files -------------------------------------------------------------------


def test_the_rate_is_read_as_given_and_na_stays_missing():
    name = "EMIT_L2B_CH4PLM_002_20240807T172838_003416"
    assert emit.rate(json.loads((FX / "emit_ch4plmmeta.json").read_text()), name) == (1000, 200)
    assert all(math.isnan(v) for v in emit.rate(meta(3416, "NA", "NA"), name))
    with pytest.raises(ValueError, match="is about CH4_PlumeComplex-1"):
        emit.rate(meta(1), name)
    for bad in ("1000", -5.0, None, math.nan):
        with pytest.raises(ValueError, match="unexpected Emissions Rate"):
            emit.rate(meta(3416, bad), name)
    changed = meta(3416)
    del changed["features"][0]["properties"][emit.RATE]
    with pytest.raises(KeyError):
        emit.rate(changed, name)


def test_nasas_own_files_have_the_fields_read():
    rates = {p.stem: emit.rate(json.loads(p.read_text()), p.stem) for p in REAL.glob("*.json")}
    assert len(rates) == 7
    given = {k: v for k, v in rates.items() if not math.isnan(v[0])}
    assert given == {
        "EMIT_L2B_CH4PLM_002_20230818T210019_001125": pytest.approx((2803.1165, 290.8773))
    }


def test_a_refused_login_saves_nothing(tmp_path):
    records = [record(1, "2024-08-07"), record(2, "2024-08-07")]
    with pytest.raises(PermissionError, match="nothing was saved"):
        emit.pull_plume_metadata(records, tmp_path, Session({1: meta(1), 2: 401}))
    assert not (tmp_path / "emit").exists()


def test_a_file_nasa_no_longer_holds_is_recorded(tmp_path):
    records = [record(1, "2024-08-07"), record(2, "2024-08-07"), record(1, "2024-08-07")]
    pull = emit.pull_plume_metadata(records, tmp_path, Session({1: meta(1), 2: 404}))
    man = json.loads((pull / "manifest.json").read_text())
    gone = {"EMIT_L2B_CH4PLM_002_20240807T172838_000002": 404}
    assert man["params"] == {"n_asked": 2, "not_available": gone}
    assert man["n_records"] == 1 and len(man["files"]) == 1
    assert list(emit.load_plume_metadata([pull])) == ["EMIT_L2B_CH4PLM_002_20240807T172838_000001"]


# --- Attribution by outline -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("outline", "site", "label"),
    [
        (box(900, 0, 4000, 1000), "a", "inside"),
        (box(1400, 0, 4000, 1000), "a", "buffer"),
        (box(1600, 0, 4000, 1000), "a", "nearby"),
        (box(0, 9000, 1000, 9500), None, "none"),
        (box(500, 0, 8600, 1000), "a", "ambiguous"),  # b is 400 m from its edge
        (box(500, 0, 9200, 1000), "a", "ambiguous"),  # touches both; overlaps a the most
        (box(0, -900, 1000, 10), "a", "ambiguous"),  # touches a, 300 m from the compost yard
    ],
)
def test_classify_outline(outline, site, label):
    sites = {"a": box(0, 0, 1000, 1000), "b": box(9000, 0, 10000, 1000)}
    compost = {"compost": box(0, -1400, 200, -1200)}
    got = classify_outline(outline, sites, compost, **KW)
    assert (got.site_id, got.label) == (site, label)


def test_only_plumes_with_an_outline_go_by_it():
    lon, lat = gpd.GeoSeries([ON_SITE.centroid], crs=UTM).to_crs("EPSG:4326").iloc[0].coords[0]
    wkt = gpd.GeoSeries([ON_SITE], crs=UTM).to_crs("EPSG:4326").to_wkt().iloc[0]
    plumes = pd.DataFrame({"origin_lon": [lon] * 2, "origin_lat": lat, "outline_wkt": [wkt, None]})
    sites = gpd.GeoDataFrame({"site_id": ["a"]}, geometry=[SITE], crs=UTM)
    out = attribute_plumes(plumes, sites, sites.iloc[0:0], metric_crs=UTM, **KW)
    assert out["attribution"].tolist() == ["inside", "nearby"]


# --- From the saved downloads to the detections ----------------------------------------------

DAYS = ["2025-03-01", "2025-03-05", "2025-03-09", "2025-03-13", "2025-03-17", "2025-03-21"]


def project_on(tmp_path):
    base = config.load_project()
    paths = {k: tmp_path / k for k in ("raw", "interim")}
    project = base.model_copy(update={"paths": base.paths.model_copy(update=paths)})
    interim = tmp_path / "interim"
    (interim / "plumes").mkdir(parents=True)
    gpd.GeoDataFrame({"site_id": ["a"], "tier": ["pilot"]}, geometry=[SITE], crs=UTM).to_crs(
        "EPSG:4326"
    ).to_parquet(interim / "sites.parquet")
    template = json.loads((FX / "emit_ch4enh.json").read_text())[0]
    ll = gpd.GeoSeries([box(580000, 4136000, 601000, 4157000)], crs=UTM).to_crs("EPSG:4326")
    scenes = []
    for i, day in enumerate(DAYS):
        r = copy.deepcopy(template)
        u = r["umm"]
        u["GranuleUR"], u["CloudCover"] = f"EMIT_L2B_CH4ENH_002_{i}", 5
        span = u["TemporalExtent"]["RangeDateTime"]
        span.update({k: f"{day}T17:28:26Z" for k in span})
        u["SpatialExtent"]["HorizontalSpatialDomain"]["Geometry"]["GPolygons"][0]["Boundary"] = {
            "Points": [{"Longitude": x, "Latitude": y} for x, y in ll.iloc[0].exterior.coords]
        }
        scenes.append(r)
    search(tmp_path / "raw", "20261230T000000Z", scenes, name=emit.ENH)
    # Carbon Mapper: a rated plume, one with no rate, and one tagged with another sector
    lon, lat = gpd.GeoSeries([SITE.centroid], crs=UTM).to_crs("EPSG:4326").iloc[0].coords[0]
    pd.DataFrame(
        {
            "plume_id": ["cm-rated", "cm-no-rate", "cm-other"],
            "source": "carbonmapper",
            "instrument": "emit",
            "acquired_utc": pd.to_datetime([f"{d}T17:28:26Z" for d in DAYS[:3]], utc=True),
            "origin_lon": lon,
            "origin_lat": lat,
            "q_kg_hr": [700.0, None, 900.0],
            "q_sigma_kg_hr": [70.0, None, 90.0],
            "data_version": "v3",
            "ipcc_sector": ["Solid Waste (6A)", "Solid Waste (6A)", "Other"],
            "pull_id": "cm",
        }
    ).to_parquet(interim / "plumes" / "carbonmapper.parquet")
    return project, interim


def detections(interim):
    det = pd.read_parquet(interim / "detections.parquet")
    return {f"{r.acquired_utc:%Y-%m-%d}": r.q_obs_kg_hr for r in det.itertuples() if r.detected}


def test_nasas_plumes_count_once_and_only_where_carbon_mapper_has_none(tmp_path, monkeypatch):
    project, interim = project_on(tmp_path)
    raw = tmp_path / "raw"
    listed = [record(i + 1, day) for i, day in enumerate(DAYS[:5])]  # one a day, five days
    withdrawn = record(6, DAYS[5])
    search(raw, "20261130T000000Z", [*listed, withdrawn])
    search(raw, "20261207T000000Z", listed)

    # Before the metadata files are read: no plume table, and Carbon Mapper's detections alone,
    # one of them with no rate (decision record 0064)
    pipeline.write_emit(project)
    assert not (interim / "plumes" / "emit-v2.parquet").exists()
    counts = build.build(project)
    assert "emit_plumes_repeated" not in counts
    assert detections(interim) == pytest.approx({DAYS[0]: 700.0, DAYS[1]: math.nan}, nan_ok=True)
    before = pd.read_parquet(interim / "detections.parquet")

    # Day 1-3: Carbon Mapper has a plume. Day 4: NASA alone, with a rate. Day 5: NASA, no rate.
    # Day 6: a rate, but NASA has taken the complex back.
    answers = {i: meta(i) for i in range(1, 7)} | {5: meta(5, "NA", "NA")}
    monkeypatch.setattr(emit, "earthdata_session", lambda: Session(answers))
    done = pipeline.ingest_emit_plumes(project)
    assert done["emit_complexes_by_rate"] == {"given": 4, "not-given": 1}
    assert (done["emit_plume_complexes"], done["emit_complexes_withdrawn"]) == (6, 1)

    counts = build.build(project)
    assert counts["emit_plumes_repeated"] == 3 and counts["detections"] == 4
    assert detections(interim) == pytest.approx(
        {DAYS[0]: 700.0, DAYS[1]: math.nan, DAYS[3]: 1000.0, DAYS[4]: math.nan}, nan_ok=True
    )
    repeated = pd.read_parquet(interim / "emit_plumes_repeated.parquet").set_index("plume_id")
    assert repeated["same_as"].tolist() == ["cm-rated", "cm-no-rate", "cm-other"]
    assert pd.read_parquet(interim / "unmatched_plumes.parquet").empty
    # Every other pass is untouched
    after = pd.read_parquet(interim / "detections.parquet")
    other = ~before["acquired_utc"].dt.strftime("%Y-%m-%d").isin([DAYS[3], DAYS[4]])
    pd.testing.assert_frame_equal(before[other], after[other])

    # The snapshot reads every complex NASA still lists, set aside or not
    sites = gpd.read_parquet(interim / "sites.parquet")
    shown = snapshot._emit_complexes(project, interim, sites)
    assert len(shown) == 5 and set(shown["attribution"]) == {"inside"}

    # Rebuilt without the metadata pull, the tables go back to what they were
    for f in (raw / "emit").glob("emit-ch4plmmeta-*/*"):
        f.unlink()
    pipeline.write_emit(project)
    build.build(project)
    assert not (interim / "emit_plumes_repeated.parquet").exists()
    pd.testing.assert_frame_equal(before, pd.read_parquet(interim / "detections.parquet"))
