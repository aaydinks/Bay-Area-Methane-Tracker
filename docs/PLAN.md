# Bay Area Landfill Methane Watch: Coding Plan

Companion to *Bay Area Landfill Methane Watch: Project Plan* (Oct 3, 2026). That document says **what** to build and **why**. This one says **how**: repo layout, data schemas, module specs, the statistical model in implementable form, the validation suite as code, and a week-by-week build order tied to the project plan's gates.

Budget: about 100–120 hours over 12 weeks at 8–10 hours a week. Every choice below is sized to that budget. The project has one Python package, flat files, one Makefile, and a static dashboard. There are no services, databases to run, or orchestration frameworks.

**Amended November 2026 (PR 68).** The project now covers two regions and more than the methane estimate. §16 says what changed and in what order it is built; where §16 and an earlier section disagree, §16 wins. The decisions are in ADRs 0018 to 0021.

---

## 0. Ground rules that shape the code

1. **Never read a non-detection as zero.** The model needs every overpass, including those where nothing was seen. The `overpasses` table therefore matters as much as the `plumes` table (see §4.2 and the week-1 spike in §11).
2. **Every published number carries an interval.** No function in `report/` accepts a point estimate without bounds.
3. **"Insufficient data" and "inconclusive" are first-class outputs**, not errors. The rules are in config, not ad hoc.
4. **Gates are tests.** Each phase gate from the project plan is a `mw validate …` command that exits non-zero on failure and writes a report to `reports/validation/`.
5. **Provenance on every pull.** Each raw download writes a manifest row (source, endpoint, params, time, record count, sha256, code version).
6. **Disputed constants live in config, never in code.** This covers GWP factors, $/t, POD curves, buffers, and floors. Each one has a `source` and a `confirmed: bool` field.
7. **Wording guardrails are enforced in code.** Report templates say "screening indication" and "retrospective tracker", and a test fails if generated text contains "saved", "real-time", "violation" or "non-compliant" (§9.4).

---

## 1. Tech stack

| Concern | Choice | Why |
|---|---|---|
| Language / env | Python 3.12, `uv` with a lockfile | Fast, reproducible installs |
| Tables | pandas + **GeoParquet** files, queried with **DuckDB** (in-process) | No server; SQL over Parquet when convenient |
| Schema checks | `pandera` | Catches bad joins and units at write time |
| Geo | geopandas, shapely, pyproj | Polygons, buffers, distances (in EPSG:32610, UTM 10N) |
| Rasters | rasterio, rioxarray, xarray | Sentinel-2 bands, EMIT enhancement maps |
| Catalog search | `pystac-client`, `earthaccess` | Sentinel-2 STAC, NASA EMIT via CMR |
| HTTP | `httpx` + `tenacity` (retry/backoff) + an on-disk cache | Polite API pulls, resumable |
| Wind | `herbie` (HRRR) and/or `cdsapi` (ERA5) | Behind one interface; decided in week 3 |
| Model | **PyMC** + ArviZ (nutpie sampler if installed) | Hierarchical Bayes; grid-marginalized likelihood |
| CLI | `typer` | `mw <group> <command>` |
| Config | YAML + `pydantic` models | Typed, validated config with citations |
| Tests / lint | pytest, hypothesis (a few property tests), ruff, pre-commit | |
| Dashboard | Jinja2 templates + Vega-Lite (via altair) → static HTML on GitHub Pages | No backend; per-site pages |
| Write-up | Quarto or plain Markdown → PDF | Technical note + 2-page briefing |
| Pipeline | `Makefile` targets that call the CLI; one end-to-end notebook that calls the same functions | Re-runnable without a workflow engine |

---

## 2. Repository layout

```
methane-watch/
├── README.md                  # purpose, non-commercial use, data terms, how to rerun
├── LICENSE                    # code license (MIT or Apache-2.0); data terms are separate
├── DATA_TERMS.md              # Carbon Mapper non-commercial terms, EMIT/ESA/EPA terms, credit lines
├── pyproject.toml / uv.lock
├── Makefile
├── .env.example               # CARBON_MAPPER_API_KEY=, CDSE_USER=, ... (real .env is git-ignored)
├── config/
│   ├── project.yaml           # paths, CRS, buffers, windows, thresholds
│   ├── instruments.yaml       # POD curves, measurement error, provenance per instrument
│   ├── impact.yaml            # GWP20, GWP100, $/t, radius for population context
│   └── model.yaml             # priors, grid, sampler settings, "insufficient data" rules
├── data/                      # git-ignored except data/registry/
│   ├── registry/              # sites.geojson, repairs.csv, operator_crosswalk.csv (hand-curated, committed)
│   ├── raw/<source>/<pull_id>/  # immutable downloads + manifest.json
│   ├── interim/               # normalized Parquet
│   └── processed/             # model inputs/outputs
├── src/methanewatch/
│   ├── config.py              # pydantic models, loader
│   ├── provenance.py          # pull manifests, hashing, run manifests
│   ├── schemas.py             # pandera schemas for every table in §4
│   ├── sites/                 # registry build, polygon QA, OSM/LMOP screening polygons
│   ├── ingest/
│   │   ├── carbonmapper.py
│   │   ├── emit.py
│   │   ├── ghgrp.py
│   │   └── airdistrict.py     # parses hand-entered repair/enforcement records
│   ├── coverage/              # builds the overpasses table (the denominator)
│   ├── attribution.py         # plume → site assignment, ambiguity flags
│   ├── sentinel2/
│   │   ├── search.py          # scene search, cloud filter
│   │   ├── retrieval.py       # MBMP fractional absorption → ΔXCH4
│   │   ├── masks.py           # low-reflectance, shadow, water masks
│   │   └── detect.py          # plume segmentation, origin finding
│   ├── wind/                  # WindProvider protocol + HRRR/ERA5 implementations
│   ├── quantify.py            # IME, U_eff, rate + Monte Carlo uncertainty
│   ├── model/
│   │   ├── pod.py             # detection-probability curves
│   │   ├── grid.py            # log-rate quadrature grid and helpers
│   │   ├── persistence.py     # PyMC hierarchical model (§6)
│   │   ├── simulate.py        # synthetic sites/overpasses with known truth
│   │   └── summarize.py       # posteriors → site_estimates table
│   ├── repair/
│   │   ├── model.py           # before/after with control sites (§7)
│   │   └── placebo.py
│   ├── validate/              # the five tests (§8) + gate checks
│   ├── impact.py              # CH4 avoided, CO2e, $, population context (§9)
│   ├── report/                # dashboard builder, templates, wording lint
│   └── cli.py                 # typer app: `mw ...`
├── notebooks/
│   ├── 00_end_to_end.ipynb    # reruns everything via package functions
│   └── scratch/               # exploration; not part of the pipeline
├── tests/                     # unit + small integration tests (fast; run in CI)
├── reports/
│   ├── validation/            # gate reports (Markdown + figures), committed
│   └── site/                  # built dashboard (published via GitHub Pages)
└── docs/
    ├── decisions/             # short ADRs: 0001-storage, 0002-wind-product, 0003-pod-curves, ...
    ├── technical-note/
    └── briefing/
```

**Data in git:** only `data/registry/` (hand-curated, small) and derived summary tables that the data terms allow. **Do not commit raw Carbon Mapper data.** Check whether the terms allow redistributing derived tables before publishing them (record the answer in `DATA_TERMS.md`).

---

## 3. Configuration

`config/instruments.yaml` (illustrative shape; **values are placeholders until sourced**):

```yaml
instruments:
  sentinel2:
    pod:                       # probit in log-rate: POD(q) = Φ((ln q − ln q50) / w)
      q50_kg_hr: null          # fit from the ML study's curve; plan cites ~90% POD at 2,200–2,500 kg/hr
      w: null
      source: "<ML detection study, see project plan Validation section>"
      confirmed: false
    meas_sigma_log: 0.4        # log-scale rate error; controlled release: 75% within ±50%
  tanager1:   { pod: {q50_kg_hr: null, w: null, source: null, confirmed: false}, meas_sigma_log: null }
  emit:       { pod: {...}, meas_sigma_log: null }
  aircraft:   { pod: {...}, meas_sigma_log: null }   # AVIRIS-NG / GAO
```

Rules:
- The persistence model refuses to run on real data while any POD entry it uses has `confirmed: false`, unless `--allow-unconfirmed` is passed. That flag stamps every output "PROVISIONAL".
- Every config value used in a published number is echoed into the run manifest.

`config/impact.yaml`:

```yaml
gwp20: {value: 84, source: "<link in project plan>", confirmed: false}
gwp100: {value: 25, source: "derived: 427,000 t CO2e / 17,000 t CH4 (two outlets)", confirmed: false,
         note: "25 matches the IPCC AR4 value; check which AR the CARB rule uses"}
usd_per_t_co2e: {value: 80, source: "derived: $34M/yr / 427,000 t CO2e", confirmed: false}
population_radius_km: [1, 3, 5]
```

`config/project.yaml` holds the attribution buffer (start at 500 m), search radius (5 km), repair windows, and the "insufficient data" thresholds (§6.6).

---

## 4. Data model

Every table has a pandera schema in `schemas.py` and is written as Parquet (GeoParquet when it has geometry). Times are UTC `timestamp[us, tz=UTC]`. Rates are kg/hr. Annual totals are t/yr.

### 4.1 `sites` (from `data/registry/sites.geojson`)

| column | type | notes |
|---|---|---|
| site_id | str | slug, e.g. `newby-island` |
| name, city, county, operator | str | |
| tier | enum | `pilot` (5) / `screen` (every other listed landfill in the two regions; see §16.2) |
| region | enum | `bay-area` / `north-valley` (§16.1) |
| air_district | str? | from an overlay of CARB's district outlines; unconfirmed until checked |
| swis_number | str? | CalRecycle's site number |
| status | enum | `active` / `closed` / `mixed` |
| district_facility_id | str? | from permits (was `baaqmd_facility_id`) |
| ghgrp_facility_id | str? | via `operator_crosswalk.csv` |
| geometry | MultiPolygon | full permitted footprint |
| working_face_geom, closed_geom | MultiPolygon? | pilot sites only |
| polygon_source | str | `manual-imagery`, `permit-map`, `osm`, `buffer` |
| neighbors | list[str] | known co-located sources (compost, WWTP, energy plant) |
| notes | str | |

### 4.2 `overpasses`: the denominator

