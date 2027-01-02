"""Table schemas (docs/PLAN.md section 4).

Times are UTC, rates are kg/hr, annual totals are t/yr. Validate every table
before it is written to ``data/interim`` or ``data/processed``.
"""

from __future__ import annotations

import pandera.pandas as pa

UTC_TS = "datetime64[ns, UTC]"

INSTRUMENTS = ["tanager1", "emit", "aircraft", "sentinel2"]
# Carbon Mapper's aircraft campaigns before the project's window (ADR 0060). Only the tables under
# interim/carbonmapper_history/ may hold them; every other table refuses them.
EARLIER_INSTRUMENTS = ["aviris_ng", "aviris_ng_high", "gao_early"]
PLUME_SOURCES = ["carbonmapper", "emit-v2", "s2-local"]
ATTRIBUTION = ["inside", "buffer", "ambiguous", "nearby", "none"]
COVERAGE_SOURCES = ["stac-footprint", "cmr-granule", "s2-scene", "inferred"]
ESTIMATE_STATUS = ["estimate", "insufficient_data", "provisional"]
# Where an overpass's valid_frac comes from (ADR 0014). Sentinel-2 uses Sen2Cor's clear share
# over the site, or the tile figure when there is none; other instruments keep the scene figure.
# EMIT takes the clear share over the landfill once its windows are read (ADR 0062).
VALID_FRAC_SITE = "site-sen2cor"
VALID_FRAC_TILE = "tile"
VALID_FRAC_SCENE = "scene"
VALID_FRAC_EMIT = "site-emit"
# What the website's database accepts (migration 0006); a pass with another source is published
# with none
PUBLISHED_VALID_FRAC_SOURCES = [VALID_FRAC_SITE, VALID_FRAC_TILE, VALID_FRAC_SCENE]
VALID_FRAC_SOURCES = [*PUBLISHED_VALID_FRAC_SOURCES, VALID_FRAC_EMIT]

_nonneg = pa.Check.ge(0)
_frac = pa.Check.in_range(0, 1)


overpasses = pa.DataFrameSchema(
    {
        "overpass_id": pa.Column(str, unique=True),
        "site_id": pa.Column(str),
        "instrument": pa.Column(str, pa.Check.isin(INSTRUMENTS)),
        "acquired_utc": pa.Column(UTC_TS),
        "coverage_frac": pa.Column(float, _frac),
        "valid_frac": pa.Column(float, _frac),
        # Added by the coverage step after the footprints are intersected (ADR 0014)
        "valid_frac_tile": pa.Column(float, _frac, nullable=True, required=False),
        "valid_frac_source": pa.Column(str, pa.Check.isin(VALID_FRAC_SOURCES), required=False),
        # EMIT only, and only once its windows are read (ADR 0062)
        "valid_frac_scene": pa.Column(float, _frac, nullable=True, required=False),
        "usable": pa.Column(bool),
        "coverage_source": pa.Column(str, pa.Check.isin(COVERAGE_SOURCES)),
    },
    strict=False,
    coerce=True,
)

plumes = pa.DataFrameSchema(
    {
        "plume_id": pa.Column(str),
        "source": pa.Column(str, pa.Check.isin(PLUME_SOURCES)),
        "instrument": pa.Column(str, pa.Check.isin(INSTRUMENTS)),
        "acquired_utc": pa.Column(UTC_TS),
        "origin_lon": pa.Column(float, pa.Check.in_range(-180, 180)),
        "origin_lat": pa.Column(float, pa.Check.in_range(-90, 90)),
        "q_kg_hr": pa.Column(float, _nonneg, nullable=True),
        "q_sigma_kg_hr": pa.Column(float, _nonneg, nullable=True),
        "data_version": pa.Column(str),
        "site_id": pa.Column(str, nullable=True),
        "attribution": pa.Column(str, pa.Check.isin(ATTRIBUTION)),
        "distance_m": pa.Column(float, _nonneg, nullable=True),
        "pull_id": pa.Column(str),
    },
    unique=["source", "plume_id"],
    strict=False,
    coerce=True,
)

