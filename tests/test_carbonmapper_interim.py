"""Carbon Mapper scenes and plumes -> interim tables, on synthetic rows (no real data)."""

import json

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box, mapping

from methanewatch import datasets, schemas
from methanewatch.attribution import attribute_plumes
from methanewatch.ingest import carbonmapper


def _item(scene_id, platform, when, version="v3e"):
    return {
        "id": scene_id,
        "geometry": mapping(box(-122.1, 37.4, -121.9, 37.5)),
        "properties": {"datetime": when, "platform": platform, "version": version},
    }


def test_load_scenes_merges_collections_and_footprints_drop_emit(tmp_path):
    (tmp_path / "scenes_l2b-ch4-mf-v1.json").write_text(
        json.dumps([_item("g1", "gao", "2023-03-27T20:01:00Z", "v1")])
    )
    (tmp_path / "scenes_l2b-ch4-mfa-v3e.json").write_text(
        json.dumps(
            [
                _item("t1", "tan", "2025-05-01T19:00:00+00:00"),
                _item("t1", "tan", "2025-05-01T19:00:00+00:00"),  # same scene twice
                _item("e1", "iss", "2024-08-07T17:28:38Z"),
                _item("a1", "av3", "2024-04-08T21:26:19Z"),
            ]
        )
    )
    scenes = carbonmapper.load_scenes(tmp_path)
    assert sorted(scenes["scene_id"]) == ["a1", "e1", "g1", "t1"]

    fp = carbonmapper.footprints(scenes).set_index("scene_id")
    assert "e1" not in fp.index  # EMIT passes come from NASA's scene list
    assert fp.loc["g1", "instrument"] == "aircraft"
    assert fp.loc["a1", "instrument"] == "aircraft"
    assert fp.loc["t1", "instrument"] == "tanager1"
    assert (fp["valid_frac"] == 1.0).all()
    assert str(fp["acquired_utc"].dt.tz) == "UTC"
    assert fp.loc["g1", "data_version"] == "v1"


def test_a_tanager_scene_counts_under_either_platform_code(tmp_path):
    # Carbon Mapper renamed the code in its scene records on 2026-12-02
    (tmp_path / "scenes_l2b-ch4-mfa-v3e.json").write_text(
        json.dumps(
            [
                _item("t1", "tan", "2025-05-01T19:00:00+00:00"),
                _item("t2", "tan-1", "2026-07-14T20:24:00+00:00"),
                _item("t3", "TAN-1", "2026-09-22T20:20:00+00:00"),
                _item("t4", "tan-2", "2026-10-19T19:05:00+00:00"),  # the second platform
            ]
        )
    )
    fp = carbonmapper.footprints(carbonmapper.load_scenes(tmp_path)).set_index("scene_id")
    assert fp["instrument"].to_dict() == dict.fromkeys(["t1", "t2", "t3", "t4"], "tanager1")


def test_an_unknown_platform_code_stops_the_build_instead_of_dropping_scenes(tmp_path):
    (tmp_path / "scenes_l2b-ch4-mfa-v3e.json").write_text(
        json.dumps(
            [
                _item("t1", "tan", "2025-05-01T19:00:00+00:00"),
                _item("x1", "tan-9", "2027-01-01T19:00:00+00:00"),
            ]
        )
    )
    scenes = carbonmapper.load_scenes(tmp_path)
    with pytest.raises(ValueError, match=r"unknown Carbon Mapper platform codes.*tan-9"):
        carbonmapper.footprints(scenes)


def _plume_rows():
    return pd.DataFrame(
        {
            "plume_id": ["GAO-1", "tan-1", "emi-1"],
            "datetime": ["2023-03-27T20:01:00Z", "2025-05-01T19:00:00Z", "2024-08-07T17:28:38Z"],
            "instrument": ["GAO", "tan", "emi"],
            "platform": ["Global Airborne Observatory", "Tanager", "ISS"],
            "plume_longitude": [-121.941, -121.941, -122.5],
            "plume_latitude": [37.459, 37.459, 38.2],
            "emission_auto": [450.0, None, 900.0],
            "emission_uncertainty_auto": [120.0, None, 300.0],
            "emission_version": ["v1", "v3e", "v3d"],
            "ipcc_sector": ["Solid Waste (6A)"] * 3,
        }
    )


def test_plumes_map_instruments_and_keep_versions():
    out = carbonmapper.plumes(_plume_rows(), "carbonmapper-test").set_index("plume_id")
    assert out.loc["GAO-1", "instrument"] == "aircraft"
    assert out.loc["tan-1", "instrument"] == "tanager1"
    assert out.loc["emi-1", "instrument"] == "emit"
    assert out.loc["GAO-1", "data_version"] == "v1"
    assert pd.isna(out.loc["tan-1", "q_kg_hr"])  # no published rate: reported, not modelled
    assert str(out["acquired_utc"].dt.tz) == "UTC"
    assert (out["source"] == "carbonmapper").all()


def test_plumes_pass_schema_after_attribution():
    plumes = carbonmapper.plumes(_plume_rows(), "carbonmapper-test")
    site = gpd.GeoDataFrame(
        {"site_id": ["newby"]}, geometry=[box(-121.945, 37.455, -121.937, 37.463)], crs="EPSG:4326"
    )
    nb = gpd.GeoDataFrame({"name": []}, geometry=[], crs="EPSG:4326")
    out = attribute_plumes(
        plumes, site, nb, buffer_m=500, search_radius_m=5000, metric_crs="EPSG:32610"
    )
    schemas.plumes.validate(out)
    assert out.set_index("plume_id").loc["GAO-1", "attribution"] == "inside"


