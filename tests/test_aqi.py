"""EPA's Air Quality Index for each landfill's county, as context (ADR 0037), on a recorded sample.

``tests/fixtures/aqi/annual_aqi_by_county_<year>_sample.csv`` hold four rows each of EPA's 2024
and 2025 county files as they stood on 2026-12-04, every column as published, the counts of
days in each of EPA's named bands included. Santa Clara has a 2024 row and no 2025 row; Sonoma's
2025 row is set by PM10 on every day; Washoe (Nevada) is there to show other states are left out.
"""

import io
import json
import re
import zipfile
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd
import pytest
from shapely.geometry import box

from methanewatch import config
from methanewatch.config import load_data_terms
from methanewatch.ingest import aqi, aqs, pipeline
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

FIXTURES = Path(__file__).parent / "fixtures" / "aqi"
ROOT = Path(__file__).parent.parent
YEARS = [2021, 2022, 2023, 2024, 2025]
FIPS = {c.name: c.fips for c in config.load_project().counties}

# EPA's names for its bands of the index, and words that would say what a level means for
# people. None may appear in anything published for this source.
BANNED = re.compile(
    r"\b(good|moderate|sensitive|unhealthy|healthy|hazardous|safe|unsafe|health|"
    r"clean|cleaner|poor|better|worse)\b",
    re.IGNORECASE,
)
# The columns that count days in each band, as the sample's header names them
BAND_COLUMNS = [
    "Good Days",
    "Moderate Days",
    "Unhealthy for Sensitive Groups Days",
    "Unhealthy Days",
    "Very Unhealthy Days",
    "Hazardous Days",
]


def _published(year: int) -> pd.DataFrame:
    """A year of the sample, every column, as the file holds it."""
    return pd.read_csv(FIXTURES / f"annual_aqi_by_county_{year}_sample.csv", dtype=str)


def _zip(table: pd.DataFrame, year: int) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(f"annual_aqi_by_county_{year}.csv", table.to_csv(index=False))
    return out.getvalue()


def _table() -> pd.DataFrame:
    """Both sampled years, read as the step reads them."""
    return pd.concat(
        [aqi.read_year(_zip(_published(y), y), y) for y in (2024, 2025)], ignore_index=True
    )


def _sites(*counties: str) -> gpd.GeoDataFrame:
    """One small landfill in each county, named after it, with a provisional outline."""
    return gpd.GeoDataFrame(
        {
            "site_id": [c.lower().replace(" ", "-") for c in counties],
            "county": list(counties),
            "polygon_source": ["provisional 500 m buffer"] * len(counties),
        },
        geometry=[box(i, 0, i + 0.5, 0.5) for i in range(len(counties))],
        crs="EPSG:32610",
    )


def _measures(*counties: str, table=None) -> pd.DataFrame:
    rows = aqi.county_table(table if table is not None else _table(), FIPS)
    return aqi.measures(rows, _sites(*counties), FIPS, pull_id="epa-aqi-test", years=YEARS)


def _figures(rows: pd.DataFrame, site_id: str) -> dict:
    mine = rows[rows["site_id"] == site_id].set_index("metric_id")
    return mine["value"].dropna().to_dict()


def test_the_sample_carries_the_band_columns_the_step_drops():
    assert set(BAND_COLUMNS) <= set(_published(2025).columns)
    table = _table()
    assert list(table.columns) == list(aqi.COLUMNS)
    assert not set(BAND_COLUMNS) & set(table.columns)


def test_only_californias_rows_are_read():
    table = _table()
    assert set(table[aqi.C_STATE]) == {"California"} and "Washoe" not in set(table[aqi.C_COUNTY])
    assert len(table) == 5


