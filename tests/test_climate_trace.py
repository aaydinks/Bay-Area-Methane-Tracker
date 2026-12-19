"""Climate TRACE's modelled landfill emissions, shown as another group's model (ADR 0053).

``tests/fixtures/climate_trace/`` holds Climate TRACE's API answers of 2026-12-19 (release
v5.13.0), cut down to four California landfills: Newby Island, Sonoma County Central, Zanker
Road (Nine Par) and Sunshine Canyon, far to the south. The three per-source records are the
ones the pull asks for: those near a test landfill.
"""

import json
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd
import pytest
from shapely.geometry import Point

from methanewatch import config
from methanewatch.config import load_data_terms
from methanewatch.ingest import climate_trace as ct
from methanewatch.ingest import pipeline
from methanewatch.report.lint import check_text
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

FIXTURE = Path(__file__).parent / "fixtures" / "climate_trace"
NEWBY, SONOMA, ZANKER, FAR = "46005943", "46006534", "46008399", "46005635"
TRACED = "CalRecycle LandfillBoundaries layer (drawn from permit maps; data as of 2021-09)"
BUFFER = "provisional 750 m buffer around CalRecycle SWIS point"


def _point(source_id: str) -> Point:
    s = next(
        s
        for s in json.loads((FIXTURE / "sources-ch4.json").read_text())
        if str(s["id"]) == source_id
    )
    return Point(s["centroid"]["longitude"], s["centroid"]["latitude"])


def _sites() -> gpd.GeoDataFrame:
    """Four test landfills: two with a source inside and an agreeing name (one outline is a
    provisional buffer), one with a source inside whose name differs, one with none near."""
    rows = [
        ("newby-island", "Newby Island Landfill", _point(NEWBY), 300, TRACED),
        ("sonoma-central", "Sonoma Central Landfill", _point(SONOMA), 750, BUFFER),
        ("zanker-material", "Zanker Material Processing Facility", _point(ZANKER), 200, TRACED),
        ("shoreline", "Shoreline Landfill", Point(-122.085, 37.431), 400, TRACED),
    ]
    df = gpd.GeoDataFrame(
        {
            "site_id": [r[0] for r in rows],
            "name": [r[1] for r in rows],
            "polygon_source": [r[4] for r in rows],
        },
        geometry=[r[2] for r in rows],
        crs="EPSG:4326",
    ).to_crs(ct.CRS_M)
    df["geometry"] = [g.buffer(r[3]) for g, r in zip(df.geometry, rows, strict=True)]
    return df.to_crs("EPSG:4326")


def _fake_api(seen: list[str], release: str = "v5.13.0", second: str | None = None) -> httpx.Client:
    calls = {"metadata": 0}

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        path, q = request.url.path, dict(request.url.params)
        if path == "/v7/metadata":
            calls["metadata"] += 1
            meta = json.loads((FIXTURE / "metadata.json").read_text())
            meta["dataVersion"] = second if (second and calls["metadata"] > 1) else release
            return httpx.Response(200, json=meta)
        if path == "/v7/sources":
            assert (q["subsectors"], q["gadmId"], q["year"]) == (ct.SUBSECTOR, ct.AREA, "2025")
            return httpx.Response(200, content=(FIXTURE / f"sources-{q['gas']}.json").read_bytes())
        if path.startswith("/v7/sources/"):
            file = FIXTURE / "source" / f"{path.rsplit('/', 1)[1]}.json"
            return (
                httpx.Response(200, content=file.read_bytes())
                if file.exists()
                else httpx.Response(404)
            )
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(answer))


def _pulled(tmp_path: Path) -> Path:
    return ct.pull(tmp_path / "raw", _sites(), client=_fake_api([]), pause_s=0)


# --- the release and the lists


def test_the_newest_full_year_comes_from_the_release_coverage():
    assert ct.newest_full_year({"temporalCoverage": {"end": "2026-09"}}) == 2025
    assert ct.newest_full_year({"temporalCoverage": {"end": "2025-12"}}) == 2025
    with pytest.raises(ValueError, match="YYYY-MM"):
        ct.newest_full_year({"temporalCoverage": {"end": "2026"}})


def test_a_list_with_another_unit_year_or_a_full_page_is_refused():
    good = json.loads((FIXTURE / "sources-ch4.json").read_text())
    assert ct.check_list(good, "ch4", 2025) == good
    with pytest.raises(ValueError, match="unit"):
        ct.check_list(
            [{**good[0], "emissionsFactorUnits": "t of CO2e_100yr per t of waste"}], "ch4", 2025
        )
    with pytest.raises(ValueError, match="year"):
        ct.check_list(good, "ch4", 2024)
    with pytest.raises(ValueError, match="full"):
        ct.check_list(good * 250, "ch4", 2025)
    with pytest.raises(ValueError, match="twice"):
        ct.check_list([good[0], good[0]], "ch4", 2025)


