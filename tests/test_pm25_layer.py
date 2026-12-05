"""The fine-particle map layer (ADR 0036), on tiny made-up grids. No network.

The real source is a 0.01 degree grid of annual PM2.5 for North America with -999.9 over open
water and no fill value named. The grids here copy that layout at a few cells a side.
"""

import io
import json
from pathlib import Path

import numpy as np
import pytest
import xarray as xr
from PIL import Image

from methanewatch import config
from methanewatch import pm25_layer as m

REPO = Path(__file__).resolve().parents[1]
COMMITTED = REPO / "web" / "public" / "context"
FILL = -999.9


def _grid(south: float, north: float, west: float, east: float, ascending: bool = True):
    """Cell centres at x.xx5 like the source, values = row index * 10 + column index + 1."""
    lat = np.round(np.arange(south + 0.005, north, 0.01), 3)
    lon = np.round(np.arange(west + 0.005, east, 0.01), 3)
    if not ascending:
        lat = lat[::-1]
    values = (np.arange(len(lat))[:, None] * 10 + np.arange(len(lon))[None, :] + 1).astype(float)
    return lat, lon, values


# --- the clip ---------------------------------------------------------------------------------


def test_the_clip_keeps_exactly_the_cells_whose_centres_are_in_the_box():
    lat, lon, values = _grid(36.95, 37.10, -122.10, -121.95)  # 15 x 15 cells
    out = m.clip(values, lat, lon, (-122.05, 37.0, -122.0, 37.03))
    assert out.shape == (3, 5)
    # North at the top: the first row is the northern edge's row (lat 37.025)
    north_row = int(np.flatnonzero(np.isclose(lat, 37.025))[0])
    west_col = int(np.flatnonzero(np.isclose(lon, -122.045))[0])
    assert out[0, 0] == values[north_row, west_col]
    assert out[-1, 0] == values[north_row - 2, west_col]


def test_a_grid_stored_north_first_gives_the_same_clip():
    lat, lon, values = _grid(36.95, 37.10, -122.10, -121.95)
    up = m.clip(values, lat, lon, (-122.05, 37.0, -122.0, 37.03))
    down = m.clip(values[::-1], lat[::-1], lon, (-122.05, 37.0, -122.0, 37.03))
    np.testing.assert_array_equal(up, down)


def test_no_estimate_cells_become_nan():
    lat, lon, values = _grid(37.0, 37.03, -122.03, -122.0)
    values[0, 0] = FILL
    values[1, 1] = np.nan
    out = m.clip(values, lat, lon, (-122.03, 37.0, -122.0, 37.03))
    assert np.isnan(out[-1, 0]) and np.isnan(out[1, 1])
    assert np.isfinite(out).sum() == 7


def test_a_box_off_the_cell_edges_is_refused():
    lat, lon, values = _grid(37.0, 37.05, -122.05, -122.0)
    with pytest.raises(ValueError, match="cell edge"):
        m.clip(values, lat, lon, (-122.045, 37.0, -122.0, 37.03))


def test_a_grid_with_another_spacing_is_refused():
    lat = np.arange(37.0125, 37.1, 0.025)
    lon = np.arange(-122.0875, -122.0, 0.025)
    with pytest.raises(ValueError, match="spacing"):
        m.clip(np.ones((len(lat), len(lon))), lat, lon, (-122.1, 37.0, -122.0, 37.1))


def test_the_project_box_is_on_cell_edges_and_holds_every_region():
    project = config.load_project()
    box = project.context.pm25_layer_bbox
    m.check_box(box)
    west, south, east, north = project.bbox
    assert box[0] <= west and box[1] <= south and box[2] >= east and box[3] >= north


# --- the change of projection ---------------------------------------------------------------


def test_mercator_rows_are_evenly_spaced_in_mercator_and_north_first():
    north, south = 39.0, 36.7
    grid = np.arange(230, dtype=float)[:, None] * np.ones((1, 3))  # row index as the value
    height = m.mercator_rows(north, south)
    out = m.to_mercator(grid, north, south, height)
    assert out.shape == (height, 3)
    assert out[0, 0] == 0 and out[-1, 0] == 229
    assert np.all(np.diff(out[:, 0]) >= 0)  # never goes back north
    # Every source row appears: no row of the grid is dropped
    assert set(out[:, 0].astype(int)) == set(range(230))


def test_a_known_latitude_lands_in_the_right_output_row():
    north, south = 39.0, 36.7
    grid = np.arange(230, dtype=float)[:, None] * np.ones((1, 2))
    height = m.mercator_rows(north, south)
    out = m.to_mercator(grid, north, south, height)
    y_n, y_s = m.mercator_y(north), m.mercator_y(south)
    for lat in (38.505, 37.855, 36.705):  # the centres of three source cells
        row = int((y_n - m.mercator_y(lat)) / (y_n - y_s) * height)
        # The source row holding this latitude (rows run north to south, 0.01 degree each)
        assert out[row, 0] == round((north - lat - 0.005) / 0.01)


def test_drawing_by_latitude_alone_would_be_off_by_kilometres():
    """Why the resampling is needed: a linear stretch in latitude misplaces the middle."""
    north, south = 39.0, 36.7
    y_n, y_s = m.mercator_y(north), m.mercator_y(south)
    middle = float(m.latitude((y_n + y_s) / 2))
    assert abs(middle - (north + south) / 2) > 0.008  # nearly a whole cell, about 1 km


# --- colour and the picture -----------------------------------------------------------------


