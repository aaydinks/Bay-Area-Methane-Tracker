"""Which county and air district lines go to the map, and how they are simplified (ADR 0040).

Reads the committed outlines in ``datasets/boundaries/``; no network, no database.
"""

import json

import geopandas as gpd
import pytest
import shapely
from shapely.geometry import MultiPolygon, box
from typer.testing import CliRunner

from methanewatch import config
from methanewatch.cli import app
from methanewatch.config import PublicScope
from methanewatch.publish import boundaries as bnd

PROJECT = config.load_project()
TERMS = config.load_data_terms()
FOLDER = PROJECT.resolve(PROJECT.paths.datasets) / "boundaries"
BAY_FIPS = ["001", "013", "041", "055", "075", "081", "085", "095", "097"]
NORTH_VALLEY_FIPS = ["047", "067", "077", "099", "113"]


def _scope(*regions: str) -> PublicScope:
    return PublicScope(regions=regions, tiers=("pilot",))


def _confirmed(key: str):
    term = TERMS.sources[key].model_copy(update={"confirmed": True, "derived_publishable": True})
    return TERMS.model_copy(update={"sources": {**TERMS.sources, key: term}})


def test_default_loads_the_nine_bay_area_counties_and_no_district():
    plan = bnd.plan(PROJECT, _scope("bay-area"), TERMS, FOLDER)
    assert plan.regions == ("bay-area",)
    assert [o.boundary_id for o in plan.outlines] == [f"county-06{f}" for f in BAY_FIPS]
    assert {o.kind for o in plan.outlines} == {"county"}
    assert all(isinstance(o.geometry, MultiPolygon) for o in plan.outlines)
    assert all(
        o.source == "US Census Bureau, 2025 Cartographic Boundary Files" for o in plan.outlines
    )
    # CARB's terms are not confirmed, so its line is named as left out
    assert len(plan.skipped) == 1 and "carb-air-districts" in plan.skipped[0]


def test_census_terms_are_confirmed_and_carbs_are_not():
    assert not TERMS.sources["census-boundaries"].restricted
    assert TERMS.sources["carb-air-districts"].restricted


def test_county_lines_are_the_committed_ones_unchanged():
    plan = bnd.plan(PROJECT, _scope("bay-area"), TERMS, FOLDER)
    file = gpd.read_file(FOLDER / bnd.COUNTY_FILE).set_index("GEOID")
    for o in plan.outlines:
        assert o.shift_m is None
        assert o.geometry.equals(file.loc[o.boundary_id.removeprefix("county-"), "geometry"])


def test_district_line_loads_once_its_terms_are_confirmed():
    plan = bnd.plan(PROJECT, _scope("bay-area"), _confirmed("carb-air-districts"), FOLDER)
    (d,) = [o for o in plan.outlines if o.kind == "air-district"]
    assert (d.boundary_id, d.name, d.as_of.isoformat()) == (
        "air-district-ba",
        "Bay Area",
        "2004-03-01",
    )
    assert d.source.startswith(
        "California Air Resources Board, air district boundaries as of March 2004"
    )
    full = gpd.read_file(FOLDER / bnd.DISTRICT_FILE).set_index("DIS").loc["BA", "geometry"]
    # simplified for display only: fewer points, moved under the limit, still valid
    assert d.points < shapely.get_num_coordinates(full) / 2
    assert 0 < d.shift_m <= bnd.MAX_SHIFT_M
    assert d.geometry.is_valid and len(d.geometry.geoms) == len(full.geoms)
    assert plan.skipped == ()


def test_committed_scope_loads_the_counties_of_both_regions():
    plan = bnd.plan(PROJECT, config.load_public_scope(), TERMS, FOLDER)
    assert plan.regions == ("bay-area", "north-valley")
    assert [o.boundary_id for o in plan.outlines] == [
        f"county-06{f}" for f in sorted(BAY_FIPS + NORTH_VALLEY_FIPS)
    ]
    assert {o.kind for o in plan.outlines} == {"county"}


def test_county_outlines_do_not_overlap():
    file = gpd.read_file(FOLDER / bnd.COUNTY_FILE).to_crs(PROJECT.crs_metric)
    assert len(file) == len(BAY_FIPS + NORTH_VALLEY_FIPS)
    assert sum(g.area for g in file.geometry) == pytest.approx(
        shapely.union_all(file.geometry.values).area, rel=1e-9
    )


