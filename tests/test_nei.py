"""EPA's National Emissions Inventory (ADR 0050): the facility-level file, the match to the
registry, which figures reach a page, and the measures written for each landfill.

``fixtures/nei/`` holds the report's settings file as EPA served it on 2026-12-19 and a made-up
data file in the exact layout of the real one: the same header line, the same data set names, a
figure the state submitted, figures EPA estimated or added to, an EPA estimate record with no
agency id, and a row from another state. Names, ids and figures are invented.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import httpx
import pandas as pd
import pytest

from methanewatch import config
from methanewatch.config import load_data_terms
from methanewatch.ingest import nei, pipeline, pollutants
from methanewatch.report.lint import check_text
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

FIXTURE = Path(__file__).parent / "fixtures" / "nei"
CARB_ROWS = [
    # site_id, county, basin, district, id, confirmed
    ("newby-island", "43", "SF", "BA", "9001", "true"),
    ("shoreline", "43", "SF", "BA", "9002", "false"),
    ("acme-fill", "", "", "", "", "false"),
]
NEI_ROWS = [
    # site_id, EIS id, agency id, confirmed
    ("newby-island", "9000011", "4313039001", "true"),
    ("shoreline", "9000021", "4313039002", "false"),
    ("acme-fill", "", "", "false"),
]


def _carb(tmp_path: Path, rows=CARB_ROWS) -> pd.DataFrame:
    path = tmp_path / "carb.csv"
    pd.DataFrame(
        [(*r, "made-up note") for r in rows],
        columns=[
            "site_id",
            "carb_county",
            "carb_air_basin",
            "carb_district",
            "carb_facility_id",
            "confirmed",
            "notes",
        ],
    ).to_csv(path, index=False)
    return pollutants.read_crosswalk(path)


def _nei_csv(path: Path, rows=NEI_ROWS) -> Path:
    pd.DataFrame(
        [(*r, "made-up note") for r in rows],
        columns=["site_id", "eis_facility_id", "agency_facility_id", "confirmed", "notes"],
    ).to_csv(path, index=False)
    return path


def _crosswalk(tmp_path: Path, rows=NEI_ROWS) -> pd.DataFrame:
    return nei.read_crosswalk(_nei_csv(tmp_path / "nei.csv", rows), _carb(tmp_path))


def _zip_bytes(data: bytes | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(nei.SETTINGS_FILE, (FIXTURE / nei.SETTINGS_FILE).read_bytes())
        z.writestr(nei.DATA_FILE, data or (FIXTURE / nei.DATA_FILE).read_bytes())
    return buf.getvalue()


def _archive(tmp_path: Path, data: bytes | None = None) -> Path:
    path = tmp_path / nei.ARCHIVE
    path.write_bytes(_zip_bytes(data))
    return path


def _got(tmp_path: Path) -> dict[str, pd.DataFrame]:
    archive = _archive(tmp_path)
    return nei.tables(nei.read_state(archive), _crosswalk(tmp_path), nei.inventory_year(archive))


def _row(rows: pd.DataFrame, site_id: str, metric_id: str) -> pd.Series:
    hit = rows[(rows["site_id"] == site_id) & (rows["metric_id"] == metric_id)]
    assert len(hit) == 1, (site_id, metric_id)
    return hit.iloc[0]


# --- the file


def test_carbs_key_is_written_as_county_basin_district_and_id():
    assert nei.carb_key("43", "SF", "BA", "9013") == "4313039013"
    assert nei.carb_key("7", "SF", "BA", "1464") == "0713031464"
    assert nei.carb_key("34", "SV", "SAC", "196") == "341624196"
    assert nei.carb_key("48", "SV", "YS", "5341") == "4816355341"
    assert nei.carb_key("24", "SJV", "SJU", "5018") == "2414305018"


def test_the_inventory_year_comes_from_the_reports_data_set(tmp_path):
    assert nei.inventory_year(_archive(tmp_path)) == 2023


def test_one_state_is_read_and_the_outlier_columns_never_are(tmp_path):
    rows = nei.read_state(_archive(tmp_path))
    assert set(rows["state"]) == {"CA"}
    assert set(rows["eis facility id"]) == {"9000011", "9000021", "9000031"}
    assert not set(nei.DROPPED) & set(rows.columns)
    records = nei.state_records(rows)
    assert list(records["eis_facility_id"]) == ["9000011", "9000021", "9000031"]


def test_a_file_with_another_layout_is_refused(tmp_path):
    archive = _archive(tmp_path, b"facility,pollutant,tons\n1,CO,2\n")
    with pytest.raises(ValueError, match="usual header"):
        nei.read_state(archive)


# --- the match


def test_a_confirmed_match_must_be_carbs_address_match_under_its_key(tmp_path):
    xw = _crosswalk(tmp_path)
    assert list(nei.matched(xw)["site_id"]) == ["newby-island", "shoreline"]
    with pytest.raises(ValueError, match="not matched by address"):
        _crosswalk(tmp_path, [("shoreline", "9000021", "4313039002", "true")])
    with pytest.raises(ValueError, match="not CARB's key"):
        _crosswalk(tmp_path, [("newby-island", "9000011", "4313039009", "true")])
    with pytest.raises(ValueError, match="needs a CARB match"):
        _crosswalk(tmp_path, [("acme-fill", "9000031", "", "true")])
    with pytest.raises(ValueError, match="more than one site"):
        _crosswalk(
            tmp_path,
            [
                ("newby-island", "9000011", "4313039001", "true"),
                ("shoreline", "9000011", "4313039001", "false"),
            ],
        )


def test_echos_address_match_of_the_districts_site_also_confirms_a_bay_area_record(tmp_path):
    rows = [("shoreline", "9000021", "4313039002", "true")]
    path = _nei_csv(tmp_path / "nei.csv", rows)
    echo = pd.DataFrame(
        {
            "site_id": ["shoreline"],
            "air_id": ["CABAA00006085A9002"],
            "confirmed": [True],
        }
    )
    xw = nei.read_crosswalk(path, _carb(tmp_path), echo)
    assert xw.loc[xw["site_id"] == "shoreline", "confirmed"].item()
    with pytest.raises(ValueError, match="not matched by address"):
        nei.read_crosswalk(path, _carb(tmp_path), echo.assign(confirmed=False))
    with pytest.raises(ValueError, match="not matched by address"):
        nei.read_crosswalk(path, _carb(tmp_path), echo.assign(air_id="CABAA00006085A9001"))


def test_the_file_must_carry_the_agency_id_the_crosswalk_names(tmp_path):
    rows = nei.read_state(_archive(tmp_path))
    xw = _crosswalk(tmp_path, [("shoreline", "9000021", "4313039099", "false")])
    with pytest.raises(ValueError, match="carries agency id"):
        nei.tables(rows, xw, 2023)


def test_every_figure_is_kept_with_who_made_it(tmp_path):
    got = _got(tmp_path)
    assert list(got["records"]["site_id"]) == ["newby-island", "shoreline"]
    figures = got["figures"].set_index(["site_id", "pollutant_code"])
    assert figures.loc[("newby-island", "VOC"), "agency_only"]
    assert not figures.loc[("newby-island", "110543"), "agency_only"]  # EPA's landfill estimate
    assert not figures.loc[("newby-island", "127184"), "agency_only"]  # the state's plus EPA's
    assert figures.loc[("newby-island", "75014"), "figure_as_written"] == ".0000463"
    assert nei.missing_records(got, _crosswalk(tmp_path)) == []


# --- the measures


def test_only_the_states_own_figures_for_a_confirmed_match_are_written(tmp_path):
    rows, left_out = nei.measures(_got(tmp_path), pull_id="epa-nei-test")
    assert set(rows["site_id"]) == {"newby-island"}  # Shoreline's match waits on a hand check
    assert set(rows["period"]) == {"2023"} and rows["confirmed"].all()
    assert set(rows["metric_id"]) == {
        nei.RECORD, *nei.CRITERIA, "nei_vinyl_chloride", "nei_h2s", "nei_ethylbenzene",
    }  # fmt: skip
    record = _row(rows, "newby-island", nei.RECORD)
    assert record["source"] == nei.CRITERIA_SOURCE and record["unit"] == "text"
    assert record["value_text"].startswith("MADE-UP DISPOSAL CO, 1 EXAMPLE RD, MILPITAS")
    assert "EIS facility 9000011" in record["value_text"]
    assert _row(rows, "newby-island", "nei_voc")["value"] == pytest.approx(12.5)
    assert _row(rows, "newby-island", "nei_so2")["value"] == 0  # a 0 the state lists stays 0
    assert _row(rows, "newby-island", "nei_vinyl_chloride")["value"] == pytest.approx(4.63e-5)
    assert _row(rows, "newby-island", "nei_pm10")["unit"] == "short tons/yr"
    assert _row(rows, "newby-island", "nei_h2s")["unit"] == "lb/yr"
    assert set(rows.loc[rows["metric_id"].isin(nei.TOXICS), "source"]) == {nei.TOXICS_SOURCE}
    assert set(rows["source_id"]) == {"9000011"} and set(rows["url"]) == {nei.PAGE}
    # hexane is EPA's estimate and perc is the state's figure with EPA's added: neither is shown
    assert left_out.to_dict("records") == [
        {"metric_id": "nei_hexane", "reason": "estimated or added to by EPA", "rows": 1},
        {"metric_id": "nei_perc", "reason": "estimated or added to by EPA", "rows": 1},
    ]


def test_a_figure_in_another_unit_is_left_off(tmp_path):
    got = _got(tmp_path)
    figures = got["figures"].copy()
    figures.loc[figures["pollutant_code"] == "CO", "uom"] = "LB"
    rows, left_out = nei.measures({**got, "figures": figures}, pull_id="p")
    assert "nei_co" not in set(rows["metric_id"])
    assert {"metric_id": "nei_co", "reason": "in another unit", "rows": 1} in left_out.to_dict(
        "records"
    )


# --- catalogue, terms and publishing


def test_the_catalogue_describes_the_measures_as_the_step_writes_them():
    measures = config.load_metrics().measures
    ids = list(measures)
    first = ids.index(nei.RECORD)
    expected = [nei.RECORD, *nei.CRITERIA, *nei.TOXICS]
    assert ids[first : first + len(expected)] == expected  # the pages list them in this order
    assert measures[nei.RECORD].source == nei.CRITERIA_SOURCE
    for metric_id in nei.CRITERIA:
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == (
            "short tons/yr",
            "reported",
            nei.CRITERIA_SOURCE,
        )
    for metric_id in nei.TOXICS:
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == ("lb/yr", "reported", nei.TOXICS_SOURCE)
    assert "methane" in measures["nei_voc"].caveat
    for metric_id in expected:
        entry = measures[metric_id]
        assert check_text(entry.label) == [] and check_text(entry.caveat or "") == []


def test_the_sources_are_open_under_epas_terms():
    terms = load_data_terms().sources
    for source in (nei.CRITERIA_SOURCE, nei.TOXICS_SOURCE):
        term = terms[source]
        assert term.confirmed and not term.restricted and not term.display_only
        assert term.terms_url and term.checked_on and term.instruments == ()


def test_published_rows_are_open(tmp_path):
    rows, _ = nei.measures(_got(tmp_path), pull_id="epa-nei-test")
    _write_inputs(tmp_path)
    for source in (nei.CRITERIA_SOURCE, nei.TOXICS_SOURCE):
        _write(tmp_path, rows[rows["source"] == source], name=source)
    got = _build(tmp_path).tables["site_metrics"]
    got = got[got["source"].str.startswith("epa-nei-")]
    assert len(got) == len(rows) and not got["restricted"].any()


# --- the step


def _project(tmp_path: Path) -> config.ProjectConfig:
    base = config.load_project()
    folders = {
        "raw": tmp_path / "raw",
        "interim": tmp_path / "interim",
        "registry": tmp_path / "registry",
    }
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)})


def _serve(content: bytes, seen: list[str]) -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, content=content, headers={"last-modified": "Wed, 22 Jul 2026"})

    return httpx.Client(transport=httpx.MockTransport(answer))


def test_the_step_saves_the_file_and_writes_two_measure_files(tmp_path, monkeypatch):
    project = _project(tmp_path)
    registry = project.resolve(project.paths.registry)
    registry.mkdir(parents=True)
    carb = _carb(tmp_path)
    carb.assign(confirmed=carb["confirmed"].map(str).str.lower()).to_csv(
        registry / "carb_facility_crosswalk.csv", index=False
    )
    _nei_csv(registry / "nei_facility_crosswalk.csv")
    seen: list[str] = []
    real_pull = nei.pull
    monkeypatch.setattr(nei, "pull", lambda raw: real_pull(raw, client=_serve(_zip_bytes(), seen)))

    counts = pipeline.ingest_nei(project)
    assert seen == [nei.DOWNLOAD]
    raw = project.resolve(project.paths.raw)
    pull_dir = nei.finished_pulls(raw)[-1]
    manifest = json.loads((pull_dir / "manifest.json").read_text())
    assert manifest["source"] == nei.RAW and manifest["params"]["inventory_year"] == 2023
    assert manifest["params"]["file_url"] == nei.DOWNLOAD
    assert list(manifest["files"]) == [nei.ARCHIVE]
    interim = project.resolve(project.paths.interim)
    assert sorted(p.name for p in (interim / "nei").iterdir()) == [
        "figures.parquet",
        "left_off_pages.csv",
        "records.parquet",
        "records_not_listed.csv",
        "state_records.parquet",
    ]
    criteria = pd.read_parquet(interim / "site_metrics" / f"{nei.CRITERIA_SOURCE}.parquet")
    toxics = pd.read_parquet(interim / "site_metrics" / f"{nei.TOXICS_SOURCE}.parquet")
    assert len(criteria) == 7 and len(toxics) == 3
    assert counts == {
        "pull": pull_dir.name,
        "inventory_year": 2023,
        "state_records": 3,
        "records_matched": 2,
        "records_confirmed": 1,
        "records_not_listed": 0,
        "landfills_with_figures": 1,
        "measure_rows": 10,
        "figures_left_off_pages": 2,
    }
    assert pipeline.write_nei(project) == counts


def test_a_server_that_answers_with_an_error_page_leaves_nothing(tmp_path):
    client = _serve(b"<html>The service is not available</html>", [])
    with pytest.raises(zipfile.BadZipFile):
        nei.pull(tmp_path / "raw", client=client)
    assert not nei.finished_pulls(tmp_path / "raw")
    assert not list((tmp_path / "raw" / nei.RAW).iterdir())


def test_the_step_says_what_to_run_when_no_pull_is_on_disk(tmp_path):
    with pytest.raises(FileNotFoundError, match="mw ingest nei"):
        pipeline.write_nei(_project(tmp_path))
