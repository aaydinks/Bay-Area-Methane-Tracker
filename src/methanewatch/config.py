"""Typed configuration loaded from ``config/*.yaml``.

Disputed or derived constants (GWP factors, $/t, detection curves) carry a
``source`` and a ``confirmed`` flag so outputs can be stamped provisional.
"""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Sourced(_Strict):
    """A numeric constant with its citation."""

    value: float | None
    source: str | None = None
    confirmed: bool = False
    note: str | None = None


# --- project.yaml -----------------------------------------------------------


class Paths(_Strict):
    registry: Path
    raw: Path
    interim: Path
    processed: Path
    datasets: Path
    reports: Path


class Attribution(_Strict):
    buffer_m: float = Field(gt=0)
    search_radius_km: float = Field(gt=0)
    # Sector tags (a plume's ``ipcc_sector``) that mean landfill. A plume on or beside a site
    # with any other tag is marked ambiguous and never assigned (decision record 0022).
    waste_sectors: tuple[str, ...] = Field(min_length=1)


class Coverage(_Strict):
    min_coverage_frac: float = Field(ge=0, le=1)
    min_valid_frac: float = Field(ge=0, le=1)
    # Registry tiers whose sites get Sentinel-2 passes (coverage step and ``mw s2 site-clear``)
    sentinel2_site_tiers: tuple[str, ...] = ("pilot",)
    # An EMIT pass in a scene listed above this cloud share keeps the scene figure, however
    # clear the landfill was: nobody may have searched such a scene for plumes (ADR 0062)
    emit_max_scene_cloud: float = Field(default=0.85, ge=0, le=1)


class PlaceboSettings(_Strict):
    """Gate 5 on the real pass schedules: fake check dates where nothing is known (ADR 0039)."""

    # A fake date on the first of every step_months-th month, at every chosen site
    step_months: int = Field(default=1, gt=0)
    # Fewest judged fake dates whose windows do not overlap before the share is judged
    min_independent_units: int = Field(default=35, gt=0)
    # Pass mark: share of judged fake dates called "drop" or "rise"
    max_false_call_share: float = Field(default=0.10, gt=0, lt=1)
    # At most this many fits; a seeded draw picks them when more dates qualify
    max_fits: int = Field(default=200, gt=0)


class RepairWindows(_Strict):
    window_months: int = Field(gt=0)
    gap_days: int = Field(ge=0)
    min_overpasses_per_window: int = Field(gt=0)
    call_probability: float = Field(gt=0.5, lt=1)
    # Extra days excluded on both sides of a repair whose date is known only roughly
    date_uncertainty_days: dict[str, int] = Field(
        default_factory=lambda: {"exact": 0, "week": 7, "month": 31}
    )
    placebo: PlaceboSettings = PlaceboSettings()


BBox = tuple[float, float, float, float]  # min lon, min lat, max lon, max lat


# East edge of UTM zone 10N. Distances (EPSG:32610) and the Sentinel-2 pixel code assume it.
UTM10_EAST_LON = -120.0


class County(_Strict):
    name: str
    fips: str = Field(pattern=r"^\d{3}$")  # county part of the FIPS code, California implied


class Region(_Strict):
    """One area the project covers (ADR 0018)."""

    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    label: str
    bbox: BBox
    counties: tuple[County, ...] = Field(min_length=1)
    # CARB's air-district codes (its DIS field) whose outlines `mw ingest boundaries` pulls
    carb_districts: tuple[str, ...] = ()


class Ingest(_Strict):
    """What every scheduled refresh asks the sources, so repeated pulls stay comparable.
    The box for EMIT and Carbon Mapper is ``ProjectConfig.bbox``."""

    start: date
    sentinel2_bbox: BBox
    # EMIT scenes dated after this day are recorded but never become passes, because no plume
    # search covers them (ADR 0057)
    emit_plume_search_through: date

    @model_validator(mode="after")
    def _search_ends_inside_the_window(self) -> Ingest:
        if self.emit_plume_search_through < self.start:
            raise ValueError("ingest.emit_plume_search_through is before ingest.start")
        return self


