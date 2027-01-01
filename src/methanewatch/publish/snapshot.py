"""Assemble one publication from the pipeline's outputs.

A snapshot is everything the website needs for one run: sites, passes, plumes, estimates,
checks and their labelled results, operator figures, residents nearby, the other measures and
their catalogue, the method checks and the run manifests. It is written to
``data/processed/publications/<publish_id>/`` as Parquet tables plus ``manifest.json``,
validated against ``publish.schemas`` and the wording check.

Estimates can come from two fits side by side. A site's row comes from the model run (the
official fit) when that run has the site, otherwise from the screening run when one is given,
and otherwise the site has no row. Screening rows are always marked provisional.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from methanewatch import schemas as base_schemas
from methanewatch.config import (
    DataTermsConfig,
    ImpactConfig,
    MetricsConfig,
    ModelConfig,
    ProjectConfig,
    PublicScope,
    load_metrics,
    load_model,
    load_public_scope,
)
from methanewatch.ingest import ghgrp
from methanewatch.ingest.airdistrict import regulator_problems
from methanewatch.model.sufficiency import under_current_rule
from methanewatch.provenance import git_dirty, git_sha, new_id, utcnow
from methanewatch.publish import schemas as pub
from methanewatch.publish.labels import label_result
from methanewatch.publish.validation import validation_rows
from methanewatch.report.lint import check_text

# Marks the screening run among a snapshot's runs. Its ``kind`` stays "model", the only kind
# the database has for a fit.
SCREENING = "screening"


class SimulatedRunError(ValueError):
    """A synthetic run was offered for publication without ``allow_simulated``."""


class WrongPeriodError(ValueError):
    """A fit of the earlier period was offered as a landfill's current estimate (ADR 0060)."""


class WordingError(ValueError):
    """A text field contains a banned phrase."""


class MeasureError(ValueError):
    """A measure row does not agree with the catalogue in ``config/metrics.yaml``."""


class RegulatorError(ValueError):
    """A dated check does not name its regulator, or names one its site does not fall under."""


@dataclass
class Snapshot:
    publication: dict[str, Any]
    runs: list[dict[str, Any]]
    data_terms: list[dict[str, Any]]
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)

    @property
    def publish_id(self) -> str:
        return self.publication["publish_id"]

    def model_instruments(self) -> tuple[list[str], dict[str, str]]:
        """Instruments in the model run, and those with usable passes it left out, with why.

        A run that records ``instruments_left_out`` (ADR 0016) gives its reason. For an older
        run only the gap between its instruments and the published passes is known.
        """
        model = next(
            (
                r["manifest"]
                for r in self.runs
                if r["kind"] == "model" and r.get("role") != SCREENING
            ),
            None,
        )
        if not model:
            return [], {}
        used = sorted(model.get("instruments") or [])
        recorded = model.get("instruments_left_out") or {}
        left = {k: v.get("reason", "") for k, v in recorded.items()}
        passes = self.tables.get("passes")
        usable = (
            set(passes.loc[passes["usable"].astype(bool), "instrument"])
            if passes is not None and len(passes)
            else set()
        )
        for name in sorted(usable - set(used) - set(left)):
            left[name] = "not in this model run"
        return used, left

    def write(self, root: Path) -> Path:
        out = root / self.publish_id
        out.mkdir(parents=True, exist_ok=True)
        for name, df in self.tables.items():
            df.to_parquet(out / f"{name}.parquet", index=False)
        (out / "manifest.json").write_text(
            json.dumps(
                {
                    "publication": self.publication,
                    "runs": self.runs,
                    "data_terms": self.data_terms,
                    "tables": {k: len(v) for k, v in self.tables.items()},
                },
                indent=2,
                default=str,
            )
        )
        return out

    @classmethod
    def read(cls, folder: Path) -> Snapshot:
        manifest = json.loads((folder / "manifest.json").read_text())
        tables = {
            name: pd.read_parquet(folder / f"{name}.parquet")
            for name in manifest["tables"]
            if (folder / f"{name}.parquet").exists()
        }
        return cls(manifest["publication"], manifest["runs"], manifest["data_terms"], tables)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def _none(x: Any) -> Any:
    """NaN and pandas NA as None, for manifests and labels."""
    if x is None:
        return None
    if isinstance(x, float) and math.isnan(x):
        return None
    try:
        if pd.isna(x):
            return None
    except (TypeError, ValueError):
        pass
    return x