detections = pa.DataFrameSchema(
    {
        "overpass_id": pa.Column(str, unique=True),
        "site_id": pa.Column(str),
        "instrument": pa.Column(str, pa.Check.isin(INSTRUMENTS)),
        "detected": pa.Column(bool),
        "q_obs_kg_hr": pa.Column(float, pa.Check.gt(0), nullable=True),
        "q_sigma_log": pa.Column(float, pa.Check.gt(0), nullable=True),
    },
    # A detection may have no rate: some plumes are published without one (ADR 0064)
    checks=[
        pa.Check(
            lambda df: df["detected"] | df["q_obs_kg_hr"].isna(),
            error="q_obs_kg_hr must be missing when detected is False",
        ),
        pa.Check(
            lambda df: df["q_obs_kg_hr"].notna() | df["q_sigma_log"].isna(),
            error="q_sigma_log must be missing when q_obs_kg_hr is",
        ),
    ],
    strict=False,
    coerce=True,
)

# The same two tables for the earlier period (ADR 0060)
_earlier = {"checks": [pa.Check.isin(EARLIER_INSTRUMENTS)]}
earlier_overpasses = overpasses.update_column("instrument", **_earlier)
earlier_detections = detections.update_column("instrument", **_earlier)

site_features = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str, unique=True),
        "status": pa.Column(str),
        "closed": pa.Column(bool),
        "area_km2": pa.Column(float, pa.Check.gt(0)),
        "ghgrp_reporter": pa.Column(bool),
        "dist_neighbor_m": pa.Column(float, _nonneg, nullable=True),
    },
    strict=False,
    coerce=True,
)

CHECK_TYPES = [
    "air-district-inspection",
    "air-district-notice",
    "operator-repair",
    "carb-plume-notice",
    "other",
]
REPAIR_KINDS = ["well-field", "cover", "leak-repair", "other"]
DATE_CONFIDENCE = ["exact", "week", "month"]
# The column that marks a table of machine-made proposals (ADR 0030). A proposal is not a check
# until a person has compared it with its report and entered it in checks.csv by hand.
PROPOSAL_MARK = "hand_check"

# Dated records at a landfill (data/registry/checks.csv, ADR 0010): air district inspections and
# notices, operator repairs, CARB plume notices. No row without a source document. The before/after
# test runs on every type; the result is the change after the date, never a cause. `regulator`
# names who issued the record; `ingest.airdistrict.regulator_problems` checks it against the site.
checks = pa.DataFrameSchema(
    {
        "check_id": pa.Column(str, unique=True),
        "site_id": pa.Column(str),
        "check_type": pa.Column(str, pa.Check.isin(CHECK_TYPES)),
        "regulator": pa.Column(str, nullable=True, required=False),
        "repair_kind": pa.Column(str, pa.Check.isin(REPAIR_KINDS), nullable=True),
        "date_start": pa.Column("datetime64[ns]"),
        "date_end": pa.Column("datetime64[ns]", nullable=True),
        "date_confidence": pa.Column(str, pa.Check.isin(DATE_CONFIDENCE)),
        "description": pa.Column(str),
        "source_doc": pa.Column(str, pa.Check.str_length(min_value=1)),
        "source_doc_title": pa.Column(str, nullable=True),
        "source_url": pa.Column(str, nullable=True),
        "source_page": pa.Column(str, nullable=True),
    },
    checks=[
        pa.Check(
            lambda df: (df["check_type"] != "operator-repair") | df["repair_kind"].notna(),
            error="an operator repair needs a repair_kind",
        ),
        pa.Check(
            lambda df: PROPOSAL_MARK not in df.columns,
            error=f"a table with a {PROPOSAL_MARK} column holds proposals, not checks: "
            "compare each with its report and enter it in checks.csv by hand (ADR 0030)",
        ),
    ],
    strict=False,
    coerce=True,
)

REPAIR_CALLS = ["drop", "rise", "inconclusive", "insufficient_data"]