def test_no_estimate_is_transparent_and_the_ramp_runs_light_to_dark():
    grid = np.array([[np.nan, 3.0, 8.0, 13.0, 40.0, 1.0]])
    idx = m.level_index(grid)
    assert idx[0, 0] == 0
    assert idx[0, 1] == 1 and idx[0, 3] == m.LEVELS and idx[0, 4] == m.LEVELS
    assert idx[0, 5] == 1  # below the ramp is clamped to its lightest step
    pal = m.palette()
    lightness = [sum(c) for c in pal]
    assert lightness == sorted(lightness, reverse=True)
    image = Image.open(io.BytesIO(m.png_bytes(grid))).convert("RGBA")
    assert image.getpixel((0, 0))[3] == 0
    assert all(image.getpixel((x, 0))[3] == 255 for x in range(1, 6))


def test_the_ramp_has_no_red_or_green_and_no_anchor_at_a_standard():
    for colour in m.RAMP_COLOURS:
        r, g, b = m._rgb(colour)
        assert b > r and b > g  # purple: blue strongest, so never a red or a green
    # WHO guideline 5, EPA annual standard 9 (and 12 before 2024), EPA daily standard 35
    for standard in (5, 9, 12, 15, 35):
        assert standard not in m.anchors() and standard not in m.TICKS


def test_the_same_grid_gives_the_same_bytes():
    grid = np.linspace(3, 13, 40).reshape(5, 8)
    assert m.png_bytes(grid) == m.png_bytes(grid.copy())


def test_written_files_carry_edges_licence_and_no_site(tmp_path):
    lat, lon, values = _grid(36.95, 37.10, -122.10, -121.95)
    values[0, :] = FILL
    box = (-122.10, 36.95, -121.95, 37.10)
    layer = m.Layer(values=m.clip(values, lat, lon, box), bbox=box, year=2024)
    counts = m.write_layer(layer, tmp_path, {"file": "made-up.nc"})
    meta = json.loads((tmp_path / "pm25.json").read_text())
    corners = [[-122.1, 37.1], [-121.95, 37.1], [-121.95, 36.95], [-122.1, 36.95]]
    assert meta["coordinates"] == corners
    assert meta["year"] == 2024 and meta["unit"] == "µg/m³" and meta["kind"] == "context"
    assert meta["licence"]["name"] == "CC BY 4.0"
    assert "10.1021/acsestair.3c00054" in meta["citation"]
    text = json.dumps(meta).lower()
    assert "site" not in text and "landfill" not in text
    image = Image.open(tmp_path / "pm25.png")
    assert image.size == (meta["width"], meta["height"]) == (15, m.mercator_rows(37.10, 36.95))
    assert counts["cells_with_no_estimate"] == 15


# --- the source file ------------------------------------------------------------------------


def _netcdf(path: Path, units: str = "ug/m3", year: str = "2024", delta: float = 0.01) -> None:
    lat, lon, values = _grid(36.6, 39.1, -123.7, -119.9)
    values[:, 6:9] = FILL  # the first three columns inside the box
    ds = xr.Dataset(
        {"PM25": (("lat", "lon"), values.astype("float32"), {"units": units})},
        coords={"lat": lat.astype("float32"), "lon": lon.astype("float32")},
        attrs={"LAT_DELTA": delta, "LON_DELTA": delta, "TIMECOVERAGE": year},
    )
    ds.to_netcdf(path, engine="netcdf4")


def test_the_file_is_read_and_clipped_to_the_project_box(tmp_path):
    path = tmp_path / m.file_name(2024)
    _netcdf(path)
    box = config.load_project().context.pm25_layer_bbox
    layer = m.read_file(path, 2024, box)
    assert layer is not None
    assert layer.values.shape == (230, 364)
    assert np.isnan(layer.values[:, :3]).all() and np.isfinite(layer.values[:, 3:]).all()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"units": "mg/m3"}, "not 'ug/m3'"),
        ({"year": "2023"}, "covers 2023"),
        ({"delta": 0.1}, "LAT_DELTA"),
    ],
)
def test_a_file_whose_layout_changed_is_refused(tmp_path, kwargs, message):
    path = tmp_path / m.file_name(2024)
    _netcdf(path, **kwargs)
    with pytest.raises(ValueError, match=message):
        m.read_file(path, 2024)


def test_the_listing_gives_the_years_held():
    listing = (
        "<ListBucketResult>"
        f"<Contents><Key>{m.FOLDER}V6GL03.CNNPM25.NA.202301-202312.nc</Key></Contents>"
        f"<Contents><Key>{m.FOLDER}V6GL03.CNNPM25.NA.202401-202412.nc</Key></Contents>"
        f"<Contents><Key>{m.FOLDER}index.html</Key></Contents>"
        "</ListBucketResult>"
    )
    assert m.years_listed(listing) == [2023, 2024]


# --- the committed files --------------------------------------------------------------------


def test_the_committed_layer_matches_its_key_and_the_project_box():
    meta = json.loads((COMMITTED / "pm25.json").read_text())
    west, south, east, north = config.load_project().context.pm25_layer_bbox
    assert meta["coordinates"] == [[west, north], [east, north], [east, south], [west, south]]
    image = Image.open(COMMITTED / "pm25.png")
    assert image.size == (meta["width"], meta["height"])
    assert (COMMITTED / "pm25.png").stat().st_size < 200_000
    assert meta["ramp"]["colours"] == list(m.RAMP_COLOURS)
    assert meta["licence"]["name"] == "CC BY 4.0"
    terms = config.load_data_terms().sources[m.SOURCE]
    assert terms.confirmed and terms.derived_publishable


def test_no_per_landfill_figure_is_made():
    """The module reads no site table and writes no measure (ADR 0036)."""
    source = Path(m.__file__).read_text()
    for word in ("site_metrics", "sites.parquet", "read_parquet", "registry"):
        assert word not in source
