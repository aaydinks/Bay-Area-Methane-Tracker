"""County and air district lines for the website's map (ADR 0040).

The table ``public.boundaries`` has no publication or scope column, and the public key reads
every row, so whatever is loaded here is drawn on the public map at its next build. Two rules
keep that safe:

- **Scope.** Only the counties and CARB district codes of the regions in
  ``config/public_scope.json`` are chosen (their lists are in ``config/project.yaml``). A region
  whose outlines are not in ``datasets/boundaries/`` stops the load rather than loading part of
  it.
- **Terms.** A file is loaded only when its source in ``config/data_terms.yaml`` is confirmed
  and publishable. CARB's district outlines are not confirmed (checked 2026-12-05), so by
  default only the county lines load.

The committed files in ``datasets/boundaries/`` are never changed. District outlines are kept
at full detail there (the site registry tests which district a landfill sits in) and are
simplified here for display only. County outlines are already simplified in their file.

Lines are reference context: nothing joins a landfill to a line.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import geopandas as gpd
import shapely
from shapely.geometry import MultiPolygon, Polygon, mapping

from methanewatch.config import DataTermsConfig, ProjectConfig, PublicScope, Region

# The kinds the table allows; the loader manages every row of them.
KINDS = ("county", "air-district")
COUNTY_FILE = "counties_2025.geojson"
DISTRICT_FILE = "air_districts.geojson"
COUNTY_TERMS = "census-boundaries"
DISTRICT_TERMS = "carb-air-districts"
# CARB's metadata dates the outlines to March 2004; the table's column is a date.
DISTRICT_AS_OF = date(2004, 3, 1)
# Display simplification of the district outlines, in metres in the project's metric CRS. A
# coverage simplify keeps edges shared between districts shared. At 100 m the Bay Area outline
# moved up to 332 m; at 50 m it moves at most 92 m (measured 2026-12-05).
DISTRICT_SIMPLIFY_M = 50.0
# Refuse an outline whose simplified line strays farther than this from the full one.
MAX_SHIFT_M = 150.0
# The view `v_boundaries` writes coordinates with this many decimals (about 1 m).
VIEW_DECIMALS = 5


class MissingOutlines(ValueError):
    """A region in the public scope has no outline in ``datasets/boundaries/``."""


@dataclass(frozen=True)
class Outline:
    boundary_id: str
    kind: str
    name: str
    source: str
    as_of: date | None
    geometry: MultiPolygon  # EPSG:4326
    shift_m: float | None = None  # largest move from simplifying here; None if not simplified

    @property
    def points(self) -> int:
        return int(shapely.get_num_coordinates(self.geometry))

    def feature(self) -> dict[str, Any]:
        """The feature the website build writes into ``boundaries.geojson``."""
        return {
            "type": "Feature",
            "geometry": _rounded(mapping(self.geometry)),
            "properties": {
                "boundary_id": self.boundary_id,
                "kind": self.kind,
                "name": self.name,
                "as_of": self.as_of.isoformat() if self.as_of else None,
                "source": self.source,
            },
        }

    @property
    def bytes(self) -> int:
        return len(_compact(self.feature()))


@dataclass(frozen=True)
class Plan:
    regions: tuple[str, ...]
    outlines: tuple[Outline, ...]
    skipped: tuple[str, ...]  # one plain sentence per file left out, with the reason

    @property
    def geojson_bytes(self) -> int:
        """Size of the ``boundaries.geojson`` the website build would write from these rows."""
        fc = {"type": "FeatureCollection", "features": [o.feature() for o in self.outlines]}
        return len(_compact(fc))


def _compact(obj: Any) -> bytes:
    return json.dumps(obj, separators=(",", ":")).encode()


def _rounded(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, VIEW_DECIMALS)
    if isinstance(value, list | tuple):
        return [_rounded(v) for v in value]
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    return value


def _multi(geom) -> MultiPolygon:
    geom = shapely.make_valid(geom)
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    if isinstance(geom, MultiPolygon):
        return geom
    polys = [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon | MultiPolygon)]
    parts = [p for g in polys for p in (g.geoms if isinstance(g, MultiPolygon) else [g])]
    if not parts:
        raise ValueError(f"outline is not a polygon: {geom.geom_type}")
    return MultiPolygon(parts)


def scope_regions(project: ProjectConfig, scope: PublicScope) -> list[Region]:
    """The project's regions that the public scope allows, in the project's order."""
    unknown = scope.unknown_regions(project)
    if unknown:
        raise ValueError(f"public scope names regions the project does not define: {unknown}")
    return [r for r in project.regions if r.id in scope.regions]


def county_outlines(path: Path, fips: Sequence[str], source: str) -> list[Outline]:
    """The counties with these FIPS county parts, as they are in the committed file."""
    gdf = gpd.read_file(path)
    have = set(gdf["COUNTYFP"])
    missing = [f for f in fips if f not in have]
    if missing:
        raise MissingOutlines(
            f"{path.name} has no outline for county FIPS {missing}; rebuild it with "
            "`mw datasets build --only boundaries` for the regions in the scope"
        )
    gdf = gdf[gdf["COUNTYFP"].isin(fips)].sort_values("GEOID")
    return [
        Outline(
            boundary_id=f"county-{r['GEOID']}",
            kind="county",
            name=f"{r['NAME']} County",
            source=source,
            as_of=None,  # the file is the 2025 vintage; the date of its lines is not stated
            geometry=_multi(r["geometry"]),
        )
        for _, r in gdf.iterrows()
    ]


def district_outlines(
    path: Path,
    codes: Sequence[str],
    source: str,
    metric_crs: str,
    tolerance_m: float = DISTRICT_SIMPLIFY_M,
    max_shift_m: float = MAX_SHIFT_M,
) -> list[Outline]:
    """CARB district outlines with these codes, simplified together for display so shared
    edges stay shared, each with the largest distance its line moved."""
    gdf = gpd.read_file(path)
    have = set(gdf["DIS"])
    missing = [c for c in codes if c not in have]
    if missing:
        raise MissingOutlines(
            f"{path.name} has no outline for CARB district {missing}; rebuild it with "
            "`mw datasets build --only air-districts`"
        )
    full = gdf[gdf["DIS"].isin(codes)].sort_values("DIS").to_crs(metric_crs)
    full["geometry"] = full.geometry.make_valid()
    simple = full.geometry.simplify_coverage(tolerance_m)
    out = []
    for (_, r), s in zip(full.iterrows(), simple, strict=True):
        shift = float(r["geometry"].hausdorff_distance(s))
        if shift > max_shift_m:
            raise ValueError(
                f"district {r['DIS']}: simplified line moves {shift:.0f} m, more than "
                f"{max_shift_m:.0f} m; lower the tolerance"
            )
        geom = gpd.GeoSeries([s], crs=metric_crs).to_crs("EPSG:4326").iloc[0]
        out.append(
            Outline(
                boundary_id=f"air-district-{r['DIS'].lower()}",
                kind="air-district",
                name=str(r["NAME"]),
                source=source,
                as_of=DISTRICT_AS_OF,
                geometry=_multi(geom),
                shift_m=shift,
            )
        )
    return out


def plan(
    project: ProjectConfig,
    scope: PublicScope,
    terms: DataTermsConfig,
    folder: Path,
) -> Plan:
    """What the loader would write: the public scope's county and district lines whose
    sources' terms are confirmed."""
    regions = scope_regions(project, scope)
    fips = list(dict.fromkeys(c.fips for r in regions for c in r.counties))
    codes = list(dict.fromkeys(d for r in regions for d in r.carb_districts))
    outlines: list[Outline] = []
    skipped: list[str] = []
    for what, wanted, key, build in (
        (
            "county",
            fips,
            COUNTY_TERMS,
            lambda src: county_outlines(folder / COUNTY_FILE, fips, src),
        ),
        (
            "air district",
            codes,
            DISTRICT_TERMS,
            lambda src: district_outlines(folder / DISTRICT_FILE, codes, src, project.crs_metric),
        ),
    ):
        if not wanted:
            continue
        term = terms.sources.get(key)
        if term is None or term.restricted:
            skipped.append(
                f"{len(wanted)} {what} line(s) left out: the terms of `{key}` in "
                "config/data_terms.yaml are not confirmed"
            )
            continue
        outlines.extend(build(term.credit_line or term.display_name))
    return Plan(tuple(r.id for r in regions), tuple(outlines), tuple(skipped))


def _rows(outlines: Iterable[Outline]) -> list[tuple]:
    return [(o.boundary_id, o.kind, o.name, o.geometry.wkt, o.source, o.as_of) for o in outlines]


def apply(dsn: str, outlines: Sequence[Outline]) -> dict[str, int]:
    """Replace every county and district row with these, in one transaction. No other table
    is touched."""
    import psycopg

    with psycopg.connect(dsn) as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("delete from public.boundaries where kind = any(%s)", (list(KINDS),))
        removed = cur.rowcount
        if not outlines:  # an empty scope clears the lines
            return {"removed": removed, "loaded": 0}
        cur.executemany(
            "insert into public.boundaries (boundary_id, kind, name, geom, source, as_of) "
            "values (%s, %s, %s, extensions.st_multi(extensions.st_geomfromtext(%s, 4326)), "
            "%s, %s)",
            _rows(outlines),
        )
    return {"removed": removed, "loaded": len(outlines)}
