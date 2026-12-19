"""Water-monitoring records from the State Water Board's open files (ADR 0052), on recorded rows.

``tests/fixtures/geotracker/`` holds, as the data portal answered on 2026-12-19, the land
disposal records of five landfills (Newby Island, Acme Fill, Shoreline, Pacheco Pass and the
Zanker materials facility) and two records no landfill is matched to (Albany Landfill and the
IT Corp site beside Acme), with every well and PFAS test row of the five. Only the columns the
step asks for are there; no test result was ever requested.
"""

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pandas as pd
import pytest

from methanewatch import config
from methanewatch.config import load_data_terms
from methanewatch.ingest import geotracker, pipeline
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

FIXTURES = Path(__file__).parent / "fixtures" / "geotracker"
NEWBY, ACME, SHORELINE = "L10002276721", "L10008706352", "L10009561125"
PACHECO, ZANKER = "L10006062799", "L10007272651"


def _rows(key: str) -> list[dict]:
    return json.loads((FIXTURES / f"{key}.json").read_text())


def _crosswalk(**over) -> pd.DataFrame:
    rows = pd.DataFrame(
        {
            "site_id": [
                "newby-island",
                "acme-fill",
                "shoreline",
                "pacheco-pass",
                "zanker-material",
            ],
            "global_id": [NEWBY, ACME, SHORELINE, PACHECO, ZANKER],
            "geotracker_name": [
                "NEWBY ISLAND LANDFILL",
                "ACME FILL LAND DISPOSAL - SW1",
                "SHORELINE REGIONAL PARK",
                "Recology Pacheco Pass Closed Landfill",
                "Zanker Materials Processing Facility (Old Owens Corning Landfill)",
            ],
            "geotracker_street": [
                "1601 DIXON LANDING",
                "950 WATERBIRD WAY",
                "NORTH END OF N SHORELINE BLVD",
                "3675 PACHECO PASS HWY",
                "675 LOS ESTEROS ROAD",
            ],
            "confirmed": ["true", "true", "false", "true", "true"],
            "notes": "a reason",
        }
    )
    return rows.assign(**over)


def _read_crosswalk(tmp_path, xw=None) -> pd.DataFrame:
    path = tmp_path / "geotracker_crosswalk.csv"
    (xw if xw is not None else _crosswalk()).to_csv(path, index=False)
    return geotracker.read_crosswalk(path)


def _measures(tmp_path, xw=None, pfas=None):
    crosswalk = _read_crosswalk(tmp_path, xw)
    recs = geotracker.records(geotracker.sites_table(_rows("sites")), crosswalk)
    points = geotracker.sampling_points(_rows("wells"), crosswalk)
    tests = geotracker.pfas_tests(pfas if pfas is not None else _rows("pfas"), crosswalk)
    return geotracker.measures(recs, points, tests, period="2026-12", pull_id="geotracker-test")


def _cell(rows, site_id, metric_id):
    hit = rows[(rows["site_id"] == site_id) & (rows["metric_id"] == metric_id)]
    assert len(hit) <= 1
    return None if hit.empty else hit.iloc[0]


# --- the match list -------------------------------------------------------------------------


def test_a_record_belongs_to_one_landfill(tmp_path):
    with pytest.raises(ValueError, match="more than one landfill"):
        _read_crosswalk(tmp_path, _crosswalk(global_id=[NEWBY, NEWBY, SHORELINE, PACHECO, ZANKER]))


def test_a_malformed_record_id_is_refused(tmp_path):
    with pytest.raises(ValueError, match="not GeoTracker record ids"):
        _read_crosswalk(
            tmp_path, _crosswalk(global_id=[NEWBY, "L1' OR '1", SHORELINE, PACHECO, ZANKER])
        )


def test_a_confirmed_match_needs_a_record(tmp_path):
    with pytest.raises(ValueError, match="confirmed with no record id"):
        _read_crosswalk(tmp_path, _crosswalk(global_id=[NEWBY, "", SHORELINE, PACHECO, ZANKER]))