One row per (site, instrument, observation day), not per scene. Same-day repeat passes from one instrument collapse to one row so that repeat passes are not counted as independent evidence.

| column | type | notes |
|---|---|---|
| overpass_id | str | `{site}:{instrument}:{date}` |
| site_id, instrument | str | |
| acquired_utc | timestamp | first acquisition that day |
| scene_ids | list[str] | |
| coverage_frac | float | fraction of site polygon inside the footprint |
| valid_frac | float | fraction cloud-free / unmasked. Sentinel-2: Sen2Cor's clear share over the central 5.08 km around the site (ADR 0014), else the tile figure. EMIT: the clear share of the landfill's outline once its windows are read (ADR 0062), until then the scene figure |
| valid_frac_tile | float | Sentinel-2 only: the tile-level figure (`1 − eo:cloud_cover/100`), kept for comparison |
| valid_frac_source | enum | `site-sen2cor`, `tile` (Sentinel-2 pass with no Sen2Cor share), `site-emit` (EMIT, clear share over the landfill), `scene` (other instruments, and EMIT until then) |
| valid_frac_scene | float | EMIT only, once its windows are read: the scene figure, kept for comparison |
| usable | bool | `coverage_frac ≥ 0.8 and valid_frac ≥ 0.7` (config) |
| coverage_source | enum | `stac-footprint`, `cmr-granule`, `s2-scene`, `inferred` |

### 4.3 `plumes`

| column | type | notes |
|---|---|---|
| plume_id | str | source ID, never re-minted |
| source | enum | `carbonmapper`, `emit-v2`, `s2-local` |
| instrument | str | |
| acquired_utc | timestamp | |
| origin_lon, origin_lat | float | |
| plume_geom | Polygon? | |
| q_kg_hr, q_sigma_kg_hr | float | as reported |
| wind_speed_ms, wind_source | float, str | as reported |
| data_version | str | e.g. EMIT v2 only; v1 is decommissioned |
| site_id | str? | after attribution |
| attribution | enum | `inside`, `buffer`, `ambiguous`, `nearby`, `none` |
| distance_m | float | origin to polygon edge (0 if inside); published only for a plume tied to a site |
| pull_id | str | → provenance |

### 4.4 `detections` (model input, built by joining 4.2 + 4.3)

`overpass_id, site_id, instrument, detected: bool, q_obs_kg_hr?, q_sigma_log?, n_plumes, n_scenes, n_unrated`. A pass with any attributed plume is a detection; when none of its plumes has a published rate, the rate is missing (ADR 0064). Several attributed plumes in one scene are summed (separate sources seen at once), and a flag is set for them. Aircraft fly several lines over a site in one day and see the same sources each time, so the per-scene totals of one day are averaged, not summed.

### 4.5 `s2_retrievals`

`scene_id, ref_scene_id, site_id, date, valid_frac, masked_frac, detected, ime_kg, plume_len_m, u10_ms, ueff_ms, q_kg_hr, q_lo, q_hi, flags[]`. Enhancement rasters go to `data/interim/s2/<site>/<date>.tif`.

### 4.6 `wind`

`site_id, time_utc, u10, v10, speed, product, product_version`.

### 4.7 `repairs` (hand-entered: `data/registry/repairs.csv`)

`repair_id, site_id, date_start, date_end, kind (well-field|cover|leak-repair|other), description, source_doc, source_page, date_confidence (exact|week|month), entered_on`. **No row without a source document.**

### 4.8 `operator_reports`

`site_id, year, source (GHGRP|CARB-MRR), reported_ch4_t, method_note, facility_id, url, pull_id`.

### 4.9 `site_estimates` (model output)

`site_id, period, run_id, n_overpasses{by instrument}, n_detections, f_med/f_lo/f_hi, qbar_med/lo/hi, E_t_yr_med/lo/hi, status (estimate|insufficient_data|provisional), rhat_max, ess_bulk_min, divergences`.

### 4.10 `provenance` (`data/raw/**/manifest.json` → `provenance.parquet`)

`pull_id, source, endpoint, params_json, started_at, finished_at, n_records, sha256, file_paths, git_sha`.

### 4.11 `site_metrics` and its catalogue (§16.3, ADR 0019)

`site_id, metric_id, period, source, value, value_text, unit, kind (reported|observed|context), confirmed, source_id, url, pull_id`. One row per site, measure, period and source. Each ingest step writes its own file under `data/interim/site_metrics/`.

- **The catalogue is `config/metrics.yaml`:** `metric_id → label, unit, kind, source, caveat`. It is published with each copy as `metric_catalogue`. A row whose measure is not in the catalogue, or whose unit, kind or source differs from it, stops `mw publish build`.
- **Figures stay in the unit the source publishes.** EPA's gases are in t CO2e and are not converted.
- **A missing row means not reported, never zero.**

---

## 5. Module specs by build phase

### Phase 1: Site registry (`sites/`)

- **Pilot (5):** Newby Island, Acme Fill, Sonoma Central, Shoreline, Potrero Hills. Draw polygons by hand (QGIS or geojson.io) over recent imagery, cross-checked against permit maps. Tag the working face and closed cells.
- **Screen (~38):** get the list from the Air District (Rule 8-34 landfills). Use EPA LMOP coordinates where they help. Pull `landuse=landfill` polygons from OpenStreetMap, and fall back to a 750 m buffer around the point (`polygon_source=buffer`).
- `mw sites build` validates the result. It checks that polygons are valid, that each falls in the 9 Bay Area counties, and that polygons don't overlap. It then writes `interim/sites.parquet` and a QA map (`reports/validation/sites_map.html`).
- Record known neighbors, which matters most at Newby Island (compost facility, energy facility, wastewater plant).
- *Amended November 2026:* the screening tier was never loaded from an Air District list. It is now built from CalRecycle's list for both regions, with outlines from CalRecycle's boundary layer where one exists, and the region check replaces the nine-county check (§16.1, §16.2).

### Phase 2: Ingest and the overpass table

**2a. Carbon Mapper (`ingest/carbonmapper.py`)**
- Read the Carbon Mapper product guide and API docs. **Do not guess endpoints.** Record in `docs/decisions/0001-carbonmapper-api.md`:
  1. how to query plumes by bbox and date,
  2. the fields for rate and uncertainty,
  3. whether scene or acquisition footprints are exposed, which decides the denominator,
  4. rate limits and terms.
- Pull every plume within 5 km of each site polygon. The raw JSON goes to `raw/carbonmapper/<pull_id>/` with a manifest. Normalize to the `plumes` schema.
- The pull is idempotent and incremental (`--since` the last pull). This lets it re-run monthly as the 30-day lag clears.

**2b. EMIT v2 (`ingest/emit.py`)**
- Use `earthaccess` (Earthdata login via `~/.netrc`). Find the v2 CH4 plume-complex and enhancement collection short names in CMR and record them. **Reject any v1 granule.**
- Granule footprints give EMIT's overpass coverage directly. That makes EMIT the most reliable denominator, even though EMIT plumes are manually reviewed before release.

**2c. Coverage (`coverage/`)**: builds `overpasses`:
- EMIT: CMR granule polygons ∩ site polygons, with NASA's per-pixel cloud mask over the outline once `mw ingest emit-clear` has read it (ADR 0062).
- Carbon Mapper instruments (Tanager-1, aircraft): from footprints if the API or STAC exposes them. **If not, use the fallback ladder:**
  1. Ask Carbon Mapper for acquisition lists. This is outreach step 5 in the project plan.
  2. Use Tanager/aircraft detections for the rate distribution only (μ, σ). Estimate f from instruments with known coverage (EMIT, Sentinel-2).
  3. As a last resort, infer coverage from plumes at *other* sites on the same scene/day (`coverage_source=inferred`). Flag the result and run a sensitivity check.
- Sentinel-2: every scene from search is an overpass. `valid_frac` is Sen2Cor's clear share over the site (`mw s2 site-clear`, run by `mw refresh`; ADR 0014). The cloud model is not used: it failed its check on recent passes.
- A plume never creates a pass. `coverage build` lists every plume on a landfill that no pass counts, with the reason, so a scene list that was not read shows up (§18.5).

**2d. Attribution (`attribution.py`)**
- `inside`: origin within polygon. `buffer`: within polygon + 500 m and no other registry/neighbor polygon is closer. `ambiguous`: within the buffer of two candidates, or a known neighbor is closer. `nearby`: within 5 km but outside the buffer.
- Only `inside` and `buffer` feed the model. `ambiguous` plumes are listed on the dashboard, never assigned to a site.
- A plume on or beside a site that its source tags with a sector other than waste is also `ambiguous` (ADR 0022). A plume with no tag follows the distance rule alone.

**2e. Operator reports (`ingest/ghgrp.py`)**: EPA GHGRP subpart HH (landfills), via the FLIGHT export or the Envirofacts API. The project plan notes the exact steps are unverified, so confirm them in week 8. Map facilities to sites through `operator_crosswalk.csv`.

**2f. Air District records (`ingest/airdistrict.py`)**: there is no scraping here. Repair dates and enforcement events are entered by hand into `repairs.csv` from the order, lawsuit, fine notice, monitoring reports, and any operator logs. A loader validates them.

**Gate 1 (`mw validate gate1`)**: writes a plume table for all 5 pilot sites with counts per instrument per year, plus overpass counts per instrument per year. It **fails** if any pilot site has zero rows in `overpasses` for an instrument that has detections there, because that means the denominator is missing.

### Phase 3: Sentinel-2 retrieval (`sentinel2/`)

1. **Read the open MIT-licensed pipeline first.** The repo link is in the project plan. Note its inputs (L1C vs L2A), its reference-scene logic, and its unit conversions in `docs/decisions/0004-s2-pipeline.md`. Wrap or vendor only what you have read. Keep the license notice. (ADR 0004 was never written; ADR 0048 records the reading. Nothing was copied.)
2. **Search:** STAC search for scenes intersecting each pilot polygon. Use L1C top-of-atmosphere reflectance if the method requires it (Copernicus Data Space Ecosystem; free account).
3. **Multi-band multi-pass (MBMP):** compute the per-scene band ratio `R = (c·B12 − B11)/B11` with `c` fit by regression over the scene. Difference against a clean reference scene from the same relative orbit, then convert fractional absorption to ΔXCH4 using the method's lookup. The method publishes no lookup, only one point of its model per satellite; ADR 0048 draws a straight line through that point, marked unconfirmed, and Sentinel-2C scenes get no conversion.
4. **Masks (`masks.py`):** low-reflectance threshold on B12, shadow (cloud-shadow and terrain), water (NDWI), bright surfaces. Follow the low-reflectance artifact approach cited in the plan. Masked pixels are excluded from detection, and `masked_frac` is stored.
5. **Detection (`detect.py`):** threshold the enhancement at k·σ of the local background (start at k=2, configurable), take connected components above a minimum pixel count, and use the origin in the component nearest the upwind edge. A detection counts only if its origin is inside polygon + buffer.
6. **Policy:** an S2 detection never supports a site-specific claim by itself. It must coincide with a Carbon Mapper or EMIT plume (§0, risk table).