def _day(ts: pd.Series) -> pd.Series:
    return pd.to_datetime(ts, utc=True).dt.strftime("%Y-%m-%d")


def _pass_detections(ov: pd.DataFrame, det: pd.DataFrame) -> pd.DataFrame:
    """``detected``, ``q_obs_kg_hr`` and ``n_plumes`` for every overpass; nothing seen if absent."""
    cols = ["detected", "q_obs_kg_hr", "n_plumes"]
    d = det.set_index("overpass_id") if len(det) else pd.DataFrame(columns=cols)
    d = d.reindex(index=ov["overpass_id"], columns=cols)
    return pd.DataFrame(
        {
            "detected": d["detected"].eq(True).to_numpy(),
            "q_obs_kg_hr": pd.to_numeric(d["q_obs_kg_hr"]).to_numpy(dtype=float),
            "n_plumes": pd.to_numeric(d["n_plumes"]).fillna(0).astype(int).to_numpy(),
        },
        index=ov.index,
    )


def _emit_complexes(project: ProjectConfig, interim: Path, sites) -> pd.DataFrame | None:
    """NASA's own EMIT plume complexes as attributed plume rows, or None if there are none.

    Every complex NASA still lists, with its rate once the metadata files are downloaded and an
    empty rate until then. The dot is the middle of the outline. Attribution uses the coverage
    step's rule and inputs, which for these plumes go by the outline (ADR 0061).
    """
    import geopandas as gpd

    from methanewatch.attribution import attribute_plumes
    from methanewatch.ingest.emit import complex_plumes

    path, with_rates = interim / "emit_plume_outlines.parquet", interim / "plumes/emit-v2.parquet"
    if with_rates.exists():
        complexes = pd.read_parquet(with_rates)
    elif path.exists():
        complexes = complex_plumes(gpd.read_parquet(path), {}, project.crs_metric)
    else:
        return None
    if complexes.empty:
        return None
    nb_path = interim / "neighbors.parquet"
    neighbors = gpd.read_parquet(nb_path) if nb_path.exists() else sites.iloc[0:0]
    return attribute_plumes(
        complexes,
        sites,
        neighbors,
        buffer_m=project.attribution.buffer_m,
        search_radius_m=project.attribution.search_radius_km * 1000,
        metric_crs=project.crs_metric,
    )


# Tables whose rows belong to one site, and the column that names it
SITE_KEYED = {
    "neighbours": "nearest_site_id",
    "passes": "site_id",
    "site_estimates": "site_id",
    "checks": "site_id",
    "operator_reports": "site_id",
    "population": "site_id",
    "site_features": "site_id",
    "site_metrics": "site_id",
}


def open_sites(sites: pd.DataFrame) -> set[str]:
    """Sites the public website may show. A table without the stamp predates the scope."""
    if "public_scope" not in sites:
        return set(sites["site_id"])
    return set(sites.loc[sites["public_scope"].astype(bool), "site_id"])


def stamp_public_scope(
    tables: dict[str, pd.DataFrame], project: ProjectConfig, scope: PublicScope
) -> None:
    """Mark every row the public website may show (ADR 0021), in place.

    A site is in scope when its county's region and its tier are both on the allowlist, and
    every row that belongs to a site follows the site. A plume is in scope when it lies in an
    allowed region; ``site_public`` then says whether its tie to a site may be shown, so a
    plume near a site that is still under review stays a plain dot. Method checks belong to
    no site and are not stamped.
    """
    sites = tables["sites"]
    region = (
        sites["county"].map(project.region_of_county) if len(sites) else pd.Series(dtype=object)
    )
    tables["sites"] = sites.assign(
        region=region.astype(object).where(region.notna(), None),
        public_scope=pd.Series(
            [scope.allows(r, t) for r, t in zip(region, sites["tier"], strict=True)],
            index=sites.index,
            dtype=bool,
        ),
    )
    allowed = open_sites(tables["sites"])
    for name, key in SITE_KEYED.items():
        tables[name] = tables[name].assign(
            public_scope=tables[name][key].isin(allowed).astype(bool)
        )
    check_site = dict(zip(tables["checks"]["check_id"], tables["checks"]["site_id"], strict=True))
    results = tables["check_results"]
    tables["check_results"] = results.assign(
        public_scope=results["check_id"].map(check_site).isin(allowed).astype(bool)
    )
    plumes = tables["plumes"]
    where = [
        project.region_at(lon, lat) for lon, lat in zip(plumes["lon"], plumes["lat"], strict=True)
    ]
    tables["plumes"] = plumes.assign(
        region=pd.Series(where, index=plumes.index, dtype=object),
        public_scope=pd.Series([w in scope.regions for w in where], index=plumes.index, dtype=bool),
        site_public=(plumes["site_id"].isna() | plumes["site_id"].isin(allowed)).astype(bool),
    )