def test_plumes_refuse_unknown_codes_and_repeats():
    rows = _plume_rows()
    with pytest.raises(ValueError, match="unknown"):
        carbonmapper.plumes(rows.assign(instrument=["GAO", "xyz", "emi"]), "p")
    with pytest.raises(ValueError, match="more than once"):
        carbonmapper.plumes(pd.concat([rows, rows.iloc[:1]]), "p")


def test_no_emit_scene_inside_the_outage():
    # EMIT was off from 2022-09-13 to 2023-01-06. No scene there means the outage
    # already counts as "no look", not as a look with no plume.
    scenes = gpd.read_file("datasets/emit/scenes.geojson")
    assert not datasets.in_emit_outage(pd.to_datetime(scenes["acquired_utc"], utc=True)).any()


class _Response:
    def __init__(self, text="", payload=None):
        self.text = text
        self._payload = payload

    def json(self):
        return self._payload


def _fake_api(monkeypatch, listed, scenes_by_collection, calls):
    """Stand in for the API: no plumes, the collection list, one page per collection."""

    def get(client, path, params):
        calls.append((path, dict(params)))
        if path == "/catalog/plume-csv":
            return _Response(text="plume_id,datetime,modified\n")
        if path == "/stac/collections":
            return _Response(payload={"collections": [{"id": i} for i in listed]})
        items = scenes_by_collection.get(dict(params)["collections"], [])
        return _Response(payload={"features": items, "numberMatched": len(items)})

    monkeypatch.setattr(carbonmapper, "_get", get)


def _pull(tmp_path):
    start, end = pd.Timestamp("2022-08-01").date(), pd.Timestamp("2026-12-29").date()
    return carbonmapper.pull((-122.2, 37.3, -121.8, 37.6), start, end, tmp_path / "raw")


def test_the_pull_searches_every_methane_scene_collection_the_api_lists(tmp_path, monkeypatch):
    # The API lists a collection per processing version. A version added after the code was
    # written (here v3g) and an older one nobody had listed (mf-j001) must both be searched.
    listed = [
        "l2b-ch4",  # the parent collection: no dash after "ch4", so not a scene collection
        "l2b-ch4-mfa-v3g",
        "l2b-ch4-mfa-v3e",
        "l2b-ch4-mf-j001",
        "l2b-co2-mfa-v3e",
        "l3a-ime-ch4-mfa-v3g",
        "l2b-rgb-v3g",
    ]
    scenes = {
        "l2b-ch4-mfa-v3e": [_item("t1", "tan-1", "2026-10-18T18:56:21Z")],
        "l2b-ch4-mfa-v3g": [
            _item("t1", "tan-1", "2026-10-18T18:56:21Z", "v3g"),  # also in v3e: one scene
            _item("t2", "tan-2", "2026-11-25T18:45:29Z", "v3g"),
        ],
        "l2b-ch4-mf-j001": [_item("g1", "gao", "2024-04-09T19:00:00Z", "j001")],
    }
    calls = []
    _fake_api(monkeypatch, listed, scenes, calls)
    pull_dir = _pull(tmp_path)

    searched = [params["collections"] for path, params in calls if path == "/stac/search"]
    assert searched == ["l2b-ch4-mf-j001", "l2b-ch4-mfa-v3e", "l2b-ch4-mfa-v3g"]
    manifest = json.loads((pull_dir / "manifest.json").read_text())
    assert manifest["params"]["scene_collections"] == searched
    assert sorted(p.name for p in pull_dir.glob("scenes_*.json")) == [
        f"scenes_{c}.json" for c in searched
    ]

    fp = carbonmapper.footprints(carbonmapper.load_scenes(pull_dir)).set_index("scene_id")
    assert sorted(fp.index) == ["g1", "t1", "t2"]  # t1 once, though two collections hold it
    assert fp.loc["t2", "instrument"] == "tanager1"
    assert fp.loc["g1", "instrument"] == "aircraft"


def test_the_pull_stops_when_the_api_lists_no_methane_scene_collection(tmp_path, monkeypatch):
    _fake_api(monkeypatch, ["l2b-co2-mfa-v3e", "l2b-ch4"], {}, [])
    with pytest.raises(RuntimeError, match="no collection named l2b-ch4-"):
        _pull(tmp_path)
    assert not (tmp_path / "raw").exists()  # a failed pull leaves nothing behind


def test_the_scene_file_built_for_datasets_holds_every_collection(tmp_path, monkeypatch):
    listed = ["l2b-ch4-mfa-v3e", "l2b-ch4-mfa-v3g"]
    scenes = {
        "l2b-ch4-mfa-v3e": [_item("t1", "tan-1", "2026-10-18T18:56:21Z")],
        "l2b-ch4-mfa-v3g": [_item("t2", "tan-2", "2026-11-25T18:45:29Z", "v3g")],
    }
    _fake_api(monkeypatch, listed, scenes, [])
    _pull(tmp_path)
    counts = datasets.build_carbonmapper(tmp_path / "raw", tmp_path / "out")
    assert counts["carbonmapper_scenes"] == 2
    built = gpd.read_file(tmp_path / "out" / "scenes.geojson")
    assert list(built["scene_id"]) == ["t1", "t2"]