# The engineered outcome: one row per dated check (PLAN section 7, ADR 0010).
# effect = log(E_after / E_counterfactual); mde_pct = smallest tested drop called in at
# least 80% of simulated fits on this repair's own pass schedule (null when none was).
repair_outcomes = pa.DataFrameSchema(
    {
        "repair_id": pa.Column(str, unique=True),
        "site_id": pa.Column(str),
        "check_type": pa.Column(str, pa.Check.isin(CHECK_TYPES)),
        "date_start": pa.Column("datetime64[ns]"),
        "date_confidence": pa.Column(str, pa.Check.isin(DATE_CONFIDENCE)),
        "call": pa.Column(str, pa.Check.isin(REPAIR_CALLS)),
        "effect_med": pa.Column(float, nullable=True),
        "effect_lo": pa.Column(float, nullable=True),
        "effect_hi": pa.Column(float, nullable=True),
        "p_decrease": pa.Column(float, _frac, nullable=True),
        "dE_t_yr_med": pa.Column(float, nullable=True),
        "dE_t_yr_lo": pa.Column(float, nullable=True),
        "dE_t_yr_hi": pa.Column(float, nullable=True),
        "mde_pct": pa.Column(float, pa.Check.in_range(0, 100), nullable=True),
        "n_before": pa.Column(int, _nonneg),
        "n_after": pa.Column(int, _nonneg),
        "controls": pa.Column(str),
        "diag_ok": pa.Column("boolean", nullable=True),
        "reason": pa.Column(str),
        "run_id": pa.Column(str),
    },
    checks=pa.Check(
        lambda df: (df["call"] == "insufficient_data") | df["effect_med"].notna(),
        error="an outcome other than insufficient_data needs an effect",
    ),
    strict=False,
    coerce=True,
)

operator_reports = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "year": pa.Column(int, pa.Check.in_range(2010, 2100)),
        "source": pa.Column(str, pa.Check.isin(["GHGRP", "CARB-MRR"])),
        "reported_ch4_t": pa.Column(float, _nonneg),
        "facility_id": pa.Column(str),
        "url": pa.Column(str),
    },
    unique=["site_id", "year", "source"],
    strict=False,
    coerce=True,
)

# Measures beside the methane estimate (ADR 0019): one row per site, measure, period and
# source. ``kind`` says whose statement a figure is: reported by an operator or agency,
# observed by the project in public data, or context about the surroundings.
METRIC_KINDS = ["reported", "observed", "context"]

site_metrics = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "metric_id": pa.Column(str, pa.Check.str_length(min_value=1)),
        "period": pa.Column(str, pa.Check.str_length(min_value=1)),
        "source": pa.Column(str, pa.Check.str_length(min_value=1)),
        "value": pa.Column(float, nullable=True),
        "value_text": pa.Column(str, nullable=True),
        "unit": pa.Column(str, pa.Check.str_length(min_value=1)),
        "kind": pa.Column(str, pa.Check.isin(METRIC_KINDS)),
        "confirmed": pa.Column(bool),
        "source_id": pa.Column(str, nullable=True),
        "url": pa.Column(str, nullable=True),
    },
    checks=pa.Check(
        lambda df: df["value"].notna() | df["value_text"].notna(),
        error="a measure needs a number or a text value",
    ),
    unique=["site_id", "metric_id", "period", "source"],
    strict=False,
    coerce=True,
)

# EPA's Air Quality Index by county (ADR 0037): one row per project county and year EPA lists.
# Only these columns are kept; the file's counts of days in each of EPA's named bands are not.
_days = pa.Column(int, pa.Check.in_range(0, 366))
county_aqi = pa.DataFrameSchema(
    {
        "county": pa.Column(str),
        "fips": pa.Column(str, pa.Check.str_matches(r"^\d{3}$")),
        "year": pa.Column(int, pa.Check.in_range(1980, 2100)),
        "aqi_days": pa.Column(int, pa.Check.in_range(1, 366)),
        "aqi_median": pa.Column(int, pa.Check.ge(0)),
        "aqi_p90": pa.Column(int, pa.Check.ge(0)),
        "aqi_max": pa.Column(int, pa.Check.ge(0)),
        "aqi_main_ozone": _days,
        "aqi_main_pm25": _days,
        "aqi_main_no2": _days,
        "aqi_main_pm10": _days,
        "aqi_main_co": _days,
    },
    checks=[
        pa.Check(
            lambda df: (df["aqi_median"] <= df["aqi_p90"]) & (df["aqi_p90"] <= df["aqi_max"]),
            error="the median, 90th percentile and maximum must be in order",
        ),
    ],
    strict=True,
    coerce=True,
    unique=["county", "year"],
)

