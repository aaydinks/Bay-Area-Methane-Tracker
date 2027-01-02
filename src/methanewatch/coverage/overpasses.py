"""The denominator (docs/PLAN.md sections 4.2 and 5, phase 2c).

``overpasses`` has one row per (site, instrument, UTC day): every time an
instrument looked at a site, whether or not it saw a plume. Same-day repeat
passes collapse to one row so they are not counted as independent evidence.

Fallback ladder when an instrument's footprints are unavailable (Carbon
Mapper's Tanager-1 and aircraft, pending ADR 0001):
1. ask Carbon Mapper for acquisition lists;
2. use that instrument's detections for rates only, not for f;
3. last resort, inferred coverage (flagged ``coverage_source="inferred"``).

Plumes never create overpasses: adding an overpass only when something was
detected would bias the emitting fraction upward. Plumes without a matching
overpass are returned separately as coverage gaps.
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import pandera.pandas as pa

from methanewatch import schemas
from methanewatch.config import Coverage


def sentinel2_sites(sites: gpd.GeoDataFrame, coverage: Coverage) -> gpd.GeoDataFrame:
    """The sites Sentinel-2 passes are built for: those of ``coverage.sentinel2_site_tiers``.

    The coverage step and ``sentinel2/siteclear`` both use this, so they build the same
    passes. A site table with no ``tier`` column is returned whole.
    """
    if "tier" not in sites:
        return sites
    return sites[sites["tier"].isin(coverage.sentinel2_site_tiers)]


def from_footprints(
    footprints: gpd.GeoDataFrame,
    sites: gpd.GeoDataFrame,
    coverage: Coverage,
    *,
    source: str,
    metric_crs: str,
    schema: pa.DataFrameSchema = schemas.overpasses,
) -> pd.DataFrame:
    """Intersect scene footprints with site polygons.

    ``footprints`` needs ``scene_id``, ``instrument``, ``acquired_utc``, geometry and,
    optionally, ``valid_frac`` (cloud-free share; defaults to 1 when the source has
    no mask). ``sites`` needs ``site_id`` and geometry. ``schema`` is the table the result must
    fit: the earlier period has its own (ADR 0060).
    """
    fp = footprints.to_crs(metric_crs)
    st = sites[["site_id", "geometry"]].to_crs(metric_crs)
    st = st.assign(site_area=st.geometry.area)
    if "valid_frac" not in fp:
        fp = fp.assign(valid_frac=1.0)

    pairs = gpd.sjoin(fp, st, predicate="intersects", how="inner")
    if pairs.empty:
        return _empty()
    site_geom = st.set_index("site_id").geometry
    inter = [
        g.intersection(site_geom[s]).area
        for g, s in zip(pairs.geometry, pairs["site_id"], strict=True)
    ]
    pairs = pairs.assign(coverage_frac=np.array(inter) / pairs["site_area"].to_numpy())
    pairs["day"] = pd.to_datetime(pairs["acquired_utc"], utc=True).dt.floor("D")

    # Collapse same-day passes: best coverage, first acquisition, all scene ids
    pairs = pairs.sort_values(["site_id", "instrument", "day", "acquired_utc"])
    out = pairs.groupby(["site_id", "instrument", "day"], as_index=False).agg(
        acquired_utc=("acquired_utc", "min"),
        scene_ids=("scene_id", lambda s: sorted(set(s))),
        coverage_frac=("coverage_frac", "max"),
        valid_frac=("valid_frac", "max"),
    )
    out["coverage_frac"] = out["coverage_frac"].clip(0, 1)
    out["usable"] = (out["coverage_frac"] >= coverage.min_coverage_frac) & (
        out["valid_frac"] >= coverage.min_valid_frac
    )
    out["coverage_source"] = source
    out["overpass_id"] = (
        out["site_id"] + ":" + out["instrument"] + ":" + out["day"].dt.strftime("%Y-%m-%d")
    )
    out = out.drop(columns="day")
    return schema.validate(out)


def apply_site_clear(
    overpasses: pd.DataFrame, site_clear: pd.DataFrame | None, coverage: Coverage
) -> pd.DataFrame:
    """Sentinel-2 passes take Sen2Cor's clear share over the site as ``valid_frac`` (ADR 0014).

    ``site_clear`` is ``sentinel2/siteclear``'s table (``overpass_id``, ``valid_frac_site``).
    The tile figure is kept in ``valid_frac_tile``. A Sentinel-2 pass with no Sen2Cor share keeps
    the tile figure, marked ``valid_frac_source = "tile"``. Other instruments are left as they
    are (``"scene"``). ``usable`` is then worked out again from the new ``valid_frac``.
    """
    ov = overpasses.copy()
    s2 = ov["instrument"] == "sentinel2"
    ov["valid_frac_tile"] = ov["valid_frac"].where(s2)
    ov["valid_frac_source"] = np.where(s2, schemas.VALID_FRAC_TILE, schemas.VALID_FRAC_SCENE)
    if site_clear is not None and len(site_clear):
        share = site_clear.dropna(subset=["valid_frac_site"]).set_index("overpass_id")
        site = ov["overpass_id"].map(share["valid_frac_site"])
        has = s2 & site.notna()
        ov.loc[has, "valid_frac"] = site[has]
        ov.loc[has, "valid_frac_source"] = schemas.VALID_FRAC_SITE
    ov["usable"] = (ov["coverage_frac"] >= coverage.min_coverage_frac) & (
        ov["valid_frac"] >= coverage.min_valid_frac
    )
    return schemas.overpasses.validate(ov)


def scene_too_cloudy(valid_frac_scene: pd.Series, max_scene_cloud: float) -> pd.Series:
    """True where a scene is listed above ``max_scene_cloud`` cloud (ADR 0062)."""
    return (1 - valid_frac_scene) > max_scene_cloud + 1e-9


def apply_emit_clear(
    overpasses: pd.DataFrame, emit_clear: pd.DataFrame | None, coverage: Coverage
) -> pd.DataFrame:
    """EMIT passes take the clear share over the landfill as ``valid_frac`` (ADR 0062).

    ``emit_clear`` is ``ingest/emit_clear``'s table. The scene figure is kept in
    ``valid_frac_scene``. An EMIT pass with no share keeps the scene figure, still marked
    ``"scene"``. So does a pass in a scene listed above ``coverage.emit_max_scene_cloud``:
    such a scene may never have been searched for plumes, so a clear landfill in it is not a
    look that saw nothing. With no table the passes are returned as they came.
    """
    if emit_clear is None or emit_clear.empty:
        return overpasses
    ov = overpasses.copy()
    is_emit = ov["instrument"] == "emit"
    share = ov["overpass_id"].map(emit_clear.set_index("overpass_id")["valid_frac_site"])
    searched = ~scene_too_cloudy(ov["valid_frac"], coverage.emit_max_scene_cloud)
    has = is_emit & share.notna() & searched
    ov["valid_frac_scene"] = ov["valid_frac"].where(is_emit)
    ov.loc[has, "valid_frac"] = share[has]
    ov.loc[has, "valid_frac_source"] = schemas.VALID_FRAC_EMIT
    ov["usable"] = (ov["coverage_frac"] >= coverage.min_coverage_frac) & (
        ov["valid_frac"] >= coverage.min_valid_frac
    )
    return schemas.overpasses.validate(ov)


def _empty() -> pd.DataFrame:
    cols = [
        "overpass_id",
        "site_id",
        "instrument",
        "acquired_utc",
        "scene_ids",
        "coverage_frac",
        "valid_frac",
        "usable",
        "coverage_source",
    ]
    return pd.DataFrame(columns=cols)


def split_repeated_emit(plumes: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Attributed plumes to count, and NASA's EMIT complexes that Carbon Mapper already has.

    Carbon Mapper and NASA each publish plumes from the same EMIT scenes. Where Carbon Mapper
    has an EMIT plume tied to a landfill on a day, NASA's complexes at that landfill on that
    day are set aside, so the plume counts once and Carbon Mapper's row stands (decision
    record 0061). That holds for a Carbon Mapper plume with no rate, and for one marked
    ambiguous: a plume held back by its sector tag must not come back through NASA's list,
    which has no tags. The match is by day, not second, since NASA dates a complex by the
    first scene it touches.

    The second table's ``same_as`` names the Carbon Mapper plumes.
    """
    keys = ["site_id", "instrument", "day"]
    pl = plumes.assign(day=pd.to_datetime(plumes["acquired_utc"], utc=True).dt.floor("D"))
    tied = pl["attribution"].isin(["inside", "buffer", "ambiguous"])
    emit = pl[tied & (pl["instrument"] == "emit")]
    theirs = emit[emit["source"] == "carbonmapper"]
    names = theirs.groupby(keys)["plume_id"].agg(lambda s: ", ".join(sorted(s)))
    nasa = emit[emit["source"] == "emit-v2"]
    same_as = nasa.join(names.rename("same_as"), on=keys)["same_as"].dropna()
    repeated = plumes.loc[same_as.index].assign(same_as=same_as)
    return plumes.drop(index=same_as.index), repeated


