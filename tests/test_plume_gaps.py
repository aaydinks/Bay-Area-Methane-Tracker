"""Plumes on a landfill that no pass counts, each with its reason (synthetic tables)."""

from datetime import date

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from methanewatch.config import load_project
from methanewatch.coverage import plume_gaps

UTM = "EPSG:32610"


def lonlat(x, y):
    p = gpd.GeoSeries(gpd.points_from_xy([x], [y]), crs=UTM).to_crs("EPSG:4326").iloc[0]
    return p.x, p.y


def outlines():
    """A pilot and a screen landfill, each a 1 km square."""
    return gpd.GeoDataFrame(
        {"site_id": ["a", "b"], "tier": ["pilot", "screen"]},
        geometry=[box(590000, 4146000, 591000, 4147000), box(600000, 4146000, 601000, 4147000)],
        crs=UTM,
    )


def passes(rows):
    """``(site, instrument, day, coverage_frac, valid_frac)``; usable as the config would say."""
    return pd.DataFrame(
        [
            {"site_id": s, "instrument": i, "acquired_utc": pd.Timestamp(f"{d}T18:00Z"),
             "coverage_frac": c, "valid_frac": v, "usable": c >= 0.8 and v >= 0.7}
            for s, i, d, c, v in rows
        ]
    )  # fmt: skip


def plumes(rows):
    """``(plume_id, site, instrument, day, x, y)``, attributed inside the outline by default."""
    out = []
    for plume_id, site, instrument, day, x, y in rows:
        lon, lat = lonlat(x, y)
        out.append(
            {"plume_id": plume_id, "source": "carbonmapper", "site_id": site,
             "instrument": instrument, "acquired_utc": pd.Timestamp(f"{day}T18:05Z"),
             "origin_lon": lon, "origin_lat": lat, "attribution": "inside", "q_kg_hr": None}
        )  # fmt: skip
    return pd.DataFrame(out)


def scenes(rows):
    """``(instrument, day, (x0, y0, x1, y1))``."""
    return gpd.GeoDataFrame(
        {
            "instrument": [i for i, _, _ in rows],
            "acquired_utc": [pd.Timestamp(f"{d}T18:00Z") for _, d, _ in rows],
        },
        geometry=[box(*b) for _, _, b in rows],
        crs=UTM,
    ).to_crs("EPSG:4326")


def project():
    base = load_project()
    ingest = base.ingest.model_copy(update={"emit_plume_search_through": date(2025, 6, 30)})
    return base.model_copy(update={"ingest": ingest})


def find(overpasses, assigned, footprints):
    return plume_gaps.find(overpasses, assigned, [footprints], outlines(), project())


def test_every_plume_without_a_usable_pass_gets_one_reason():
    inside_a, inside_b = (590500, 4146500), (600500, 4146500)
    beside_a = (591300, 4146500)  # 300 m east of the outline
    overpasses = passes(
        [
            ("a", "aircraft", "2025-01-01", 1.0, 1.0),
            ("a", "aircraft", "2025-01-02", 0.4, 1.0),
            ("a", "emit", "2025-01-03", 1.0, 0.2),
            ("a", "tanager1", "2025-01-09", 1.0, 1.0),
        ]
    )
    assigned = plumes(
        [
            ("counted", "a", "aircraft", "2025-01-01", *inside_a),
            ("part", "a", "aircraft", "2025-01-02", *inside_a),
            ("cloud", "a", "emit", "2025-01-03", *inside_a),
            ("beside", "a", "aircraft", "2025-01-04", *beside_a),
            ("elsewhere", "a", "aircraft", "2025-01-05", *inside_a),
            ("none", "a", "aircraft", "2025-01-06", *inside_a),
            ("s2", "b", "sentinel2", "2025-01-07", *inside_b),
            ("late", "a", "emit", "2025-07-01", *inside_a),
            ("other-instrument", "a", "emit", "2025-01-09", *inside_a),
        ]
    )
    footprints = scenes(
        [
            ("aircraft", "2025-01-04", (591100, 4146000, 592000, 4147000)),  # holds the plume only
            ("aircraft", "2025-01-05", (595000, 4146000, 596000, 4147000)),  # holds nothing
        ]
    )
    got = find(overpasses, assigned, footprints).set_index("plume_id")["reason"].to_dict()
    assert got == {
        "part": plume_gaps.PART_VIEW,
        "cloud": plume_gaps.CLOUDY,
        "beside": plume_gaps.OFF_OUTLINE,
        "elsewhere": plume_gaps.NOT_LISTED,
        "none": plume_gaps.NOT_LISTED,
        "s2": plume_gaps.S2_TIER,
        "late": plume_gaps.EMIT_UNSEARCHED,
        "other-instrument": plume_gaps.NOT_LISTED,
    }


def test_counts_and_warning():
    overpasses = passes([("a", "emit", "2025-01-03", 1.0, 0.2)])
    assigned = plumes(
        [
            ("p1", "a", "aircraft", "2025-01-05", 590500, 4146500),
            ("p2", "a", "aircraft", "2025-01-05", 590600, 4146500),
            ("p3", "a", "aircraft", "2025-01-06", 590500, 4146500),
            ("p4", "a", "emit", "2025-01-03", 590500, 4146500),
        ]
    )
    counts = plume_gaps.summarise(find(overpasses, assigned, scenes([])))
    assert counts == {
        "plumes_scene_missing": 3,
        "plumes_without_pass": {
            plume_gaps.NOT_LISTED: {"aircraft": {"plumes": 3, "landfill_days": 2}},
            plume_gaps.CLOUDY: {"emit": {"plumes": 1, "landfill_days": 1}},
        },
    }
    assert "aircraft: 3 on 2 landfill-day(s)" in plume_gaps.warning(counts)


def test_an_expected_gap_warns_of_nothing_and_unassigned_plumes_are_left_out():
    overpasses = passes([("a", "emit", "2025-01-03", 1.0, 0.2)])
    assigned = plumes(
        [
            ("cloud", "a", "emit", "2025-01-03", 590500, 4146500),
            ("nearby", "a", "aircraft", "2025-01-05", 592000, 4146500),
        ]
    )
    assigned.loc[1, "attribution"] = "nearby"
    gaps = find(overpasses, assigned, scenes([]))
    assert list(gaps["plume_id"]) == ["cloud"]
    assert plume_gaps.warning(plume_gaps.summarise(gaps)) is None


def test_the_table_is_empty_but_typed_without_plumes(tmp_path):
    none = plumes([("x", "a", "emit", "2025-01-03", 590500, 4146500)]).iloc[0:0]
    gaps = find(passes([("a", "emit", "2025-01-03", 1.0, 1.0)]), none, scenes([]))
    assert gaps.empty and list(gaps.columns) == list(plume_gaps.COLUMNS)
    gaps.to_parquet(tmp_path / plume_gaps.TABLE)
    assert str(pd.read_parquet(tmp_path / plume_gaps.TABLE)["day"].dtype) == "datetime64[ns, UTC]"
    assert plume_gaps.summarise(gaps) == {"plumes_scene_missing": 0, "plumes_without_pass": {}}