class Severity(_Strict):
    """Size of a measured change (ADR 0009): slight, moderate or severe, on the log scale."""

    scale: Literal["log"] = "log"
    slight_max_factor: float = Field(default=1.33, gt=1)
    moderate_max_factor: float = Field(default=2.0, gt=1)
    source: str | None = None
    confirmed: bool = False


class ChecksSettings(_Strict):
    severity: Severity = Severity()


class PublishSettings(_Strict):
    source_lag_days: int = Field(default=30, ge=0)
    # The checked fit whose estimates scheduled copies carry (``mw scheduled-run``)
    official_model_run: str | None = None
    # A second fit for the sites the official fit does not cover. Its rows are always
    # published as provisional, and the official fit's rows win where both have a site.
    screening_model_run: str | None = None
    # The fit of the earlier period whose estimates ``mw model earlier-rows`` writes for review
    # copies (ADR 0060). Never the source of a landfill's own estimate.
    earlier_model_run: str | None = None


class ContextSettings(_Strict):
    """Limits on figures that describe a landfill's surroundings (ADR 0020)."""

    # No air monitor farther than this from a landfill's outline is listed (ADR 0027)
    monitor_limit_km: float = Field(default=25.0, gt=0)
    # The fine-particle map layer is clipped to this box (ADR 0036). It must hold every region.
    pm25_layer_bbox: BBox = (-123.64, 36.7, -120.0, 39.0)


class ProjectConfig(_Strict):
    crs_geographic: str
    crs_metric: str
    regions: tuple[Region, ...] = Field(min_length=1)
    paths: Paths
    attribution: Attribution
    coverage: Coverage
    repair: RepairWindows
    ingest: Ingest
    checks: ChecksSettings = ChecksSettings()
    context: ContextSettings = ContextSettings()
    publish: PublishSettings = PublishSettings()

    def resolve(self, p: Path) -> Path:
        return p if p.is_absolute() else REPO_ROOT / p

    @model_validator(mode="after")
    def _regions_are_distinct_and_in_zone(self) -> ProjectConfig:
        ids = [r.id for r in self.regions]
        if len(set(ids)) != len(ids):
            raise ValueError(f"duplicate region id in {ids}")
        fips = [c.fips for c in self.counties]
        if len(set(fips)) != len(fips):
            raise ValueError("a county is listed in more than one region")
        for r in self.regions:
            west, south, east, north = r.bbox
            if not (west < east and south < north):
                raise ValueError(f"region {r.id}: bbox is (min lon, min lat, max lon, max lat)")
            if self.crs_metric == "EPSG:32610" and east > UTM10_EAST_LON:
                raise ValueError(
                    f"region {r.id} reaches east of {abs(UTM10_EAST_LON):g}°W, outside UTM zone 10N"
                )
        lw, ls, le, ln = self.context.pm25_layer_bbox
        for r in self.regions:
            west, south, east, north = r.bbox
            if west < lw or south < ls or east > le or north > ln:
                raise ValueError(f"context.pm25_layer_bbox does not hold region {r.id}")
        return self

    @property
    def bbox(self) -> BBox:
        """The box that covers every region: what EMIT and Carbon Mapper are asked for."""
        boxes = [r.bbox for r in self.regions]
        return (
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        )

    @property
    def counties(self) -> tuple[County, ...]:
        return tuple(c for r in self.regions for c in r.counties)

    @property
    def county_fips(self) -> dict[str, str]:
        """County FIPS part -> name, in FIPS order."""
        return {c.fips: c.name for c in sorted(self.counties, key=lambda c: c.fips)}

    @property
    def carb_districts(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(d for r in self.regions for d in r.carb_districts))

    @property
    def county_region(self) -> dict[str, str]:
        """County name -> the id of its region."""
        return {c.name: r.id for r in self.regions for c in r.counties}

    def region_of_county(self, county: str | None) -> str | None:
        """The region a county belongs to, by name; ``None`` for a county in no region."""
        if not isinstance(county, str):
            return None
        wanted = county.strip().lower()
        for r in self.regions:
            if any(c.name.lower() == wanted for c in r.counties):
                return r.id
        return None

    def region_at(self, lon: float, lat: float) -> str | None:
        """The first region whose box holds the point; ``None`` outside every region.

        Region boxes overlap (the Bay Area's reaches Sacramento and Stockton), so the order of
        the list in ``project.yaml`` decides: a point in two boxes belongs to the earlier
        region. This is a box test, not a county test."""
        for r in self.regions:
            west, south, east, north = r.bbox
            if west <= lon <= east and south <= lat <= north:
                return r.id
        return None


