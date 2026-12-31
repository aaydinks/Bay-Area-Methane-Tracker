"""Published flights that measured a landfill's whole methane emission (ADR 0058).

``tests/fixtures/whole_site_flights/`` holds page texts laid out as the four publications print
them, with made-up figures.
"""

import io
import json
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd
import pytest
from shapely.geometry import Point

from methanewatch import config
from methanewatch.config import load_data_terms
from methanewatch.ingest import pipeline
from methanewatch.ingest import whole_site_flights as wsf
from methanewatch.report.lint import check_text
from tests.test_publish_snapshot import _write_inputs
from tests.test_site_metrics import _build, _write

FIXTURE = Path(__file__).parent / "fixtures" / "whole_site_flights"
REGISTRY = Path(__file__).parents[1] / "data" / "registry"
KEYED = """landfill,flight_date,ch4_kg_h,uncertainty_kg_h,page,confirmed
Altamont,2016-11-09,2100,400,S22,true
Altamont,2017-12-07,1300,500,S22,true
Altamont,2018-05-10,1700,260,S22,true
Newby Island,2018-05-11,800,150,S22,false
Newby Island,2019-06-12,900,210,S22,true
Sonoma County,2018-07-17,790,120,S23,false
"""
CROSSWALK = """publication,landfill,site_id,confirmed,notes
guha-2020,Altamont,altamont,true,
guha-2020,Newby Island,newby-island,true,
guha-2020,Sonoma County,sonoma-central,false,
16RD018,Potrero Hills,potrero-hills,false,
16RD018,Newby Island,newby-island,false,
16RD018,Far Canyon,,false,Far to the south.
16ISD006,Tiny Disposal Site,,false,Far to the north.
16ISD006,Site A,,false,Name withheld.
16ISD006,Potrero Hills LF,potrero-hills,false,
18RD032,Central,sonoma-central,false,
18RD032,Compost Works Inc,,false,Not a landfill.
18RD032,Newby Island,newby-island,false,
18RD032,Potrero Hills,potrero-hills,false,
"""


def _pages(name: str) -> list[str]:
    return [p.read_text() for p in sorted(FIXTURE.glob(f"{name}-*.txt"))]


def _documents() -> dict[str, list[str]]:
    names = {"guha-2020": "guha", "16RD018": "16rd018", "16ISD006": "calpoly", "18RD032": "18rd032"}
    return {key: _pages(name) for key, name in names.items()}


def _changed(name: str, old: str, new: str) -> list[str]:
    pages = _pages(name)
    assert sum(p.count(old) for p in pages) >= 1
    return [p.replace(old, new) for p in pages]


def _keyed(text: str = KEYED) -> pd.DataFrame:
    return wsf.read_guha_keyed(_file(text, wsf.GUHA_FILE))


def _crosswalk(text: str = CROSSWALK) -> pd.DataFrame:
    return wsf.read_crosswalk(_file(text, wsf.CROSSWALK_FILE))


class _Text(io.StringIO):
    """A registry file held in memory, with the name the readers put in their messages."""

    name = ""


def _file(text: str, name: str) -> _Text:
    out = _Text(text)
    out.name = name
    return out


def _sites() -> gpd.GeoDataFrame:
    points = {
        "altamont": (-121.65, 37.75),
        "newby-island": (-121.94, 37.46),
        "sonoma-central": (-122.75, 38.30),
        "potrero-hills": (-121.98, 38.21),
    }
    df = gpd.GeoDataFrame(
        {"site_id": list(points), "name": list(points)},
        geometry=[Point(p) for p in points.values()],
        crs="EPSG:4326",
    ).to_crs(wsf.CRS_M)
    df["geometry"] = df.buffer(300)
    return df.to_crs("EPSG:4326")


def _assemble(documents=None, keyed=None, crosswalk=None):
    return wsf.assemble(
        documents or _documents(),
        _keyed() if keyed is None else keyed,
        _crosswalk() if crosswalk is None else crosswalk,
        _sites(),
        pull_id="whole-site-flights-x",
    )