def test_every_registry_site_has_a_line_in_the_match_list():
    registry = config.load_project().resolve(config.load_project().paths.registry)
    sites = pd.read_csv(registry / "sites.csv", dtype=str)
    crosswalk = geotracker.read_crosswalk(registry / "geotracker_crosswalk.csv")
    assert sorted(crosswalk["site_id"]) == sorted(sites["site_id"])
    assert crosswalk["notes"].str.len().gt(0).all()  # each line says why
    # a name-only match says it waits for a hand check; a confirmed one names the street
    waiting = crosswalk.loc[~crosswalk["confirmed"], "notes"]
    assert waiting.str.startswith("Matched by name and place, awaiting a hand check").all()
    confirmed = crosswalk[crosswalk["confirmed"]]
    assert confirmed["notes"].str.contains("the street number and street CalRecycle gives").all()
    # a confirmed match rests on a street number the record gives
    assert confirmed["geotracker_street"].str.match(r"^\d+ ").all()


# --- the files as tables ----------------------------------------------------------------------


def test_the_files_blanks_are_left_out_of_a_street():
    sites = geotracker.sites_table(_rows("sites")).set_index("global_id")
    assert sites.loc[ACME, "street"] == "950 WATERBIRD WAY"  # the file writes the number "NA"
    assert sites.loc[NEWBY, "street"] == "1601 DIXON LANDING"
    assert sites.loc[NEWBY, "status"] == "Open - Operating"
    assert sites.loc[NEWBY, "lead_agency"] == "SAN FRANCISCO BAY RWQCB (REGION 2)"


def test_a_record_listed_twice_stops_the_step():
    rows = _rows("sites")
    with pytest.raises(ValueError, match="more than once"):
        geotracker.sites_table([*rows, rows[0]])


def test_points_and_tests_are_kept_only_for_matched_records(tmp_path):
    crosswalk = _read_crosswalk(tmp_path)
    points = geotracker.sampling_points(_rows("wells"), crosswalk)
    assert points.groupby("site_id")["point_id"].nunique().to_dict() == {
        "acme-fill": 35,
        "newby-island": 13,
        "pacheco-pass": 4,
        "shoreline": 5,
    }
    tests = geotracker.pfas_tests(_rows("pfas"), crosswalk)
    assert set(tests["site_id"]) == {"newby-island", "acme-fill"}
    # no column of a table holds a test's result, unit or limit
    for table in (points, tests):
        assert not {"result", "unit", "reporting_limit", *geotracker.NEVER_READ} & set(table)


def test_a_substance_listed_twice_for_one_point_and_day_is_one_test(tmp_path):
    rows = _rows("pfas")
    tests = geotracker.pfas_tests([*rows, rows[0]], _read_crosswalk(tmp_path))
    assert len(tests) == len(geotracker.pfas_tests(rows, _read_crosswalk(tmp_path)))


# --- the figures ----------------------------------------------------------------------------


def test_a_confirmed_landfill_gets_its_record_and_counts(tmp_path):
    rows = _measures(tmp_path)
    newby = rows[rows["site_id"] == "newby-island"].set_index("metric_id")
    assert newby.loc[geotracker.RECORD, "value_text"] == (
        "NEWBY ISLAND LANDFILL, 1601 DIXON LANDING, MILPITAS "
        "(GeoTracker record L10002276721, SAN FRANCISCO BAY RWQCB (REGION 2))"
    )
    assert newby.loc[geotracker.STATUS, "value_text"] == "Open - Operating"
    assert newby["value"].dropna().to_dict() == {
        geotracker.POINTS: 13.0,
        geotracker.PFAS_YEAR: 2019.0,
        geotracker.PFAS_SAMPLES: 8.0,  # eight points sampled, each on one day
        geotracker.PFAS_SUBSTANCES: 24.0,
    }
    assert set(rows["period"]) == {"2026-12"} and set(rows["source"]) == {geotracker.SOURCE}
    assert set(rows["kind"]) == {"reported"} and rows["confirmed"].all()
    assert (rows["unit"] == rows["metric_id"].map(geotracker.UNITS)).all()
    assert set(newby["source_id"]) == {NEWBY}