# --- instruments.yaml -------------------------------------------------------


class PodCurve(_Strict):
    """Probit detection curve in log-rate: POD(q) = Phi((ln q - ln q50) / w)."""

    q50_kg_hr: float | None = Field(default=None, gt=0)
    w: float | None = Field(default=None, gt=0)
    source: str | None = None
    confirmed: bool = False

    @property
    def is_set(self) -> bool:
        return self.q50_kg_hr is not None and self.w is not None


# Plume sources (schemas.PLUME_SOURCES, repeated here so config needs no pandera import)
PlumeSource = Literal["carbonmapper", "emit-v2", "s2-local"]
# The one source of the earlier period (ADR 0060). It is not in schemas.PLUME_SOURCES, so no
# plume table of the current period can carry it.
EarlierPlumeSource = Literal["carbonmapper-history"]


class Instrument(_Strict):
    platform: Literal["satellite", "aircraft"]
    # The period whose passes this instrument flew (model/periods.py, ADR 0060)
    period: Literal["current", "earlier"] = "current"
    pod: PodCurve
    meas_sigma_log: Sourced
    release_prob: Sourced
    # Sources whose plume search covers this instrument's scenes. Its passes enter a real fit
    # only once one of them has written its plume table (model/searched.py, ADR 0016).
    plume_sources: list[PlumeSource | EarlierPlumeSource] = Field(default_factory=list)


class InstrumentsConfig(_Strict):
    instruments: dict[str, Instrument]

    def unconfirmed(self, names: list[str] | None = None) -> list[str]:
        names = names or list(self.instruments)
        return [n for n in names if not self.instruments[n].pod.confirmed]

    def of_period(self, period: str) -> list[str]:
        return [n for n, i in self.instruments.items() if i.period == period]


# --- model.yaml -------------------------------------------------------------


class Grid(_Strict):
    n_points: int = Field(ge=16)
    q_min_kg_hr: float | None = Field(default=None, gt=0)
    q_min_source: str | None = None
    q_min_confirmed: bool = False
    q_max_kg_hr: float = Field(gt=0)


class Priors(_Strict):
    alpha_f_mu: float
    alpha_f_sd: float = Field(gt=0)
    tau_f_sd: float = Field(gt=0)
    alpha_mu_mu: float
    alpha_mu_sd: float = Field(gt=0)
    tau_mu_sd: float = Field(gt=0)
    sigma_log_mu: float
    sigma_log_sd: float = Field(gt=0)


class Sampler(_Strict):
    chains: int = Field(ge=1)
    draws: int = Field(ge=100)
    tune: int = Field(ge=100)
    target_accept: float = Field(gt=0, lt=1)
    seed: int


class Diagnostics(_Strict):
    rhat_max: float
    ess_bulk_min: int
    max_divergences: int


class InsufficientData(_Strict):
    min_usable_overpasses: int
    max_interval_orders_of_magnitude: float
    # Usable passes with a plume a site needs before it gets a number (ADR 0044). 0 = no such rule.
    min_detections: int = Field(default=0, ge=0)