def test_a_county_missing_from_the_file_stops(tmp_path):
    file = gpd.read_file(FOLDER / bnd.COUNTY_FILE)
    file[file["COUNTYFP"].isin(BAY_FIPS)].to_file(tmp_path / bnd.COUNTY_FILE, driver="GeoJSON")
    with pytest.raises(bnd.MissingOutlines, match="047"):
        bnd.county_outlines(tmp_path / bnd.COUNTY_FILE, BAY_FIPS + NORTH_VALLEY_FIPS, "test")


def test_nothing_in_scope_loads_nothing():
    plan = bnd.plan(PROJECT, _scope(), TERMS, FOLDER)
    assert plan.outlines == () and plan.skipped == () and plan.geojson_bytes < 100


def test_unknown_region_in_scope_stops():
    with pytest.raises(ValueError, match="mars"):
        bnd.plan(PROJECT, _scope("mars"), TERMS, FOLDER)


def _two_districts(tmp_path, wiggle: bool):
    """Two made-up districts in UTM 10N sharing a wiggly edge, written as the CARB file is."""
    x0, y0 = 580_000.0, 4_150_000.0
    edge = [(x0 + 5_000 + (20 if (i % 2 and wiggle) else 0), y0 + i * 100) for i in range(51)]
    west = shapely.Polygon([(x0, y0), *edge, (x0, y0 + 5_000)])
    east = shapely.Polygon([*edge, (x0 + 10_000, y0 + 5_000), (x0 + 10_000, y0)])
    gdf = gpd.GeoDataFrame(
        {"NAME": ["West", "East"], "DIS": ["WW", "EE"], "boundary_as_of": "2004-03"},
        geometry=[west, east],
        crs=PROJECT.crs_metric,
    ).to_crs("EPSG:4326")
    path = tmp_path / "districts.geojson"
    gdf.to_file(path, driver="GeoJSON")
    return path


def test_shared_district_edges_stay_shared(tmp_path):
    path = _two_districts(tmp_path, wiggle=True)
    out = bnd.district_outlines(path, ["WW", "EE"], "test", PROJECT.crs_metric)
    assert [o.boundary_id for o in out] == ["air-district-ee", "air-district-ww"]
    east, west = (
        gpd.GeoSeries([o.geometry], crs="EPSG:4326").to_crs(PROJECT.crs_metric).iloc[0] for o in out
    )
    assert east.intersection(west).area < 1  # no overlap
    assert east.union(west).area == pytest.approx(10_000 * 5_000, rel=1e-6)  # no gap
    assert all(o.points < 50 for o in out)  # the 20 m wiggle is gone


def test_a_line_that_would_move_too_far_is_refused(tmp_path):
    path = _two_districts(tmp_path, wiggle=True)
    with pytest.raises(ValueError, match="lower the tolerance"):
        bnd.district_outlines(path, ["WW"], "test", PROJECT.crs_metric, tolerance_m=5_000)


def test_missing_district_code_stops(tmp_path):
    path = _two_districts(tmp_path, wiggle=False)
    with pytest.raises(bnd.MissingOutlines, match="ZZ"):
        bnd.district_outlines(path, ["ZZ"], "test", PROJECT.crs_metric)


def test_feature_matches_what_the_view_and_build_write():
    o = bnd.Outline(
        "county-x",
        "county",
        "X County",
        "src",
        None,
        MultiPolygon([box(-122.123456789, 37.1, -122.0, 37.2)]),
    )
    f = o.feature()
    assert f["properties"] == {
        "boundary_id": "county-x",
        "kind": "county",
        "name": "X County",
        "as_of": None,
        "source": "src",
    }
    assert f["geometry"]["type"] == "MultiPolygon"
    assert -122.12346 in [c[0] for c in f["geometry"]["coordinates"][0][0]]
    assert o.bytes == len(json.dumps(f, separators=(",", ":")))


def test_cli_dry_run_lists_and_writes_nothing(monkeypatch):
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)
    result = CliRunner().invoke(app, ["publish", "boundaries"])
    assert result.exit_code == 0, result.output
    assert "county-06085" in result.output and "Santa Clara County" in result.output
    assert "county-06077" in result.output and "San Joaquin County" in result.output
    assert "carb-air-districts" in result.output
    assert "dry run: nothing was written" in result.output