# Climate TRACE's California landfills for one release and year (ADR 0053): one row per source,
# figures in tonnes a year as Climate TRACE publishes them. The confidence label is Climate
# TRACE's own for the methane figure, filled in only for sources near a landfill.
_tonnes = pa.Column(float, pa.Check.ge(0))
climate_trace_sources = pa.DataFrameSchema(
    {
        "source_id": pa.Column(str, pa.Check.str_matches(r"^\d+$"), unique=True),
        "name": pa.Column(str, pa.Check.str_length(min_value=1)),
        "asset_type": pa.Column(str, nullable=True),
        "lon": pa.Column(float, pa.Check.in_range(-180, 180)),
        "lat": pa.Column(float, pa.Check.in_range(-90, 90)),
        "ct_ch4": _tonnes,
        "ct_nmvoc": _tonnes,
        "ct_pm25": _tonnes,
        "ct_ch4_confidence": pa.Column(
            str, pa.Check.isin(["very low", "low", "medium", "high", "very high"]), nullable=True
        ),
        "year": pa.Column(int, pa.Check.in_range(2015, 2100)),
        "release": pa.Column(str, pa.Check.str_matches(r"^v\d+\.\d+\.\d+$")),
    },
    strict=True,
    coerce=True,
)

# EPA WebFIRE landfill reports (ADR 0028), as the operator filed them. ``filings`` has one row
# per reporting period in a filed report; a filing with no copy of EPA's template has no period.
WEBFIRE_LIMIT_KINDS = ["surface", "wellhead-temperature", "wellhead-pressure", "other"]

webfire_filings = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "confirmed": pa.Column(bool),
        "document_id": pa.Column(str, pa.Check.str_length(min_value=1)),
        "submitted": pa.Column("datetime64[ns]"),
        "url": pa.Column(str),
        "record_id": pa.Column(str, nullable=True),
        "has_template": pa.Column(bool),
        "problem": pa.Column(str, nullable=True),
        "template_version": pa.Column(str, nullable=True),
        "workbook": pa.Column(str, nullable=True),
        "facility": pa.Column(str, nullable=True),
        "state_facility_id": pa.Column(str, nullable=True),
        "period_start": pa.Column("datetime64[ns]", nullable=True),
        "period_end": pa.Column("datetime64[ns]", nullable=True),
        "superseded": pa.Column(bool),
    },
    strict=False,
    coerce=True,
)

webfire_over_limit = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "document_id": pa.Column(str),
        "record_id": pa.Column(str),
        "kind": pa.Column(str, pa.Check.isin(WEBFIRE_LIMIT_KINDS)),
        "limit": pa.Column(str, nullable=True),
        "unit_name": pa.Column(str, nullable=True),
        "start": pa.Column("datetime64[ns]", nullable=True),
        "end": pa.Column("datetime64[ns]", nullable=True),
        "lat": pa.Column(float, nullable=True),
        "lon": pa.Column(float, nullable=True),
        "ppm": pa.Column(float, nullable=True),
    },
    strict=False,
    coerce=True,
)

webfire_wells = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "document_id": pa.Column(str),
        "record_id": pa.Column(str),
        "name": pa.Column(str, nullable=True),
        "installed": pa.Column("datetime64[ns]", nullable=True),
        "location": pa.Column(str, nullable=True),
        "lat": pa.Column(float, nullable=True),
        "lon": pa.Column(float, nullable=True),
    },
    strict=False,
    coerce=True,
)

# EPA GHGRP subpart HH detail (ADR 0031): one Envirofacts table, every column EPA publishes kept
# as text beside these keys. A year may appear more than once; the measures step counts that.
ghgrp_detail_table = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "facility_id": pa.Column(str),
        "reporting_year": pa.Column(int, pa.Check.in_range(2010, 2100)),
        "url": pa.Column(str),
    },
    strict=False,
    coerce=True,
)