class CovariateSettings(_Strict):
    """Site-level covariates in the persistence model (ADR 0008). Empty = none."""

    names: tuple[str, ...] = ()
    beta_sd: float = Field(default=0.5, gt=0)
    # Covariate fits diverge slightly more often; a smaller step size fixes most of it
    target_accept: float = Field(default=0.95, gt=0, lt=1)
    # Draws per chain for a fit that pools regions (ADR 0023). With some fifty sites the shared
    # spreads mix slowly, and chains of the usual length end just outside the checks too often.
    pooled_draws: int = Field(default=3000, ge=1)

    def sampler(self, base: Sampler, active: bool, *, pooled: bool = False) -> Sampler:
        """``base`` with the covariate target_accept when covariates are in the fit, and with
        at least ``pooled_draws`` draws when the fit pools regions."""
        update: dict[str, float | int] = {}
        if active and base.target_accept < self.target_accept:
            update["target_accept"] = self.target_accept
        if pooled and base.draws < self.pooled_draws:
            update["draws"] = self.pooled_draws
        return base.model_copy(update=update) if update else base


class ModelConfig(_Strict):
    grid: Grid
    priors: Priors
    sampler: Sampler
    diagnostics: Diagnostics
    insufficient_data: InsufficientData
    interval_mass: float = Field(gt=0, lt=1)
    covariates: CovariateSettings = CovariateSettings()


# --- impact.yaml ------------------------------------------------------------


class YearRangeValue(_Strict):
    years: tuple[int, int]
    value: float = Field(gt=0)
    source: str | None = None
    confirmed: bool = False

    def by_year(self) -> dict[int, float]:
        return {y: self.value for y in range(self.years[0], self.years[1] + 1)}


class ImpactConfig(_Strict):
    gwp20: Sourced
    gwp100: Sourced
    usd_per_t_co2e: Sourced
    population_radius_km: list[float]
    ghgrp_gwp_ch4: YearRangeValue


# --- synthetic.yaml ---------------------------------------------------------


class SyntheticInstrument(_Strict):
    q50_kg_hr: float = Field(gt=0)
    w: float = Field(gt=0)
    meas_sigma_log: float = Field(gt=0)
    release_prob: float = Field(gt=0, le=1)
    overpasses_per_year: float = Field(ge=0)

    @property
    def pod(self) -> PodCurve:
        # Synthetic curves are "confirmed" only in the sense that they are the truth
        # used to generate the simulated data.
        return PodCurve(q50_kg_hr=self.q50_kg_hr, w=self.w, source="synthetic", confirmed=True)


class Scenario(_Strict):
    f: float = Field(gt=0, lt=1)
    qbar_kg_hr: float = Field(gt=0)
    sigma: float = Field(gt=0)


class SyntheticConfig(_Strict):
    label: Literal["SYNTHETIC"]
    q_min_kg_hr: float = Field(gt=0)
    q_max_kg_hr: float = Field(gt=0)
    years: float = Field(gt=0)
    n_sites: int = Field(ge=2)
    instruments: dict[str, SyntheticInstrument]
    no_rate_share: float = Field(default=0.0, ge=0, lt=1)  # Gate 3 only (ADR 0064)
    sampler: Sampler
    coverage_target: tuple[float, float]
    scenarios: dict[str, Scenario]


# --- quantify.yaml ----------------------------------------------------------


class Ueff(_Strict):
    a: Sourced
    b: Sourced
    relative_sigma: float = Field(ge=0)


class QuantifyConfig(_Strict):
    ueff: Ueff
    u10_sigma_ms: float = Field(gt=0)
    min_u10_ms: float = Field(gt=0)
    surface_pressure_pa: float = Field(gt=0)
    n_draws: int = Field(ge=100)


# --- sentinel2.yaml ---------------------------------------------------------


class S2Masks(_Strict):
    min_b12_reflectance: float
    max_b12_reflectance: float
    max_ndwi: float
    max_b02_reflectance: float


class S2Detection(_Strict):
    k_sigma: float = Field(gt=0)
    min_pixels: int = Field(ge=1)


class S2Column(_Strict):
    """One published point of the paper's radiative transfer: the single-pass fractional signal
    for a doubled methane column, per satellite, at one Sun and view geometry."""

    m_at_doubling: dict[str, float]
    background_mol_m2: float = Field(gt=0)
    reference_sza_deg: float = Field(ge=0, lt=90)
    reference_vza_deg: float = Field(ge=0, lt=90)
    source: str
    confirmed: bool = False