def catalogue_table(metrics: MetricsConfig) -> pd.DataFrame:
    """The catalogue of measures as a published table, in the order of the config file."""
    rows = [
        {
            "metric_id": metric_id,
            "label": m.label,
            "unit": m.unit,
            "kind": m.kind,
            "source": m.source,
            "caveat": m.caveat,
            "sort_order": i,
        }
        for i, (metric_id, m) in enumerate(metrics.measures.items(), start=1)
    ]
    return pd.DataFrame(rows, columns=list(pub.metric_catalogue.columns))


def measure_rows(
    interim: Path, metrics: MetricsConfig, terms: DataTermsConfig, site_ids: set[str]
) -> pd.DataFrame:
    """Every measure the ingest steps wrote under ``interim/site_metrics/`` (ADR 0019).

    Each source writes its own file. A row must name a measure in the catalogue and agree with
    its unit, kind and source, or the build stops: the catalogue is what the pages label a
    figure with. A row follows its source's terms, and a source the terms do not list is
    restricted. Rows for a site that is not in the registry are left out.
    """
    columns = list(pub.site_metrics.columns)
    folder = interim / "site_metrics"
    files = sorted(folder.glob("*.parquet")) if folder.exists() else []
    if not files:
        return pd.DataFrame(columns=columns)
    rows = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    rows = rows[rows["site_id"].isin(site_ids)]
    unknown = sorted(set(rows["metric_id"]) - set(metrics.measures))
    if unknown:
        raise MeasureError(f"measures not in config/metrics.yaml: {unknown}")
    problems = []
    for column in ("unit", "kind", "source"):
        catalogue = {m: getattr(entry, column) for m, entry in metrics.measures.items()}
        expected = rows["metric_id"].map(catalogue)
        for metric_id in sorted(set(rows.loc[rows[column] != expected, "metric_id"])):
            problems.append(f"{metric_id}: {column} differs from the catalogue")
    if problems:
        raise MeasureError("; ".join(problems))
    open_sources = {n for n, term in terms.sources.items() if not term.restricted}
    return rows.assign(
        restricted=~rows["source"].isin(open_sources),
        display_only=rows["source"].isin(set(terms.display_only_sources())),
    )[columns].reset_index(drop=True)


def latest_refresh(interim: Path) -> dict | None:
    path = interim / "refresh" / "latest.json"
    return _read_json(path) if path.exists() else None


def check_wording(tables: dict[str, pd.DataFrame]) -> list[str]:
    """Every banned phrase in a text column, as ``table.column[row]: phrase``."""
    problems = []
    for name, columns in pub.TEXT_COLUMNS.items():
        df = tables.get(name)
        if df is None:
            continue
        for col in columns:
            if col not in df.columns:
                continue
            for i, value in df[col].items():
                if value is None or (isinstance(value, float) and math.isnan(value)):
                    continue
                for p in check_text(str(value), field=col):
                    problems.append(f"{name}.{col}[{i}]: {p}")
    return problems


def _no_plume_reason(n_passes: int, n_detections: int, rule) -> str:
    """Why a site with too few passes showing a plume has no number, in plain words."""
    passes = "1 usable pass" if n_passes == 1 else f"{n_passes} usable passes"
    if n_detections == 0:
        return f"no plume was detected in {passes}, so no estimate is given"
    need = rule.min_detections
    return f"a plume was detected in only {n_detections} of {passes} (at least {need} needed)"