def test_the_pull_reads_one_release_and_asks_only_for_sources_near_a_landfill(tmp_path):
    seen: list[str] = []
    pull_dir = ct.pull(tmp_path / "raw", _sites(), client=_fake_api(seen), pause_s=0)
    manifest = json.loads((pull_dir / "manifest.json").read_text())
    assert manifest["source"] == ct.SOURCE and manifest["endpoint"] == ct.API
    assert manifest["params"]["release"] == "v5.13.0" and manifest["params"]["year"] == 2025
    assert sorted(manifest["files"]) == [
        "metadata.json",
        f"source/{NEWBY}.json",
        f"source/{SONOMA}.json",
        f"source/{ZANKER}.json",
        "sources-ch4.json",
        "sources-nmvoc.json",
        "sources-pm2_5.json",
    ]
    # the release twice, one list a gas, one record a nearby source; never the far landfill
    assert len(seen) == 2 + 3 + 3 and not any(FAR in url for url in seen)
    assert all(url.startswith(ct.API) for url in seen)


def test_a_release_that_changes_during_the_pull_leaves_nothing(tmp_path):
    with pytest.raises(ValueError, match="release changed"):
        ct.pull(tmp_path / "raw", _sites(), client=_fake_api([], second="v5.14.0"), pause_s=0)
    assert not (tmp_path / "raw").exists()


def test_the_table_holds_every_landfill_with_three_figures_and_a_label_only_where_pulled(tmp_path):
    sources = ct.read_pull(_pulled(tmp_path))
    assert list(sources["source_id"]) == [FAR, NEWBY, SONOMA, ZANKER]
    assert (sources["release"] == "v5.13.0").all() and (sources["year"] == 2025).all()
    newby = sources.set_index("source_id").loc[NEWBY]
    assert newby["ct_ch4"] == pytest.approx(14631.097, abs=0.01)
    assert newby["ct_ch4_confidence"] == "high"
    assert pd.isna(sources.set_index("source_id").loc[FAR, "ct_ch4_confidence"])
    # NMVOC and fine particles are one fixed share of the methane figure at every landfill
    for metric_id in ("ct_nmvoc", "ct_pm25"):
        shares = sources[metric_id] / sources["ct_ch4"]
        assert shares.max() == pytest.approx(shares.min(), rel=1e-9)


# --- the match


@pytest.mark.parametrize(
    ("a", "b", "agree"),
    [
        ("Sonoma Central Landfill", "Sonoma County Central Disposal Site", True),
        ("L and D Landfill", "L & D Landfill Company", True),
        ("Tri-Cities Landfill", "Tri-Cities Recycling", True),
        ("Sacramento City Landfill", "City Of Sacramento Landfill", True),
        ("Zanker Material Processing Facility", "Zanker Road (Nine Par) Slf", False),
        ("UC Davis Landfill", "University Of California At Davis Slf", False),
        ("Shoreline Landfill", "Palo Alto Landfill And Recycling Center", False),
        ("Landfill", "Sanitary Landfill", False),  # no distinctive word: never a match
    ],
)
def test_names_agree_when_every_distinctive_word_of_one_is_in_the_other(a, b, agree):
    assert ct.names_agree(a, b) is agree


def test_the_rule_confirms_a_point_inside_with_an_agreeing_name_and_nothing_else(tmp_path):
    sites = _sites()
    cands = ct.candidates(ct.read_pull(_pulled(tmp_path)), sites)
    suggested = ct.suggest(cands, sites).set_index("site_id")
    assert suggested.loc["newby-island", ["ct_source_id", "status"]].tolist() == [
        NEWBY,
        "confirmed",
    ]
    assert suggested.loc["sonoma-central", "status"] == "confirmed"
    assert "provisional buffer" in suggested.loc["sonoma-central", "notes"]
    assert suggested.loc["zanker-material", "status"] == "check"
    assert "names differ" in suggested.loc["zanker-material", "notes"]
    assert suggested.loc["shoreline", ["ct_source_id", "status"]].tolist() == ["", "none"]