def test_a_file_with_another_layout_is_refused():
    published = _published(2025)
    with pytest.raises(ValueError, match="layout has changed"):
        aqi.read_year(_zip(published.drop(columns=["Median AQI"]), 2025), 2025)
    with pytest.raises(ValueError, match="other years"):
        aqi.read_year(_zip(published, 2025), 2024)
    with pytest.raises(ValueError, match="not a whole number"):
        aqi.read_year(_zip(published.assign(**{"Max AQI": "39.5"}), 2025), 2025)
    twice = pd.concat([published, published.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="two rows"):
        aqi.read_year(_zip(twice, 2025), 2025)


def test_the_county_table_keeps_the_figures_and_never_the_bands():
    counties = aqi.county_table(_table(), FIPS)
    assert list(counties.columns) == aqi.TABLE_COLUMNS
    assert set(zip(counties["county"], counties["year"], strict=True)) == {
        ("Sacramento", 2024), ("Santa Clara", 2024), ("Sonoma", 2024),
        ("Sacramento", 2025), ("Sonoma", 2025),
    }  # fmt: skip
    santa_clara = counties[counties["county"] == "Santa Clara"].iloc[0]
    assert santa_clara["fips"] == "085"
    assert (santa_clara["aqi_median"], santa_clara["aqi_p90"], santa_clara["aqi_max"]) == (
        47, 63, 111,
    )  # fmt: skip
    assert not any("good" in c or "unhealthy" in c or "hazard" in c for c in counties.columns)


def test_county_names_match_whatever_their_case_and_spacing():
    table = _table()
    table[aqi.C_COUNTY] = table[aqi.C_COUNTY].str.upper().str.replace(" ", "  ")
    counties = aqi.county_table(table, FIPS)
    assert set(counties["county"]) == {"Sacramento", "Santa Clara", "Sonoma"}


def test_each_county_is_read_at_its_own_newest_year_with_a_row():
    rows = _measures("Santa Clara", "Sonoma", "Sacramento")
    assert _figures(rows, "santa-clara")["aqi_year"] == 2024.0  # no 2025 row: 2024 is shown
    assert _figures(rows, "sonoma")["aqi_year"] == 2025.0
    sonoma = _figures(rows, "sonoma")
    # Sonoma's 2025 index is set by PM10 on every day: the counts say so beside the median
    assert (sonoma["aqi_median"], sonoma["aqi_main_pm10"], sonoma["aqi_main_ozone"]) == (
        9.0, 365.0, 0.0,
    )  # fmt: skip
    assert _figures(rows, "sacramento") == {
        "aqi_year": 2025.0, "aqi_days": 365.0, "aqi_median": 49.0, "aqi_p90": 72.0,
        "aqi_max": 122.0, "aqi_main_ozone": 205.0, "aqi_main_pm25": 160.0, "aqi_main_no2": 0.0,
        "aqi_main_pm10": 0.0, "aqi_main_co": 0.0,
    }  # fmt: skip


def test_rows_are_context_for_the_county_and_follow_the_registry_not_the_outline():
    rows = _measures("Santa Clara")
    assert set(rows["metric_id"]) == set(aqi.UNITS)
    assert (rows["unit"] == rows["metric_id"].map(aqi.UNITS)).all()
    assert set(rows["kind"]) == {"context"} and set(rows["source"]) == {aqi.SOURCE}
    assert set(rows["period"]) == {"2021-2025"} and set(rows["url"]) == {aqi.PAGE}
    assert set(rows["source_id"]) == {"06-085"}
    # the outline is provisional, but the county does not depend on it
    assert rows["confirmed"].all()
    county = rows[rows["metric_id"] == aqi.COUNTY].iloc[0]
    assert (county["value_text"], pd.isna(county["value"])) == ("Santa Clara County", True)


def test_a_county_with_no_row_in_any_year_is_named_and_nothing_else():
    rows = _measures("Napa", "Sonoma")
    napa = rows[rows["site_id"] == "napa"]
    assert list(napa["metric_id"]) == [aqi.COUNTY]
    assert napa.iloc[0]["value_text"] == "Napa County" and napa.iloc[0]["source_id"] == "06-055"
    # a missing year is never written as zero
    assert not (napa["value"] == 0).any()


def test_a_site_in_a_county_outside_the_regions_stops_the_step():
    sites = _sites("Sonoma").assign(county="Lake")
    counties = aqi.county_table(_table(), FIPS)
    with pytest.raises(ValueError, match="in no region"):
        aqi.measures(counties, sites, FIPS, pull_id="x", years=YEARS)


def _fake_get(seen: list):
    def get(client, url):
        seen.append(url)
        year = int(url.removesuffix(".zip")[-4:])
        table = _published(2024 if year < 2025 else 2025).assign(Year=str(year))
        if year < 2024:
            table = table[table["County"] != "Santa Clara"]
        return httpx.Response(
            200,
            content=_zip(table, year),
            headers={"last-modified": "Mon, 13 Jul 2026 15:47:39 GMT"},
        )

    return get


def test_the_pull_reads_the_monitor_steps_years_into_its_own_folder(tmp_path, monkeypatch):
    seen: list = []
    monkeypatch.setattr(aqi, "_get", _fake_get(seen))
    raw = tmp_path / "raw"
    pull_dir = aqi.pull(raw, 2025)
    assert seen == [f"{aqs.BASE}/annual_aqi_by_county_{y}.zip" for y in YEARS]
    assert pull_dir.parent == raw / aqi.SOURCE and [p.name for p in raw.iterdir()] == [aqi.SOURCE]
    manifest = json.loads((pull_dir / "manifest.json").read_text())
    assert manifest["params"]["years"] == YEARS
    assert manifest["params"]["files"]["2023"]["url"] == seen[2]
    assert sorted(manifest["files"]) == [aqi.file_name(y) for y in YEARS]
    assert manifest["n_records"] == 3 * 2 + 3 + 2  # California's rows only
    assert aqi.finished_pulls(raw) == [pull_dir] and aqi.pull_years(pull_dir) == YEARS


def test_a_file_with_another_layout_stops_the_pull_and_leaves_nothing(tmp_path, monkeypatch):
    def bad(client, url):
        return httpx.Response(200, content=_zip(_published(2025).drop(columns=["Year"]), 2025))

    monkeypatch.setattr(aqi, "_get", bad)
    raw = tmp_path / "raw"
    with pytest.raises(ValueError, match="layout has changed"):
        aqi.pull(raw, 2025)
    assert not raw.exists()


def test_the_step_writes_the_county_table_and_the_measures(tmp_path, monkeypatch):
    base = config.load_project()
    folders = {name: tmp_path / name for name in ("raw", "interim")}
    project = base.model_copy(update={"paths": base.paths.model_copy(update=folders)})
    monkeypatch.setattr(aqi, "_get", _fake_get([]))
    with pytest.raises(FileNotFoundError, match="mw ingest aqi"):
        pipeline.write_aqi(project)
    aqi.pull(tmp_path / "raw", 2025)
    with pytest.raises(FileNotFoundError, match="mw sites build"):
        pipeline.write_aqi(project)
    (tmp_path / "interim").mkdir()
    _sites("Santa Clara", "Sonoma", "Napa").to_parquet(tmp_path / "interim" / "sites.parquet")
    counts = pipeline.write_aqi(project)
    assert counts["years"] == "2021-2025"
    assert counts["year_shown"] == "2025: Sacramento, Sonoma; 2024: Santa Clara"
    assert counts["counties_with_no_row"].startswith("Alameda, Contra Costa, Marin")
    assert (counts["sites_with_figures"], counts["sites_with_county_not_listed"]) == (2, 1)
    assert counts["rows"] == 11 + 11 + 1
    interim = tmp_path / "interim"
    table = pd.read_parquet(interim / "epa-aqi" / "county_aqi.parquet")
    rows = pd.read_parquet(interim / "site_metrics" / f"{aqi.SOURCE}.parquet")
    assert list(table.columns) == aqi.TABLE_COLUMNS and len(rows) == counts["rows"]
    # the counts of days in EPA's named bands reach neither table
    for written in (table, rows):
        assert not set(BAND_COLUMNS) & set(written.columns)
    assert not rows["metric_id"].str.contains("good|moderate|unhealthy|hazard").any()


def test_the_catalogue_describes_the_measures_as_the_step_writes_them():
    measures = config.load_metrics().measures
    ours = {m: e for m, e in measures.items() if e.source == aqi.SOURCE}
    assert list(ours) == list(aqi.UNITS)
    for metric_id, unit in aqi.UNITS.items():
        assert (ours[metric_id].unit, ours[metric_id].kind) == (unit, "context")
    county = ours[aqi.COUNTY].caveat
    assert "whole county" in county and "every source" in county
    assert "from 0 upward" in ours["aqi_median"].caveat
    assert "fewer of them can show a lower number" in ours["aqi_median"].caveat


def test_nothing_published_for_this_source_carries_epas_band_names_or_a_health_word():
    measures = config.load_metrics().measures
    term = load_data_terms().sources[aqi.SOURCE]
    texts = [term.display_name, term.credit_line]
    for entry in measures.values():
        if entry.source == aqi.SOURCE:
            texts += [entry.label, entry.caveat or ""]
    data_terms_row = next(
        line for line in (ROOT / "DATA_TERMS.md").read_text().splitlines() if "ADR 0037" in line
    )
    # the row says the band counts are not read; the words of the bands never appear
    texts.append(data_terms_row)
    # the page's own words for this source (caption, missing figure, empty county)
    page = (ROOT / "web" / "src" / "components" / "ContextMeasures.astro").read_text()
    block = page.split("const COUNTY_INDEX", 1)[1].split("};", 1)[0]
    texts.append(block)
    for text in texts:
        assert not BANNED.search(text), text
    # no band boundary is quoted: the boundaries are the bands in other words
    for text in texts:
        assert not re.search(r"\b(51|101|150|151|200|201|300|301)\b", text), text


def test_the_source_is_open_and_names_its_terms():
    term = load_data_terms().sources[aqi.SOURCE]
    assert term.confirmed and not term.restricted and not term.display_only
    assert term.terms_url and term.credit_line and term.instruments == ()
    assert term.checked_on.isoformat() == "2026-12-04"


def test_published_rows_are_open_and_carry_no_band(tmp_path):
    rows = _measures("Santa Clara").assign(site_id="newby-island")
    _write_inputs(tmp_path)
    _write(tmp_path, rows, name=aqi.SOURCE)
    snapshot = _build(tmp_path)
    got = snapshot.tables["site_metrics"]
    got = got[got["source"] == aqi.SOURCE]
    assert len(got) == len(aqi.UNITS)
    assert not got["restricted"].any() and not got["display_only"].any()
    assert set(got["kind"]) == {"context"}
    for name, table in snapshot.tables.items():
        assert not set(BAND_COLUMNS) & set(table.columns), name
    catalogue = snapshot.tables["metric_catalogue"]
    ours = catalogue[catalogue["source"] == aqi.SOURCE]
    assert len(ours) == len(aqi.UNITS)
    for text in pd.concat([ours["label"], ours["caveat"].dropna()]):
        assert not BANNED.search(text), text