# ---- the readers


def test_guha_rows_take_their_names_from_the_keyed_file_and_are_checked_against_the_pdf():
    rows = wsf.guha_flights(_pages("guha"), _keyed())
    assert [(r["landfill"], r["flight_date"], r["ch4_published"]) for r in rows][2:5] == [
        ("Altamont", "2018-05-10", 1700.0),
        ("Newby Island", "2018-05-11", 800.0),  # printed on the same line in the PDF's text
        ("Newby Island", "2019-06-12", 900.0),  # carries the 2018 inventory figure
    ]
    with pytest.raises(wsf.LayoutError, match="differs from the PDF"):
        wsf.guha_flights(_pages("guha"), _keyed(KEYED.replace("1700,260", "1070,260")))
    with pytest.raises(wsf.LayoutError, match="has 6 rows"):
        wsf.guha_flights(_pages("guha"), _keyed().iloc[1:])


def test_a_guha_name_on_the_wrong_row_is_caught_by_the_inventory_column():
    swapped = KEYED.replace("Altamont,2018-05-10", "Newby Island,2018-05-10")
    with pytest.raises(wsf.LayoutError, match="another landfill's inventory figure"):
        wsf.guha_flights(_pages("guha"), _keyed(swapped))


def test_guha_refuses_a_dated_line_it_cannot_read():
    with pytest.raises(wsf.LayoutError, match="was not read"):
        wsf.read_guha(_changed("guha", "ARB 6/12/2019 900 210", "ARB 6/12/2019 900 -"))


def test_16rd018_joins_wrapped_names_and_agrees_with_its_own_averages():
    rows = wsf.read_16rd018(_pages("16rd018"))
    assert [r["landfill"] for r in rows] == [
        "Potrero Hills",
        "Potrero Hills",
        "Newby Island",
        "Far Canyon",
    ]
    assert rows[0]["ch4_published"] == 1900 and rows[0]["uncertainty_published"] == 910
    assert (rows[2]["lat"], rows[2]["lon"]) == (37.46, -121.94)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("1,111 1,900 910", "1,111 1,990 910", "do not give table 2's average"),
        ("Portrero Hills 2 2000.0", "Portrero Hills 2 2100.0", "average for Portrero Hills"),
        ("Portrero Hills 2", "Elsewhere 2", "averages other landfills"),
        ("1,333 801 150", "1,333 801", "cannot read"),
        ("CH4 Em. Radius", "CO2 Em. Radius", "other columns"),
    ],
)
def test_16rd018_refuses_what_it_does_not_expect(old, new, message):
    with pytest.raises(wsf.LayoutError, match=message):
        wsf.read_16rd018(_changed("16rd018", old, new))


def test_calpoly_reads_both_slides_and_notes_rates_below_detection():
    rows = wsf.read_calpoly(_pages("calpoly"))
    assert [r["landfill"] for r in rows] == ["Tiny Disposal Site", "Site A", "Potrero Hills LF"]
    assert rows[0]["note"] == "below the method's detection limit" and rows[1]["note"] is None
    pages = _pages("calpoly")
    with pytest.raises(wsf.LayoutError, match="differ"):
        wsf.read_calpoly([pages[0], pages[1].replace("345.6", "354.6")])
    with pytest.raises(wsf.LayoutError, match="two slides, found 1"):
        wsf.read_calpoly(pages[:1])