# CARB's emission inventory and the Bay Area Air District's toxic inventory (ADR 0033). Only
# figures and the record's own description are kept: no risk or prioritisation column is read.
carb_records = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "county": pa.Column(str),
        "air_basin": pa.Column(str),
        "district": pa.Column(str),
        "facility_id": pa.Column(str),
        "name": pa.Column(str),
        "street": pa.Column(str, nullable=True),
        "city": pa.Column(str, nullable=True),
        "zip": pa.Column(str, nullable=True),
        "sic": pa.Column(str, nullable=True),
        "district_name": pa.Column(str, nullable=True),
        "confirmed": pa.Column(bool),
        "year": pa.Column(int, pa.Check.in_range(1987, 2100)),
        "url": pa.Column(str),
    },
    strict=True,
    coerce=True,
    unique=["site_id"],
)

carb_criteria = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "district": pa.Column(str),
        "facility_id": pa.Column(str),
        "pollutant_id": pa.Column(str),
        "pollutant": pa.Column(str),
        "figure_as_written": pa.Column(str),
        "tons_yr": pa.Column(float, nullable=True),
        "year": pa.Column(int, pa.Check.in_range(1987, 2100)),
    },
    strict=True,
    coerce=True,
)

carb_toxics = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "district": pa.Column(str),
        "facility_id": pa.Column(str),
        "cas": pa.Column(str),
        "pollutant": pa.Column(str),
        "figure_as_written": pa.Column(str),
        "lb_yr": pa.Column(float, nullable=True),
        "year": pa.Column(int, pa.Check.in_range(1996, 2100)),
    },
    strict=True,
    coerce=True,
)

# EPA's National Emissions Inventory (ADR 0050): the records matched to landfills, and every
# figure the facility-level file holds for them, as EPA wrote it, beside a typed figure.
nei_records = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "eis_facility_id": pa.Column(str),
        "program_system": pa.Column(str),
        "agency_facility_id": pa.Column(str),
        "site_name": pa.Column(str),
        "address": pa.Column(str, nullable=True),
        "city": pa.Column(str, nullable=True),
        "confirmed": pa.Column(bool),
        "year": pa.Column(int, pa.Check.in_range(2008, 2100)),
    },
    strict=True,
    coerce=True,
)

nei_figures = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "eis_facility_id": pa.Column(str),
        "pollutant_code": pa.Column(str),
        "pollutant": pa.Column(str),
        "pollutant_type": pa.Column(str),
        "figure_as_written": pa.Column(str),
        "value": pa.Column(float, nullable=True),
        "uom": pa.Column(str),
        "data_sets": pa.Column(str),
        "agency_only": pa.Column(bool),
        "year": pa.Column(int, pa.Check.in_range(2008, 2100)),
    },
    strict=True,
    coerce=True,
)

district_toxics = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "facility_id": pa.Column(str),
        "plant_name": pa.Column(str),
        "address": pa.Column(str),
        "city": pa.Column(str),
        "pollutant_code": pa.Column(str),
        "pollutant": pa.Column(str),
        "lb_yr": pa.Column(float, nullable=True),
        "year": pa.Column(int, pa.Check.in_range(2000, 2100)),
    },
    strict=True,
    coerce=True,
)

site_estimates = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "period": pa.Column(str),
        "run_id": pa.Column(str),
        "n_usable_overpasses": pa.Column(int, _nonneg),
        "n_detections": pa.Column(int, _nonneg),
        "f_med": pa.Column(float, _frac, nullable=True),
        "f_lo": pa.Column(float, _frac, nullable=True),
        "f_hi": pa.Column(float, _frac, nullable=True),
        "E_t_yr_med": pa.Column(float, _nonneg, nullable=True),
        "E_t_yr_lo": pa.Column(float, _nonneg, nullable=True),
        "E_t_yr_hi": pa.Column(float, _nonneg, nullable=True),
        "status": pa.Column(str, pa.Check.isin(ESTIMATE_STATUS)),
    },
    unique=["site_id", "period", "run_id"],
    strict=False,
    coerce=True,
)

# The Bay Area Air District's table of the notices it has issued (ADR 0032), for the notices
# under a site number matched to a landfill. ``section`` is the rule section as the district
# writes it (``8-34-301.1``); ``landfill_gas_rule`` marks Regulation 8, Rule 34.
NOTICE_STATUSES = ["Pending", "Resolved", "Cancelled", "No Further Action"]