**Gate 2 (`mw validate gate2`):** reproduce one plume that Carbon Mapper also shows, from an S2 scene within ±1 day, with a rate whose interval overlaps Carbon Mapper's.
**Fallback:** Bay Area landfills may never produce a plume above S2's ~2 t/hr limit on a matching day. If so, reproduce the open pipeline's own published example plume (any site) to prove the retrieval works, and record that no Bay Area match exists. That is itself a finding.

**Built (ADR 0048).** `mw validate gate2` takes every Carbon Mapper plume attributed to a landfill through five questions and counts what remains after each: a scene within one UTC day; Sen2Cor's clear share over the landfill at least 0.7; a rate at or above 2,000 kg/hr; the plume test standing out from control maps at the plume's origin; the two rate intervals overlapping. PASS needs one plume at or above the limit with a yes to all five. Otherwise the fallback runs on the dated plume in the method's paper (Hassi Messaoud, 20 November 2019, 8.5 ± 5.7 t/hr), since the open pipeline's own example has no published rate. Exit 0 on PASS or a met fallback, 1 on FAIL, 2 when an input is missing. The report holds overall counts only.

**First run (2026-12-19 UTC): FALLBACK.** Of 648 plumes at 16 landfills, 339 had a scene within a day and 312 could be tested. 14 were at or above the limit with a clear scene; none was reproduced with a rate that agrees. The published plume was reproduced at 10.1 t/hr (90% interval 6.8 to 20.8). The finding: at landfills in both regions, Sentinel-2 does not show the plumes Carbon Mapper shows, and the plume grouping fires on most maps with or without one. Rates from this check are provisional until the method's radiative transfer table replaces the straight line.

### Phase 4: Wind and quantification (`wind/`, `quantify.py`)