def test_18rd032_tells_one_asterisk_from_two():
    rows = {(r["landfill"], r["flight_date"]): r for r in wsf.read_18rd032(_pages("18rd032"))}
    assert len(rows) == 8
    assert not rows["Central", "2020-04-15"]["usable"]  # one: not for quantitative use
    assert rows["Central", "2020-10-09"]["usable"]  # two: another gas was below detection
    assert rows["Central", "2020-10-09"]["ch4_published"] == -22
    assert ("Compost Works Inc", "2020-11-02") in rows
    failed = rows["Newby Island", "2019-11-22"]
    assert failed["ch4_published"] is None and not failed["usable"]
    assert "likely underestimate" in rows["Newby Island", "2020-04-22"]["note"]
    assert not rows["Newby Island", "2021-02-17"]["in_text"]  # the text gives no rate


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("4 landfills (8", "4 landfills (9", "it states 9 at 4"),
        ("emission of 510 ± 160", "emission of 501 ± 160", "another rate for flight 1"),
        ("7. Newby Island LF, 02-17-21", "7. Newby Island LF, 02-18-21", "dated 02-18-21"),
        ("8. Potrero Hills LF, 04-15-20", "Potrero Hills", "covers 7 of 8"),
        ("1900 ± 700 21 ± 12", "1900 21 ± 12", "cannot read"),
        ("Newby Island* 11/22/19", "Newby Island 11/22/19", "no rate and no flag"),
        ("*indicates that the measurement was attempted", "*indicates", "asterisks"),
    ],
)
def test_18rd032_refuses_what_it_does_not_expect(old, new, message):
    with pytest.raises(wsf.LayoutError, match=message):
        wsf.read_18rd032(_changed("18rd032", old, new))


# ---- matching and repeats


def test_one_flight_in_two_publications_is_kept_once_from_the_open_one():
    flights, unmatched = _assemble()
    repeats = flights[flights["repeat_of"].notna()]
    assert list(zip(repeats["publication"], repeats["flight_date"], strict=True)) == [
        ("16RD018", "2018-05-11")
    ]
    assert repeats["repeat_of"].tolist() == ["guha-2020"]
    assert set(unmatched["landfill"]) == {
        "Far Canyon",
        "Tiny Disposal Site",
        "Site A",
        "Compost Works Inc",
    }
    assert (unmatched["notes"] != "").all()


def test_two_publications_that_disagree_on_one_flight_stop_the_step():
    documents = _documents()
    documents["16RD018"] = [
        p.replace("1,333 801 150", "1,333 803 150").replace("4 1550.3", "4 1550.8")
        for p in documents["16RD018"]
    ]
    with pytest.raises(wsf.LayoutError, match="give different figures"):
        _assemble(documents)


def test_names_are_never_guessed():
    without = _crosswalk(CROSSWALK.replace("18RD032,Central,sonoma-central,false,\n", ""))
    with pytest.raises(ValueError, match=r"does not list .*Central"):
        _assemble(crosswalk=without)
    extra = _crosswalk(CROSSWALK + "18RD032,Nowhere,,false,Not there.\n")
    with pytest.raises(ValueError, match="no publication uses"):
        _assemble(crosswalk=extra)
    wrong = _crosswalk(
        CROSSWALK.replace("18RD032,Central,sonoma-central", "18RD032,Central,altamont")
    )
    with pytest.raises(ValueError, match="away from the landfill"):
        _assemble(crosswalk=wrong)
    with pytest.raises(ValueError, match="needs a reason"):
        _crosswalk(CROSSWALK.replace("Name withheld.", ""))


# ---- measures


def _values(rows: pd.DataFrame, site_id: str) -> dict:
    mine = rows[rows["site_id"] == site_id]
    return {
        (r.metric_id, r.period): r.value if pd.notna(r.value) else r.value_text
        for r in mine.itertuples()
    }