district_notices = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "confirmed": pa.Column(bool),
        "notice_number": pa.Column(str, pa.Check.str_length(min_value=1), unique=True),
        "issued": pa.Column("datetime64[ns]"),
        "name": pa.Column(str),
        "city": pa.Column(str, nullable=True),
        "county": pa.Column(str, nullable=True),
        "address": pa.Column(str, nullable=True),
        "district_facility": pa.Column(str, nullable=True),
        "district_site": pa.Column(str),
        "status": pa.Column(str, pa.Check.isin(NOTICE_STATUSES)),
        "status_date": pa.Column("datetime64[ns]", nullable=True),
        "section": pa.Column(str, nullable=True),
        "regulation": pa.Column(str, nullable=True),
        "rule": pa.Column(str, nullable=True),
        "landfill_gas_rule": pa.Column(bool),
    },
    strict=False,
    coerce=True,
)

# Dated Clean Air Act records from EPA's ECHO service (ICIS-Air), for the air programme ids
# matched to a landfill (ADR 0032): inspections or evaluations, and enforcement actions.
# ``agency`` is who recorded it: the local air district, the state, or EPA. ``shared`` marks a
# record id that also covers, or sits at the address of, a neighbouring plant. No compliance
# status, penalty or pass/fail field is kept.
ECHO_EVENTS = ["evaluation", "informal-action", "formal-action"]
ECHO_AGENCIES = ["local", "state", "epa"]

echo_events = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "confirmed": pa.Column(bool),
        "shared": pa.Column(bool),
        "registry_id": pa.Column(str),
        "air_id": pa.Column(str),
        "activity_id": pa.Column(str),
        "event": pa.Column(str, pa.Check.isin(ECHO_EVENTS)),
        "date": pa.Column("datetime64[ns]", nullable=True),
        "agency": pa.Column(str, pa.Check.isin(ECHO_AGENCIES)),
        "regulator": pa.Column(str, nullable=True),
        "kind": pa.Column(str, nullable=True),
        "on_site": pa.Column(bool),
        "purpose": pa.Column(str, nullable=True),
        "programs": pa.Column(str, nullable=True),
    },
    unique=["air_id", "event", "activity_id"],
    strict=False,
    coerce=True,
)

# CARB's satellite methane programme (CalSMP), one row per plume event in its public file (ADR
# 0034), placed against the registry outlines. The provider's rate, wind and plume names are
# never kept (ADR 0017), and ``strict`` refuses any column not listed here. The five flags are
# the kinds of answer CARB's note gives (an event can carry more than one). ``site_id`` is the
# nearest landfill, kept even when the event is not assigned to it.
CALSMP_STATUSES = ["Operator Notified - Resolved", "Operator Notified - Open"]
ATTRIBUTION_LABELS = ["inside", "buffer", "ambiguous", "nearby", "none"]

calsmp_events = pa.DataFrameSchema(
    {
        "observed_local": pa.Column("datetime64[ns]"),
        "event_id": pa.Column(int, unique=True),
        "status": pa.Column(str, pa.Check.isin(CALSMP_STATUSES)),
        "notes": pa.Column(str),
        "location": pa.Column(str, nullable=True),
        "operator": pa.Column(str, nullable=True),
        "sector": pa.Column(str, nullable=True),
        "facility_type": pa.Column(str, nullable=True),
        "source_id": pa.Column(str, nullable=True),
        "lon": pa.Column(float, pa.Check.in_range(-125, -113)),
        "lat": pa.Column(float, pa.Check.in_range(32, 43)),
        "observed_utc": pa.Column("datetime64[ns]", nullable=True),
        "no_answer": pa.Column(bool),
        "repair": pa.Column(bool),
        "no_exceedance": pa.Column(bool),
        "temporary": pa.Column(bool),
        "allowable": pa.Column(bool),
        "site_id": pa.Column(str, nullable=True),
        "attribution": pa.Column(str, pa.Check.isin(ATTRIBUTION_LABELS)),
        "distance_m": pa.Column(float, nullable=True),
    },
    strict=True,
    coerce=True,
)