def test_one_source_is_confirmed_for_one_landfill_only(tmp_path):
    path = tmp_path / "xw.csv"
    rows = [
        ["newby-island", NEWBY, "Newby Island Landfill", "confirmed", ""],
        ["all-purpose", NEWBY, "Newby Island Landfill", "confirmed", ""],
    ]
    pd.DataFrame(rows, columns=ct.CROSSWALK_COLUMNS).to_csv(path, index=False)
    with pytest.raises(ValueError, match="more than one landfill"):
        ct.read_crosswalk(path)
    rows[1][3] = "maybe"
    pd.DataFrame(rows, columns=ct.CROSSWALK_COLUMNS).to_csv(path, index=False)
    with pytest.raises(ValueError, match="statuses"):
        ct.read_crosswalk(path)


def test_every_registry_site_has_one_line_in_the_crosswalk():
    xw = ct.read_crosswalk(config.REPO_ROOT / "data" / "registry" / "climate_trace_crosswalk.csv")
    sites = pd.read_csv(config.REPO_ROOT / "data" / "registry" / "sites.csv", dtype=str)
    assert sorted(xw["site_id"]) == sorted(sites["site_id"])
    assert (xw.loc[xw["status"] == "check", "notes"].str.startswith("Awaiting a hand check")).all()


# --- the measures


def _measures(tmp_path: Path, statuses: dict[str, str] | None = None):
    sites = _sites()
    sources = ct.read_pull(_pulled(tmp_path))
    cands = ct.candidates(sources, sites)
    xw = ct.suggest(cands, sites)
    for site_id, status in (statuses or {}).items():
        xw.loc[xw["site_id"] == site_id, "status"] = status
    return ct.measures(sources, xw, cands, sites, pull_id="climate-trace-test")


def test_only_confirmed_landfills_get_rows_with_six_measures_for_the_newest_full_year(tmp_path):
    rows, left_out = _measures(tmp_path)
    assert left_out.empty
    assert sorted(set(rows["site_id"])) == ["newby-island", "sonoma-central"]
    newby = rows[rows["site_id"] == "newby-island"].set_index("metric_id")
    assert list(newby.index) == [
        "ct_source_name",
        "ct_release",
        "ct_ch4",
        "ct_ch4_confidence",
        "ct_nmvoc",
        "ct_pm25",
    ]
    assert set(rows["period"]) == {"2025"} and set(rows["kind"]) == {"context"}
    assert set(rows["source"]) == {ct.SOURCE} and set(newby["source_id"]) == {NEWBY}
    assert newby.loc["ct_source_name", "value_text"] == "Newby Island Landfill"
    assert newby.loc["ct_release", "value_text"] == "v5.13.0"
    assert newby.loc["ct_ch4", "unit"] == "t/yr"
    assert newby["url"].str.contains(f"asset={NEWBY}").all()
    # a match through a provisional outline is shown, marked not confirmed
    assert newby["confirmed"].all()
    assert not rows.loc[rows["site_id"] == "sonoma-central", "confirmed"].any()


def test_a_confirmed_match_that_no_longer_holds_is_left_out_with_its_reason(tmp_path):
    rows, left_out = _measures(tmp_path, {"zanker-material": "confirmed"})
    assert "zanker-material" not in set(rows["site_id"])
    assert left_out.set_index("site_id").loc["zanker-material", "reason"] == "names no longer agree"


def test_a_match_confirmed_by_hand_is_shown_without_the_rule(tmp_path):
    # Zanker Road's point is inside the Zanker Material outline, but the names differ: the rule
    # leaves it for a hand check, and a person may confirm it.
    rows, left_out = _measures(tmp_path, {"zanker-material": ct.BY_HAND})
    assert left_out.empty
    zanker = rows[rows["site_id"] == "zanker-material"]
    assert len(zanker) == 6 and zanker["confirmed"].all()
    assert set(zanker["source_id"]) == {ZANKER}


def test_a_hand_match_still_needs_its_source_in_the_release(tmp_path):
    sites = _sites()
    sources = ct.read_pull(_pulled(tmp_path))
    cands = ct.candidates(sources, sites)
    xw = ct.suggest(cands, sites)
    i = xw.index[xw["site_id"] == "shoreline"][0]
    xw.loc[i, ["ct_source_id", "status"]] = ["99999999", ct.BY_HAND]
    rows, left_out = ct.measures(sources, xw, cands, sites, pull_id="climate-trace-test")
    assert "shoreline" not in set(rows["site_id"])
    assert left_out.set_index("site_id").loc["shoreline", "reason"] == (
        "not in this release's California list"
    )