def q_sigma_log(q: pd.Series, q_sigma: pd.Series) -> pd.Series:
    """Log-scale error from a reported absolute 1-sigma error (log-normal moment match)."""
    return np.sqrt(np.log1p((q_sigma / q) ** 2))


def build_detections(
    overpasses: pd.DataFrame,
    plumes: pd.DataFrame,
    *,
    schema: pa.DataFrameSchema = schemas.detections,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Join attributed plumes to usable overpasses on (site, instrument, UTC day).

    Returns ``(detections, unmatched_plumes)``. Several plumes from one site in one
    scene (same acquisition time) are summed: they are separate sources seen at
    once, and their errors add in quadrature. Aircraft fly several lines over a
    site in one day, and each line sees the same sources again, so the per-scene
    totals of one day are averaged, not summed.

    A pass with any attributed plume is ``detected``, whether or not a rate is published
    (decision record 0064). When none of its plumes has a rate, ``q_obs_kg_hr`` and
    ``q_sigma_log`` are missing, and ``n_plumes`` and ``n_scenes`` count the plumes seen.
    When some do, the rate and both counts come from those alone, as they always have.
    ``n_unrated`` counts the plumes with no rate on every pass.
    """
    usable = overpasses[overpasses["usable"]].copy()
    usable["day"] = pd.to_datetime(usable["acquired_utc"], utc=True).dt.floor("D")

    pl = plumes[plumes["attribution"].isin(["inside", "buffer"])].copy()
    pl["day"] = pd.to_datetime(pl["acquired_utc"], utc=True).dt.floor("D")
    keys = ["site_id", "instrument", "day"]
    # Plumes with no rate mark the pass as a detection but never touch its rate: a sum over
    # them would read as zero.
    no_rate = (
        pl[pl["q_kg_hr"].isna()]
        .groupby(keys, as_index=False)
        .agg(n_unrated=("plume_id", "size"), n_scenes_no_rate=("acquired_utc", "nunique"))
    )
    rated = pl[pl["q_kg_hr"].notna()].copy()
    rated["var"] = rated["q_sigma_kg_hr"] ** 2
    per_scene = rated.groupby([*keys, "acquired_utc"], as_index=False).agg(
        q=("q_kg_hr", "sum"),
        var=("var", lambda v: v.sum(min_count=len(v))),  # NaN if any error is missing
        n_plumes=("plume_id", "size"),
    )
    per_pass = per_scene.groupby(keys, as_index=False).agg(
        q_obs_kg_hr=("q", "mean"),
        var=("var", lambda v: v.sum(min_count=len(v)) / len(v) ** 2),
        n_plumes=("n_plumes", "sum"),
        n_scenes=("q", "size"),
    )
    per_pass["q_sigma_kg_hr"] = np.sqrt(per_pass["var"])

    det = usable.merge(per_pass, on=keys, how="left").merge(no_rate, on=keys, how="left")
    det["n_unrated"] = det["n_unrated"].fillna(0).astype(int)
    only_unrated = det["q_obs_kg_hr"].isna() & (det["n_unrated"] > 0)
    det["detected"] = det["q_obs_kg_hr"].notna() | only_unrated
    # Missing reported errors stay NaN; the model falls back to the instrument default.
    det["q_sigma_log"] = q_sigma_log(det["q_obs_kg_hr"], det["q_sigma_kg_hr"])
    det["n_plumes"] = det["n_plumes"].mask(only_unrated, det["n_unrated"]).fillna(0).astype(int)
    det["n_scenes"] = (
        det["n_scenes"].mask(only_unrated, det["n_scenes_no_rate"]).fillna(0).astype(int)
    )
    det["multi_plume"] = det["n_plumes"] > 1

    matched = pl.merge(usable[keys], on=keys, how="left", indicator=True)
    unmatched = matched[matched["_merge"] == "left_only"].drop(columns=["day", "_merge"])
    unmatched = unmatched.assign(reason="no usable overpass").reset_index(drop=True)

    cols = [
        "overpass_id",
        "site_id",
        "instrument",
        "acquired_utc",
        "detected",
        "q_obs_kg_hr",
        "q_sigma_log",
        "n_plumes",
        "n_scenes",
        "multi_plume",
        "n_unrated",
    ]
    return schema.validate(det[cols]), unmatched