# Water-monitoring records from the State Water Board's open files (ADR 0052). A record is a
# GeoTracker land disposal site matched to a landfill; a point is a well or sampling point
# listed under it; a PFAS test says a substance was tested for at a point on a day. No table
# holds a test's result, its unit or a reporting limit: those columns are never requested.
geotracker_records = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str, unique=True),
        "global_id": pa.Column(str, pa.Check.str_matches(r"^[A-Z0-9]{6,20}$"), unique=True),
        "name": pa.Column(str, nullable=True),
        "street": pa.Column(str, nullable=True),
        "city": pa.Column(str, nullable=True),
        "county": pa.Column(str, nullable=True),
        "status": pa.Column(str, nullable=True),
        "status_date": pa.Column(str, nullable=True),
        "lead_agency": pa.Column(str, nullable=True),
        "confirmed": pa.Column(bool),
        "as_matched": pa.Column(bool),
    },
    strict=True,
    coerce=True,
)

geotracker_points = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "global_id": pa.Column(str),
        "point_id": pa.Column(str, unique=True),
        "dataset": pa.Column(str, nullable=True),
        "data_source": pa.Column(str, nullable=True),
        "category": pa.Column(str, nullable=True),
    },
    strict=True,
    coerce=True,
)

geotracker_pfas_tests = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "global_id": pa.Column(str),
        "point_id": pa.Column(str),
        "point_kind": pa.Column(str, nullable=True),
        "sample_date": pa.Column("datetime64[ns]"),
        "substance_code": pa.Column(str),
        "substance": pa.Column(str, nullable=True),
    },
    strict=True,
    coerce=True,
    unique=["point_id", "sample_date", "substance_code"],
)

# CalRecycle SWIS (ADR 0051). One row per landfill asked for: what SWIS lists under its SWIS
# number, with SWIS's internal site id when the number names exactly one site.
swis_sites = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str, unique=True),
        "swis_number": pa.Column(str, pa.Check.str_matches(r"^\d{2}-[A-Z]{2}-\d{4}$")),
        "listed": pa.Column(int, pa.Check.ge(0)),
        "swis_site_id": pa.Column("Int64", nullable=True),
        "swis_name": pa.Column(str, nullable=True),
        "swis_number_listed": pa.Column(str, nullable=True),
        "site_status": pa.Column(str, nullable=True),
        "activities": pa.Column(str, nullable=True),
        "landfill_activities": pa.Column(int, pa.Check.ge(0)),
    },
    strict=True,
    coerce=True,
)

# One row per inspection read at a landfill: its landfill activity's published inspections in
# the years counted (ADR 0051). The
# inspector's name is never kept, and ``strict`` refuses any column not listed here.
# ``not_met`` and ``concern`` are SWIS's two yes-or-no columns: the inspector noted a state
# standard as not met, or an area of concern.
swis_inspections = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "swis_number": pa.Column(str),
        "swis_site_id": pa.Column(int),
        "inspection_id": pa.Column(int, unique=True),
        "date": pa.Column("datetime64[ns]", nullable=True),
        "received": pa.Column("datetime64[ns]", nullable=True),
        "activity": pa.Column(str),
        "landfill": pa.Column(bool),
        "inspected_by": pa.Column(str, nullable=True),
        "inspection_type": pa.Column(str, nullable=True),
        "status": pa.Column(str, nullable=True),
        "not_met": pa.Column(bool),
        "concern": pa.Column(bool),
        "items_read": pa.Column(bool),
    },
    strict=True,
    coerce=True,
)

# One row per item an inspector noted at an inspection whose items were read: the kind
# (``not-met`` or ``concern``), the section of the regulations and its title. The item's free
# text is never kept.
swis_inspection_items = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "inspection_id": pa.Column(int),
        "item_id": pa.Column(int),
        "kind": pa.Column(str, pa.Check.isin(["not-met", "concern"])),
        "regulation": pa.Column(str, nullable=True),
        "title": pa.Column(str, nullable=True),
        "gas_related": pa.Column(bool),
    },
    unique=["kind", "item_id"],
    strict=True,
    coerce=True,
)

