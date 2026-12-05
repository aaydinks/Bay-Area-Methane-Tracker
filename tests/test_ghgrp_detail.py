"""EPA GHGRP subpart HH detail (ADR 0031): the pull, the four tables and the yearly measures.

``fixtures/ghgrp_detail/`` holds rows cut verbatim from Envirofacts' answers of 2026-12-04 for two
pilot landfills, in the layout of a raw pull: Newby Island (1006179) for 2013, 2016 and 2023,
and Shoreline (1005910) for 2017 and 2018. Rows that test blanks and odd values are made up in
this file.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import httpx
import pandas as pd
import pytest

from methanewatch import config, schemas
from methanewatch.config import load_data_terms
from methanewatch.ingest import ghgrp, ghgrp_detail, pipeline
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

FIXTURE = Path(__file__).parent / "fixtures" / "ghgrp_detail"
NEWBY, SHORELINE = "1006179", "1005910"
CROSSWALK = pd.DataFrame(
    {"site_id": ["newby-island", "shoreline"], "ghgrp_facility_id": [NEWBY, SHORELINE]}
)


def _project(tmp_path: Path) -> config.ProjectConfig:
    """The project with every folder the step touches under ``tmp_path``."""
    base = config.load_project()
    folders = {
        "raw": tmp_path / "raw",
        "interim": tmp_path / "interim",
        "registry": tmp_path / "registry",
    }
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)})


def _pull_dir(tmp_path: Path) -> Path:
    pull_dir = tmp_path / "raw" / ghgrp_detail.SOURCE / "ghgrp-detail-20261204T000000Z"
    shutil.copytree(FIXTURE, pull_dir)
    return pull_dir


def _measured(tmp_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    pull_dir = _pull_dir(tmp_path)
    return ghgrp_detail.measures(ghgrp_detail.tables(pull_dir, CROSSWALK), pull_id=pull_dir.name)


def _figure(rows: pd.DataFrame, site: str, metric: str, year: int) -> float:
    one = rows[(rows["site_id"] == site) & (rows["metric_id"] == metric)]
    return float(one.set_index("period").loc[str(year), "value"])


# --- the tables


def test_each_table_keeps_every_column_epa_publishes_with_the_site_it_is_matched_to(tmp_path):
    got = ghgrp_detail.tables(_pull_dir(tmp_path), CROSSWALK)
    assert set(got) == set(ghgrp_detail.TABLES)
    for table, df in got.items():
        raw = json.loads((FIXTURE / table / f"{NEWBY}.json").read_text())
        assert set(raw[0]) <= set(df.columns)
        assert len(df) == 5  # three years at Newby Island, two at Shoreline
        assert set(df["url"]) == {
            f"{ghgrp.BASE}/{table}/facility_id/=/{NEWBY}",
            f"{ghgrp.BASE}/{table}/facility_id/=/{SHORELINE}",
        }
    collection = got[ghgrp_detail.COLLECTION].set_index(["site_id", "reporting_year"])
    # kept as EPA wrote it
    assert (
        collection.loc[("newby-island", 2016), "ch4_gen_input_to_equation_hh6"] == "EQUATION HH-4"
    )
    assert collection.loc[("shoreline", 2018), "est_gas_collection_efficiency"] == "0.75"


def test_a_facility_no_site_is_matched_to_is_left_out(tmp_path):
    only_newby = CROSSWALK[CROSSWALK["site_id"] == "newby-island"]
    got = ghgrp_detail.tables(_pull_dir(tmp_path), only_newby)
    assert all(set(df["site_id"]) == {"newby-island"} for df in got.values())


# --- what the columns hold, checked by arithmetic (ADR 0031)


def test_the_reported_total_is_the_result_of_one_of_the_two_equations(tmp_path):
    got = ghgrp_detail.tables(_pull_dir(tmp_path), CROSSWALK)
    totals = got[ghgrp_detail.TOTALS].set_index(["facility_id", "reporting_year"])
    for row in got[ghgrp_detail.COLLECTION].itertuples():
        total = float(totals.loc[(row.facility_id, row.reporting_year), "ghg_quantity"])
        assert total in {float(row.equation_hh6_result), float(row.equation_hh8_result)}
        # 40 CFR 98.346(j)(13): when the gas caught stands in for the model, HH-8 is reported
        if row.ch4_gen_input_to_equation_hh6 == "EQUATION HH-4":
            assert total == float(row.equation_hh8_result)


def test_generation_after_the_cover_is_the_modelled_generation_less_a_set_share(tmp_path):
    # Equation HH-5: MG = G x (1 - OX), with OX from the rule's Table HH-4 (0.10 or 0.25 here)
    got = ghgrp_detail.tables(_pull_dir(tmp_path), CROSSWALK)
    landfill = got[ghgrp_detail.LANDFILL].set_index(["facility_id", "reporting_year"])
    for row in got[ghgrp_detail.COLLECTION].itertuples():
        modelled = float(
            landfill.loc[(row.facility_id, row.reporting_year), "annual_modeled_ch4_generation"]
        )
        share = 1 - float(row.equation_hh5_result) / modelled
        assert round(share, 3) in {0.10, 0.25}


# --- the measures


def test_each_landfill_gets_six_figures_a_year_in_epas_units(tmp_path):
    rows, left_out = _measured(tmp_path)
    assert len(rows) == 5 * 6 and left_out.empty
    assert list(dict.fromkeys(rows["metric_id"].sort_values())) == sorted(ghgrp_detail.MEASURES)
    assert set(rows["source"]) == {ghgrp_detail.SOURCE}
    assert set(rows["kind"]) == {"reported"} and rows["confirmed"].all()
    units = rows.drop_duplicates("metric_id").set_index("metric_id")["unit"]
    assert units["epa_hh_collection_efficiency"] == "fraction"
    assert (units.drop("epa_hh_collection_efficiency") == "t CH4").all()
    assert _figure(rows, "newby-island", "epa_hh_ch4_total", 2023) == 7954.5
    assert _figure(rows, "newby-island", "epa_hh_ch4_generated", 2023) == 20628.17
    assert _figure(rows, "newby-island", "epa_hh_ch4_collected", 2023) == 24848.51
    assert _figure(rows, "newby-island", "epa_hh_ch4_emitted_hh6", 2016) == 185.19
    assert _figure(rows, "shoreline", "epa_hh_collection_efficiency", 2018) == 0.75
    newby = rows[rows["site_id"] == "newby-island"]
    assert set(newby["source_id"]) == {NEWBY}
    assert set(newby["period"]) == {"2013", "2016", "2023"}
    collected = newby[newby["metric_id"] == "epa_hh_ch4_collected"]
    assert set(collected["url"]) == {
        f"{ghgrp.BASE}/{ghgrp_detail.COLLECTION}/facility_id/=/{NEWBY}"
    }


def test_the_total_in_tonnes_of_methane_is_the_t_co2e_total_divided_by_25():
    # The same total EPA gives in t CO2e (ghgrp.parquet), checked on the recorded Newby rows:
    # 198,862.5 t CO2e for 2023 in the site_metrics test is 7,954.5 t CH4 times 25.
    rows = json.loads((FIXTURE / ghgrp_detail.TOTALS / f"{NEWBY}.json").read_text())
    assert {r["reporting_year"]: float(r["ghg_quantity"]) for r in rows}[2023] * 25 == 198862.5


def _made_up(tmp_path: Path, collection: list[dict], totals: list[dict]) -> dict[str, pd.DataFrame]:
    pull_dir = tmp_path / "raw" / ghgrp_detail.SOURCE / "ghgrp-detail-x"
    for table in ghgrp_detail.TABLES:
        (pull_dir / table).mkdir(parents=True)
        rows = {ghgrp_detail.COLLECTION: collection, ghgrp_detail.TOTALS: totals}.get(table, [])
        (pull_dir / table / f"{NEWBY}.json").write_text(json.dumps(rows))
    return ghgrp_detail.tables(pull_dir, CROSSWALK)


def _collection(year: int, **figures) -> dict:
    row = {"facility_id": int(NEWBY), "reporting_year": year, "facility_name": "NEWBY"}
    for _, column, _ in ghgrp_detail.MEASURES.values():
        row[column] = "1"
    return row | figures


def test_a_blank_gives_no_row_a_zero_stays_zero_and_an_odd_value_is_counted(tmp_path):
    got = _made_up(
        tmp_path,
        [
            _collection(
                2021,
                equation_hh6_result=None,
                equation_hh8_result="",
                annual_qty_recoverd_ch4_eq_hh4="0",
                est_gas_collection_efficiency="n/a",
            )
        ],
        [],
    )
    rows, left_out = ghgrp_detail.measures(got, pull_id="ghgrp-detail-x")
    assert set(rows["metric_id"]) == {"epa_hh_ch4_collected"}
    assert rows["value"].tolist() == [0.0]
    assert left_out.to_dict("records") == [
        {"metric_id": "epa_hh_collection_efficiency", "reason": "not a number", "rows": 1}
    ]


def test_a_year_listed_twice_gives_no_row_and_is_counted(tmp_path):
    got = _made_up(tmp_path, [_collection(2021), _collection(2021), _collection(2022)], [])
    rows, left_out = ghgrp_detail.measures(got, pull_id="ghgrp-detail-x")
    assert set(rows["period"]) == {"2022"}
    assert set(left_out["reason"]) == {"the year is listed more than once"}
    assert set(left_out["rows"]) == {2}


def test_only_the_methane_total_is_used(tmp_path):
    def total(gas: str, quantity: str) -> dict:
        return {
            "facility_id": int(NEWBY),
            "reporting_year": 2011,
            "ghg_name": gas,
            "ghg_quantity": quantity,
        }

    got = _made_up(tmp_path, [], [total("METHANE", "4217.7"), total("NITROUS OXIDE", "3.1")])
    rows, left_out = ghgrp_detail.measures(got, pull_id="ghgrp-detail-x")
    assert rows[["metric_id", "value"]].values.tolist() == [["epa_hh_ch4_total", 4217.7]]
    assert left_out.empty


# --- catalogue, terms and publishing


def test_the_catalogue_describes_the_measures_as_the_step_writes_them():
    measures = config.load_metrics().measures
    ids = list(measures)
    after = ids.index("epa_combustion_n2o")
    assert ids[after + 1 : after + 1 + len(ghgrp_detail.MEASURES)] == list(ghgrp_detail.MEASURES)
    for metric_id, (_, _, unit) in ghgrp_detail.MEASURES.items():
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == (unit, "reported", ghgrp_detail.SOURCE)
        assert "operator" in entry.caveat  # whose figure it is
    # the operator's calculation, not a measurement
    assert "not measured" in measures["epa_hh_ch4_total"].caveat
    assert "not a measurement" in measures["epa_hh_ch4_generated"].caveat
    assert "not measured by EPA or by this project" in measures["epa_hh_ch4_collected"].caveat
    assert "not a measurement" in measures["epa_hh_collection_efficiency"].caveat


def test_the_source_is_open_and_names_its_terms():
    term = load_data_terms().sources[ghgrp_detail.SOURCE]
    assert term.confirmed and not term.restricted and not term.display_only
    assert term.terms_url and term.instruments == ()


def test_published_measures_are_open(tmp_path):
    rows, _ = _measured(tmp_path)
    _write_inputs(tmp_path)
    _write(tmp_path, rows, name=ghgrp_detail.SOURCE)
    got = _build(tmp_path).tables["site_metrics"]
    got = got[got["source"] == ghgrp_detail.SOURCE]
    assert (
        len(got) == len(rows[rows["site_id"] == "newby-island"]) == 18
    )  # Shoreline is not in that registry
    assert not got["restricted"].any() and not got["display_only"].any()


# --- the step


def _fake_envirofacts() -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        # .../efservice/<TABLE>/facility_id/=/<id>/JSON
        parts = request.url.path.split("/")
        table, fid = parts[-5], parts[-2]
        path = FIXTURE / table / f"{fid}.json"
        return httpx.Response(200, json=json.loads(path.read_text()) if path.exists() else [])

    return httpx.Client(transport=httpx.MockTransport(answer))


def test_the_step_pulls_every_table_for_each_matched_facility_and_writes_the_measures(
    tmp_path, monkeypatch
):
    project = _project(tmp_path)
    registry = project.resolve(project.paths.registry)
    registry.mkdir(parents=True)
    pd.DataFrame(
        {
            "site_id": ["newby-island", "acme-fill", "shoreline"],
            "ghgrp_facility_id": [NEWBY, None, SHORELINE],
            "carb_mrr_id": None,
            "notes": "",
        }
    ).to_csv(registry / "operator_crosswalk.csv", index=False)
    real_pull = ghgrp_detail.pull
    monkeypatch.setattr(
        ghgrp_detail, "pull", lambda ids, raw: real_pull(ids, raw, client=_fake_envirofacts())
    )

    counts = pipeline.ingest_ghgrp_detail(project)
    pull_dir = ghgrp_detail.finished_pulls(project.resolve(project.paths.raw))[-1]
    manifest = json.loads((pull_dir / "manifest.json").read_text())
    assert manifest["source"] == ghgrp_detail.SOURCE
    assert manifest["params"]["facility_ids"] == [NEWBY, SHORELINE]
    assert len(manifest["files"]) == 4 * 2 and manifest["n_records"] == 4 * 5
    out = project.resolve(project.paths.interim) / "ghgrp_detail"
    assert sorted(p.name for p in out.iterdir()) == [
        "gas_collection.parquet",
        "landfill.parquet",
        "left_off_pages.csv",
        "totals.parquet",
        "waste_history.parquet",
    ]
    schemas.ghgrp_detail_table.validate(pd.read_parquet(out / "gas_collection.parquet"))
    rows = pd.read_parquet(out.parent / "site_metrics" / f"{ghgrp_detail.SOURCE}.parquet")
    assert len(rows) == counts["measure_rows"] == 30
    assert counts["landfills_with_rows"] == 2
    assert (counts["first_year"], counts["last_year"]) == (2013, 2023)
    assert counts["figures_left_off_pages"] == 0
    assert pipeline.write_ghgrp_detail(project) == counts


def test_the_step_says_what_to_run_when_no_pull_is_on_disk(tmp_path):
    with pytest.raises(FileNotFoundError, match="mw ingest ghgrp-detail"):
        pipeline.write_ghgrp_detail(_project(tmp_path))