def test_a_name_only_match_gives_no_figure(tmp_path):
    assert "shoreline" not in set(_measures(tmp_path)["site_id"])


def test_a_landfill_with_nothing_on_file_gets_no_row_not_a_zero(tmp_path):
    rows = _measures(tmp_path)
    # Pacheco Pass lists wells but no PFAS test; the Zanker facility lists neither
    assert set(rows.loc[rows["site_id"] == "pacheco-pass", "metric_id"]) == {
        geotracker.RECORD,
        geotracker.STATUS,
        geotracker.POINTS,
    }
    assert set(rows.loc[rows["site_id"] == "zanker-material", "metric_id"]) == {
        geotracker.RECORD,
        geotracker.STATUS,
    }
    assert not (rows["value"] == 0).any()


def test_only_the_newest_year_of_pfas_tests_is_counted(tmp_path):
    older = [
        {**r, "gm_samp_collection_date": "2016-05-04"}
        for r in _rows("pfas")
        if r["gm_well_id"].startswith(NEWBY)
    ][:3]
    rows = _measures(tmp_path, pfas=[*_rows("pfas"), *older])
    assert _cell(rows, "newby-island", geotracker.PFAS_YEAR)["value"] == 2019.0
    assert _cell(rows, "newby-island", geotracker.PFAS_SAMPLES)["value"] == 8.0
    assert _cell(rows, "acme-fill", geotracker.PFAS_YEAR)["value"] == 2020.0


def test_a_record_whose_name_or_street_changed_gives_no_figure(tmp_path):
    xw = _crosswalk()
    xw.loc[xw["site_id"] == "acme-fill", "geotracker_street"] = "952 WATERBIRD WAY"
    rows = _measures(tmp_path, xw)
    assert "acme-fill" not in set(rows["site_id"]) and "newby-island" in set(rows["site_id"])


# --- the pull -------------------------------------------------------------------------------


def _portal(seen: list, *, names=None, truncated=False):
    """A stand-in for the portal's API that answers from the recorded rows."""
    names = names or {rid: name for rid, name in geotracker.RESOURCES.values()}

    def answer(request: httpx.Request) -> httpx.Response:
        url = urlparse(str(request.url))
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        action = url.path.rsplit("/", 1)[-1]
        seen.append((action, q))
        if action == "resource_show":
            result = {
                "name": names[q["id"]],
                "url": f"https://publish.data.ca.gov/{q['id']}.csv",
                "last_modified": "2026-10-13T17:11:50",
                "datastore_active": True,
            }
        elif action == "datastore_search":
            rows = _rows("sites")
            result = {"records": rows, "total": len(rows)}
        else:
            key = "wells" if geotracker.RESOURCES["wells"][0] in q["sql"] else "pfas"
            asked = q["sql"].split("IN (")[1].split(")")[0].replace("'", "").split(", ")
            rows = [r for r in _rows(key) if r["gm_well_id"].split("-")[0] in asked]
            result = {"records": rows, "records_truncated": truncated}
        return httpx.Response(200, json={"success": True, "result": result})

    return httpx.Client(transport=httpx.MockTransport(answer))


def test_the_pull_asks_only_for_the_matched_records_and_never_for_a_result(tmp_path):
    seen: list = []
    crosswalk = _read_crosswalk(tmp_path)
    pull_dir = geotracker.pull(crosswalk, tmp_path / "raw", client=_portal(seen))
    assert pull_dir.parent == tmp_path / "raw" / geotracker.SOURCE
    assert sorted(p.name for p in pull_dir.iterdir()) == [
        "manifest.json",
        "pfas.json",
        "sites.json",
        "wells.json",
    ]
    params = geotracker.pull_details(pull_dir)
    assert params["global_ids"] == sorted(crosswalk["global_id"])
    assert set(params["files"]) == {"sites", "wells", "pfas"}
    sql = [q["sql"] for action, q in seen if action == "datastore_search_sql"]
    assert len(sql) == 2 and all(NEWBY in s and SHORELINE in s for s in sql)
    assert not any(col in json.dumps(seen) for col in geotracker.NEVER_READ)
    assert geotracker.finished_pulls(tmp_path / "raw") == [pull_dir]
    assert len(geotracker.read(pull_dir, "wells")) == len(_rows("wells"))