# Published flights that measured a landfill's whole methane emission (ADR 0058): one row per
# flight a publication lists. `usable` is false where the report says the figure is not for
# quantitative use; `repeat_of` names the publication whose row of the same flight is kept.
whole_site_flights = pa.DataFrameSchema(
    {
        "publication": pa.Column(str),
        "landfill": pa.Column(str, pa.Check.str_length(min_value=1)),
        "site_id": pa.Column(str, nullable=True),
        "flight_date": pa.Column(str, pa.Check.str_matches(r"^20\d{2}-\d{2}-\d{2}$")),
        "ch4_kg_hr": pa.Column(float, pa.Check.in_range(-1_000, 50_000), nullable=True),
        "uncertainty_kg_hr": pa.Column(float, pa.Check.ge(0), nullable=True),
        "usable": pa.Column(bool),
        "note": pa.Column(str, nullable=True),
        "in_text": pa.Column(bool),
        "lat": pa.Column(float, nullable=True),
        "lon": pa.Column(float, nullable=True),
        "repeat_of": pa.Column(str, nullable=True),
        "table_ref": pa.Column(str),
        "url": pa.Column(str),
        "confirmed": pa.Column(bool),
        "pull_id": pa.Column(str),
    },
    checks=pa.Check(
        lambda df: ~df["usable"] | (df["ch4_kg_hr"].notna() & df["uncertainty_kg_hr"].notna()),
        error="a usable flight needs a rate and an uncertainty",
    ),
    strict=True,
    coerce=True,
)

# UNEP's plume list near the registry's landfills (ADR 0059): one row per plume from a satellite
# with a fine enough pixel. ``origin_lon`` and ``origin_lat`` are UNEP's point for the source,
# not where that day's plume started. ``platform`` is a short satellite name, never a key of
# ``config/instruments.yaml``. The rate stays in this table and is never published.
unep_plumes = pa.DataFrameSchema(
    {
        "plume_id": pa.Column(str, unique=True),
        "source_id": pa.Column(str, nullable=True),
        "acquired_utc": pa.Column("datetime64[ns, UTC]"),
        "origin_lat": pa.Column(float, pa.Check.in_range(-90, 90)),
        "origin_lon": pa.Column(float, pa.Check.in_range(-180, 180)),
        "sector": pa.Column(str, nullable=True),
        "detected_by": pa.Column(str),
        "scene": pa.Column(str, nullable=True),
        "rate_kg_hr": pa.Column(float, pa.Check.ge(0), nullable=True),
        "rate_sigma_kg_hr": pa.Column(float, pa.Check.ge(0), nullable=True),
        "last_update": pa.Column(str, nullable=True),
        "platform": pa.Column(str),
        "site_id": pa.Column(str, nullable=True),
        "attribution": pa.Column(
            str, pa.Check.isin(["inside", "buffer", "ambiguous", "nearby", "none"])
        ),
        "distance_m": pa.Column(float, nullable=True),
    },
    strict=True,
    coerce=True,
)

# The published table of landfill plume flights (ADR 0066), for the landfills of the registry. A
# rate is missing where none of the plumes it rests on has one. Never a pass or a detection.
_published_rate = {
    "rate_kg_hr": pa.Column(float, pa.Check.ge(0), nullable=True),
    "uncertainty_kg_hr": pa.Column(float, pa.Check.ge(0), nullable=True),
}
published_flight_landfills = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str, unique=True),
        "facility_id": pa.Column(int, unique=True),
        "days_flown": pa.Column(int, pa.Check.ge(1)),
        "days_with_plume": pa.Column(int, pa.Check.ge(0)),
        **_published_rate,
    },
    strict=True,
    coerce=True,
)
published_flight_days = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "day": pa.Column(str, pa.Check.str_matches(r"^20\d{2}-\d{2}-\d{2}$")),
        **_published_rate,
    },
    unique=["site_id", "day"],
    strict=True,
    coerce=True,
)
published_flight_plumes = pa.DataFrameSchema(
    {
        "site_id": pa.Column(str),
        "plume_id": pa.Column(str),
        "day": pa.Column(str, pa.Check.str_matches(r"^20\d{2}-\d{2}-\d{2}$")),
        "origin_lat": pa.Column(float, pa.Check.in_range(-90, 90)),
        "origin_lon": pa.Column(float, pa.Check.in_range(-180, 180)),
        **_published_rate,
    },
    strict=True,
    coerce=True,
)
