"""Pipeline step: footprints + attributed plumes -> overpasses and detections.

Ingest steps write scene footprints to ``data/interim/footprints/<source>.parquet``
(GeoParquet with ``scene_id, instrument, acquired_utc, valid_frac, geometry``)
and normalized plumes to ``data/interim/plumes/<source>.parquet``. This step
writes ``overpasses.parquet``, ``detections.parquet`` and
``unmatched_plumes.parquet`` to ``data/interim``. It also writes ``plumes_without_pass.parquet``,
the plumes on a landfill that no pass counts, with the reason for each (``plume_gaps``).

NASA's EMIT complexes, when their table exists, are attributed by outline. Those Carbon
Mapper also has are set aside in ``emit_plumes_repeated.parquet`` before anything is counted
(ADR 0061); no later step reads that table.

Sentinel-2 passes are built only for sites of the tiers in
``coverage.sentinel2_site_tiers`` (``config/project.yaml``). They take Sen2Cor's clear
share over each site from ``data/interim/s2_site_clear.parquet`` (``mw s2 site-clear``,
ADR 0014) before detections are joined, so both tables count the same passes. This step
reads that table only; it never goes to the network.

EMIT passes take the clear share over each landfill from ``data/interim/emit_site_clear.parquet``
in the same way, when that table exists (``mw ingest emit-clear``, ADR 0062).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from methanewatch import schemas
from methanewatch.attribution import attribute_plumes
from methanewatch.config import ProjectConfig
from methanewatch.coverage import plume_gaps
from methanewatch.coverage.overpasses import (
    apply_emit_clear,
    apply_site_clear,
    build_detections,
    from_footprints,
    sentinel2_sites,
    split_repeated_emit,
)

# Footprint file stem -> coverage_source label
SOURCES = {"emit": "cmr-granule", "sentinel2": "s2-scene", "carbonmapper": "stac-footprint"}
SITE_CLEAR = "s2_site_clear.parquet"  # sentinel2/siteclear.TABLE, without its imports
EMIT_CLEAR = "emit_site_clear.parquet"  # ingest/emit_clear.TABLE, without its imports


def build(project: ProjectConfig) -> dict[str, Any]:
    interim = project.resolve(project.paths.interim)
    sites = gpd.read_parquet(interim / "sites.parquet")
    nb_path = interim / "neighbors.parquet"
    neighbors = gpd.read_parquet(nb_path) if nb_path.exists() else sites.iloc[0:0]

    frames, footprints = [], []
    for path in sorted((interim / "footprints").glob("*.parquet")):
        if path.stem not in SOURCES:
            raise ValueError(f"unknown footprint source {path.stem!r}")
        fp = gpd.read_parquet(path)
        footprints.append(fp)
        frames.append(
            from_footprints(
                fp,
                sentinel2_sites(sites, project.coverage) if path.stem == "sentinel2" else sites,
                project.coverage,
                source=SOURCES[path.stem],
                metric_crs=project.crs_metric,
            )
        )
    if not frames:
        raise FileNotFoundError(f"no footprint files in {interim / 'footprints'}")
    overpasses = pd.concat(frames, ignore_index=True)
    site_clear_path = interim / SITE_CLEAR
    site_clear = pd.read_parquet(site_clear_path) if site_clear_path.exists() else None
    overpasses = apply_site_clear(overpasses, site_clear, project.coverage)
    emit_clear_path = interim / EMIT_CLEAR
    emit_clear = pd.read_parquet(emit_clear_path) if emit_clear_path.exists() else None
    overpasses = apply_emit_clear(overpasses, emit_clear, project.coverage)

    plume_files = sorted((interim / "plumes").glob("*.parquet"))
    plumes = (
        pd.concat([pd.read_parquet(p) for p in plume_files], ignore_index=True)
        if plume_files
        else None
    )
    if plumes is None or plumes.empty:
        plumes = no_plumes()
    else:
        plumes = attribute_plumes(
            plumes,
            sites,
            neighbors,
            buffer_m=project.attribution.buffer_m,
            search_radius_m=project.attribution.search_radius_km * 1000,
            metric_crs=project.crs_metric,
            waste_sectors=project.attribution.waste_sectors,
        )
    counts = {}
    repeated_path = interim / "emit_plumes_repeated.parquet"
    if (plumes["source"] == "emit-v2").any():
        plumes, repeated = split_repeated_emit(plumes.drop(columns="outline_wkt", errors="ignore"))
        plumes = plumes.reset_index(drop=True)
        repeated.to_parquet(repeated_path)
        counts["emit_plumes_repeated"] = len(repeated)
    else:
        repeated_path.unlink(missing_ok=True)
    detections, unmatched = build_detections(overpasses, plumes)
    gaps = plume_gaps.find(overpasses, plumes, footprints, sites, project)

    overpasses.to_parquet(interim / "overpasses.parquet")
    plumes.to_parquet(interim / "plumes_attributed.parquet")
    detections.to_parquet(interim / "detections.parquet")
    unmatched.to_parquet(interim / "unmatched_plumes.parquet")
    gaps.to_parquet(interim / plume_gaps.TABLE)
    s2 = overpasses["instrument"] == "sentinel2"
    source = overpasses["valid_frac_source"]
    return {
        "overpasses": len(overpasses),
        "usable": int(overpasses["usable"].sum()),
        "s2_site_share": int((source == schemas.VALID_FRAC_SITE).sum()),
        "s2_tile_fallback": int((s2 & (source == schemas.VALID_FRAC_TILE)).sum()),
        "emit_site_share": int((source == schemas.VALID_FRAC_EMIT).sum()),
        "detections": int(detections["detected"].sum()),
        "unmatched_plumes": len(unmatched),
        **counts,
        **plume_gaps.summarise(gaps),
    }


def no_plumes() -> pd.DataFrame:
    """An attributed plume table with no rows, typed by the plume schema.

    Untyped empty columns are object dtype, and the detection join then cannot take the log of
    the rates. The full column set also lets later steps read ``plumes_attributed.parquet``
    (the snapshot filters on ``source``).
    """
    return schemas.plumes.validate(pd.DataFrame(columns=list(schemas.plumes.columns)))


def latest(path: Path) -> Path:
    dirs = sorted(p for p in path.iterdir() if p.is_dir())
    if not dirs:
        raise FileNotFoundError(f"no pulls under {path}")
    return dirs[-1]