def insufficient_reasons(est: pd.DataFrame, model: ModelConfig) -> pd.Series:
    """Why each insufficient estimate is insufficient, from the rule in PLAN section 6.6.

    ``est`` has the publish column names (``e_t_yr_lo``/``e_t_yr_hi``). Rows with an estimate
    get None. Every part of the rule that applies is named; a row marked insufficient under
    thresholds that have since changed gets a plain label.
    """
    rule, lim = model.insufficient_data, model.diagnostics
    factor = 10**rule.max_interval_orders_of_magnitude
    lo = pd.to_numeric(est["e_t_yr_lo"], errors="coerce").clip(lower=1e-12)
    hi = pd.to_numeric(est["e_t_yr_hi"], errors="coerce")
    too_wide = (hi / lo) > factor
    too_few = est["n_usable_overpasses"] < rule.min_usable_overpasses
    undetected = est["n_detections"] < rule.min_detections
    failed = (
        (est["rhat_max"] > lim.rhat_max)
        | (est["ess_bulk_min"] < lim.ess_bulk_min)
        | (est["divergences"] > lim.max_divergences)
    )
    reasons = []
    for i in range(len(est)):
        if est["status"].iloc[i] != "insufficient_data":
            reasons.append(None)
            continue
        parts = []
        if too_few.iloc[i]:
            n, need = int(est["n_usable_overpasses"].iloc[i]), rule.min_usable_overpasses
            parts.append(f"too few usable passes ({n}; at least {need} needed)")
        if undetected.iloc[i]:
            n = int(est["n_usable_overpasses"].iloc[i])
            parts.append(_no_plume_reason(n, int(est["n_detections"].iloc[i]), rule))
        if too_wide.iloc[i] and not undetected.iloc[i]:
            parts.append(
                f"the 90% range is too wide (its top is more than {factor:,.0f} times its bottom)"
            )
        if failed.iloc[i]:
            parts.append("the model fit failed its convergence checks")
        reasons.append("; ".join(parts) or "marked insufficient by the model run")
    return pd.Series(reasons, index=est.index, dtype=object)


def _current_period(manifest: dict, run_id: str) -> None:
    """Stop a fit of the earlier period from standing as a landfill's estimate: its figures are
    of other years and rest on passes whose terms are not settled (ADR 0060)."""
    period = manifest.get("period") or "current"
    if period != "current":
        raise WrongPeriodError(
            f"{run_id} is a fit of the {period} period; `mw model earlier-rows` writes its rows"
        )


def _estimate_rows(processed: Path, run_id: str, model: ModelConfig) -> pd.DataFrame:
    """One fit's estimates with the published column names, its run id and the reasons."""
    est = pd.read_parquet(processed / "site_estimates" / f"{run_id}.parquet")
    est = under_current_rule(est, model.insufficient_data)
    est = est.rename(
        columns={"E_t_yr_med": "e_t_yr_med", "E_t_yr_lo": "e_t_yr_lo", "E_t_yr_hi": "e_t_yr_hi"}
    )
    return est.assign(
        model_run_id=run_id,
        period=est.get("period", "all"),
        insufficient_reason=insufficient_reasons(est, model),
    )