def test_measures_list_each_usable_flight_and_never_combine_the_two_sources():
    rows = wsf.measures(_assemble()[0])
    newby = _values(rows, "newby-island")
    assert newby["guha_flights", "2016 to 2019"] == 2
    assert newby["guha_ch4_median", "2016 to 2019"] == 850
    assert newby["guha_flight_years", "2016 to 2019"] == "2018, 2019"
    # the repeat of 2018-05-11 is left out, and the flight that failed is only counted
    assert newby["carb_flights", "2017 to 2021"] == 2
    assert newby["carb_flights_unusable", "2017 to 2021"] == 1
    assert (newby["carb_ch4_low", "2017 to 2021"], newby["carb_ch4_high", "2017 to 2021"]) == (
        1900,
        2400,
    )
    assert ("carb_flight_ch4", "2018-05-11") not in newby
    assert ("carb_flight_ch4", "2019-11-22") not in newby
    assert newby["carb_flight_report", "2021-02-17"] == "CARB report 18RD032"
    assert "likely underestimate" in newby["carb_flight_report", "2020-04-22"]


def test_a_single_flight_gets_no_middle_value():
    sonoma = _values(wsf.measures(_assemble()[0]), "sonoma-central")
    assert sonoma["guha_flights", "2016 to 2019"] == 1
    assert ("guha_ch4_median", "2016 to 2019") not in sonoma
    assert sonoma["guha_flight_ch4", "2018-07-17"] == 790


def test_a_figure_is_confirmed_only_when_its_match_and_its_rows_were_checked():
    rows = wsf.measures(_assemble()[0])
    confirmed = rows.groupby(["site_id", "source"])["confirmed"].agg(["all", "any"])
    assert confirmed.loc[("altamont", wsf.OPEN_SOURCE), "all"]
    assert not confirmed.loc[("newby-island", wsf.OPEN_SOURCE), "any"]  # one row unchecked
    assert not confirmed.loc[("newby-island", wsf.CARB_SOURCE), "any"]


def test_the_catalogue_describes_the_measures_as_the_step_writes_them():
    measures = config.load_metrics().measures
    listed = {m for m, e in measures.items() if e.source in wsf.SOURCES}
    assert listed == set(wsf.UNITS)
    for metric_id, unit in wsf.UNITS.items():
        entry = measures[metric_id]
        source = next(s for s, prefix in wsf.SOURCES.items() if metric_id.startswith(prefix))
        assert (entry.unit, entry.kind, entry.source) == (unit, "context", source)
        assert check_text(entry.label) == [] and check_text(entry.caveat or "") == []
    for prefix in wsf.SOURCES.values():
        caveat = measures[f"{prefix}_flights"].caveat
        assert "one day" in caveat and "not comparable one to one" in caveat


def test_the_open_study_is_open_and_the_reports_are_held_back(tmp_path):
    terms = load_data_terms().sources
    guha, carb = terms[wsf.OPEN_SOURCE], terms[wsf.CARB_SOURCE]
    assert not guha.restricted and wsf.LICENCE in guha.credit_line
    assert carb.restricted and not carb.confirmed and not carb.display_only
    # no instrument of the model: these flights are never a pass
    assert guha.instruments == () and carb.instruments == ()
    rows = wsf.measures(_assemble()[0])
    _write_inputs(tmp_path)
    for source in wsf.SOURCES:
        _write(tmp_path, rows[rows["source"] == source], name=source)
    got = _build(tmp_path).tables["site_metrics"]
    assert not got.loc[got["source"] == wsf.OPEN_SOURCE, "restricted"].any()
    assert got.loc[got["source"] == wsf.CARB_SOURCE, "restricted"].all()
    assert set(got["source"]) >= set(wsf.SOURCES)


# ---- the registry files and the step


def test_the_registry_files_are_read_and_nothing_is_marked_checked_yet():
    keyed = wsf.read_guha_keyed(REGISTRY / wsf.GUHA_FILE)
    assert len(keyed) == 34 and keyed["landfill"].nunique() == 10
    crosswalk = wsf.read_crosswalk(REGISTRY / wsf.CROSSWALK_FILE)
    assert set(crosswalk["publication"]) == set(wsf.PUBLICATIONS)
    known = set(pd.read_csv(REGISTRY / "sites.csv")["site_id"])
    assert set(crosswalk["site_id"]) - {""} <= known
    assert not keyed["confirmed"].any() and not crosswalk["confirmed"].any()