def test_the_pull_also_reads_the_record_of_a_hand_match_beyond_the_search(tmp_path):
    # Without the Newby Island test landfill, no landfill is near Newby Island's point; a hand
    # match still asks for its record. A source the release does not list is never asked for.
    sites = _sites()
    sites = sites[sites["site_id"] != "newby-island"]
    seen: list[str] = []
    pull_dir = ct.pull(
        tmp_path / "raw", sites, client=_fake_api(seen), pause_s=0, also=(NEWBY, "1")
    )
    assert sum(f"/v7/sources/{NEWBY}?" in url for url in seen) == 1
    assert not any("/v7/sources/1?" in url for url in seen)
    assert (pull_dir / "source" / f"{NEWBY}.json").exists()


def test_the_catalogue_describes_the_measures_as_the_step_writes_them():
    measures = config.load_metrics().measures
    for metric_id, unit in ct.UNITS.items():
        entry = measures[metric_id]
        assert (entry.unit, entry.kind, entry.source) == (unit, "context", ct.SOURCE)
        assert check_text(entry.label) == [] and check_text(entry.caveat or "") == []
    for metric_id in ("ct_ch4", "ct_nmvoc", "ct_pm25"):
        assert "measurement" in measures[metric_id].caveat


def test_the_source_is_open_by_licence_but_held_back_for_its_carbon_mapper_inputs():
    term = load_data_terms().sources[ct.SOURCE]
    assert term.raw_publishable and term.derived_publishable
    assert not term.confirmed and term.restricted and not term.display_only
    assert term.terms_url == "https://climatetrace.org/terms" and "CC BY 4.0" in term.credit_line


def test_published_rows_stay_restricted(tmp_path):
    rows, _ = _measures(tmp_path)
    _write_inputs(tmp_path)
    _write(tmp_path, rows, name=ct.SOURCE)
    got = _build(tmp_path).tables["site_metrics"]
    got = got[got["source"] == ct.SOURCE]
    assert len(got) and got["restricted"].all() and not got["display_only"].any()


# --- the step


def _project(tmp_path: Path) -> config.ProjectConfig:
    base = config.load_project()
    folders = {
        "raw": tmp_path / "raw",
        "interim": tmp_path / "interim",
        "registry": tmp_path / "registry",
    }
    return base.model_copy(update={"paths": base.paths.model_copy(update=folders)})


def test_the_step_needs_a_site_table_and_a_pull(tmp_path):
    project = _project(tmp_path)
    with pytest.raises(FileNotFoundError, match="mw sites build"):
        pipeline.ingest_climate_trace(project)
    (tmp_path / "interim").mkdir()
    _sites().to_parquet(tmp_path / "interim" / "sites.parquet")
    with pytest.raises(FileNotFoundError, match="mw ingest climate-trace"):
        pipeline.write_climate_trace(project)


def test_the_step_pulls_matches_and_writes_the_measure_file(tmp_path, monkeypatch):
    project = _project(tmp_path)
    (tmp_path / "interim").mkdir()
    _sites().to_parquet(tmp_path / "interim" / "sites.parquet")
    registry = tmp_path / "registry"
    registry.mkdir()
    sites = _sites()
    real_pull = ct.pull
    monkeypatch.setattr(
        ct,
        "pull",
        lambda raw, s, also=(): real_pull(raw, s, client=_fake_api([]), pause_s=0, also=also),
    )
    pulled = real_pull(tmp_path / "scratch", sites, client=_fake_api([]), pause_s=0)
    xw = ct.suggest(ct.candidates(ct.read_pull(pulled), sites), sites)
    xw.to_csv(registry / "climate_trace_crosswalk.csv", index=False)

    counts = pipeline.ingest_climate_trace(project)
    assert (counts["release"], counts["year"], counts["california_landfills"]) == (
        "v5.13.0",
        2025,
        4,
    )
    assert (counts["crosswalk_confirmed"], counts["crosswalk_awaiting_check"]) == (2, 1)
    assert counts["crosswalk_confirmed_by_hand"] == 0
    assert counts["sites_with_figures"] == 2 and counts["rows"] == 12
    assert counts["rule_differs_from_crosswalk"] == "none"
    interim = tmp_path / "interim"
    assert sorted(p.name for p in (interim / "climate_trace").iterdir()) == [
        "left_out.csv",
        "match_candidates.csv",
        "sources.parquet",
        "suggested_crosswalk.csv",
    ]
    rows = pd.read_parquet(interim / "site_metrics" / "climate-trace.parquet")
    assert len(rows) == 12
    assert pipeline.write_climate_trace(project) == counts