- `WindProvider` protocol: `get(site_id, time_utc) -> (u10, v10, meta)`.
- **Week 3 decision (ADR 0002):** HRRR (3 km, hourly, archived on AWS, accessed via `herbie`) versus ERA5 (≈31 km, hourly). The Bay Area's sea breeze and terrain argue for HRRR, with ERA5 kept as a cross-check. Record the choice, the version, and the bias between the two at the pilot sites.
- **IME method:** `Q = U_eff · IME / L`, where IME is the integrated mass enhancement (kg) over plume pixels, `L = sqrt(plume area)`, and `U_eff = a·U10 + b` from the method's published calibration (cite it in the ADR).
- **Uncertainty:** Monte Carlo (n=1000) over U10 (±1.5 m/s or the product's error), the U_eff coefficients, and background noise in IME. Report the median and the 5th/95th percentiles.
- Unit test: a synthetic Gaussian plume with known Q on a grid, recovered within 10%.

### Phase 5: Persistence model (`model/`). See §6.

### Phase 6: Repair verification (`repair/`). See §7.

### Phase 7: Package (`report/`, notebook)

- `make all` rebuilds the pass table from raw caches with the network forbidden (`mw rebuild`, ADR 0046) and then repeats the named fits (ADR 0045). `notebooks/00_end_to_end.ipynb` calls the same functions and renders the key figures.
- The dashboard is described in §10.

---

## 6. Persistence model: implementable spec

The project plan calls its model structure a proposal to be tested on simulated data first. This section is the concrete version of that proposal. The synthetic test (§8.1) decides whether it holds.

### 6.1 Quantities

- `q_min`: the emission floor (config). Define `f_s` as the fraction of observed hours with emissions ≥ `q_min`. Put `q_min` near the most sensitive instrument's ~10% POD point. Below that, the data say nothing and the prior would be doing the work.
- While emitting, `q ~ LogNormal(μ_s, σ_s)` truncated to `[q_min, q_max]`. The truncated density is `g_s(q)`.
- `Q̄_s = E[q | q ≥ q_min]`, computed on the grid (§6.3). The closed form `exp(μ+σ²/2) · Φ((μ+σ²−ln q_min)/σ) / Φ((μ−ln q_min)/σ)` (ignoring `q_max`) is a unit-test check.
- `E_s = f_s · Q̄_s · 8760 / 1000` in t/yr.
- **Interpretation, stated in every output:** E_s is the annualized emission from events above `q_min` during observable (daytime, clear-sky) conditions. It is not the site's total emissions. Diffuse emissions below the floor are invisible to these instruments.

### 6.2 Likelihood per usable overpass i at site s with instrument j

- Detection probability curve: `POD_j(q) = Φ((ln q − ln q50_j) / w_j)`, from config.
- Probability of a detection: `p_sj = f_s · ∫ POD_j(q) g_s(q) dq`
- **Non-detection:** `log(1 − p_sj)`
- **Detection with measured rate `q_obs` and log-scale error `τ_i`:**
  `log f_s + log ∫ POD_j(q) · g_s(q) · LogNormal(q_obs | ln q, τ_i) dq`
  Here `τ_i` is taken from the reported uncertainty when it exists, or from the instrument default in config. This is the "weighted by detectability" form, not a hard truncation.
- **Detection with no published rate:** `log p_sj`. This is the line above summed over every rate that could have been reported: the measurement factor integrates to 1, so it drops out (ADR 0064). It assumes that a missing rate says nothing about the plume's size.
- **Optional (v2):** make POD depend on wind, POD_j(q/u). Do it only if the synthetic tests show it matters.

### 6.3 Numerical integration on a log-rate grid (`model/grid.py`)

- K = 96 points uniform in `x = ln q` over `[ln q_min, ln q_max]` with `q_max` = 20,000 kg/hr, using trapezoid weights in x.
- **Integrate in log space so no Jacobian is needed.** Define `h_s(x)` as a Normal(μ_s, σ_s) density in x, truncated to the grid range and normalized on the grid so that Σ w_k h_s(x_k) = 1. Every integral `∫ … g_s(q) dq` becomes `Σ_k w_k · … · h_s(x_k)`. For example, `Q̄_s = Σ_k w_k e^{x_k} h_s(x_k)`.
- Precompute constants: `POD[j, k]` (instruments × grid) and the measurement kernel `M[i, k] = LogNormal(q_obs_i | x_k, τ_i)` for detections.
- `h_s(x_k)` is a PyTensor expression of (μ_s, σ_s). All integrals become matrix products followed by a log-sum-exp. This keeps the model fast enough to fit hundreds of synthetic datasets.

### 6.4 Hierarchy and priors (`model/persistence.py`)

Non-centered parameterization throughout:

```
logit f_s = α_f + τ_f · z_f[s]            α_f ~ N(-1, 1.5),   τ_f ~ HalfNormal(1)
μ_s       = α_μ + τ_μ · z_μ[s]            α_μ ~ N(ln 300, 1), τ_μ ~ HalfNormal(0.75)
σ_s       = σ  (shared to start)          σ   ~ HalfNormal(1)
z_f, z_μ ~ N(0, 1)
```

The numbers are starting points. Run a **prior predictive check** first. Implied annual totals should span plausible landfill magnitudes (from a few t/yr to tens of thousands of t/yr) without piling up at the extremes. Record the final priors in ADR 0005.

Sampler: 4 chains × 1000 draws after 1000 tuning steps, `target_accept=0.95` (0.9 until the first real-data fit diverged at it; summary 0047). Model code is compiled with exact arithmetic (fast math off, ADR 0043), so the same model, passes and seed give the same draws from a clean checkout as from a machine that has run the fit before; the run manifest records it. A fit **fails the diagnostics** if `r̂ > 1.01`, bulk ESS < 400, or there are any divergences. A failed fit is not reported.

### 6.5 Known modeling caveats (each gets a check)

| Caveat | Check |
|---|---|
| Daytime / clear-sky sampling bias | Report f as "observable-hours" fraction. Sensitivity run with a diurnal multiplier in simulation |
| Persistence → autocorrelated overpasses | Same-day collapse (§4.2). Simulation with Markov on/off emitters to measure interval under-coverage |
| Manual review: some real plumes never released | Sensitivity run with a release probability r_j ∈ {0.7, 0.85, 1.0} multiplying POD |
| POD curve uncertainty | Rerun with q50 × {0.5, 1, 2}. Report rank stability. Set the assumed curves beside Carbon Mapper's own per-scene figures and rerun under them (§8.7) |
| Neighbor contamination | Only `inside`/`buffer` plumes. Count `ambiguous` per site on the dashboard |
| Plumes published without a rate | They count as detections of unknown size (ADR 0064). Gate 3 strips the rate from the real share of simulated detections |
| Passes nobody searched counted as "saw nothing" | An instrument enters a real fit only once a plume table from one of its sources exists (ADR 0016); the run manifest and site pages name any instrument left out |

The POD and release-probability checks are `mw validate sensitivity` (ADR 0041): the passes of a named model run, the official fit by default, are refitted with every instrument's q50 × {0.5, 2} and release probability {0.85, 0.7}, one input at a time, and compared with a refit as configured. No pass mark. The public report gives overall figures only: whether the order of the landfills holds and how far the medians move. First run (2026-12-08, five pilots): order unchanged in all four scenarios, and no median annual total moved by more than a factor of 1.81. On the 52-landfill screening fit (ADR 0042): rank correlation with the baseline at least 0.97 in the three scenarios that passed the sampler checks; the fit with the limits doubled failed them; landfills with no detection moved most.

### 6.6 "Insufficient data" rule (config)

A site is reported as `insufficient_data` instead of a number when any of these holds:
- it has fewer than 8 usable overpasses in the period,
- it has no usable overpass with a detected plume (ADR 0044); a plume with no published rate counts as one (ADR 0064),
- the 90% interval for E_s spans more than 2 orders of magnitude,
- it failed the diagnostics.

Thresholds are tunable once the synthetic tests show what is achievable.

The rule is applied when a fit writes its estimates and again when a stored fit is published or
compared with operators' reports, so a site is always shown under the current rule (ADR 0044).
Applied to a stored fit it only ever removes a number.

---

## 7. Repair verification: implementable spec

The repair date is **known**, so this is a before/after comparison with controls, not a search for an unknown change point. An unknown-change-point model is an optional extra for exploratory plots only.

- **Windows:** `before = [t_r − W, t_start)` and `after = (t_end + gap, t_r + W]`, with W = 12 months and gap = 14 days by default. Overpasses during the repair itself are excluded.
- **Model:** the persistence model with a site × period structure:
  ```
  logit f_{s,after} = logit f_{s,before} + γ_f + δ_f[s]·treated_s
  μ_{s,after}       = μ_{s,before}       + γ_μ + δ_μ[s]·treated_s
  ```
  The common shifts `γ` are estimated from **control sites**: other landfills seen by the same instruments over the same windows. They absorb instrument changes, such as Tanager-1 coming online, and seasonal effects.
- **Effect reported:** the posterior of `log(E_after/E_before)` net of controls, with its median, 90% interval, and probability of a decrease. Also convert to t/yr for impact accounting.
- **Call rule:** "drop" if P(effect < 0) ≥ 0.975, "rise" if P(effect < 0) ≤ 0.025, and **"inconclusive" otherwise**. This is a two-sided 95% test with a nominal false-positive rate of 5%. The effect is still reported with its 90% interval. An earlier rule called a result whenever the 90% interval excluded 0, which has a nominal false-positive rate of exactly the 10% gate; see ADR 0006.
- **Placebo test (`repair/placebo.py`):** draw ≥200 random pseudo-repair dates at control sites, with the same windows and the same real overpass schedule.
  - In each placebo fit, **remove the pseudo-treated site from the control set** used to estimate γ. Otherwise it partly cancels its own effect.
  - False-positive rate = the share called "drop" or "rise". **Gate 5: FPR ≤ 10%**, with a Wilson interval reported. No repair result is published before this passes.
  - Pseudo-dates at the same few sites have overlapping windows, so they are not independent and the Wilson interval is optimistic. Also report the FPR per site and a block-bootstrap interval over sites.
- **Power check:** inject synthetic drops (−25%, −50%, −75%) into the real overpass schedule at each pilot site. Report the minimum detectable effect, so an "inconclusive" result can be read correctly.
- **Sonoma Central first, after counting (week 2, right after Gate 1):** `mw repair count --site sonoma-central` lists overpasses per instrument in each window. In mid-2023 only EMIT and aircraft were flying, so if either window has fewer than about 5 usable overpasses, mark the case "insufficient data" and move to another repair.

---

## 8. Validation suite (the five tests as code)

All tests live under `mw validate <name>`. Each writes `reports/validation/<name>/<run_id>.md` with figures and exits non-zero on gate failure.

### 8.1 Synthetic recovery (`validate synthetic`): Gate 3

- The simulator (`model/simulate.py`) draws S sites with known (f_s, μ_s, σ). **Draw the truths from the prior's hyperparameters, not from fixed values.** That is the setting where 85–95% coverage of 90% intervals is the right expectation. Also run a fixed-truth scenario set (for example, one rare large emitter and one frequent small emitter) and report it separately. Overpass schedules are resampled from the real `overpasses` table once it exists, or drawn from assumed rates before then. It applies `POD_j`, release probability, and measurement error, and emits `detections` in the real schema.
- Run R = 200 replicate datasets with S = 10 sites each. Fit each one. Record whether the 90% interval contains the truth for f_s, Q̄_s, and E_s.
- A share of the simulated detections lose their rate before the fit, as 29 of the 176 real passes with a plume have none (ADR 0064). `--no-rate-share` runs another share as a trial, under `reports/trials/`.
- **Pass:** coverage within [85%, 95%] for each quantity, pooled over sites and replicates, with a binomial CI shown.
- Also run: rank-based simulation-based calibration histograms (diagnostic only) and the misspecification scenarios from §6.5. These are reported, not gated.
- Run cost: the grid model fits in seconds to tens of seconds, so 200 fits can run overnight. `--quick` (R = 20) runs in CI.
- `--at-scale` (ADR 0023) runs the same test in the shape of a fit of every registry site: as many sites, in their regions, with each site's real pass counts, the region term in the model, and chains as long as a real fit's. Each region must be inside the band as well. Its report goes to `reports/trials/synthetic-scale/`, which is not published.

### 8.2 Matched pairs (`validate matched-pairs`)

- Pair each S2 scene with Carbon Mapper/EMIT overpasses at the same site within ±1 day, preferring the same day.
- Binned by reference rate (`<500, 500–1000, 1000–2000, 2000–5000, >5000 kg/hr`):
  - **Hit rate:** S2 detection when the reference saw a plume. A reference plume with no published rate has a row of its own.
  - **False-positive rate:** S2 detection when the reference had a usable overpass and saw no plume. This needs reference coverage, so it is only possible for EMIT if the Carbon Mapper footprints are unavailable.
- Report counts and Wilson intervals. There is no minimum, per the project plan.

### 8.3 Hold-out prediction (`validate holdout`): part of Gate 4

- For each site, split usable overpasses 80/20, stratified by instrument, over 5 random folds.
- Fit on 80%. Draw the posterior-predictive number of detections in the held-out 20%.
- **Pass:** the observed held-out count falls inside the 90% predictive interval for ≥ 80% of site-folds (a proposed threshold). Also show a calibration plot of predicted versus observed detection frequency.
- **On real passes the check is of one model run** (ADR 0038): it splits and refits the passes that run was fitted to, so the sites and instruments are the run's own. `mw validate holdout` checks the official fit unless `--run-id` names another. A run fitted with site covariates, such as the region term of the screening fit, is refitted with the covariates and sampler settings its manifest records (ADR 0042); the report then adds the share inside the range for each region. First run on the 52-landfill screening fit (2026-12-08): pass, 99.6% of 255 site-folds, though 197 of them held no detection.

### 8.4 Operator comparison (`validate operator`): part of Gate 4

- For each site-year, compare the model's E_s interval with GHGRP-reported CH4. Classify each as `model above`, `model below`, or `consistent`.
- Output a table and a forest plot. Each gap gets a free-text "possible explanations" column: floor definition, daytime bias, reporting method, neighbors.
- **Gate:** all gaps documented. This is a documentation gate, not a numeric one.
- **What is committed** (ADR 0038): the public report gives each compared year, the operator's figure, where the model's range sits against it and the written explanation from `data/registry/operator_gap_notes.csv`. The model's own figures stay in `data/processed/validation/`, which is not committed. The same holds for the hold-out check's row per landfill and fold.

### 8.5 Placebo repairs (`validate placebo`): Gate 5

See §7. **Pass: FPR ≤ 10%** under the 97.5% call rule (nominal 5%). On synthetic data, run placebos across independent simulated worlds and bootstrap over worlds.

On the real pass schedules (ADR 0039, `mw validate placebo`): a fake date on the first of every month at each landfill of the official fit (or `--fit`, `--tier`, `--site`, one region only), wherever both windows fit inside the passes, in place of §7's 200 random dates. The test is `mw repair run`'s, with each landfill left out of its own controls, and dates near a real dated check at the same landfill are not used. The share is judged only when at least 35 judged dates have windows that do not overlap (`repair.placebo.min_independent_units`); otherwise the report reads "too few passes to judge" and the command exits 2. The public report gives overall counts only; the table with one row per date stays in `data/processed/validation/placebo/`. First run (2026-12-05, five pilots): not judged, too few passes.

---

### 8.6 Repeat check (`validate reproduce`, ADR 0045)

`make all` first runs `mw rebuild` (ADR 0046), so the pass table the check reads is the one the
saved downloads give: it is built from `data/raw` with the network forbidden, each download is
checked against its manifest, and a source whose downloads are missing stops the run.

For each named model run (the official and the screening fit, or `--run-id`):
- compare the passes the run stored with today's pass table, for its own sites and instruments;
- fit the stored passes again with the run's recorded sampler settings and covariates;
- compare every stored figure with the refit's: the median and both ends of the 90% interval for
  f, Q̄ and E, the three sampler diagnostics, the pass and detection counts, and the status under
  the current insufficient-data rule.

**Pass:** the passes are unchanged and every figure is equal to the last digit. No tolerance.
One report per run under `reports/validation/reproduce/`, overall figures only. Run it before a
model run is named in `config/project.yaml` and before a release is tagged.

### 8.7 Detection limits beside Carbon Mapper's own (`validate detection-limits`, ADR 0047)

Carbon Mapper's newest scene records carry `cm:pod`: the emission rates (kg/h) detected 10%, 50%
and 90% of the time in that scene. The check reads it from the cached pulls, with no network:
- join it to the usable passes of the pass table (scene id for aircraft and Tanager, the second
  of acquisition for EMIT; the lowest 50% rate when a pass has several scenes); a scene under a
  platform code the pass list does not know is counted and left out;
- per instrument, give the count, the median, the 5th to 95th percentile, the share of passes
  above and below the assumed q50, and the median as a multiple of the assumed q50;
- refit each named model run (or `--run-id`) with its recorded sampler settings and covariates,
  as configured and with one curve per instrument taken from Carbon Mapper's figures in three
  ways (`cm-median`, `cm-median-width`, `cm-average`), and compare as in §6.5.

**No pass mark, and no change to config:** the curves in `config/instruments.yaml` stay as they
are and stay unconfirmed until limits are chosen with a citation. One report per run under
`reports/validation/detection-limits/`, per-instrument and overall figures only; a group's
figures are given only with at least 10 passes from at least 5 scenes. `--no-refit` writes the
comparison alone. First run (2026-12-18): Carbon Mapper's median 50% rate is 1.49 (aircraft),
2.08 (EMIT) and 4.07 (Tanager) times the assumed q50; under its figures every median annual total
rises, by at most a factor of 1.88 at a landfill with a detection, and no landfill moves to or
from insufficient data.

---

## 9. Impact accounting (`impact.py`)

### 9.1 Functions

```python
ch4_avoided_t(E_before_t_yr, E_after_t_yr, years_held) -> Interval   # propagates posterior draws
to_co2e(ch4_t, horizon: Literal["gwp20","gwp100"]) -> Interval       # reads config; marks unconfirmed
to_usd(co2e_t) -> Interval                                           # reads config; marks unconfirmed
population_within(site_id, radius_km) -> int                          # ACS block-group areal interpolation
```

- All functions operate on **posterior draws** and return intervals, never single numbers.
- `ch4_avoided_t` returns `None` unless the repair call is "drop". Nothing is "saved" otherwise.
- GWP20 and GWP100 results are always shown side by side.

### 9.2 Unit test: the worked example from the project plan

100 kg/hr × 4,380 h = 438 t CH4. At GWP 25 that is ≈ 10,950 t CO2e (≈ 11,000), and at $80/t it is ≈ $876k (≈ $0.9M). The test asserts these numbers exactly.

### 9.3 Population context

Use ACS 5-year population by block group (Census API plus TIGER shapes). Interpolate by area overlap with the buffer around the site polygon. The label reads "residents nearby (context, not a health effect)".

### 9.4 Wording lint (`report/lint.py`)

- A test renders every template with fixture data and scans the output for banned phrases: `saved` (outside the verified-drop template), `real-time`, `violation`, `non-compliant`, `illegal`, `lives`, `health impact`.
- It also requires "screening indication" on every site page and "retrospective" in the dashboard header.

---

## 10. Dashboard and publications (`report/`)

- **Index page:** a ranked table of sites with E_s median and 90% interval as a dot-and-whisker plot. Insufficient-data sites are listed separately, not ranked. Columns: usable overpasses by instrument, detections, ambiguous plumes nearby, GHGRP figure, data through (date). The header states: retrospective tracker, data lag ≈30 days, screening indications only, data credits.
- **Site page:** map with the polygon, working face, plume origins (attributed and ambiguous), and neighbors. A timeline of every usable overpass (detections with rates and error bars; non-detections as ticks). Posterior densities for f, Q̄, and E. Repair markers with the effect and interval, or "inconclusive". The operator comparison. Sources and pull dates.
- **Methods page:** an auto-generated summary of the validation results with links to `reports/validation/`.
  A check of a model run that no longer supplies a publication's figures is shown as superseded, with the fit it checked. Earlier reports are kept as records.
- **Build:** `mw report build` writes `reports/site/`, published to GitHub Pages **only after the review window** (outreach steps 2–3).
- The technical note and the two-page briefing pull figures and tables from the same run (`run_id` in their captions).

---

## 11. Week-1 unknowns (spikes)

These are resolved before code depends on them. Each produces an ADR.

| Unknown | How to resolve | Blocks |
|---|---|---|
| Carbon Mapper API: plume query, fields, **footprint/coverage availability**, rate limits | Product guide + API docs after registration; one test pull at Newby Island | Phase 2, and phase 5 on real data |
| EMIT v2 collection short names; cloud mask availability | CMR search via `earthaccess` | Phase 2 |
| The open Sentinel-2 pipeline: inputs, license, what breaks | Clone it, run it on one scene near Newby Island, write notes | Phase 3 |
| The Air District's list of Rule 8-34 landfills | Air District site / permit search; LMOP as a cross-check | Screening tier |
| Data terms for derived tables | Read Carbon Mapper terms; ask if unclear | Publishing |
| POD curves per instrument | Literature for Tanager-1, EMIT, aircraft, Sentinel-2 (week 3) | Real-data fits |
| GHGRP subpart HH download path | FLIGHT / Envirofacts (week 8) | Operator comparison |

---

## 12. Build order

### 12.1 Dependency graph

The project plan says to finish each gate before starting the next phase, but its week ranges overlap. That works because the overlapping work does not depend on the earlier gate:

```
P0 setup ─┬─► P1 registry ─► P2 ingest + overpasses ─(Gate 1)─┬─► P5b real fits ─(Gate 4)─► P6b real repairs ─► P7 package
          │                       │                            │          ▲                          ▲
          │                       └─► P3 Sentinel-2 ◄─ P4 wind  │          │                          │
          │                               (Gate 2) ─► matched pairs        │                          │
          └─► P5a simulator + model on synthetic ─(Gate 3)─────────────────┘                          │
                     └─► P6a repair model + placebo on synthetic ─(Gate 5 on real schedules)──────────┘
```

- **P5a needs only the simulator,** so it runs in parallel with Sentinel-2 work.
- **P5b (real fits) needs Gates 1 and 3.**
- **P6b (real repair results) needs P5b, the `repairs.csv` entries, and Gate 5.**
- Sentinel-2 is off the critical path. If it slips, the core deliverable (persistence table + repair method) still ships.

### 12.2 Week by week (≈9 h/week)

| Week | Tasks | Hours | Gate / exit check |
|---|---|---|---|
| **1** | Repo skeleton, `uv`, ruff, pre-commit, CI (pytest); README + DATA_TERMS. Carbon Mapper registration + API spike (ADR 0001). Newby Island pull within 5 km → first date-vs-rate plot. Pilot polygons drafted. EMIT spike. **Long-lead asks:** file the Air District public records request for complaint reports; ask Carbon Mapper for acquisition lists (rung 1 of the coverage fallback) | 9 | First plot; spikes logged; requests sent |
| **2** | `plumes` normalization + attribution; EMIT v2 ingest; `coverage/` → `overpasses` v0; provenance manifests; screening list + OSM/buffer polygons. **Right after Gate 1:** `mw repair count --site sonoma-central` to decide whether that repair case is viable | 9 | **Gate 1**: plume + overpass counts per instrument per year, 5 pilot sites; Sonoma Central go/no-go |
| **3** | Clone/read S2 pipeline (ADR 0004); scene search + one MBMP retrieval at Newby. Wind ADR 0002 + `WindProvider`. Start `model/pod.py`, `grid.py`, `simulate.py`. **Email pilot operators asking only for repair logs**, prioritizing the sites the week-2 counts favor. This asks for data and publishes nothing | 9 | Wind product chosen and recorded; repair-log requests sent |
| **4** | S2 masks + detection + IME quantification with Monte Carlo; Gate 2 attempt (or fallback). POD curves from literature (ADR 0003). Start entering `repairs.csv` from public documents | 9 | **Gate 2** (or documented fallback) |
| **5** | `persistence.py` (grid likelihood, non-centered hierarchy), prior predictive check, first synthetic fits; unit tests for integrals vs Monte Carlo | 10 | Single synthetic fit recovers truth, clean diagnostics |
| **6** | `validate synthetic` at R=200 overnight; fix under/over-coverage; misspecification scenarios; matched-pairs script. **After Gate 3, send the model spec and synthetic results to the faculty sponsor for statistical review** | 9 | **Gate 3**: coverage 85–95%; sponsor packet sent |
| **7** | Real fits for 5 pilots + screening tier; `site_estimates`; insufficient-data rule; hold-out test | 9 | Hold-out passes |
| **8** | GHGRP ingest + crosswalk; operator comparison + gap notes; matched-pairs report; sensitivity runs (POD, release prob.). Fold in sponsor feedback | 9 | **Gate 4**: hold-out passed, gaps documented |
| **9** | Finish `repairs.csv` (public documents + any operator logs received); repair model on synthetic with injected drops; power analysis | 9 | Repair model recovers injected drops |
| **10** | Placebo test (≥200 pseudo-dates); then real repair results if Gate 5 passes; impact module + tests | 9 | **Gate 5**: placebo FPR ≤ 10% |
| **11** | Dashboard build + wording lint; end-to-end `make all` from clean cache; technical note + briefing drafts. **Send site-level findings privately to operators → Air District (two-week window starts)**. The sponsor has already reviewed the statistics | 10 | Review packet sent |
| **12** | Address review feedback; freeze `run_id`; tag release; publish dashboard + note after the window closes | 8 | Public outputs live |

Total ≈ 109 hours. If behind schedule, cut in this order: S2 quantification beyond Gate 2 → screening-tier polish → population context → dashboard extras. **Never cut** the synthetic test, the placebo test, or the review window.

### 12.3 First weekend → code

| Project-plan step | Code artifact |
|---|---|
| Register on Carbon Mapper, request API access | `.env` with key; `ingest/carbonmapper.py` stub + ADR 0001 |
| Pull every plume within 5 km of Newby Island; plot date vs rate | `mw ingest carbonmapper --site newby-island --radius-km 5` → `notebooks/scratch/newby_first_plot.ipynb` |
| Get the Air District's landfill list; pick 5 pilots | `data/registry/sites.geojson` (pilot points first; polygons in week 1–2) |
| Clone the open S2 pipeline; run on one scene near Newby | `docs/decisions/0004-s2-pipeline.md` with "what broke" |
| One-page note: hypotheses + expected detection rate per instrument | `docs/hypotheses.md`. These become the simulator's default overpass/POD assumptions |
| Repo + README on non-commercial use and data terms | `README.md`, `DATA_TERMS.md` |
| Email a faculty sponsor | (outside the code) |

---

## 13. Testing and CI

- **Unit tests (fast, every push):**
  - geometry attribution cases (inside, buffer, ambiguous, neighbor-closer)
  - schema validation on fixture tables
  - POD monotonicity (hypothesis)
  - grid integrals vs Monte Carlo (within 1%)
  - truncated-lognormal mean vs closed form
  - IME on a synthetic Gaussian plume
  - impact worked example (§9.2)
  - wording lint
- **Integration (CI, small):** `mw validate synthetic --quick`, plus a 3-site end-to-end run on fixture data checked into `tests/fixtures/`. No network in CI. API clients are tested against recorded responses.
- **Manual / nightly:** the full synthetic (R = 200), placebo (≥200), and real fits.
- **Run manifest:** every model run writes `run_id, git_sha, config_hash, input table hashes, sampler settings, diagnostics` to `data/processed/runs/<run_id>.json`. Published figures cite the `run_id`.

---

## 14. Engineering risks specific to the code

| Risk | Mitigation |
|---|---|
| No coverage data for Carbon Mapper instruments | Fallback ladder in §5 phase 2c; f from EMIT/S2 only; state it in outputs |
| MCMC divergences with few detections per site | Non-centered parameters, shared σ, tighter priors; report failure rather than force |
| Synthetic coverage outside 85–95% | Inspect which quantity fails. Usually σ or the floor `q_min`; adjust model, not threshold |
| Placebo FPR > 10% | Widen windows, require more overpasses, or report repairs as "method not yet reliable for this site" |
| API changes / rate limits | Cached raw pulls, `tenacity` backoff, idempotent incremental pulls |
| S2 pipeline doesn't run or is wrong | It's off the critical path; Gate 2 fallback; document |
| Scope creep in dashboard | Static pages only; one template per page type |

---

## 15. Definition of done (week 12)

- [ ] `make all` reproduces every published number from cached raw data on a clean checkout.
  Two parts done. `make all` starts with `mw rebuild` (ADR 0046), which builds the pass table
  from the saved downloads of every source with the network forbidden, and ends with
  `mw validate reproduce` (ADR 0045), which fits each named model run again from its stored
  passes and requires its figures back exactly. On 2026-12-18 the rebuilt pass table equalled
  the one in use, for the downloads up to 2026-12-17. Still open:
  - the platform code `tan-2`, which stopped the build on 2026-12-17, is now read as Tanager
    (ADR 0049), so `mw rebuild` runs with no cut-off; the two named fits predate its passes
    and fail the repeat check until they are remade and named again;
  - the context tables from the other sources, and a publication's tables from the fits, are
    not rebuilt and compared;
  - the downloads and the named fits are not in the repository, so a clean checkout needs
    `data/raw` and the named fits (`data/processed/runs` and `site_estimates`) copied in.
- [ ] Gates 1–5 reports committed under `reports/validation/` with passing status (or documented fallback for Gate 2)
  Gate 2: the fallback is documented (ADR 0048, `reports/validation/gate2/`). No local plume was
  reproduced; the method's published plume was. Its rates stay provisional.
- [ ] `site_estimates` for all screened sites, with intervals or "insufficient data"
- [ ] Repair results for every documented repair at the 5 pilots: effect, interval, call, and minimum detectable effect
- [ ] Operator comparison table with gap explanations
- [ ] Dashboard, technical note, and two-page briefing published after the two-week review window
- [ ] README and DATA_TERMS state non-commercial use and credit every data source

---

## 16. Expansion: two regions and more measures (November 2026)

Decided on Nov 19, 2026. The reasons and the options turned down are in ADRs 0018 (regions), 0019 (measures), 0020 (wording for context) and 0021 (public scope, two fits, old copies). This section is the build plan.

**What does not change:** this is still a retrospective tracker. Outputs are screening indications, never compliance findings, never health claims. The persistence model, the repair test and the five gates stay as written above.

### 16.1 Regions

| Region | Counties |
|---|---|
| `bay-area` | Alameda, Contra Costa, Marin, Napa, San Francisco, San Mateo, Santa Clara, Solano, Sonoma |
| `north-valley` | San Joaquin, Stanislaus, Merced, Sacramento, Yolo |

- Regions are one list in `config/project.yaml`, read by one loader. No module keeps its own box or county list.
- Everything lies west of 120°W, so EPSG:32610 stays. The registry check rejects a site east of that line.
- Each site carries `region`, `air_district` and `swis_number`.

### 16.2 Sites

- **Pilot (5):** unchanged. Four gain real outlines from CalRecycle's boundary layer; Shoreline keeps a provisional outline until one is drawn.
- **Screen:** every permitted landfill, open or closed, on CalRecycle's list for the two regions. No transfer stations, exempt sites or waste-to-energy plants. The list is reviewed by hand before it enters the registry.
- **Deep-dive sites in the North Valley** are chosen after the first screening results.
- **Outlines:** hand-drawn, else CalRecycle's boundary layer by SWIS number, else a 750 m buffer marked provisional.
- **Neighbours:** a plume that Carbon Mapper tags with a sector other than waste is marked ambiguous and never assigned to a landfill.
- **Sentinel-2:** pilot and deep-dive sites only.

### 16.3 Measures

Everything that is not a methane estimate goes in one table, `site_metrics`, described by a catalogue in `config/metrics.yaml`. The methane tables get no gas column.

| Measure | Source | Kind |
|---|---|---|
| Reported CH4, CO2, biogenic CO2 and N2O per year | EPA GHGRP | reported |
| CO2 plumes seen near the site per year (a count) | Carbon Mapper | observed |
| Waste in place, gas collected and flared, energy projects | EPA landfill program database, CalRecycle | reported |
| Inspections, notices and repairs | air districts, CARB (the checks tables of ADR 0010) | reported |
| Nearest air monitors | EPA AQS | context |
| People nearby, CalEnviroScreen scores | Census, OEHHA | context |

- **CO2 is never modelled.** No instrument used here sees landfill CO2. It is shown as reported, or as a count of plumes found.
- **The CO2 count (ADR 0024).** `mw ingest carbonmapper-co2` pulls Carbon Mapper's CO2 plumes and CO2 scenes into their own raw folder and writes two counts per landfill and year: days searched, and plumes that start on the outline or within 500 m. A zero is written only for a year that was searched. The counts are review-only until Carbon Mapper confirms its terms cover them.
- **How a landfill is run (ADR 0025).** `mw ingest lmop` pulls EPA's landfill gas program workbook for California and writes seven measures for each landfill matched by hand in `data/registry/lmop_crosswalk.csv`: waste in place and its year, whether a gas collection system is in place, gas collected and flared, and the running energy projects with their types. They are a list of current facts under the file's edition, not yearly figures, and a figure EPA leaves blank reads "not listed". A match nobody has checked by hand says so on the page.
- **The area around a landfill (ADR 0026).** `mw ingest calenviroscreen` pulls the state's CalEnviroScreen 5.0 geodatabase and writes eight context measures per landfill: the census tract that holds most of its outline, the people living there, that tract's three percentiles, and the number, lowest and highest overall percentile of the tracts within 1 km. Nothing is averaged, and a tract with no score reads "no score". The page shows them under the fixed context sentence of ADR 0020. They are review-only until OEHHA's terms of reuse are confirmed.
- **The air near a landfill (ADR 0027).** `mw ingest aqs` pulls EPA's annual air monitor files for five years and writes ten context measures per landfill: for fine particles and for nitrogen dioxide, the nearest monitor within 25 km of the outline, its distance, the year of its figure, the days measured and the average over that year. A year is listed only when EPA marks it complete and the monitor's agency has certified it, so each monitor is read at its own newest such year. Nothing is averaged or compared with a standard, and a landfill with no monitor in range reads "none close enough". The source is open.
- **"Not reported" is not zero.** Most landfills file no combustion report.
- **Context is never attributed to the landfill** and never ranked (ADR 0020).

### 16.4 What the public site may show

- An allowlist of regions and tiers (`config/public_scope.json`). It started as the Bay Area pilot tier; since 2026-12-19 it holds both regions and both tiers (ADR 0055). It is enforced in the database, in the web build and in the public-output check.
- A site or region outside the allowlist goes to the review copy first. Only the owner widens the allowlist.
- `official_model_run` supplies the figures for the sites it covers. An optional `screening_model_run` supplies estimates for the rest, marked provisional.
- A pooled fit becomes official only after Gate 3 passes at the real site count, with a region term and each region's own pass rates. ADR 0023 says how: `mw validate synthetic --at-scale`, and `mw model fit --covariate north_valley` for the fit itself, which stops if its sites span regions without the term.

### 16.5 Build order

One pull request each, from `main`, merged before the next starts.

| # | Step | Changes the public site? |
|---|---|---|
| 1 | This amendment and ADRs 0018 to 0021 | No |
| 2 | Commit the registry as the scheduled run uses it | No |
| 3 | Make the scheduled run and fits safe for more sites (§16.4, two fits) | No |
| 4 | Public scope gate | No |
| 5 | Prune command for old review copies | No |
| 6 | Regions loader, Bay Area only; EPA county-name fix | No |
| 7 | Registry columns | SWIS number appears on pilot pages |
| 8 | Screening builder | No |
| 9 | Bay Area screening rows | No; review copy grows |
| 10 | North Valley: region, wider pulls, rows | No; review copy only |
| 11 | Real outlines for four pilots, the sector rule, refit and gates | When the owner promotes the new fit |
| 12 | `site_metrics`, the catalogue and EPA's gases | New section at the next promotion |
| 13 | Pages for many sites, neutral copy | Layout and wording |
| 14 | Regulators generalised | Label wording |
| 15 | Gate 3 at scale and the first screening fit | No; review copy only |
| 16+ | One source each: CO2 plume counts, site operations, CalEnviroScreen, air monitors | New sections as promoted |

If time runs short, cut from the end of step 16 backwards: air monitors, CalEnviroScreen, site operations, CO2 plume counts, then the screening fit. **Never cut** steps 3 to 5, the Gate 3 rerun, the wording check or the review window.

### 16.6 Checks for this work

- Step 3: the same publication tables as before for the five pilots.
- Step 4: a fixture with a site and a plume outside the allowlist must fail the public build and appear in the review build.
- Step 6: the Bay Area region reproduces the earlier box and county lists exactly.
- Steps 9 and 10: counts per county match the CalRecycle pull; the wider pulls reproduce the counts recorded in ADR 0018.
- Step 12: EPA's 2023 rows for Kiefer Landfill match the figures recorded in ADR 0019.
- Step 15: Gate 3 coverage inside 85 to 95% at the new site count, pooled and within each region.
- CO2 step: the methane plume and detection tables are unchanged with CO2 pulls present (`tests/test_carbonmapper_co2.py`), and a public build shows no CO2 count and no CO2 section.
- Site operations step: the figures written for a landfill match EPA's file (`tests/test_lmop.py`, on recorded rows), every registry site has a line in the match list, and a public build shows the list only for landfills on the allowlist.
- CalEnviroScreen step: the figures written for a landfill match the state's file (`tests/test_calenviroscreen.py`, on recorded tracts), a page with a context section fails the wording check without the fixed sentence, and a public build shows no context section and no CalEnviroScreen figure.
- Air monitor step: the figures written for a landfill match EPA's file (`tests/test_aqs.py`, on recorded rows), an uncertified or incomplete year and the instruments in EPA's advisory are left out, and a public build shows the section only for landfills on the allowlist.

### 16.7 Regulators

Sites fall under five air districts (by CARB's 2004 outlines, unconfirmed): Bay Area, Northern Sonoma, Sacramento Metro, San Joaquin Valley Unified and Yolo-Solano.

- **A record names its regulator.** `checks.csv` has a `regulator` column. An air district inspection or notice must name its district, and that must be the district its site sits in; `mw publish build` stops otherwise.
- **Pages name the regulator from the site.** A record's label is built from its site's district ("Sacramento Metro AQMD inspection"), so nothing on a page says "the Air District". Because the build has checked the record against the site, no new database column is needed.
- **A district joins `config/data_terms.yaml` when its records arrive** and its terms have been checked, not before. Until then it is listed in `DATA_TERMS.md` only, so the website's list of sources names no district the project holds nothing from.
- **Lines on the map are reference only (ADR 0040).** `mw publish boundaries --apply` loads them from `datasets/boundaries/` into the database's `boundaries` table, which every build of the site reads, public included. So it loads only the regions in `config/public_scope.json`, and only files whose terms are confirmed in `config/data_terms.yaml`. Since 2026-12-19 that is the fourteen county lines of both regions (US Census Bureau, 2025); before the scope was widened (ADR 0055) it was the nine Bay Area ones. The Bay Area district line (CARB, as of March 2004) waits until CARB confirms its terms. Nothing joins a landfill to a line.

### 16.8 Out of scope

A CO2 emission model. Sources other than landfills, except as a reason to mark a plume ambiguous. Counties south of Merced or east of 120°W. Linking an air monitor to a site by wind direction.

## 17. Records that need no reply (December 2026)

The before/after test (section 7) needs dated records of leaks found and work done. The records requests to the air district and the emails to operators had brought nothing by December 2026. This section adds sources that are already posted publicly, so no step waits on a reply. It changes no rule of sections 1 to 16.

### 17.1 Sources, in build order

Each is its own pull request from `main`. Sources were checked live on 2026-12-01.

| # | Source | What it adds | Status |
|---|---|---|---|
| 1 | EPA WebFIRE: the twice-yearly reports landfills file under 40 CFR part 63 subpart AAAA | Per reporting period: surface readings and wellhead measurements the operator lists as over a limit, with dates, and wells added with dates | Pulled and read (ADR 0028) |
| 2 | The same reports, shown and used | Counts per period on a landfill's page; dated records proposed for `data/registry/checks.csv` after a hand check | Counts shown (ADR 0029). Dated records proposed by `mw repair propose` (ADR 0030); entering them in `checks.csv` waits on the owner's hand check |
| 3 | Air district notices and EPA's ECHO service | Dated notices by rule section | Read (ADR 0032): yearly notice counts on a landfill's page in review copies until the district's terms are confirmed; notices and inspections proposed by `mw repair propose`, entered in `checks.csv` only after a hand check |
| 4 | CARB's satellite plume notices | What each operator reported after a notice. Its emission rates are Carbon Mapper's, so they stay display-only (ADR 0017) | Read (ADR 0034): yearly counts of the plumes CARB told operators about, and of what each operator reported, on a landfill's page in review copies until CARB's terms are confirmed; the rates are never read; each plume proposed by `mw repair propose`, dated by the day it was seen (the file gives no notice or repair date) |
| 5 | Carbon Mapper, 2016 to mid-2022 | Older aircraft passes, with the passes that saw nothing. Each older instrument needs its own sourced detection limit before it enters a fit | Counted (ADR 0035): `mw ingest carbonmapper-history` writes, per landfill and year, the days an AVIRIS-NG or Global Airborne Observatory scene covered it and the days with a plume on or beside it; never part of the current estimate; review copies only until Carbon Mapper confirms its terms cover these campaigns. Fitted as a period of their own since ADR 0060 (section 18.10) |
| 6 | EPA subpart HH detail tables | Collection efficiency and methane recovered, for the operator comparison | Shown as a yearly table on a landfill's page (ADR 0031). Not used by the operator comparison |
| 7 | CARB and air district emission inventories | Each landfill's own reported air pollutants, one year at a time | Pulled by `mw ingest pollutants` and shown as a list of measure and figure for CARB's newest inventory year (ADR 0033); the air district's workbook checks CARB's toxic figures and is not shown. Review copies only until CARB's terms are confirmed |
| 8 | Washington University's satellite-derived fine particles (SatPM V6.GL.03) | A layer on the map showing the region's air, as context (ADR 0020 amended) | Built (ADR 0036): `mw context pm25-layer` writes the 2024 average as a picture and its key into `web/public/context/`, committed; off by default; never read at a landfill. The source is open (CC BY 4.0) |
| 9 | EPA's yearly Air Quality Index by county | Context for the air of the whole county a landfill sits in: days with an index value, the median, 90th percentile and highest daily index, and the days each pollutant set the index | Shown as context (ADR 0037): `mw ingest aqi` reads EPA's county file for the same five years as the air monitor step and shows each county at its own newest year with a row; EPA's named bands of the index are never read or shown; the source is open |

### 17.2 Rules for these sources

- A machine-read record is the operator's or agency's own statement. Pages say whose statement it is and never call it a finding.
- A count of readings over a limit is never ranked, coloured or compared between landfills: operators differ in how much they monitor and how fully they report.
- A record enters `data/registry/checks.csv` only after a person has checked it against its source document (ADR 0010). Machine reading proposes rows; it does not enter them.
- A report covers its own six months only. A period with no report on file has no row, and a kind of record the report lists nothing for reads "none listed", never zero.

## 18. More pollutants and landfill records (December 2026)

The owner asked to keep adding pollutants and more records per landfill. Each source here is its
own pull request from `main` and its own decision record. The rules of section 17.2 apply: a
record is the operator's or agency's own statement, shown as context, never ranked or compared
between landfills, and a gap reads "none listed", never zero. It changes no rule of sections 1
to 17.

### 18.1 Water-monitoring records from the State Water Board (GeoTracker)

Landfills monitor groundwater and leachate and report to their regional water board; the State
Water Board lists the records in GeoTracker under its land disposal program (ADR 0052).

- **Source.** GeoTracker's own pages turn away scripts with a browser check, which this project
  does not get past. The board's open copies on the state data portal (`data.ca.gov`) are read
  instead, through the portal's API, no login: the "GeoTracker Sites" file (case type and
  status), and from GAMA, the wells file and the PFAS file. PFAS are the only test results the
  open copies hold.
- **Step.** `mw ingest geotracker` downloads every land disposal record and, for matched records
  only, their wells and PFAS rows (about 2 MB, under a minute); the result columns are never
  requested. `--offline` rebuilds from the newest pull.
- **Matching.** `data/registry/geotracker_crosswalk.csv`, one line per landfill. Confirmed only
  where the street number and street name are CalRecycle's; name-only matches wait for a hand
  check and give no figure. First pull: 24 confirmed, 28 waiting.
- **Shown.** Per landfill, as the files were read in one month: the record, its case status, the
  wells and sampling points listed, and for PFAS the newest year with a test, the samples that
  year and the substances tested. No result, no limit, no trend. The source is open for counts.

### 18.2 EPA's National Emissions Inventory (ADR 0050)

- **Source.** EPA's 2023 National Emissions Inventory, the "Facility-level by Pollutant" file on
  the 2023 NEI "Supporting Data and Summaries" page (checked live 2026-12-19; no login). Units
  as EPA gives them: short tons a year for criteria pollutants, pounds a year for the others.
- **Step.** `mw ingest nei` saves the file with a manifest, reads California's rows, and writes
  `data/interim/nei/` and two measure files, `epa-nei-criteria` and `epa-nei-toxics`, into
  `site_metrics` (no migration).
- **Match.** `data/registry/nei_facility_crosswalk.csv`. The NEI's California point records are
  CARB's, under CARB's facility key, so a match is confirmed only where the record is a CARB
  record matched to the landfill by address (ADR 0033, or ECHO's crosswalk for a Bay Area
  site). Other matches wait on a hand check and are not shown.
- **What a page shows.** For the newest inventory year, as one list per source: the record,
  six criteria pollutants and seven other substances, only where California's own submission is
  the figure's only data set. Figures EPA estimated, such as its landfill estimates from
  reported methane, read "not listed". The sources are open on EPA's terms.
- **TRI.** Checked and not built: one landfill (Forward) files TRI reports, and they list no
  release to air for 2023 to 2025.

### 18.3 Climate TRACE's modelled landfill emissions

- **Source:** Climate TRACE's public API, version 7 (`https://api.climatetrace.org/v7`), no account. It was checked live on 2026-12-19: release v5.13.0, covering months up to 2026-09.
- **What it adds:** another group's modelled figures for each landfill, for the release's newest full year:
  - methane, non-methane volatile organic compounds and fine particles, in t/yr;
  - Climate TRACE's own confidence label for the methane figure.
- **Status:** built (ADR 0053).
  - `mw ingest climate-trace` writes the figures for the landfills confirmed in `data/registry/climate_trace_crosswalk.csv`. A match is confirmed when Climate TRACE's point lies inside the outline and the names agree; anything weaker awaits a hand check.
  - The figures are shown in their own section of a landfill's page, apart from the project's estimate and from the area around the landfill.
  - The licence is CC BY 4.0. The source is still held to review copies, because Climate TRACE scales some estimates to plume detections, including Carbon Mapper's, and does not say which landfills.

### 18.4 CalRecycle's inspection records and landfill details (ADR 0051)

CalRecycle's Solid Waste Information System (SWIS) is already the source of the site list. It also lists, for each landfill, every inspection its local enforcement agency (a county or city office) has filed, the items the inspector noted, and the landfill's own record: statuses, permitted throughput and capacity, remaining capacity, acreage and closure date.

- **Pull:** `mw ingest swis-records` reads, for every landfill with a SWIS number, the site, its activities, its landfill activity's page, its published inspections in the years counted (SWIS fails deep in a long list, so the list is filtered by year), the number on file with the oldest and newest, and the items noted at those inspections. SWIS can take about 20 seconds a call, so a full pull can take hours; a pull that stops is picked up where it stopped. `--offline` rebuilds from the newest finished pull.
- **On the landfill's page:** yearly counts of the landfill's inspections, and of those where the inspector noted a state standard as not met, an area of concern, or an item under a landfill gas standard; "none listed" where the records list none, never 0. Five whole years, each counted once the pull is at least 90 days after it ends. The landfill's details are a list of measure and figure as of the day read.
- **Wording:** the inspector's note on the day, the agency's own record, not a finding by this project, and not a survey of methane at the landfill's surface. SWIS's own heading for the first kind of item is never printed.
- **Terms:** the landfill details are CalRecycle's own information, which its Conditions of Use call public domain, so they are open. The inspection records are filed by the local agencies, so everything counted from them (the yearly counts, and the number, oldest and newest of the inspections on file) stays in review copies until CalRecycle confirms it may be shown.
- **Not used:** the inspection records are not proposed as dated records for `checks.csv` in this step; an inspection is a visit, not a repair, and the before/after test would need a hand check of each.

### 18.5 Plumes on a landfill that no pass counts

A plume never creates a pass, so a plume on a day the pass table does not hold drops out of the estimates without a trace. In December 2026 three of Carbon Mapper's scene collections were not being searched, and 81 plumes on 12 landfill-days had no pass without anything saying so (PR 128).

`coverage build` (and so `mw refresh`, `mw rebuild` and the scheduled run) now looks up every plume marked `inside` or `buffer`, with or without a rate, by landfill, instrument and UTC day. It writes those with no usable pass to `data/interim/plumes_without_pass.parquet`, and counts them by reason and instrument.

| Reason | Expected? |
|---|---|
| There is a pass, but too little of the landfill was in view, or it was too cloudy | yes |
| Sentinel-2 passes are not built for the landfill's tier | yes |
| An EMIT day after the last one a plume search covers (ADR 0057) | yes |
| A scene holds the plume but does not reach the landfill outline (a plume in the 500 m margin) | yes |
| No scene on file that day holds the plume | **no: a scene list may be missing** |

The last case is a warning, not a failure: the tables are still built. A scheduled run that finds one loads its copy as a draft and stops at `review`, as it does when the official fit no longer matches.

### 18.6 Flights that measured a whole landfill (ADR 0058)

- **Source:** four documents that list aircraft flights of 2016 to 2021 around landfills: Guha et al. 2020 (Supporting Information, table S4) and three reports on CARB's site (16RD018, 16ISD006, 18RD032). Each flight gives the landfill's whole methane emission on one day, in kg/hr, with an uncertainty.
- **Step:** `mw ingest whole-site-flights` downloads them, reads the tables, checks each against other figures in the same document, matches names through `data/registry/whole_site_flights_crosswalk.csv` and counts a flight listed twice once. `--offline` rebuilds from the newest pull. First pull: 92 usable flights at 16 landfills; none at Acme Fill or Shoreline.
- **On the landfill's page:** a section of their own with each flight, the number of flights, their years, the middle value and the range. It says these are whole-site totals on single days, not comparable one to one with the estimate. They are never a pass, a detection or an input of a fit.
- **Terms:** Guha et al. is open (CC BY-NC 4.0). The three reports state no licence, so their figures stay in review copies and out of the repository.
- **Open:** a hand check of every row; CARB's answer on reuse.

### 18.8 UNEP's plume list, a second list of detections (ADR 0059)

- **Source:** the plume file of UNEP's Eye on Methane site, one open zip replaced in place (checked live 2026-12-30). It lists plumes only. It does not say which scenes were searched.
- **Steps:**
  - `mw ingest unep-plumes` keeps satellites with a ground pixel of 60 m or finer, places plumes with the project's own rule, and writes yearly counts of days per landfill: all, EMIT, EnMAP, and those with no Carbon Mapper plume. `--offline` recounts.
  - `mw validate unep-plumes` sets each UNEP day beside the project's own record for that satellite, landfill and day. No pass mark.
- **First run:** 39 landfill-days at 6 landfills. On 18 of the project's 566 usable EMIT passes recorded with no plume, UNEP lists one; four more fall on EMIT scenes held back by ADR 0057.
- **Not in the model:** with no list of searched scenes it can add no pass, and it cannot release the held-back EMIT scenes.
- **Terms:** not confirmed, so the counts stay in review copies and no rate is shown.

### 18.9 NASA's reviewed EMIT plumes (ADR 0061)

- **Source.** `EMITL2BCH4PLM` version 002: NASA's reviewed plume complexes, already pulled as outlines. Each has a metadata file with NASA's rate and uncertainty in kg/hr, behind a free Earthdata login.
- **Step.** `mw ingest emit-plumes` saves the files and writes `data/interim/plumes/emit-v2.parquet`; run `mw coverage build` after it. It is not part of a refresh, which reuses the files already saved.
- **Rules.** A complex NASA no longer lists is kept on record and not counted. A complex is tied to a landfill by its outline. Where Carbon Mapper has the same plume, NASA's is set aside.
- **Status.** In use. The files were read on 2027-01-02 (UTC) with a new Earthdata token. NASA gives a rate for 1 of the 18 complexes it still lists here and "NA" for the other 17. Four passes changed from no plume to a plume with no rate: Forward on 2023-06-22, 2025-06-15 and 2025-08-22, and Kiefer on 2026-04-18.
- **No rate.** A NASA plume with no rate counts as a detection of unknown size once the plume table exists (ADR 0064).

### 18.10 An earlier-period estimate from the older aircraft passes (ADR 0060)

Carbon Mapper's aircraft campaigns from before the project's window (section 17.1, row 5) now have a fit of their own, so a landfill can have a history. It is the same model with the same priors and rules, run on other passes and other instruments. Nothing in the current estimates changes.

- **Steps, in order:** `mw ingest carbonmapper-history --offline` builds the passes and detections; `mw model fit --period earlier --tier pilot --tier screen --covariate north_valley --allow-unconfirmed` fits them; name the run in `publish.earlier_model_run`; `mw model earlier-rows` writes the rows for the pages; `mw validate earlier-period`, `mw validate reproduce --run-id` and `mw validate sensitivity --run-id` check it.
- **Detection curves:** three keys marked `period: earlier` in `config/instruments.yaml`, from published release tests. Two are extrapolated beyond the heights tested. None is confirmed.
- **Result:** 117 passes at 22 landfills, 1 to 10 each, in 11 calendar months from June 2017 to May 2022. Four landfills get an estimate; 18 are insufficient data.
- **Shown:** in review copies only, under its own heading below the yearly pass counts, until Carbon Mapper confirms its terms cover these campaigns.

### 18.11 Plumes with no published rate (ADR 0064)

- **Rule.** A usable pass with any plume assigned to the landfill is a detection. When none of its plumes has a rate, the model takes it as a detection of unknown size (section 6.2). Both periods and every plume source follow it.
- **Assumption.** A missing rate says nothing about the plume's size. Not confirmed.
- **Status.** Built. It turns 29 of 2,287 usable passes from "no plume" into detections. Gate 3 passes with one rate in six missing. The three named fits have to be remade, checked and named.
- **Open.** On 52 passes some plumes have a rate and some do not, and the pass's rate counts only those that do.

### 18.12 The cloud over each landfill on EMIT passes (ADR 0062)

- **Why:** 646 of the 688 EMIT passes set aside fail only on one cloud figure for a scene about 72 km across.
- **Step:** `mw ingest emit-clear` saves a small window of NASA's methane file per landfill and scene, and takes the share of the outline that has data. NASA has already masked cloud, cirrus and water there. Points that are blank far more often than the rest are taken as water and not scored. `--offline` rebuilds from the saved windows, and `--trial` shows the effect at the five pilots without a login.
- **Status:** in use from the next `mw coverage build`. The read for all 52 landfills finished on 2027-01-02 (UTC): 1,421 windows, 1,229 passes.
- **Very cloudy scenes:** a pass in a scene listed above 85% cloud keeps the scene figure and does not count (`coverage.emit_max_scene_cloud`, the owner's choice of 2027-01-01). 85% is the cloudiest scene with a published plume at a landfill; a cloudier scene may never have been searched.
- **Result:** usable EMIT passes go from 583 to 983. 419 are gained, 19 are lost to cloud over the landfill in a clear scene, and 46 are kept out by the limit. All 34 passes with a listed plume are usable, ten of them gained. At the pilots, 41 becomes 106 with none lost.
- **Next:** both named models must be fitted and checked again. Five outlines are partly scored because of water (American Canyon, Burlingame, Sunnyvale, Third Avenue, West Contra Costa) and need replacing.

### 18.13 NASA's AVIRIS-3 images that nobody has searched (ADR 0063)

- **Source:** NASA's AVIRIS-3 methane images at the ORNL DAAC (`AV3_L2B_GHG_2358`). The list needs no login; the images need an Earthdata token.
- **What it could add:** 34 landfill-days at 15 landfills that no other source covers. None has a plume list, so none counts as a pass yet.
- **The gate:** the project's own plume search must first pass a test on 40 landfill-days whose flight lines Carbon Mapper searched too. The rule and thresholds were fixed before any image was read (`config/aviris3.yaml`).
- **Result:** the test ran on 2027-01-02 (UTC) and the search failed it (`reports/trials/aviris3/`). It found the listed plume on 9 of 22 days (the rule asks for 80%), found a plume on 1 of 17 days with none listed (within the rule), and gave rates about a third of the published ones. It sees the large plumes at Newby Island and Keller Canyon and misses the smaller ones elsewhere.
- **So the 34 days stay out.** The thresholds are not changed after the fact. A better search would need a new decision record with its rule fixed in advance.

### 18.14 EPA's operator-reported figures for every landfill that reports (ADR 0065)

- **Match.** 31 of the 52 landfills report or reported landfill methane to EPA (it was 4 matched). A match needs EPA's name plus the street address or the coordinates. It is written in `data/registry/operator_crosswalk.csv` and nowhere else.
- **Steps after a change to the crosswalk:** `mw ingest ghgrp`, `mw ingest ghgrp-detail`, `mw features build`.
- **Result.** 379 landfill-years of reported methane, 2010 to 2023. 21 landfills have no reporter.
- **Comparison.** `mw validate operator` lists every gap that has no written explanation. The screening fit had 13, at Altamont, Forward, Hay Road, Kiefer, Kirby Canyon, Redwood and Yolo Central. Each now has a written explanation built from that landfill's own pass counts, and both fits pass (official: 4 landfill-years compared, 3 outside the range; screening: 24 compared, 16 outside).
- **Open.** The explanations say why the two figures can differ, not which is right. The factor used to turn EPA's figure back into methane (25) is still unconfirmed.

### 18.15 A published table of plume flights (ADR 0066)

- **Source:** Data S1 of Cusworth et al. 2024 (Science), in EPA's copy: for each landfill where a plume was seen between 2016 and 2022, the days flown, the days with a plume and the average plume rate. Twelve of the project's landfills are in it.
- **Not new data on passes.** They are the same aircraft flights as sections 17.1 (row 5) and 18.10. The table never enters a fit or a pass count.
- **Steps:** `mw ingest published-flights` (`--offline` rebuilds from the newest pull) writes the figures for each landfill's page, in a section of their own. `mw validate published-flights` compares them with the project's count of the same flights and with the earlier-period fit, and prints the result. No pass mark.
- **Terms:** not confirmed. EPA's licence page covers data EPA produced, and its record says Carbon Mapper produced these rates. So the figures stay in review copies and out of the repository.
- **Open:** the answer on terms; whether nearby plumes in one scene should be added up or averaged; which of Carbon Mapper's processing versions the earlier period should use.