class S2CrossCheck(_Strict):
    max_days: int = Field(ge=0)
    limit_kg_hr: Sourced
    match_radius_m: float = Field(gt=0)
    reference_min_clear: float = Field(ge=0, le=1)
    reference_max_age_days: int = Field(ge=1)
    reference_max_tile_cloud_pct: float = Field(ge=0, le=100)
    quiet_days: int = Field(ge=0)
    null_quantile: float = Field(gt=0, lt=1)
    mask_percentile: float = Field(gt=0, lt=100)
    mask_median_px: int = Field(ge=1)
    mask_scene_m: float = Field(gt=0)


class S2Example(_Strict):
    """A published plume with a published rate, for the plan's Gate 2 fallback."""

    name: str
    lon: float
    lat: float
    target: str
    reference: str
    second_reference: str
    published_rate_t_hr: float = Field(gt=0)
    published_rate_sigma_t_hr: float = Field(gt=0)
    published_precision_mol_m2: float = Field(gt=0)
    wind_product: str
    source: str


class Sentinel2Config(_Strict):
    masks: S2Masks
    detection: S2Detection
    ppb_lookup_table: Path | None = None
    column: S2Column | None = None
    crosscheck: S2CrossCheck | None = None
    example: S2Example | None = None


# --- aviris3.yaml -----------------------------------------------------------


class Av3Window(_Strict):
    margin_m: float = Field(gt=0)
    min_line_coverage: float = Field(gt=0, le=1)


class Av3Search(_Strict):
    outline_sigma: float = Field(gt=0)
    strong_sigma: float = Field(gt=0)
    min_pixels: int = Field(ge=1)
    dilate_pixels: int = Field(ge=0)
    outline_source: str


class Av3Controls(_Strict):
    min_distance_landfill_m: float = Field(gt=0)
    min_distance_plume_m: float = Field(ge=0)
    max_distance_m: float = Field(gt=0)
    step_m: float = Field(gt=0)
    max_uncertainty_ratio: float = Field(ge=1)
    quantile: float = Field(gt=0, lt=1)
    min_controls: int = Field(ge=1)


class Av3Rate(_Strict):
    source: str
    confirmed: bool = False
    temperature_k: float = Field(gt=0)
    outline_relative_sigma: float = Field(ge=0)


class Av3Test(_Strict):
    """The pass rule of decision record 0063."""

    min_found_share: float = Field(gt=0, le=1)
    max_false_share: float = Field(ge=0, lt=1)
    min_agree_share: float = Field(gt=0, le=1)
    median_ratio_range: tuple[float, float]
    min_days_listed: int = Field(ge=1)
    min_days_none: int = Field(ge=1)
    min_days_rate: int = Field(ge=1)


class Aviris3Config(_Strict):
    """NASA AVIRIS-3 methane images: windows, plume search and its test."""

    collection: str
    concept_id: str
    window: Av3Window
    search: Av3Search
    controls: Av3Controls
    rate: Av3Rate
    test: Av3Test


# --- data_terms.yaml --------------------------------------------------------


class DataTerm(_Strict):
    """What one source allows (DATA_TERMS.md). Restricted unless confirmed and publishable.

    ``display_publishable`` is the level between (ADR 0017): figures built from the source may be
    shown on the website, but its data may not be downloaded or republished. Its rows stay
    restricted and are marked display-only.
    """

    display_name: str
    instruments: tuple[str, ...] = ()
    raw_publishable: bool = False
    derived_publishable: bool = False
    display_publishable: bool = False
    confirmed: bool = False
    checked_on: date | None = None
    terms_url: str | None = None
    credit_line: str | None = None

    @property
    def restricted(self) -> bool:
        return not (self.confirmed and self.derived_publishable)

    @property
    def display_only(self) -> bool:
        return self.restricted and self.confirmed and self.display_publishable