def test_a_file_renamed_on_the_portal_stops_the_pull_and_leaves_nothing(tmp_path):
    names = {rid: name for rid, name in geotracker.RESOURCES.values()}
    names[geotracker.RESOURCES["pfas"][0]] = "Something else"
    with pytest.raises(ValueError, match="is now 'Something else'"):
        geotracker.pull(
            _read_crosswalk(tmp_path), tmp_path / "raw", client=_portal([], names=names)
        )
    assert not (tmp_path / "raw").exists()


def test_an_answer_cut_short_stops_the_pull(tmp_path):
    with pytest.raises(ValueError, match="cut an answer short"):
        geotracker.pull(
            _read_crosswalk(tmp_path), tmp_path / "raw", client=_portal([], truncated=True)
        )
    assert not (tmp_path / "raw").exists()


def test_the_step_writes_the_figures_and_lists_records_to_check(tmp_path, monkeypatch):
    base = config.load_project()
    folders = {name: tmp_path / name for name in ("raw", "interim", "registry")}
    project = base.model_copy(update={"paths": base.paths.model_copy(update=folders)})
    (tmp_path / "registry").mkdir()
    _crosswalk().to_csv(tmp_path / "registry" / "geotracker_crosswalk.csv", index=False)
    with pytest.raises(FileNotFoundError, match="mw ingest geotracker"):
        pipeline.write_geotracker(project)
    real_pull = geotracker.pull
    monkeypatch.setattr(geotracker, "pull", lambda xw, raw: real_pull(xw, raw, client=_portal([])))
    counts = pipeline.ingest_geotracker(project)
    assert counts["matches_confirmed_by_address"] == 4
    assert counts["matches_awaiting_a_hand_check"] == 1
    assert counts["landfills_with_figures"] == 4
    assert counts["landfills_with_pfas_tests"] == 2
    rows = pd.read_parquet(tmp_path / "interim" / "site_metrics" / f"{geotracker.SOURCE}.parquet")
    assert len(rows) == counts["measure_rows"]
    # in the project's counties and matched to no landfill: listed for a hand check
    unmatched = pd.read_csv(tmp_path / "interim" / "geotracker" / "unmatched.csv")
    assert sorted(unmatched["global_id"]) == ["L10003305286", "L10009838494"]
    # a record matched later than the newest pull needs a new download
    xw = _crosswalk(global_id=[NEWBY, ACME, "L10009838494", PACHECO, ZANKER])
    xw.to_csv(tmp_path / "registry" / "geotracker_crosswalk.csv", index=False)
    with pytest.raises(FileNotFoundError, match="without --offline"):
        pipeline.write_geotracker(project)


# --- the catalogue and the terms ----------------------------------------------------------------


def test_the_catalogue_describes_the_measures_as_the_step_writes_them():
    measures = config.load_metrics().measures
    for metric_id, unit in geotracker.UNITS.items():
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == (unit, "reported", geotracker.SOURCE)


def test_the_source_is_open_for_counts_and_names_its_terms():
    term = load_data_terms().sources[geotracker.SOURCE]
    assert term.confirmed and not term.restricted and not term.display_only
    assert not term.raw_publishable  # the rows themselves are not republished
    assert term.terms_url and term.instruments == ()


def test_published_rows_are_open(tmp_path):
    rows = _measures(tmp_path)
    _write_inputs(tmp_path)
    _write(tmp_path, rows, name=geotracker.SOURCE)
    got = _build(tmp_path).tables["site_metrics"]
    got = got[got["source"] == geotracker.SOURCE]
    assert len(got) and not got["restricted"].any() and not got["display_only"].any()
