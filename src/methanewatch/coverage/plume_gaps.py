"""Plumes assigned to a landfill that no pass counts, each with its reason.

A plume never creates a pass (see ``overpasses``), so a plume on a day the pass table does not
hold is dropped without a trace in the estimates. Usually that is how the rules work. It can
also mean that a list of scenes was not read: Carbon Mapper files its scenes in collections,
and in December 2026 three of them were not being searched. This check tells the two apart.

Every plume marked ``inside`` or ``buffer`` is looked up, with or without an emission rate, by
(landfill, instrument, UTC day). One with a usable pass is fine. The rest are listed with one
reason each. Only ``NOT_LISTED`` points to a gap in the downloads; the others are expected.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import geopandas as gpd
import pandas as pd

from methanewatch.config import ProjectConfig
from methanewatch.coverage.overpasses import sentinel2_sites

TABLE = "plumes_without_pass.parquet"

# Expected: there is a pass that day, but it does not count
PART_VIEW = "pass not usable: too little of the landfill in view"
CLOUDY = "pass not usable: too cloudy"
# Expected: there is no pass that day
S2_TIER = "no Sentinel-2 passes are built for this landfill's tier"
EMIT_UNSEARCHED = "EMIT day after the last one a plume search covers (not a pass yet)"
OFF_OUTLINE = "the scene holding the plume does not reach the landfill outline"
# Not expected: nothing on file shows that the instrument looked
NOT_LISTED = "no scene on file holds the plume: a scene list may be missing"

COLUMNS = {
    "site_id": "object",
    "day": "datetime64[ns, UTC]",
    "instrument": "object",
    "plume_id": "object",
    "source": "object",
    "attribution": "object",
    "reason": "object",
}


def _day(times: pd.Series) -> pd.Series:
    return pd.to_datetime(times, utc=True).dt.floor("D").astype("datetime64[ns, UTC]")


def find(
    overpasses: pd.DataFrame,
    plumes: pd.DataFrame,
    footprints: Sequence[gpd.GeoDataFrame],
    sites: gpd.GeoDataFrame,
    project: ProjectConfig,
) -> pd.DataFrame:
    """One row per assigned plume with no usable pass, with ``COLUMNS``.

    ``plumes`` are attributed plumes and ``footprints`` the scene tables the passes were built
    from, one per source.
    """
    assigned = plumes[plumes["attribution"].isin(["inside", "buffer"])].copy()
    assigned["day"] = _day(assigned["acquired_utc"])
    passes = overpasses.assign(day=_day(overpasses["acquired_utc"]))
    passes = {(p.site_id, p.instrument, p.day): p for p in passes.itertuples()}

    scenes = pd.concat(
        [f[["instrument", "acquired_utc", "geometry"]].to_crs(project.crs_metric)
         for f in footprints],
        ignore_index=True,
    )  # fmt: skip
    scenes["day"] = _day(scenes["acquired_utc"])
    origins = gpd.GeoSeries(
        gpd.points_from_xy(assigned["origin_lon"], assigned["origin_lat"]), crs="EPSG:4326"
    ).to_crs(project.crs_metric)
    s2_sites = set(sentinel2_sites(sites, project.coverage)["site_id"])
    searched_through = project.ingest.emit_plume_search_through

    rows = []
    for plume, origin in zip(assigned.itertuples(), origins, strict=True):
        looked = passes.get((plume.site_id, plume.instrument, plume.day))
        if looked is not None:
            if looked.usable:
                continue
            part = looked.coverage_frac < project.coverage.min_coverage_frac
            reason = PART_VIEW if part else CLOUDY
        elif plume.instrument == "sentinel2" and plume.site_id not in s2_sites:
            reason = S2_TIER
        elif plume.instrument == "emit" and plume.day.date() > searched_through:
            reason = EMIT_UNSEARCHED
        else:
            same_day = scenes[
                (scenes["instrument"] == plume.instrument) & (scenes["day"] == plume.day)
            ]
            # Had this scene reached the outline there would be a pass row
            reason = OFF_OUTLINE if same_day.intersects(origin).any() else NOT_LISTED
        rows.append({c: getattr(plume, c, None) for c in COLUMNS if c != "reason"})
        rows[-1]["reason"] = reason
    out = pd.DataFrame(rows, columns=list(COLUMNS)).astype(COLUMNS)
    return out.sort_values(["site_id", "day", "instrument", "plume_id"], ignore_index=True)


def summarise(gaps: pd.DataFrame) -> dict[str, Any]:
    """Counts for the step's output and the manifests.

    ``plumes_scene_missing`` is the number to watch. ``plumes_without_pass`` gives plumes and
    landfill-days for each reason and instrument, and is empty when every plume has a usable pass.
    """
    by_reason: dict[str, dict[str, dict[str, int]]] = {}
    for (reason, instrument), g in gaps.groupby(["reason", "instrument"]):
        by_reason.setdefault(str(reason), {})[str(instrument)] = {
            "plumes": len(g),
            "landfill_days": len(g[["site_id", "day"]].drop_duplicates()),
        }
    return {
        "plumes_scene_missing": int((gaps["reason"] == NOT_LISTED).sum()),
        "plumes_without_pass": by_reason,
    }


def warning(counts: dict[str, Any]) -> str | None:
    """What to say when ``summarise`` found a missing scene, else None."""
    missing = counts.get("plumes_scene_missing")
    if not missing:
        return None
    by_instrument = counts["plumes_without_pass"][NOT_LISTED]
    detail = ", ".join(
        f"{inst}: {n['plumes']} on {n['landfill_days']} landfill-day(s)"
        for inst, n in sorted(by_instrument.items())
    )
    return (
        f"{missing} plume(s) on a landfill have no scene on file that day ({detail}); "
        f"a scene list may be missing, see data/interim/{TABLE}"
    )
