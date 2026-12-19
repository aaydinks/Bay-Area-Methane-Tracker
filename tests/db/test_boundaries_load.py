"""Load the map's county and district lines into the migrated database (ADR 0040)."""

from __future__ import annotations

import pytest

from methanewatch import config
from methanewatch.publish import boundaries as bnd
from tests.db.conftest import as_role, rows, run_script

psycopg = pytest.importorskip("psycopg")

PROJECT = config.load_project()
FOLDER = PROJECT.resolve(PROJECT.paths.datasets) / "boundaries"


@pytest.fixture
def clean(test_dsn):
    with psycopg.connect(test_dsn, autocommit=True) as conn:
        run_script(conn, "delete from public.boundaries;")
    yield test_dsn
    with psycopg.connect(test_dsn, autocommit=True) as conn:
        run_script(conn, "delete from public.boundaries;")


def _plan(*regions):
    terms = config.load_data_terms()
    district = terms.sources["carb-air-districts"].model_copy(
        update={"confirmed": True, "derived_publishable": True}
    )
    terms = terms.model_copy(update={"sources": {**terms.sources, "carb-air-districts": district}})
    return bnd.plan(PROJECT, config.PublicScope(regions=regions, tiers=("pilot",)), terms, FOLDER)


def _table(conn):
    return rows(
        conn,
        "select boundary_id, kind, name, source, as_of, extensions.st_astext(geom) "
        "from public.boundaries order by boundary_id",
    )


def test_load_is_repeatable_and_replaces_what_it_loaded(clean):
    default = bnd.plan(
        PROJECT,
        config.PublicScope(regions=("bay-area",), tiers=("pilot",)),
        config.load_data_terms(),
        FOLDER,
    ).outlines
    with_district = _plan("bay-area").outlines
    assert bnd.apply(clean, with_district) == {"removed": 0, "loaded": 10}
    with psycopg.connect(clean) as conn:
        first = _table(conn)
    assert bnd.apply(clean, with_district) == {"removed": 10, "loaded": 10}
    with psycopg.connect(clean) as conn:
        assert _table(conn) == first
        assert rows(conn, "select count(*) from public.boundaries where kind = 'air-district'") == [
            (1,)
        ]
    # the default (CARB unconfirmed) takes the district line back out
    assert bnd.apply(clean, default) == {"removed": 10, "loaded": 9}
    with psycopg.connect(clean) as conn:
        assert [k for (k,) in rows(conn, "select distinct kind from public.boundaries")] == [
            "county"
        ]
    # an empty scope clears the lines
    assert bnd.apply(clean, []) == {"removed": 9, "loaded": 0}
    with psycopg.connect(clean) as conn:
        assert rows(conn, "select count(*) from public.boundaries") == [(0,)]


def test_anonymous_key_reads_the_lines_through_the_view(clean):
    bnd.apply(clean, _plan("bay-area").outlines)
    with psycopg.connect(clean, autocommit=True) as conn, as_role(conn, "anon"):
        got = rows(
            conn,
            "select boundary_id, kind, as_of, source, geojson->>'type' "
            "from public.v_boundaries order by boundary_id",
        )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("delete from public.boundaries")
    assert len(got) == 10
    assert all(t == "MultiPolygon" for *_, t in got)
    district = next(r for r in got if r[1] == "air-district")
    assert district[0] == "air-district-ba" and str(district[2]) == "2004-03-01"
    assert {r[3] for r in got if r[1] == "county"} == {
        "US Census Bureau, 2025 Cartographic Boundary Files"
    }


def test_a_failed_load_changes_nothing(clean):
    bnd.apply(clean, _plan("bay-area").outlines)
    bad = bnd.Outline(
        "county-bad", "not-a-kind", "Bad", "test", None, _plan("bay-area").outlines[0].geometry
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        bnd.apply(clean, [bad])
    with psycopg.connect(clean) as conn:
        assert rows(conn, "select count(*) from public.boundaries") == [(10,)]