def test_page_texts_reads_a_pdf():
    from matplotlib.figure import Figure

    fig = Figure()
    fig.text(0.1, 0.5, "Table 1 kg/hr")
    out = io.BytesIO()
    fig.savefig(out, format="pdf")
    pages = wsf.page_texts(out.getvalue())
    assert len(pages) == 1 and "Table 1 kg/hr" in pages[0]


def _client(licence: str = wsf.LICENCE, body: bytes = b"%PDF-") -> httpx.Client:
    keys = {p.url: key for key, p in wsf.PUBLICATIONS.items()}

    def answer(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == wsf.LICENCE_RECORD:
            record = {"license": {"name": licence}, "files": [{"id": 23987261}]}
            return httpx.Response(200, json=record)
        return httpx.Response(200, content=body + keys[url].encode())

    return httpx.Client(transport=httpx.MockTransport(answer))


@pytest.fixture
def fake_pdfs(monkeypatch):
    monkeypatch.setattr(
        wsf, "page_texts", lambda pdf: _documents()[pdf.removeprefix(b"%PDF-").decode()]
    )


def test_a_pull_keeps_the_documents_and_the_licence_record(tmp_path, fake_pdfs):
    pull = wsf.pull(tmp_path, client=_client())
    manifest = json.loads((pull / "manifest.json").read_text())
    assert set(manifest["files"]) == {p.file for p in wsf.PUBLICATIONS.values()} | {
        "guha-2020-licence-record.json"
    }
    assert manifest["n_records"] == 6 + 4 + 3 + 8
    assert wsf.pulls(tmp_path) == [pull]


def test_a_pull_that_cannot_be_used_leaves_nothing(tmp_path, fake_pdfs):
    with pytest.raises(ValueError, match=r"not 'CC BY-NC 4\.0'"):
        wsf.pull(tmp_path, client=_client(licence="In Copyright"))
    with pytest.raises(wsf.LayoutError, match="did not return a PDF"):
        wsf.pull(tmp_path, client=_client(body=b"<html>"))
    assert list(tmp_path.iterdir()) == []


def test_the_step_writes_one_file_per_source_and_touches_no_pass(tmp_path, fake_pdfs, monkeypatch):
    base = config.load_project()
    folders = {n: tmp_path / n for n in ("raw", "interim", "registry")}
    project = base.model_copy(update={"paths": base.paths.model_copy(update=folders)})
    with pytest.raises(FileNotFoundError, match="mw sites build"):
        pipeline.ingest_whole_site_flights(project)
    folders["interim"].mkdir()
    folders["registry"].mkdir()
    _sites().to_parquet(folders["interim"] / "sites.parquet")
    with pytest.raises(FileNotFoundError, match="mw ingest whole-site-flights"):
        pipeline.write_whole_site_flights(project)
    (folders["registry"] / wsf.GUHA_FILE).write_text(KEYED)
    (folders["registry"] / wsf.CROSSWALK_FILE).write_text(CROSSWALK)
    real_pull = wsf.pull
    monkeypatch.setattr(wsf, "pull", lambda raw: real_pull(raw, client=_client()))

    counts = pipeline.ingest_whole_site_flights(project)
    assert counts["usable_flights"] == 6 + 2 + 1 + 5
    assert (counts["repeats_left_out"], counts["flagged_not_quantitative"]) == (1, 2)
    assert counts["of_these_open"] == 6 and counts["landfills"] == 4
    written = {str(p.relative_to(folders["interim"])) for p in folders["interim"].rglob("*.*")}
    assert written == {
        "sites.parquet",
        "whole_site_flights/flights.parquet",
        "whole_site_flights/unmatched_names.csv",
        "site_metrics/guha-2020-flights.parquet",
        "site_metrics/carb-flights.parquet",
    }
    assert pipeline.write_whole_site_flights(project) == counts