class DataTermsConfig(_Strict):
    sources: dict[str, DataTerm]

    def source_for_instrument(self, instrument: str) -> str | None:
        for name, term in self.sources.items():
            if instrument in term.instruments:
                return name
        return None

    def restricted_sources(self) -> list[str]:
        return [n for n, t in self.sources.items() if t.restricted]

    def restricted_instruments(self) -> list[str]:
        return [i for n, t in self.sources.items() if t.restricted for i in t.instruments]

    def display_only_sources(self) -> list[str]:
        return [n for n, t in self.sources.items() if t.display_only]

    def display_only_instruments(self) -> list[str]:
        return [i for n, t in self.sources.items() if t.display_only for i in t.instruments]


# --- metrics.yaml -----------------------------------------------------------

MetricKind = Literal["reported", "observed", "context"]


class Measure(_Strict):
    """One measure shown beside the methane estimate (ADR 0019)."""

    label: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    kind: MetricKind
    source: str = Field(min_length=1)
    caveat: str | None = None


class MetricsConfig(_Strict):
    """The catalogue of measures, in the order the pages list them."""

    measures: dict[str, Measure]

    def unknown_sources(self, terms: DataTermsConfig) -> list[str]:
        """Sources no entry of ``data_terms.yaml`` covers; their rows could never be shown."""
        return sorted({m.source for m in self.measures.values()} - set(terms.sources))


# --- loaders ----------------------------------------------------------------


def _read(name: str, config_dir: Path) -> dict:
    with (config_dir / name).open() as fh:
        return yaml.safe_load(fh)


@lru_cache
def load_project(config_dir: Path = CONFIG_DIR) -> ProjectConfig:
    return ProjectConfig.model_validate(_read("project.yaml", config_dir))


@lru_cache
def load_instruments(config_dir: Path = CONFIG_DIR) -> InstrumentsConfig:
    return InstrumentsConfig.model_validate(_read("instruments.yaml", config_dir))


@lru_cache
def load_model(config_dir: Path = CONFIG_DIR) -> ModelConfig:
    return ModelConfig.model_validate(_read("model.yaml", config_dir))


@lru_cache
def load_synthetic(config_dir: Path = CONFIG_DIR) -> SyntheticConfig:
    return SyntheticConfig.model_validate(_read("synthetic.yaml", config_dir))


@lru_cache
def load_quantify(config_dir: Path = CONFIG_DIR) -> QuantifyConfig:
    return QuantifyConfig.model_validate(_read("quantify.yaml", config_dir))


@lru_cache
def load_sentinel2(config_dir: Path = CONFIG_DIR) -> Sentinel2Config:
    return Sentinel2Config.model_validate(_read("sentinel2.yaml", config_dir))


@lru_cache
def load_impact(config_dir: Path = CONFIG_DIR) -> ImpactConfig:
    return ImpactConfig.model_validate(_read("impact.yaml", config_dir))


class PublicScope(_Strict):
    """Which regions and site tiers the public website may show (ADR 0021,
    ``config/public_scope.json``). JSON, because the web build reads the same file."""

    about: str | None = None
    version: int = 1
    regions: tuple[str, ...]
    tiers: tuple[Literal["pilot", "screen"], ...]

    def allows(self, region: str | None, tier: str | None) -> bool:
        return region in self.regions and tier in self.tiers

    def unknown_regions(self, project: ProjectConfig) -> list[str]:
        return sorted(set(self.regions) - {r.id for r in project.regions})


@lru_cache
def load_public_scope(config_dir: Path = CONFIG_DIR) -> PublicScope:
    return PublicScope.model_validate(json.loads((config_dir / "public_scope.json").read_text()))


@lru_cache
def load_data_terms(config_dir: Path = CONFIG_DIR) -> DataTermsConfig:
    return DataTermsConfig.model_validate(_read("data_terms.yaml", config_dir))


@lru_cache
def load_metrics(config_dir: Path = CONFIG_DIR) -> MetricsConfig:
    return MetricsConfig.model_validate(_read("metrics.yaml", config_dir))


@lru_cache
def load_aviris3(config_dir: Path = CONFIG_DIR) -> Aviris3Config:
    return Aviris3Config.model_validate(_read("aviris3.yaml", config_dir))