def build(
    project: ProjectConfig,
    terms: DataTermsConfig,
    impact: ImpactConfig,
    *,
    model_run_id: str | None = None,
    screening_run_id: str | None = None,
    check_run_id: str | None = None,
    refresh_id: str | None = None,
    reports_root: Path | None = None,
    allow_simulated: bool = False,
    publish_id: str | None = None,
    notes: str | None = None,
    model: ModelConfig | None = None,
    scope: PublicScope | None = None,
    metrics: MetricsConfig | None = None,
) -> Snapshot:
    """The snapshot for one run. Raises on a simulated run or a wording hit.

    ``screening_run_id`` names a second fit whose estimates fill in the sites ``model_run_id``
    does not have, marked provisional. Without it the snapshot holds the model run's rows only.
    """
    metrics = metrics or load_metrics()
    interim = project.resolve(project.paths.interim)
    processed = project.resolve(project.paths.processed)
    registry = project.resolve(project.paths.registry)
    reports_root = reports_root or project.resolve(project.paths.reports)
    restricted_instruments = set(terms.restricted_instruments())
    restricted_sources = set(terms.restricted_sources())
    display_instruments = set(terms.display_only_instruments())
    display_sources = set(terms.display_only_sources())

    # --- runs and flags -------------------------------------------------------------------
    runs: list[dict] = []
    simulated = False
    provisional = False
    refresh = (
        _read_json(interim / "refresh" / f"{refresh_id}.json")
        if refresh_id
        else latest_refresh(interim)
    )
    if refresh:
        refresh_id = refresh["run_id"]
        runs.append({"run_id": refresh_id, "kind": "refresh", "manifest": refresh})
    model_manifest = None
    if model_run_id:
        model_manifest = _read_json(processed / "runs" / f"{model_run_id}.json")
        _current_period(model_manifest, model_run_id)
        simulated = model_manifest.get("kind") == "synthetic-demo"
        provisional = provisional or bool(model_manifest.get("provisional"))
        runs.append({"run_id": model_run_id, "kind": "model", "manifest": model_manifest})
    if screening_run_id == model_run_id:
        screening_run_id = None  # the same fit twice adds nothing
    simulated_run = model_run_id if simulated else None
    if screening_run_id:
        screening_manifest = _read_json(processed / "runs" / f"{screening_run_id}.json")
        _current_period(screening_manifest, screening_run_id)
        if screening_manifest.get("kind") == "synthetic-demo":
            simulated, simulated_run = True, simulated_run or screening_run_id
        runs.append(
            {
                "run_id": screening_run_id,
                "kind": "model",
                "role": SCREENING,
                "manifest": screening_manifest,
            }
        )
    check_manifest = None
    if check_run_id:
        path = processed / "repair_outcomes" / f"{check_run_id}.json"
        check_manifest = _read_json(path) if path.exists() else {}
        provisional = provisional or bool(check_manifest.get("provisional"))
        runs.append({"run_id": check_run_id, "kind": "repair", "manifest": check_manifest})
    if simulated and not allow_simulated:
        raise SimulatedRunError(
            f"{simulated_run} is a simulated run; pass allow_simulated to publish it as a draft"
        )

    tables: dict[str, pd.DataFrame] = {}

    # --- sites and neighbours --------------------------------------------------------------
    import geopandas as gpd

    sites_path = interim / "sites.parquet"
    if not sites_path.exists():
        raise FileNotFoundError(f"missing {sites_path}; run `mw refresh` or `mw sites build` first")
    sites = gpd.read_parquet(sites_path)
    feats_path = interim / "site_features.parquet"
    feats = (
        pd.read_parquet(feats_path) if feats_path.exists() else pd.DataFrame(columns=["site_id"])
    )
    # The EPA match lives in the crosswalk only; sites.csv leaves its column blank (ADR 0065)
    xw_path = registry / "operator_crosswalk.csv"
    epa_ids = (
        ghgrp.facility_ids(pd.read_csv(xw_path, dtype=str))
        if xw_path.exists()
        else pd.Series(dtype=str)
    )
    area = feats.set_index("site_id")["area_km2"] if "area_km2" in feats else pd.Series(dtype=float)
    tables["sites"] = pd.DataFrame(
        {
            "site_id": sites["site_id"],
            "name": sites["name"],
            "city": sites.get("city"),
            "county": sites.get("county"),
            "operator": sites.get("operator"),
            "tier": sites.get("tier"),
            "status": sites.get("status"),
            "swis_number": sites.get("swis_number"),
            "ghgrp_facility_id": sites["site_id"].map(epa_ids).astype(object),
            "air_district": sites.get("air_district"),
            # a registry built before the column existed, or a blank, reads as unconfirmed
            "air_district_confirmed": sites.get(
                "air_district_confirmed", pd.Series(False, index=sites.index)
            ).eq(True),
            "district_facility_id": sites.get("district_facility_id"),
            "outline_wkt": sites.geometry.to_wkt(),
            "polygon_source": sites.get("polygon_source"),
            "provisional": sites.get("polygon_source", pd.Series("", index=sites.index))
            .fillna("")
            .str.lower()
            .str.startswith("provisional"),
            "area_km2": sites["site_id"].map(area).astype(float),
        }
    ).replace({"": None})

    nb_path = interim / "neighbors.parquet"
    if nb_path.exists():
        nb = gpd.read_parquet(nb_path)
        nb = nb[nb.get("part", "neighbor") == "neighbor"] if len(nb) else nb
        tables["neighbours"] = pd.DataFrame(
            {
                "neighbour_id": [
                    f"{r.site_id}:neighbour:{i}" for i, r in enumerate(nb.itertuples())
                ],
                "name": nb.get("source", pd.Series(dtype=str))
                .fillna("neighbouring source")
                .to_numpy(),
                "kind": "other",
                "geom_wkt": nb.geometry.to_wkt().to_numpy(),
                "nearest_site_id": nb["site_id"].to_numpy(),
                "distance_m": None,
                "source": nb.get("source", pd.Series(dtype=str)).to_numpy(),
            }
        )
    else:
        tables["neighbours"] = pd.DataFrame(columns=list(pub.neighbours.columns)).astype(
            {"distance_m": float}
        )

    # --- passes --------------------------------------------------------------------------
    from methanewatch.coverage.overpasses import build_detections, split_repeated_emit

    ov = pd.read_parquet(interim / "overpasses.parquet")
    det_path = interim / "detections.parquet"
    det = pd.read_parquet(det_path) if det_path.exists() else pd.DataFrame(columns=["overpass_id"])
    pl_path = interim / "plumes_attributed.parquet"
    pl = pd.read_parquet(pl_path) if pl_path.exists() else None
    # NASA's complexes are taken whole from their own table: the coverage step sets aside the
    # ones Carbon Mapper also has, and the count from open sources below needs them back.
    complexes = _emit_complexes(project, interim, sites)
    if complexes is not None:
        if pl is not None:
            nasa = (pl["source"] == "emit-v2") & pl["plume_id"].isin(complexes["plume_id"])
            pl = pl[~nasa]
        pl = pd.concat([f for f in (pl, complexes) if f is not None], ignore_index=True)
    # detections.parquet pools plumes from every source, so a pass by an open instrument can
    # carry a rate from Carbon Mapper's copy of the same plume. Those passes are counted again
    # from the plumes of unrestricted sources only, with the coverage step's own rule. NASA's
    # complexes count here only once their plume table exists, as in the coverage step: a plume
    # with no rate marks its pass (ADR 0064), and until then the model counts none of them.
    pass_restricted = ov["instrument"].isin(restricted_instruments)
    recorded = _pass_detections(ov, det)
    open_plumes = pl
    if pl is not None:
        open_plumes = pl[~pl["source"].isin(restricted_sources)]
        if complexes is not None and not (interim / "plumes" / "emit-v2.parquet").exists():
            open_plumes = open_plumes[~open_plumes["plume_id"].isin(complexes["plume_id"])]
    open_only = _pass_detections(
        ov, build_detections(ov, open_plumes)[0] if pl is not None else pd.DataFrame()
    )
    seen = {c: recorded[c].where(pass_restricted, open_only[c]) for c in recorded.columns}
    # The tile figure and the source of valid_frac (ADR 0014). Overpass tables written before
    # the change have neither; they stay null then rather than being guessed.
    tile = (
        ov["valid_frac_tile"]
        if "valid_frac_tile" in ov
        else pd.Series(float("nan"), index=ov.index)
    )
    frac_source = (
        ov["valid_frac_source"]
        if "valid_frac_source" in ov
        else pd.Series(None, index=ov.index, dtype=object)
    )
    # The database has no name yet for EMIT's share over the landfill (ADR 0062), so it is null
    known = frac_source.isin(base_schemas.PUBLISHED_VALID_FRAC_SOURCES)
    frac_source = frac_source.astype(object).where(known, None)
    tables["passes"] = pd.DataFrame(
        {
            "overpass_id": ov["overpass_id"],
            "site_id": ov["site_id"],
            "instrument": ov["instrument"],
            "acquired_utc": pd.to_datetime(ov["acquired_utc"], utc=True),
            "usable": ov["usable"],
            "coverage_frac": ov["coverage_frac"],
            "valid_frac": ov["valid_frac"],
            "valid_frac_tile": tile.astype(float),
            "valid_frac_source": frac_source,
            "coverage_source": ov["coverage_source"],
            "detected": seen["detected"],
            "q_obs_kg_hr": seen["q_obs_kg_hr"],
            "n_plumes": seen["n_plumes"],
            "restricted": pass_restricted,
            "display_only": ov["instrument"].isin(display_instruments),
        }
    )

    # --- plumes --------------------------------------------------------------------------
    if pl is not None:
        # One plume, one row: the map counts a landfill's plumes by row (ADR 0061)
        pl = split_repeated_emit(pl)[0].reset_index(drop=True)
        key = pl["site_id"].fillna("") + ":" + pl["instrument"] + ":" + _day(pl["acquired_utc"])
        known = set(ov["overpass_id"])
        tables["plumes"] = pd.DataFrame(
            {
                "plume_id": pl["plume_id"],
                "source": pl["source"],
                "instrument": pl["instrument"],
                "acquired_utc": pd.to_datetime(pl["acquired_utc"], utc=True),
                "lon": pl["origin_lon"],
                "lat": pl["origin_lat"],
                "q_kg_hr": pl["q_kg_hr"],
                "q_sigma_kg_hr": pl["q_sigma_kg_hr"],
                "site_id": pl["site_id"],
                "attribution": pl["attribution"],
                # A plume tied to no site would otherwise carry its distance to the nearest
                # site on the list, which may be one the public website does not show yet.
                "distance_m": pl["distance_m"].where(pl["site_id"].notna()),
                "data_version": pl.get("data_version"),
                "overpass_id": key.where(key.isin(known)),
                "restricted": pl["source"].isin(restricted_sources),
                "display_only": pl["source"].isin(display_sources),
                "new_in_update": False,
            }
        )
    else:
        tables["plumes"] = pd.DataFrame(columns=list(pub.plumes.columns))

    # Estimates and check results use every pass, so they are restricted whenever a restricted
    # instrument contributed, until that source's terms are confirmed. They are display-only when
    # every restricted instrument behind them comes from a source that allows display (ADR 0017).
    behind = set(ov["instrument"]) & restricted_instruments
    derived_restricted = bool(behind)
    derived_display_only = derived_restricted and behind <= display_instruments

    # --- estimates -----------------------------------------------------------------------
    # The model run's rows first; the screening run only fills in sites that run lacks.
    frames = []
    if model_run_id:
        frames.append(
            _estimate_rows(processed, model_run_id, model or load_model()).assign(
                provisional=bool(model_manifest and model_manifest.get("provisional"))
            )
        )
    if screening_run_id:
        rows = _estimate_rows(processed, screening_run_id, model or load_model())
        covered = set(frames[0]["site_id"]) if frames else set()
        rows = rows[~rows["site_id"].isin(covered)]
        if len(rows):
            # Always provisional, whatever the screening fit says of itself
            status = rows["status"].replace("estimate", "provisional")
            frames.append(rows.assign(provisional=True, status=status))
            provisional = True
    if frames:
        est = frames[0] if len(frames) == 1 else pd.concat(frames, ignore_index=True)
        tables["site_estimates"] = est.assign(
            restricted=derived_restricted,
            display_only=derived_display_only,
        )[list(pub.site_estimates.columns)]
    else:
        tables["site_estimates"] = pd.DataFrame(columns=list(pub.site_estimates.columns))

    # --- checks and results --------------------------------------------------------------
    checks_path = registry / "checks.csv"
    if checks_path.exists():
        ck = pd.read_csv(checks_path, dtype=str)
        if base_schemas.PROPOSAL_MARK in ck:
            # proposals pasted whole, evidence and all, are not checks (ADR 0030)
            raise RegulatorError(
                f"checks.csv has a {base_schemas.PROPOSAL_MARK} column: it holds proposals; "
                "enter only the first 14 columns of a row once it is checked against its report"
            )
        if "entered_on" not in ck:
            ck["entered_on"] = None
        # The pages name an air district record's regulator from its site's district, so a
        # record that disagrees with its site stops the build (ADR 0020).
        problems = regulator_problems(ck, sites)
        if problems:
            raise RegulatorError("checks.csv: " + "; ".join(problems))
        tables["checks"] = ck
    else:
        tables["checks"] = pd.DataFrame(columns=list(pub.checks.columns))
    if check_run_id:
        oc = pd.read_parquet(processed / "repair_outcomes" / f"{check_run_id}.parquet")
        labelled = [
            label_result({k: _none(v) for k, v in r.items()}, project.checks.severity)
            for r in oc.to_dict("records")
        ]
        tables["check_results"] = (
            pd.concat([oc.reset_index(drop=True), pd.DataFrame(labelled)], axis=1)
            .rename(
                columns={
                    "repair_id": "check_id",
                    "dE_t_yr_med": "de_t_yr_med",
                    "dE_t_yr_lo": "de_t_yr_lo",
                    "dE_t_yr_hi": "de_t_yr_hi",
                }
            )
            .assign(
                check_run_id=check_run_id,
                provisional=bool(check_manifest and check_manifest.get("provisional")),
                restricted=derived_restricted,
                display_only=derived_display_only,
            )[list(pub.check_results.columns)]
        )
    else:
        tables["check_results"] = pd.DataFrame(columns=list(pub.check_results.columns))

    # --- operator reports, residents, features -------------------------------------------
    op_path = interim / "operator_reports.parquet"
    if op_path.exists():
        op = pd.read_parquet(op_path)
        tables["operator_reports"] = op.assign(gwp_confirmed=impact.ghgrp_gwp_ch4.confirmed)[
            list(pub.operator_reports.columns)
        ]
    else:
        tables["operator_reports"] = pd.DataFrame(columns=list(pub.operator_reports.columns))
    pop_path = interim / "population.csv"
    tables["population"] = (
        pd.read_csv(pop_path)[list(pub.population.columns)]
        if pop_path.exists()
        else pd.DataFrame(columns=list(pub.population.columns))
    )
    tables["site_features"] = (
        feats[list(pub.site_features.columns)]
        if len(feats) and "closed" in feats
        else pd.DataFrame(columns=list(pub.site_features.columns))
    )

    # --- measures beside the methane estimate (ADR 0019) ---------------------------------
    tables["site_metrics"] = measure_rows(interim, metrics, terms, set(tables["sites"]["site_id"]))
    tables["metric_catalogue"] = catalogue_table(metrics)

    # --- method checks -------------------------------------------------------------------
    tables["validation_results"] = pd.DataFrame(
        validation_rows(reports_root, current_runs=(model_run_id, screening_run_id)),
        columns=list(pub.validation_results.columns),
    )
    tables["update_log"] = pd.DataFrame(columns=list(pub.update_log.columns))

    # --- validate, mark what the public site may show, check wording ---------------------
    for name, schema in pub.TABLES.items():
        tables[name] = schema.validate(tables[name]) if len(tables[name]) else tables[name]
    stamp_public_scope(tables, project, scope or load_public_scope())
    problems = check_wording(tables)
    if problems:
        raise WordingError("wording check failed: " + "; ".join(problems))

    data_through = None
    if refresh and refresh.get("window", {}).get("end"):
        data_through = str(refresh["window"]["end"])
    elif len(tables["passes"]):
        data_through = tables["passes"]["acquired_utc"].max().strftime("%Y-%m-%d")

    publication = {
        "publish_id": publish_id or new_id("pub"),
        "created_at": utcnow().isoformat(),
        "visibility": "draft",
        "simulated": simulated,
        "provisional": provisional,
        "refresh_id": refresh_id,
        "model_run_id": model_run_id,
        "check_run_id": check_run_id,
        "data_through": data_through,
        "source_lag_days": project.publish.source_lag_days,
        "git_sha": git_sha(),
        "git_dirty": git_dirty(),
        "notes": notes,
    }
    if screening_run_id:
        # Only when one is used, so a snapshot without it is the same as before
        publication["screening_run_id"] = screening_run_id
    data_terms = [
        {
            "source": name,
            "display_name": t.display_name,
            "raw_publishable": t.raw_publishable,
            "derived_publishable": t.derived_publishable,
            "display_publishable": t.display_publishable,
            "confirmed": t.confirmed,
            "checked_on": str(t.checked_on) if t.checked_on else None,
            "terms_url": t.terms_url,
            "credit_line": t.credit_line,
        }
        for name, t in terms.sources.items()
    ]
    return Snapshot(publication, runs, data_terms, tables)
