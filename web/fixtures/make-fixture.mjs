// Writes fixtures/snapshot.json: sample rows in the shape of the database, for CI and local
// work without keys. Nothing here is a real result. Site names and reference points are the
// public CalRecycle entries; every figure is made up and the site shows a banner saying so.
// Deterministic: the same file comes out every time.

import { writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));

// A small seeded generator so the fixture never changes by accident.
let seed = 20261030;
function rand() {
  seed = (seed * 1103515245 + 12345) % 2147483648;
  return seed / 2147483648;
}
const pick = (xs) => xs[Math.floor(rand() * xs.length)];

const SITES = [
  { site_id: 'newby-island', name: 'Newby Island Landfill', city: 'Milpitas', county: 'Santa Clara', lat: 37.45897, lon: -121.94108, status: 'active', swis: '43-AN-0003', ghgrp: '1006179' },
  { site_id: 'acme-fill', name: 'Acme Fill', city: 'Martinez', county: 'Contra Costa', lat: 38.02532, lon: -122.0873, status: 'active', swis: null, ghgrp: null },
  { site_id: 'sonoma-central', name: 'Sonoma Central Landfill', city: 'Petaluma', county: 'Sonoma', lat: 38.29964, lon: -122.74951, status: 'active', swis: '49-AA-0001', ghgrp: '1004123' },
  { site_id: 'shoreline', name: 'Shoreline Landfill', city: 'Mountain View', county: 'Santa Clara', lat: 37.42788, lon: -122.08513, status: 'closed', swis: null, ghgrp: '1005910' },
  { site_id: 'potrero-hills', name: 'Potrero Hills Landfill', city: 'Suisun City', county: 'Solano', lat: 38.21188, lon: -121.98081, status: 'active', swis: null, ghgrp: '1007345' },
];

// Screening landfills (ADR 0018, 0021): on the review update only, in both regions, outside the
// public scope. They have passes and plumes but no operator report or measure yet. Two of them
// have a row from the screening fit; the other two are in no fit.
const SCREEN_SITES = [
  { site_id: 'altamont', name: 'Altamont Landfill', city: 'Livermore', county: 'Alameda', region: 'bay-area', lat: 37.75762, lon: -121.64948, status: 'active', swis: '01-AA-0009', ghgrp: null, detect: 0.2, district: 'Bay Area' },
  { site_id: 'keller-canyon', name: 'Keller Canyon Landfill', city: 'Bay Point', county: 'Contra Costa', region: 'bay-area', lat: 37.99224, lon: -121.9365, status: 'active', swis: '07-AA-0032', ghgrp: null, district: 'Bay Area' },
  { site_id: 'forward', name: 'Forward Landfill', city: 'Manteca', county: 'San Joaquin', region: 'north-valley', lat: 37.87802, lon: -121.19074, status: 'active', swis: '39-AA-0015', ghgrp: null, detect: 0.1, district: 'San Joaquin Valley Unified' },
  { site_id: 'kiefer', name: 'Kiefer Landfill', city: 'Sloughhouse', county: 'Sacramento', region: 'north-valley', lat: 38.51796, lon: -121.18595, status: 'active', swis: '34-AA-0001', ghgrp: null, detect: 0.3, district: 'Sacramento Metro' },
];
const REVIEW = 'fixture-review-0002';

function circle(lon, lat, metres, n = 32) {
  const dLat = metres / 111320;
  const dLon = metres / (111320 * Math.cos((lat * Math.PI) / 180));
  const ring = [];
  for (let i = 0; i <= n; i += 1) {
    const a = (2 * Math.PI * i) / n;
    ring.push([+(lon + dLon * Math.cos(a)).toFixed(6), +(lat + dLat * Math.sin(a)).toFixed(6)]);
  }
  return { type: 'MultiPolygon', coordinates: [[ring]] };
}

const PUBS = [
  { publish_id: 'fixture-public-0001', created_at: '2026-10-01T18:00:00Z', visibility: 'public', published_at: '2026-10-01T18:05:00Z', simulated: false, provisional: true, refresh_id: 'fixture-refresh-1', model_run_id: 'fixture-model-1', check_run_id: 'fixture-repairs-1', data_through: '2026-09-01', source_lag_days: 30, git_sha: 'fixture0', git_dirty: false, notes: 'Sample publication for development.' },
  { publish_id: 'fixture-review-0002', created_at: '2026-10-20T18:00:00Z', visibility: 'review', published_at: null, simulated: false, provisional: true, refresh_id: 'fixture-refresh-2', model_run_id: 'fixture-model-1', check_run_id: 'fixture-repairs-1', data_through: '2026-09-20', source_lag_days: 30, git_sha: 'fixture0', git_dirty: false, notes: 'Sample publication for development, review visibility.' },
];

const RUNS = [
  { run_id: 'fixture-refresh-1', kind: 'refresh', created_at: '2026-10-01T17:00:00Z', git_sha: 'fixture0', git_dirty: false, config_sha256: {}, versions: {}, manifest: { note: 'sample' } },
  { run_id: 'fixture-refresh-2', kind: 'refresh', created_at: '2026-10-20T17:00:00Z', git_sha: 'fixture0', git_dirty: false, config_sha256: {}, versions: {}, manifest: { note: 'sample' } },
  {
    run_id: 'fixture-model-1', kind: 'model', created_at: '2026-10-01T17:30:00Z', git_sha: 'fixture0', git_dirty: false, config_sha256: {}, versions: {},
    // Shaped like a real fit's manifest (decision record 0016): Sentinel-2 left out, its plume search not run.
    manifest: {
      note: 'sample',
      instruments: ['aircraft', 'emit', 'tanager1'],
      instruments_left_out: { sentinel2: { reason: 'plume search not run', plume_sources: ['s2-local'], n_passes: 40, n_detections: 0 } },
      included_unsearched: [],
      sites_left_out: [],
      plume_tables: { carbonmapper: 614 },
    },
  },
  { run_id: 'fixture-repairs-1', kind: 'repair', created_at: '2026-10-01T17:45:00Z', git_sha: 'fixture0', git_dirty: false, config_sha256: {}, versions: {}, manifest: { note: 'sample' } },
];

const DATA_TERMS = [
  { source: 'cloudsen12', display_name: 'CloudSEN12+ v1.1 expert cloud labels', raw_publishable: true, derived_publishable: true, confirmed: false, checked_on: '2026-10-31', terms_url: 'https://huggingface.co/datasets/tacofoundation/cloudsen12', credit_line: 'CloudSEN12+ (Aybar et al. 2024, Data in Brief 56:110852), CC0' },
  { source: 'carbonmapper', display_name: 'Carbon Mapper (Tanager-1, aircraft)', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-10-30', terms_url: null, credit_line: 'Carbon Mapper, non-commercial use' },
  { source: 'carbonmapper-co2', display_name: 'Carbon Mapper CO2 plume and scene lists', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-11-25', terms_url: null, credit_line: 'Carbon Mapper, non-commercial use' },
  { source: 'carbonmapper-history', display_name: 'Carbon Mapper aircraft passes, 2016 to July 2022', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-04', terms_url: null, credit_line: 'Carbon Mapper, non-commercial use' },
  { source: 'unep-plumes', display_name: 'UNEP Eye on Methane, plumes listed in satellite scenes', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-30', terms_url: 'https://methanedata.unep.org/download-dataset', credit_line: 'UNEP International Methane Emissions Observatory (IMEO), Eye on Methane' },
  { source: 'emit-v2', display_name: 'NASA EMIT L2B CH4 v002', raw_publishable: true, derived_publishable: true, confirmed: false, checked_on: '2026-10-30', terms_url: 'https://lpdaac.usgs.gov/products/emitl2bch4plmv002/', credit_line: 'NASA EMIT L2B methane products, LP DAAC' },
  { source: 's2-local', display_name: 'ESA Copernicus Sentinel-2 L1C', raw_publishable: true, derived_publishable: true, confirmed: false, checked_on: '2026-10-30', terms_url: null, credit_line: 'Contains modified Copernicus Sentinel data' },
  { source: 'ghgrp', display_name: 'US EPA Greenhouse Gas Reporting Program', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-10-30', terms_url: 'https://www.epa.gov/ghgreporting', credit_line: 'US EPA Greenhouse Gas Reporting Program, accessed via Envirofacts' },
  { source: 'ghgrp-detail', display_name: 'US EPA Greenhouse Gas Reporting Program, landfill methane detail (subpart HH)', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-12-04', terms_url: 'https://www.epa.gov/web-policies-and-procedures/epa-disclaimers', credit_line: 'US EPA Greenhouse Gas Reporting Program, subpart HH detail, accessed via Envirofacts' },
  { source: 'epa-lmop', display_name: 'US EPA Landfill Methane Outreach Program database', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-11-27', terms_url: 'https://www.epa.gov/web-policies-and-procedures/epa-disclaimers', credit_line: 'US EPA Landfill Methane Outreach Program, Landfill and Project Database' },
  { source: 'calenviroscreen', display_name: 'CalEnviroScreen 5.0 (California OEHHA)', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-11-28', terms_url: 'https://oehha.ca.gov/public-information/conditions-use', credit_line: 'California Office of Environmental Health Hazard Assessment, CalEnviroScreen 5.0' },
  { source: 'epa-aqs', display_name: 'US EPA Air Quality System, annual monitor summaries', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-11-28', terms_url: 'https://www.epa.gov/web-policies-and-procedures/epa-disclaimers', credit_line: 'US EPA Air Quality System (AirData), readings reported by state and local air agencies' },
  { source: 'climate-trace', display_name: 'Climate TRACE, modelled landfill emissions', raw_publishable: true, derived_publishable: true, confirmed: false, checked_on: '2026-12-19', terms_url: 'https://climatetrace.org/terms', credit_line: 'Climate TRACE Emissions Inventory (climatetrace.org), CC BY 4.0. This project shows one year per landfill and rounds the figures.' },
  { source: 'guha-2020-flights', display_name: "Whole-landfill methane flights, 2016 to 2019 (Guha et al. 2020)", raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-12-30', terms_url: "https://creativecommons.org/licenses/by-nc/4.0/", credit_line: "Guha et al. 2020, Environmental Science & Technology, Supporting Information table S4 (doi.org/10.1021/acs.est.0c01212.s001), CC BY-NC 4.0. This project matched the flights to its list of landfills and worked out each landfill's middle value and range." },
  { source: 'carb-flights', display_name: "Whole-landfill methane flights, 2017 to 2021 (reports to the California Air Resources Board)", raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-30', terms_url: "https://ww2.arb.ca.gov/privacy-conditions-use", credit_line: "Scientific Aviation reports to the California Air Resources Board (16RD018, 18RD032) and California Polytechnic State University for CalRecycle and the Board (16ISD006)" },
  { source: 'cusworth-2024-flights', display_name: "Plume flights over landfills, 2016 to 2022 (Cusworth et al. 2024)", raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-31', terms_url: "https://pasteur.epa.gov/license/sciencehub-license.html", credit_line: "Cusworth et al. 2024, Science 383:1499 (doi.org/10.1126/science.adi7735), Data S1, from EPA's copy (doi.org/10.23719/1531980). This project matched the landfills to its own list." },
  { source: 'epa-aqi', display_name: 'US EPA AirData, yearly Air Quality Index by county', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-12-04', terms_url: 'https://www.epa.gov/web-policies-and-procedures/epa-disclaimers', credit_line: 'US EPA AirData, Air Quality Index by county, from readings reported by state and local air agencies' },
  { source: 'epa-webfire', display_name: "US EPA WebFIRE, landfill operators' twice-yearly reports", raw_publishable: false, derived_publishable: true, confirmed: true, checked_on: '2026-12-02', terms_url: 'https://www.epa.gov/electronic-reporting-air-emissions/cedri', credit_line: 'US EPA WebFIRE, reports filed by landfill operators under 40 CFR part 63 subpart AAAA' },
  { source: 'baaqmd-notices', display_name: 'Bay Area Air District, table of notices it has issued', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-04', terms_url: 'https://www.baaqmd.gov/en/online-services/terms-of-use', credit_line: 'Bay Area Air Quality Management District, public table of notices issued' },
  { source: 'carb-criteria', display_name: 'California Air Resources Board emission inventory: common air pollutants', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-04', terms_url: 'https://ww2.arb.ca.gov/privacy-conditions-use', credit_line: 'California Air Resources Board, CEIDARS facility emission inventory, as reported by air districts' },
  { source: 'carb-toxics', display_name: 'California Air Resources Board emission inventory: toxic air contaminants', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-04', terms_url: 'https://ww2.arb.ca.gov/privacy-conditions-use', credit_line: 'California Air Resources Board, CEIDARS facility emission inventory, as reported by air districts' },
  { source: 'epa-nei-criteria', display_name: 'US EPA National Emissions Inventory: common air pollutants', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-12-19', terms_url: 'https://www.epa.gov/web-policies-and-procedures/epa-disclaimers', credit_line: 'US EPA 2023 National Emissions Inventory, facility-level file; figures submitted by the California Air Resources Board' },
  { source: 'epa-nei-toxics', display_name: 'US EPA National Emissions Inventory: hazardous air pollutants and hydrogen sulfide', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-12-19', terms_url: 'https://www.epa.gov/web-policies-and-procedures/epa-disclaimers', credit_line: 'US EPA 2023 National Emissions Inventory, facility-level file; figures submitted by the California Air Resources Board' },
  { source: 'baaqmd-tac', display_name: 'Bay Area Air District toxic air contaminant inventory', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-04', terms_url: 'https://www.baaqmd.gov/en/online-services/terms-of-use', credit_line: 'Bay Area Air Quality Management District, Toxic Air Contaminant Inventory for 2024' },
  { source: 'calrecycle-site-details', display_name: 'CalRecycle SWIS, landfill details', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-12-19', terms_url: 'https://calrecycle.ca.gov/help/conditionsofuse/', credit_line: 'CalRecycle Solid Waste Information System (SWIS), landfill activity record' },
  { source: 'calrecycle-inspections-on-file', display_name: 'CalRecycle SWIS, inspections on file', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-19', terms_url: 'https://calrecycle.ca.gov/help/conditionsofuse/', credit_line: 'CalRecycle Solid Waste Information System (SWIS), inspection records filed by local enforcement agencies' },
  { source: 'calrecycle-inspections', display_name: 'CalRecycle SWIS, inspections by the local enforcement agency', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-19', terms_url: 'https://calrecycle.ca.gov/help/conditionsofuse/', credit_line: 'CalRecycle Solid Waste Information System (SWIS), inspection records filed by local enforcement agencies' },
  { source: 'carb-calsmp', display_name: "CARB satellite methane programme, plume notices and operators' answers", raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-04', terms_url: 'https://ww2.arb.ca.gov/privacy-conditions-use', credit_line: 'California Air Resources Board, California Satellite Methane Project dashboard; detections by Carbon Mapper' },
  { source: 'geotracker', display_name: 'Water-monitoring records filed with the State Water Board (GeoTracker)', raw_publishable: false, derived_publishable: true, confirmed: true, checked_on: '2026-12-19', terms_url: 'https://www.waterboards.ca.gov/conditions_of_use.html', credit_line: 'California State Water Resources Control Board, GeoTracker and GAMA open data on data.ca.gov' },
  { source: 'baaqmd', display_name: 'Bay Area Air District public records', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-10-30', terms_url: null, credit_line: 'Bay Area Air Quality Management District public records' },
  { source: 'census', display_name: 'US Census Bureau ACS and TIGER', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-10-30', terms_url: null, credit_line: 'US Census Bureau, American Community Survey 5-year estimates' },
  { source: 'census-boundaries', display_name: 'US Census Bureau 2025 cartographic boundaries (county lines on the map)', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-12-05', terms_url: 'https://www2.census.gov/geo/pdfs/maps-data/data/tiger/tgrshp2026/TGRSHP2026_TechDoc_Ch1.pdf', credit_line: 'US Census Bureau, 2025 Cartographic Boundary Files' },
  { source: 'carb-air-districts', display_name: 'CARB air district boundaries, as of March 2004 (air district lines on the map)', raw_publishable: false, derived_publishable: false, confirmed: false, checked_on: '2026-12-05', terms_url: 'https://gis.carb.arb.ca.gov/hosting/rest/services/California_Air_Resources_Board_Air_Districts_MIL1/MapServer/info/metadata', credit_line: 'California Air Resources Board, air district boundaries as of March 2004 (originally developed by Teale Data Center GIS Lab)' },
  { source: 'calrecycle', display_name: 'CalRecycle SWIS', raw_publishable: true, derived_publishable: true, confirmed: true, checked_on: '2026-10-30', terms_url: null, credit_line: 'CalRecycle Solid Waste Information System (SWIS)' },
];

const INSTRUMENTS = [
  { instrument: 'emit', source: 'emit-v2', restricted: false, perMonth: [0, 1, 1, 2], start: '2025-01', detectRate: { 'newby-island': 0.25, 'potrero-hills': 0.1 } },
  { instrument: 'sentinel2', source: 's2-local', restricted: false, perMonth: [0, 1, 1, 2], start: '2025-01', detectRate: {} },
  { instrument: 'tanager1', source: 'carbonmapper', restricted: true, perMonth: [0, 1, 1, 2], start: '2025-03', detectRate: { 'newby-island': 0.5, 'potrero-hills': 0.2 } },
  { instrument: 'aircraft', source: 'carbonmapper', restricted: true, perMonth: [0, 0, 0, 1], start: '2025-01', detectRate: { 'newby-island': 0.6, 'potrero-hills': 0.3 } },
];

function months(from, to) {
  const out = [];
  let [y, m] = from.split('-').map(Number);
  const [ty, tm] = to.split('-').map(Number);
  while (y < ty || (y === ty && m <= tm)) {
    out.push(`${y}-${String(m).padStart(2, '0')}`);
    m += 1;
    if (m > 12) { m = 1; y += 1; }
  }
  return out;
}

function passesAndPlumes(pub, through, siteList = SITES) {
  const passes = [];
  const plumes = [];
  for (const s of siteList) {
    const screen = siteList !== SITES;
    for (const inst of INSTRUMENTS) {
      // Sentinel-2 passes are built for the landfills studied in depth only.
      if (screen && inst.instrument === 'sentinel2') continue;
      for (const month of months(inst.start, through)) {
        const n = pick(inst.perMonth);
        const days = new Set();
        for (let k = 0; k < n; k += 1) {
          let day = 1 + Math.floor(rand() * 27);
          while (days.has(day)) day = 1 + Math.floor(rand() * 27);
          days.add(day);
          const acquired = `${month}-${String(day).padStart(2, '0')}T18:30:00Z`;
          const usable = rand() > 0.35;
          const detected = usable && rand() < (inst.detectRate[s.site_id] ?? (inst.instrument === 'emit' ? undefined : s.detect) ?? 0.02);
          const overpass_id = `${s.site_id}:${inst.instrument}:${acquired.slice(0, 10)}`;
          const q = detected ? Math.round(300 + rand() * 2500) : null;
          // Which figure valid_frac holds (ADR 0014). The public update was built before the
          // change and carries neither column; in the review update, Sentinel-2 passes use
          // Sen2Cor's share over the site, with the whole-tile figure kept beside it.
          const s2 = inst.instrument === 'sentinel2';
          const cloud = !pub.sen2cor ? { valid_frac_tile: null, valid_frac_source: null }
            : s2 ? { valid_frac_tile: day % 3 === 0 ? 0.55 : usable ? 0.8 : 0.3, valid_frac_source: 'site-sen2cor' }
            : { valid_frac_tile: null, valid_frac_source: 'scene' };
          passes.push({
            publish_id: pub.publish_id, overpass_id, site_id: s.site_id, instrument: inst.instrument, acquired_utc: acquired,
            usable, coverage_frac: usable ? 0.95 : 0.6, valid_frac: usable ? 0.9 : 0.4, ...cloud, coverage_source: inst.instrument === 'emit' ? 'cmr-granule' : inst.instrument === 'sentinel2' ? 's2-scene' : 'stac-footprint',
            detected, q_obs_kg_hr: q, n_plumes: detected ? 1 : 0, restricted: inst.restricted,
            ...(screen ? { public_scope: false } : {}),
          });
          if (detected) {
            plumes.push({
              publish_id: pub.publish_id, plume_id: `fx-${inst.instrument}-${s.site_id}-${acquired.slice(0, 10)}`, source: inst.source, instrument: inst.instrument,
              acquired_utc: acquired, lon: +(s.lon + (rand() - 0.5) * 0.006).toFixed(5), lat: +(s.lat + (rand() - 0.5) * 0.006).toFixed(5),
              q_kg_hr: inst.instrument === 'emit' ? null : q, q_sigma_kg_hr: inst.instrument === 'emit' ? null : Math.round(q * 0.3), site_id: s.site_id,
              attribution: rand() < 0.85 ? 'inside' : 'buffer', distance_m: 0, data_version: 'fixture', overpass_id, restricted: inst.restricted,
              region: s.region ?? 'bay-area', public_scope: (s.region ?? 'bay-area') === 'bay-area', site_public: !screen,
              new_in_update: pub.publish_id === 'fixture-review-0002' && acquired > '2026-09-01',
            });
          }
        }
      }
    }
  }
  return { passes, plumes };
}

const sites = PUBS.flatMap((pub) => SITES.map((s) => ({
  publish_id: pub.publish_id, site_id: s.site_id, name: s.name, city: s.city, county: s.county, operator: s.site_id === 'shoreline' ? 'City of Mountain View' : null,
  tier: 'pilot', status: s.status, swis_number: s.swis, ghgrp_facility_id: s.ghgrp, polygon_source: 'provisional 500 m buffer around the CalRecycle SWIS point',
  provisional: true, area_km2: 0.785, lon: s.lon, lat: s.lat, outline_geojson: circle(s.lon, s.lat, 500),
  region: 'bay-area', public_scope: true,
  air_district: 'Bay Area', air_district_confirmed: false, district_facility_id: null,
})));
sites.push(...SCREEN_SITES.map((s) => ({
  publish_id: REVIEW, site_id: s.site_id, name: s.name, city: s.city, county: s.county, operator: null,
  tier: 'screen', status: s.status, swis_number: s.swis, ghgrp_facility_id: s.ghgrp, polygon_source: 'CalRecycle LandfillBoundaries layer',
  provisional: false, area_km2: 1.767, lon: s.lon, lat: s.lat, outline_geojson: circle(s.lon, s.lat, 750),
  region: s.region, public_scope: false,
  air_district: s.district, air_district_confirmed: false, district_facility_id: null,
})));

const neighbours = PUBS.map((pub) => ({
  publish_id: pub.publish_id, neighbour_id: 'fx-compost-1', name: 'Sample compost facility (fixture)', kind: 'compost',
  nearest_site_id: 'newby-island', distance_m: 1800, source: 'fixture', geojson: { type: 'Point', coordinates: [-121.925, 37.465] },
}));

// Made-up county and air district lines (ADR 0040): two rectangles, not real outlines. Their
// source and date read as `mw publish boundaries` writes them, so the map's key can be checked.
const rect = (w, s, e, n) => ({ type: 'MultiPolygon', coordinates: [[[[w, s], [e, s], [e, n], [w, n], [w, s]]]] });
const BOUNDARIES = [
  { boundary_id: 'county-fixture', kind: 'county', name: 'Sample County (fixture)', source: 'US Census Bureau, 2025 Cartographic Boundary Files', as_of: null, geojson: rect(-122.2, 37.2, -121.6, 37.6) },
  { boundary_id: 'air-district-fixture', kind: 'air-district', name: 'Sample air district (fixture)', source: 'California Air Resources Board, air district boundaries as of March 2004 (originally developed by Teale Data Center GIS Lab)', as_of: '2004-03-01', geojson: rect(-122.9, 37.1, -121.4, 38.4) },
];

const gen1 = passesAndPlumes(PUBS[0], '2026-08');
seed = 20261030;
const gen2 = passesAndPlumes({ ...PUBS[1], sen2cor: true }, '2026-09');
// The screening landfills come from their own seed, after the rest, so adding or changing one
// leaves every other sample row as it was.
seed = 20261123;
const gen3 = passesAndPlumes({ ...PUBS[1], sen2cor: true }, '2026-09', SCREEN_SITES);
// The review update's refresh ran after Sentinel-2 passes moved to Sen2Cor's share over each
// site (ADR 0014); the public one ran before. The cloud model page reads which from the manifest.
RUNS.find((r) => r.run_id === 'fixture-refresh-2').manifest.steps = {
  coverage: { s2_site_share: gen2.passes.filter((p) => p.instrument === 'sentinel2').length, s2_tile_fallback: 0 },
};

const site_estimates = PUBS.flatMap((pub) => [
  { publish_id: pub.publish_id, model_run_id: 'fixture-model-1', site_id: 'newby-island', period: 'all', n_usable_overpasses: 61, n_detections: 19, f_med: 0.31, f_lo: 0.21, f_hi: 0.43, qbar_kg_hr_med: 1500, qbar_kg_hr_lo: 900, qbar_kg_hr_hi: 2600, e_t_yr_med: 4100, e_t_yr_lo: 1900, e_t_yr_hi: 8300, status: 'provisional', insufficient_reason: null, rhat_max: 1.004, ess_bulk_min: 812, divergences: 0, provisional: true, restricted: true },
  { publish_id: pub.publish_id, model_run_id: 'fixture-model-1', site_id: 'potrero-hills', period: 'all', n_usable_overpasses: 44, n_detections: 5, f_med: 0.11, f_lo: 0.05, f_hi: 0.22, qbar_kg_hr_med: 900, qbar_kg_hr_lo: 400, qbar_kg_hr_hi: 2100, e_t_yr_med: 870, e_t_yr_lo: 230, e_t_yr_hi: 3100, status: 'provisional', insufficient_reason: null, rhat_max: 1.006, ess_bulk_min: 640, divergences: 0, provisional: true, restricted: true },
  { publish_id: pub.publish_id, model_run_id: 'fixture-model-1', site_id: 'acme-fill', period: 'all', n_usable_overpasses: 14, n_detections: 1, f_med: 0.06, f_lo: 0.004, f_hi: 0.31, qbar_kg_hr_med: 300, qbar_kg_hr_lo: 60, qbar_kg_hr_hi: 1400, e_t_yr_med: 150, e_t_yr_lo: 3, e_t_yr_hi: 2900, status: 'insufficient_data', insufficient_reason: 'the 90% range is too wide (its top is more than 100 times its bottom)', rhat_max: 1.008, ess_bulk_min: 530, divergences: 0, provisional: false, restricted: false },
  { publish_id: pub.publish_id, model_run_id: 'fixture-model-1', site_id: 'sonoma-central', period: 'all', n_usable_overpasses: 7, n_detections: 0, f_med: null, f_lo: null, f_hi: null, qbar_kg_hr_med: null, qbar_kg_hr_lo: null, qbar_kg_hr_hi: null, e_t_yr_med: null, e_t_yr_lo: null, e_t_yr_hi: null, status: 'insufficient_data', insufficient_reason: 'fewer than 8 usable passes', rhat_max: null, ess_bulk_min: null, divergences: null, provisional: false, restricted: false },
  { publish_id: pub.publish_id, model_run_id: 'fixture-model-1', site_id: 'shoreline', period: 'all', n_usable_overpasses: 5, n_detections: 0, f_med: null, f_lo: null, f_hi: null, qbar_kg_hr_med: null, qbar_kg_hr_lo: null, qbar_kg_hr_hi: null, e_t_yr_med: null, e_t_yr_lo: null, e_t_yr_hi: null, status: 'insufficient_data', insufficient_reason: 'fewer than 8 usable passes', rhat_max: null, ess_bulk_min: null, divergences: null, provisional: false, restricted: false },
]);

// A screening fit beside the main one, on the review update only (ADR 0021, 0023): it pools the
// landfills studied in depth with two screened ones and supplies rows for those two alone.
const SCREENING_RUN = 'fixture-screening-1';
RUNS.push({
  run_id: SCREENING_RUN, kind: 'model', created_at: '2026-10-20T17:30:00Z', git_sha: 'fixture0', git_dirty: false, config_sha256: {}, versions: {},
  manifest: {
    note: 'sample',
    sites: ['acme-fill', 'altamont', 'keller-canyon', 'newby-island', 'potrero-hills', 'shoreline', 'sonoma-central'],
    instruments: ['aircraft', 'emit', 'tanager1'],
    instruments_left_out: { sentinel2: { reason: 'plume search not run', plume_sources: ['s2-local'], n_passes: 40, n_detections: 0 } },
    covariates: { names: ['north_valley'] },
    site_selection: { tiers: ['pilot', 'screen'], sites: [] },
  },
});
site_estimates.push(
  { publish_id: REVIEW, model_run_id: SCREENING_RUN, site_id: 'altamont', period: 'all', n_usable_overpasses: 26, n_detections: 5, f_med: 0.17, f_lo: 0.08, f_hi: 0.31, qbar_kg_hr_med: 350, qbar_kg_hr_lo: 160, qbar_kg_hr_hi: 800, e_t_yr_med: 520, e_t_yr_lo: 140, e_t_yr_hi: 1700, status: 'provisional', insufficient_reason: null, rhat_max: 1.005, ess_bulk_min: 700, divergences: 0, provisional: true, restricted: true, public_scope: false },
  { publish_id: REVIEW, model_run_id: SCREENING_RUN, site_id: 'keller-canyon', period: 'all', n_usable_overpasses: 12, n_detections: 0, f_med: 0.04, f_lo: 0.002, f_hi: 0.2, qbar_kg_hr_med: 280, qbar_kg_hr_lo: 50, qbar_kg_hr_hi: 1500, e_t_yr_med: 90, e_t_yr_lo: 2, e_t_yr_hi: 1300, status: 'insufficient_data', insufficient_reason: 'no plume was detected in 12 usable passes, so no estimate is given', rhat_max: 1.005, ess_bulk_min: 700, divergences: 0, provisional: true, restricted: true, public_scope: false },
);

const checks = PUBS.flatMap((pub) => [
  { publish_id: pub.publish_id, check_id: 'fx-check-1', site_id: 'newby-island', check_type: 'operator-repair', repair_kind: 'cover', date_start: '2025-05-12', date_end: '2025-05-30', date_confidence: 'week', description: 'Sample record: interim cover placed on the north slope.', source_doc: 'fixture-operator-log.pdf', source_doc_title: 'Sample operator log (fixture)', source_url: null, source_page: '3', entered_on: '2026-09-01' },
  { publish_id: pub.publish_id, check_id: 'fx-check-2', site_id: 'sonoma-central', check_type: 'air-district-notice', repair_kind: null, date_start: '2023-06-15', date_end: null, date_confidence: 'month', description: 'Sample record: a notice issued after a surface monitoring round.', source_doc: 'fixture-notice.pdf', source_doc_title: 'Notice of Violation (sample title, fixture)', source_url: 'https://www.baaqmd.gov/Rules-and-Compliance/Compliance-Assistance/Notices-of-Violations/NOVs-Issued', source_page: null, entered_on: '2026-09-01' },
]);

// One record at a screened landfill in another air district, on the review update only.
checks.push({ publish_id: REVIEW, check_id: 'fx-check-3', site_id: 'kiefer', check_type: 'air-district-inspection', repair_kind: null, date_start: '2026-02-10', date_end: null, date_confidence: 'exact', description: 'Sample record: a surface monitoring inspection.', source_doc: 'fixture-inspection.pdf', source_doc_title: 'Inspection report (sample title, fixture)', source_url: null, source_page: null, entered_on: '2026-09-01', public_scope: false });

const check_results = PUBS.flatMap((pub) => [
  { publish_id: pub.publish_id, check_run_id: 'fixture-repairs-1', check_id: 'fx-check-1', site_id: 'newby-island', call: 'inconclusive', effect_med: 0.12, effect_lo: -0.41, effect_hi: 0.63, change_pct_med: 12.7, change_pct_lo: -33.6, change_pct_hi: 87.8, de_t_yr_med: -520, de_t_yr_lo: -3600, de_t_yr_hi: 1700, p_decrease: 0.36, mde_pct: 75, n_before: 14, n_after: 16, controls: 'potrero-hills;sonoma-central', diag_ok: true, reason: '', evidence: 'weak', size: 'slight', colour: 'yellow', plain_reading: 'Methane rose about 13% (90% range -34% to 88%) after this record; weak evidence; this test could only have caught drops of 75% or more.', provisional: true, restricted: true },
  { publish_id: pub.publish_id, check_run_id: 'fixture-repairs-1', check_id: 'fx-check-2', site_id: 'sonoma-central', call: 'insufficient_data', effect_med: null, effect_lo: null, effect_hi: null, change_pct_med: null, change_pct_lo: null, change_pct_hi: null, de_t_yr_med: null, de_t_yr_lo: null, de_t_yr_hi: null, p_decrease: null, mde_pct: null, n_before: 3, n_after: 6, controls: '', diag_ok: null, reason: 'fewer than 5 overpasses in a window', evidence: 'none', size: null, colour: 'grey', plain_reading: 'Not enough passes before this record to test for a change.', provisional: false, restricted: false },
]);

const operator_reports = PUBS.flatMap((pub) => [
  { publish_id: pub.publish_id, site_id: 'newby-island', year: 2022, source: 'GHGRP', reported_ch4_t: 2345.6, reported_co2e_t: 58640, gwp_used: 25, gwp_confirmed: false, facility_id: '1006179', url: 'https://enviro.epa.gov/' },
  { publish_id: pub.publish_id, site_id: 'newby-island', year: 2023, source: 'GHGRP', reported_ch4_t: 2222.2, reported_co2e_t: 55555, gwp_used: 25, gwp_confirmed: false, facility_id: '1006179', url: 'https://enviro.epa.gov/' },
  { publish_id: pub.publish_id, site_id: 'potrero-hills', year: 2023, source: 'GHGRP', reported_ch4_t: 1234.5, reported_co2e_t: 30862, gwp_used: 25, gwp_confirmed: false, facility_id: '1007345', url: 'https://enviro.epa.gov/' },
  { publish_id: pub.publish_id, site_id: 'sonoma-central', year: 2023, source: 'GHGRP', reported_ch4_t: 987.6, reported_co2e_t: 24690, gwp_used: 25, gwp_confirmed: false, facility_id: '1004123', url: 'https://enviro.epa.gov/' },
]);

// Measures beside the methane estimate (ADR 0019): the catalogue as config/metrics.yaml words it,
// and made-up figures. Sonoma Central reports every year; Potrero Hills has one old combustion
// figure, so its recent years read "not reported"; Shoreline and Acme Fill have nothing on file.
const EPA_CAVEAT = 'Filed only by sites that report stationary combustion to EPA.';
const CATALOGUE = [
  { metric_id: 'epa_landfill_ch4', label: 'Methane from the landfill', caveat: "Calculated by the operator with EPA's method, not measured. EPA publishes it as tonnes of CO2 equivalent." },
  { metric_id: 'epa_combustion_biogenic_co2', label: 'Biogenic CO2 from burning fuel on site', caveat: `CO2 from burning landfill gas is counted here. ${EPA_CAVEAT}` },
  { metric_id: 'epa_combustion_co2', label: 'Other CO2 from burning fuel on site', caveat: `CO2 from fuel that EPA does not count as biogenic. ${EPA_CAVEAT}` },
  { metric_id: 'epa_combustion_ch4', label: 'Methane from burning fuel on site', caveat: EPA_CAVEAT },
  { metric_id: 'epa_combustion_n2o', label: 'Nitrous oxide from burning fuel on site', caveat: EPA_CAVEAT },
];
// The figures behind each landfill's reported methane (ADR 0031), worded as config/metrics.yaml
// words them. Their own source key gives them their own yearly table, after the GHGRP one.
const GHGRP_DETAIL_CATALOGUE = [
  { metric_id: "epa_hh_ch4_total", unit: "t CH4", label: "Reported total methane", caveat: "The operator's own total, calculated with EPA's method, not measured. It is the same total as \"Methane from the landfill\" in t CO2e, here in tonnes of methane as EPA publishes it. For a landfill with a gas collection system it is the result of one of EPA's two equations, HH-6 or HH-8, which the operator chooses." },
  { metric_id: "epa_hh_ch4_generated", unit: "t CH4", label: "Methane made, by EPA's model", caveat: "The operator's calculation with EPA's model of how buried waste breaks down (equation HH-1), from the tonnes of waste buried each year. It is a model, not a measurement." },
  { metric_id: "epa_hh_ch4_collected", unit: "t CH4", label: "Methane caught by the gas system", caveat: "The operator's calculation with EPA's equation HH-4, from its own meters' readings of gas flow and methane content. It is not measured by EPA or by this project. Only a landfill with a gas collection system reports it." },
  { metric_id: "epa_hh_collection_efficiency", unit: "fraction", label: "Share counted as caught", caveat: "The share of the methane made that the operator counts its gas system as catching, as a fraction: 0.75 means three quarters. It is the operator's estimate from EPA's set values for each kind of cover over the waste, not a measurement. In the rule as published from 2017 until EPA lowered the set values in 2024, the set value was 0.75 for areas with intermediate soil cover and gas collection, and 0.75 was to be used when the areas under each cover were not known." },
  { metric_id: "epa_hh_ch4_emitted_hh6", unit: "t CH4", label: "Methane emitted by equation HH-6, from the model", caveat: "The operator's calculation: the methane the model says the landfill makes, less the methane caught and destroyed, less a share of the rest taken up by the soil cover. When more is caught than the model gives, the rule has the operator start from the methane caught instead. This result is then small, and the rule has the operator report the result of equation HH-8." },
  { metric_id: "epa_hh_ch4_emitted_hh8", unit: "t CH4", label: "Methane emitted by equation HH-8, from the gas caught", caveat: "The operator's calculation: the methane caught is divided by the share counted as caught to give the methane made. What was not caught, less a share taken up by the soil cover, counts as emitted, with any caught methane that was not destroyed. Under the rule, the operator reports whichever of the two equations best represents the landfill." },
];
// Counts from Carbon Mapper's CO2 search (ADR 0024), worded as config/metrics.yaml words them.
// Their source's terms are not settled, so every count is restricted: a review build shows
// them and a public build must show no trace of the section.
const CO2_CATALOGUE = [
  { metric_id: 'cm_co2_passes', label: 'Days searched for CO2', caveat: 'Days on which a scene that Carbon Mapper searched for CO2 covered the landfill. A year with no figure was not searched.' },
  { metric_id: 'cm_co2_plumes', label: 'CO2 plumes found on or beside the landfill', caveat: 'Plumes that start on the landfill\'s outline or within 500 m of it, whatever source Carbon Mapper tagged them with. A plume beside a landfill can come from a neighbouring plant. This search picks up only very large CO2 sources, such as power plants, so "none found" does not mean no CO2.' },
];
// Counts of Carbon Mapper's older aircraft passes (ADR 0035), worded as config/metrics.yaml
// words them. Their source's terms are not settled either, so every count is restricted.
const HISTORY_CATALOGUE = [
  { metric_id: 'cm_history_passes', label: 'Days an aircraft flew over, 2016 to 2022', caveat: "Days on which a methane scene from AVIRIS-NG or the Global Airborne Observatory, the aircraft Carbon Mapper lists for these years, covered at least 80% of the landfill's outline, from 2016 to July 2022. These campaigns flew over a place on a few days in a few years, so a year with no figure was not flown over. These passes are older than the methane estimate on this page and are not part of it." },
  { metric_id: 'cm_history_plume_days', label: 'Days with a methane plume on or beside the landfill, 2016 to 2022', caveat: "Days on which Carbon Mapper listed at least one methane plume starting on the landfill's outline or within 500 m of it, under the rule the methane estimate uses: a plume tagged with another kind of source, or as close to a neighbouring source, is not counted. A flight that crossed only part of the landfill can find a plume; that day is counted here but not as a day flown over. A count of days is not an amount of gas." },
];
// Counts of days UNEP lists a plume (ADR 0059), worded as config/metrics.yaml words them. The
// source's terms are not confirmed, so every count is restricted.
const UNEP_CATALOGUE = [
  { metric_id: 'unep_plume_days', label: 'Days UNEP lists a methane plume at the landfill', caveat: "Days on which UNEP's list has at least one plume, from any satellite counted here, whose source UNEP places on the landfill's outline or within 500 m of it. Satellites whose single pixel is about as wide as that margin or wider are left out. UNEP credits a few of these plumes to NASA's own team. The newest year runs only to the day the list was read." },
  { metric_id: 'unep_plume_days_emit', label: 'of these, seen by EMIT', caveat: "EMIT is NASA's instrument on the space station. The methane estimate on this page also uses EMIT passes, read from other lists, so this is a second reading of some of the same scenes." },
  { metric_id: 'unep_plume_days_enmap', label: 'of these, seen by EnMAP', caveat: 'EnMAP is a German research satellite. Its passes are not part of the methane estimate on this page.' },
  { metric_id: 'unep_plume_days_not_in_cm', label: 'of these, with no Carbon Mapper plume that day', caveat: 'Days on which UNEP lists a plume at the landfill and Carbon Mapper lists none there. Carbon Mapper may not have looked that day: its list of EMIT scenes ends in August 2025.' },
];
// The estimate made from those older passes (ADR 0060), worded as config/metrics.yaml words it and
// restricted for the same reason.
const EARLIER_CATALOGUE = [
  { metric_id: 'cm_earlier_total', label: 'Annual methane above the floor, earlier period', unit: 't/yr', caveat: "Methane above the detection floor in daytime, clear skies, not the landfill's total. It is the middle value, with the 90% range beside it." },
  { metric_id: 'cm_earlier_share', label: 'Share of observed times emitting, earlier period', unit: '%', caveat: 'One share for the whole period. A pass on which Carbon Mapper lists a plume with no rate counts as a pass that saw nothing, which pulls this share down.' },
  { metric_id: 'cm_earlier_rate', label: 'Typical rate while emitting, earlier period', unit: 'kg/hr', caveat: null },
  { metric_id: 'cm_earlier_passes', label: 'Passes used, earlier period', unit: 'count', caveat: "Days on which one aircraft scene covered at least 80% of the landfill's outline. They fall in a few campaign weeks, so they are not evenly spread looks." },
  { metric_id: 'cm_earlier_passes_with_plume', label: 'Passes with a plume that has a rate, earlier period', unit: 'count', caveat: null },
];
// How each landfill is run, from EPA's landfill gas program file (ADR 0025), worded as
// config/metrics.yaml words it. The file is a list of current facts, so its rows carry the
// file's edition as their period.
const GAS_UNIT = 'million standard cubic feet a day';
const LMOP_CATALOGUE = [
  { metric_id: 'lmop_waste_in_place', unit: 'short tons', label: 'Waste in place', caveat: 'All the waste buried at the landfill so far, in short tons (2,000 pounds each). EPA does not update this figure every year.' },
  { metric_id: 'lmop_waste_in_place_year', unit: 'year', label: 'Year of the waste-in-place figure', caveat: 'Listed only where EPA gives the year.' },
  { metric_id: 'lmop_gas_system', unit: 'yes or no', label: 'Gas collection system in place', caveat: '"Yes" means a system that actively draws gas out of the landfill. EPA writes "No" where there is no system, where gas only vents or flares passively, or where the only wells are around the edge.' },
  { metric_id: 'lmop_gas_collected', unit: GAS_UNIT, label: 'Landfill gas collected', caveat: 'All of the gas the system draws out, not methane alone. It is not the amount the landfill makes, and it is not the amount that escapes.' },
  { metric_id: 'lmop_gas_flared', unit: GAS_UNIT, label: 'Landfill gas flared', caveat: 'Gas burned in flares. Where an energy project is running, EPA lists the gas burned in back-up flares.' },
  { metric_id: 'lmop_projects_running', unit: 'count', label: 'Energy projects running', caveat: "Projects that turn the landfill's gas into electricity, heat or fuel and that EPA lists as operational. Projects that have shut down or are only planned are not counted." },
  { metric_id: 'lmop_project_types', unit: 'list', label: 'Types of energy project running', caveat: 'As EPA names them.' },
];
// The state's score for the census tracts around a landfill (ADR 0026), worded as
// config/metrics.yaml words it. Context only (ADR 0020). The source's terms are not settled, so
// every figure is restricted: a review build shows them and a public build must show no trace
// of the section.
const CES_CATALOGUE = [
  { metric_id: 'ces_tract', unit: 'census tract', label: 'Census tract the landfill sits in', caveat: "The tract that holds the largest part of the landfill's outline, by its 2020 Census number." },
  { metric_id: 'ces_tract_population', unit: 'people', label: 'People living in that tract', caveat: "The 2024 five-year census estimate, as the state's file gives it." },
  { metric_id: 'ces_score_percentile', unit: 'percentile', label: 'CalEnviroScreen overall percentile of that tract', caveat: "The state scores every census tract by combining measures of pollution with measures of the people living there. A percentile of 70 means the tract scores higher than about 70% of California's tracts. A higher score means, by the state's method, more pollution burden and a population more vulnerable to it. The score counts solid waste sites near homes, so a landfill can be part of its own tract's score." },
  { metric_id: 'ces_pollution_percentile', unit: 'percentile', label: 'Pollution Burden percentile of that tract', caveat: "One of the two parts of the overall score: the state's measures of pollution in the tract from every kind of source, such as traffic, industry, pesticides and waste sites." },
  { metric_id: 'ces_population_percentile', unit: 'percentile', label: 'Population Characteristics percentile of that tract', caveat: "The other part of the overall score: the state's measures of the people living in the tract, such as poverty, education and the rates of certain illnesses." },
  { metric_id: 'ces_tracts_nearby', unit: 'count', label: 'Census tracts within 1 km of the outline', caveat: "Every tract with any part within 1 km of the landfill's outline, its own included." },
  { metric_id: 'ces_nearby_lowest', unit: 'percentile', label: 'Lowest overall percentile among those tracts', caveat: 'The lowest and the highest are given as the state publishes them for those tracts. Nothing is averaged across tracts.' },
  { metric_id: 'ces_nearby_highest', unit: 'percentile', label: 'Highest overall percentile among those tracts', caveat: null },
];
// The nearest air monitors to a landfill (ADR 0027), worded as config/metrics.yaml words it.
// Context only (ADR 0020). EPA's terms are open, so a public build shows these figures for the
// landfills it may show.
const AQS_CATALOGUE = [
  { metric_id: "aqs_pm25_monitor", unit: "monitor", label: "Nearest fine-particle monitor", caveat: "The closest monitor within 25 km of the landfill's outline that has a full year of readings its agency has certified to EPA, by the name and number EPA lists it under." },
  { metric_id: "aqs_pm25_distance", unit: "km", label: "Fine-particle monitor: distance from the landfill's outline", caveat: "A monitor measures the air where it stands. The further it is from the landfill, the less it says about the air beside the landfill." },
  { metric_id: "aqs_pm25_year", unit: "year", label: "Fine-particle monitor: year of its figure", caveat: "The newest year, among those the table names, that EPA marks complete and the monitor's agency has certified. Agencies certify at different times, so the year differs from monitor to monitor." },
  { metric_id: "aqs_pm25_days", unit: "days", label: "Fine-particle monitor: days measured in that year", caveat: "Some monitors take a reading every day and others on fewer, scheduled days." },
  { metric_id: "aqs_pm25_mean", unit: "µg/m³", label: "Fine particles (PM2.5) at that monitor, average over that year", caveat: "EPA's average of every measured day, in micrograms per cubic metre of air. Days EPA marks for events such as wildfire smoke are included. Fine particles come from many sources, such as traffic, wood burning and wildfires." },
  { metric_id: "aqs_no2_monitor", unit: "monitor", label: "Nearest nitrogen dioxide monitor", caveat: "Chosen the same way as the fine-particle monitor. It can be a different monitor." },
  { metric_id: "aqs_no2_distance", unit: "km", label: "Nitrogen dioxide monitor: distance from the landfill's outline", caveat: null },
  { metric_id: "aqs_no2_year", unit: "year", label: "Nitrogen dioxide monitor: year of its figure", caveat: null },
  { metric_id: "aqs_no2_days", unit: "days", label: "Nitrogen dioxide monitor: days measured in that year", caveat: null },
  { metric_id: "aqs_no2_mean", unit: "ppb", label: "Nitrogen dioxide (NO2) at that monitor, average over that year", caveat: "EPA's average of every measured hour, in parts per billion. Nitrogen dioxide comes mostly from burning fuel, so a monitor beside a busy road reads higher." },
];
// EPA's yearly index for the county a landfill is in (ADR 0037), worded as config/metrics.yaml
// words it. Context only (ADR 0020). EPA's terms are open, so a public build shows these
// figures for the landfills it may show.
const AQI_CATALOGUE = [
  { metric_id: 'aqi_county', unit: 'county', label: 'County the landfill is in', caveat: "EPA works out one index for the whole county from every monitor in it. It describes the county's air from every source, such as traffic, industry, farming, wood burning and wildfires. It is not a figure for the landfill." },
  { metric_id: 'aqi_year', unit: 'year', label: "Year of the county's figures", caveat: "The newest year, among those the table names, that EPA's file has a row for this county. Some counties have no row for recent years, so the year differs from county to county." },
  { metric_id: 'aqi_days', unit: 'days', label: 'Days in that year with an index value', caveat: 'Days on which a monitor in the county reported a reading to EPA. The figures below rest on these days only.' },
  { metric_id: 'aqi_median', unit: 'index', label: 'Median daily index value', caveat: "EPA's Air Quality Index is a daily number from 0 upward: a higher number means more pollution in the air that day. It is worked out only from the pollutants measured in the county that year, so a county that measured fewer of them can show a lower number for that reason alone. Half the days with a value were at or below the median." },
  { metric_id: 'aqi_p90', unit: 'index', label: '90th percentile of the daily index', caveat: 'Nine in ten days with a value were at or below this number.' },
  { metric_id: 'aqi_max', unit: 'index', label: 'Highest daily index value', caveat: 'The single highest day in the year. One day of wildfire smoke can set it.' },
  { metric_id: 'aqi_main_ozone', unit: 'days', label: 'Days ozone set the index', caveat: "Each day the index is set by whichever measured pollutant has the highest value. These counts say how often each one did. A zero can mean the pollutant was measured and never set the index, or that it was not measured in the county that year. EPA's file does not say which." },
  { metric_id: 'aqi_main_pm25', unit: 'days', label: 'Days fine particles (PM2.5) set the index', caveat: null },
  { metric_id: 'aqi_main_no2', unit: 'days', label: 'Days nitrogen dioxide (NO2) set the index', caveat: null },
  { metric_id: 'aqi_main_pm10', unit: 'days', label: 'Days coarser particles (PM10) set the index', caveat: null },
  { metric_id: 'aqi_main_co', unit: 'days', label: 'Days carbon monoxide (CO) set the index', caveat: null },
];
// Climate TRACE's modelled figures for a landfill (ADR 0053), worded as config/metrics.yaml
// words them. Stored as context, shown in their own section. The source is not confirmed (its
// estimates may draw on Carbon Mapper plumes), so every row is restricted: review build only.
const CT_CATALOGUE = [
  { metric_id: 'ct_source_name', unit: 'name', label: "Climate TRACE's name for the landfill", caveat: "This landfill was matched to Climate TRACE's record because the record's point lies inside the landfill's outline and the two names agree, or because a person checked the match against the record." },
  { metric_id: 'ct_release', unit: 'release', label: 'Climate TRACE data release', caveat: null },
  { metric_id: 'ct_ch4', unit: 't/yr', label: 'Methane, modelled by Climate TRACE', caveat: "Climate TRACE's estimate, not a measurement. For a landfill that reports to EPA, Climate TRACE starts from the methane the operator reported and repeats the last reported year in later years, so the figure for a recent year may be the operator's figure from an earlier year. Where plumes were seen from aircraft or satellites in at least five months, Climate TRACE scales its estimate to fit them. It covers a different quantity from this project's estimate and is not compared with it." },
  { metric_id: 'ct_ch4_confidence', unit: 'label', label: "Climate TRACE's confidence in its methane figure", caveat: "Climate TRACE's own label. Its method sets it from the figure's relative uncertainty: high below 0.5, medium from 0.5 to 1, low at 1 or more." },
  { metric_id: 'ct_nmvoc', unit: 't/yr', label: 'Non-methane volatile organic compounds (NMVOC), modelled by Climate TRACE', caveat: 'Climate TRACE works this out as a fixed share of its methane figure, the same share at every California landfill. It is not a separate estimate or a measurement.' },
  { metric_id: 'ct_pm25', unit: 't/yr', label: 'Fine particles (PM2.5), modelled by Climate TRACE', caveat: 'Climate TRACE works this out as a fixed share of its methane figure, the same share at every California landfill. It is not a separate estimate or a measurement.' },
];
// Published flights that measured a whole landfill (ADR 0058), worded as config/metrics.yaml words
// them. Guha et al. 2020 is open (CC BY-NC 4.0). The reports to CARB state no licence, so their
// rows are restricted: a public build must show no trace of them.
const FLIGHTS_CATALOGUE = [
  { metric_id: 'guha_flights', unit: "count", source: 'guha-2020-flights', label: "Flights that measured the whole landfill", caveat: "Each figure is the landfill's whole emission during one flight on one day. This project's estimates cover only methane above what plume-imaging instruments can detect, over other years and by another method. The two are not comparable one to one, and these flights are not part of any estimate here." },
  { metric_id: 'guha_flight_years', unit: "years", source: 'guha-2020-flights', label: "Years of those flights", caveat: null },
  { metric_id: 'guha_ch4_median', unit: "kg/hr", source: 'guha-2020-flights', label: "Middle value of the measured rates", caveat: "Given from two flights up. A few flights on chosen days do not make a yearly average." },
  { metric_id: 'guha_ch4_low', unit: "kg/hr", source: 'guha-2020-flights', label: "Lowest measured rate", caveat: null },
  { metric_id: 'guha_ch4_high', unit: "kg/hr", source: 'guha-2020-flights', label: "Highest measured rate", caveat: null },
  { metric_id: 'guha_flight_ch4', unit: "kg/hr", source: 'guha-2020-flights', label: "Methane from the whole landfill on the day of the flight", caveat: "The aircraft circles the landfill at rising heights and works out how much methane leaves the circle. Wind, hills and other sources upwind can make a figure too low or too high." },
  { metric_id: 'guha_flight_ch4_pm', unit: "kg/hr", source: 'guha-2020-flights', label: "Uncertainty of that rate, as published", caveat: "The plus-or-minus figure the authors give. It is not this project's 90% range." },
  { metric_id: 'guha_flight_report', unit: "publication", source: 'guha-2020-flights', label: "Publication", caveat: null },
  { metric_id: 'carb_flights', unit: "count", source: 'carb-flights', label: "Flights that measured the whole landfill", caveat: "Each figure is the landfill's whole emission during one flight on one day. This project's estimates cover only methane above what plume-imaging instruments can detect, over other years and by another method. The two are not comparable one to one, and these flights are not part of any estimate here. Flights that Guha et al. 2020 also list are left out here." },
  { metric_id: 'carb_flight_years', unit: "years", source: 'carb-flights', label: "Years of those flights", caveat: null },
  { metric_id: 'carb_ch4_median', unit: "kg/hr", source: 'carb-flights', label: "Middle value of the measured rates", caveat: "Given from two flights up. A few flights on chosen days do not make a yearly average." },
  { metric_id: 'carb_ch4_low', unit: "kg/hr", source: 'carb-flights', label: "Lowest measured rate", caveat: null },
  { metric_id: 'carb_ch4_high', unit: "kg/hr", source: 'carb-flights', label: "Highest measured rate", caveat: null },
  { metric_id: 'carb_flights_unusable', unit: "count", source: 'carb-flights', label: "Other flights the reports say not to use for figures", caveat: "Flights that were cut short, or that the wind or the ground kept from catching the whole plume. They are counted here and give no figure." },
  { metric_id: 'carb_flight_ch4', unit: "kg/hr", source: 'carb-flights', label: "Methane from the whole landfill on the day of the flight", caveat: "The aircraft circles the landfill at rising heights and works out how much methane leaves the circle. Wind, hills and other sources upwind can make a figure too low or too high." },
  { metric_id: 'carb_flight_ch4_pm', unit: "kg/hr", source: 'carb-flights', label: "Uncertainty of that rate, as published", caveat: "The plus-or-minus figure the authors give. It is not this project's 90% range." },
  { metric_id: 'carb_flight_report', unit: "publication", source: 'carb-flights', label: "Publication", caveat: null },
];
// The published table of plume flights (ADR 0066), worded as config/metrics.yaml words it. Its terms
// are not settled, so its rows are restricted: a public build must show no section for it.
const PLUME_FLIGHTS_CATALOGUE = [
  { metric_id: 'cusworth_days_flown', unit: "count", label: "Days flown over", caveat: "The study's own count. It can differ from this project's count of the same flights, which leaves out days when the aircraft covered only part of the landfill." },
  { metric_id: 'cusworth_days_with_plume', unit: "count", label: "Of these, days with a methane plume", caveat: null },
  { metric_id: 'cusworth_rate', unit: "kg/hr", label: "Average plume rate over the days flown", caveat: "Methane in the plumes the aircraft could see, not the landfill's total. Days with no plume count as zero. A few flights on chosen days do not make a yearly average." },
  { metric_id: 'cusworth_rate_pm', unit: "kg/hr", label: "Uncertainty of that average, as published", caveat: "The plus-or-minus figure the study gives. It is not this project's 90% range, and it does not cover how much the landfill changes from day to day." },
];
// Counts from the reports landfills file with EPA twice a year (ADR 0029), worded as
// config/metrics.yaml words them. A report covers a span of dates, so its rows carry that span
// as their period.
const WEBFIRE_CATALOGUE = [
  { metric_id: 'webfire_surface_over', label: 'Surface methane readings listed as over the limit', caveat: "The federal landfill rule has operators walk the landfill's surface with a methane detector and list each reading of 500 parts per million or more above the background level. The rule says such a reading is not by itself a breach of the limit, as long as the operator works on the spot and checks it again within the days the rule allows." },
  { metric_id: 'webfire_pressure_over', label: 'Wellhead pressure measurements listed as over the limit', caveat: 'A wellhead is the top of a gas well. The rule expects each one to be kept under suction, with exceptions such as a well that has been taken out of use.' },
  { metric_id: 'webfire_temperature_over', label: 'Wellhead temperature measurements listed as over the limit', caveat: 'The rule expects the gas at each wellhead to stay under 145 °F (62.8 °C), unless a higher figure has been approved for that well.' },
  { metric_id: 'webfire_wells_added', label: 'Gas wells or extensions listed as added', caveat: 'Wells and extensions of the gas collection system that the operator listed as installed. Each row the operator listed is counted once.' },
];
// Yearly counts from the air district's table of the notices it has issued (ADR 0032), worded
// as config/metrics.yaml words them. The source's terms are not settled, so every count is
// restricted: a review build shows them and a public build must show no trace of the section.
const NOTICES_CATALOGUE = [
  { metric_id: 'district_notices', label: 'Notices the air district issued', caveat: "A notice is the air district's statement that it believes one of its rules was broken. The operator can contest it, and it can be corrected or settled; it is not a finding by this project. Counted by the day each notice was issued. Notices the district later cancelled are left out, so a count can change as notices are settled or cancelled." },
  { metric_id: 'district_notices_landfill_gas', label: 'Of these, notices citing the landfill gas rule', caveat: "Notices that cite the air district's Regulation 8, Rule 34, its rule for collecting and controlling landfill gas and for methane at the landfill's surface." },
];
// CalRecycle SWIS (ADR 0051), worded as config/metrics.yaml words them. The inspection counts'
// terms are not settled, so they are restricted (review copy only); the landfill details are
// open, and the facts about the inspections on file are restricted with the counts. Made-up figures: Newby Island has five counted years, with "none listed" where the
// records list none, and every detail; Sonoma Central has details only, some left blank;
// Shoreline has nothing on file.
const SWIS_INSPECTIONS_CATALOGUE = [
  { metric_id: "swis_inspections", unit: "count", label: "Inspections of the landfill listed", caveat: "Inspections by the landfill's local enforcement agency, a county or city office that inspects it under the state's solid waste standards, as listed in CalRecycle's records. Inspections of other operations on the same site, such as a transfer station, are not counted. Agencies post most inspections within a month of the visit; a few take months." },
  { metric_id: "swis_inspections_not_met", unit: "count", label: "Of these, inspections where the inspector noted a state standard as not met", caveat: "The inspector's note on the day of the inspection. The operator can correct what was noted, and a note is not a finding by this project. One inspection is counted once, however many items were noted at it." },
  { metric_id: "swis_inspections_concern", unit: "count", label: "Of these, inspections where the inspector noted an area of concern", caveat: "CalRecycle's records list areas of concern apart from standards noted as not met." },
  { metric_id: "swis_inspections_gas_item", unit: "count", label: "Of these, inspections with a noted item under a landfill gas standard", caveat: "An item of either kind whose standard is about landfill gas. The state's gas standards (Title 27, sections 20917 to 20939) set limits for methane at the edge of the landfill, read at probes, and inside buildings on the site, and cover the gas control system. They are not a survey of methane at the landfill's surface, which other rules cover." },
];
const SWIS_DETAILS_CATALOGUE = [
  { metric_id: "swis_operational_status", unit: "as listed", label: "Operational status", caveat: null },
  { metric_id: "swis_regulatory_status", unit: "as listed", label: "Regulatory status", caveat: null },
  { metric_id: "swis_cease_date", unit: "date", label: "Date the landfill stopped, or is expected to stop, taking waste", caveat: null },
  { metric_id: "swis_cease_date_kind", unit: "as listed", label: "Kind of date", caveat: "Whether the date above is the actual date or an estimate, as SWIS lists it." },
  { metric_id: "swis_inspection_frequency", unit: "as listed", label: "How often the landfill is to be inspected", caveat: null },
  { metric_id: "swis_permitted_throughput", unit: "as listed", label: "Most waste the permit allows", caveat: "A limit set in the landfill's permit, not the amount it takes in." },
  { metric_id: "swis_permitted_capacity", unit: "as listed", label: "Capacity the permit allows", caveat: null },
  { metric_id: "swis_remaining_capacity", unit: "as listed", label: "Capacity remaining", caveat: "As reported on the date in the next line, not as of today." },
  { metric_id: "swis_remaining_capacity_date", unit: "date", label: "Date of the capacity remaining", caveat: null },
  { metric_id: "swis_total_acres", unit: "acres", label: "Area of the site", caveat: null },
  { metric_id: "swis_disposal_acres", unit: "acres", label: "Area permitted for waste", caveat: null },
];
const SWIS_ON_FILE_CATALOGUE = [
  { metric_id: "swis_inspections_on_file", unit: "count", label: "Inspections of the landfill on file", caveat: "Published inspections of the landfill activity, in every year SWIS lists." },
  { metric_id: "swis_first_inspection", unit: "date", label: "Oldest inspection on file", caveat: null },
  { metric_id: "swis_newest_inspection", unit: "date", label: "Newest inspection on file", caveat: "Agencies post most inspections within a month of the visit, so the newest may be a few weeks old." },
];
const SWIS_YEARS = [
  ['newby-island', '2025', [12, 2, 3, 1]],
  ['newby-island', '2024', [12, 1, null, null]],
  ['newby-island', '2023', [11, null, 2, 2]],
  ['newby-island', '2022', [12, null, null, null]],
  ['newby-island', '2021', [10, 3, 1, 1]],
];
const SWIS_COUNT_ROWS = SWIS_YEARS.flatMap(([site_id, period, counts]) =>
  SWIS_INSPECTIONS_CATALOGUE.map((m, i) => [site_id, period, m.metric_id, counts[i] ?? null, counts[i] == null ? 'none listed' : null]));
const SWIS_DETAILS = [
  ['newby-island', 9001, 9101, {
    swis_operational_status: [null, 'Active'], swis_regulatory_status: [null, 'Permitted'],
    swis_cease_date: [null, '2041-01-01'], swis_cease_date_kind: [null, 'Estimate'],
    swis_inspection_frequency: [null, 'Monthly'], swis_permitted_throughput: [null, '4,000 tons per day'],
    swis_permitted_capacity: [null, '50,000,000 cubic yards'], swis_remaining_capacity: [null, '20,000,000 cubic yards'],
    swis_remaining_capacity_date: [null, '2024-01-31'], swis_total_acres: [300.5, null], swis_disposal_acres: [250, null],
  }],
  ['sonoma-central', 9002, 9102, {
    swis_operational_status: [null, 'Active'], swis_regulatory_status: [null, 'Permitted'],
    swis_inspection_frequency: [null, 'Monthly'], swis_total_acres: [400, null],
  }],
];
const SWIS_DETAIL_ROWS = SWIS_DETAILS.flatMap(([site_id, swisId, activityId, figures]) =>
  Object.entries(figures).map(([metric_id, [value, value_text]]) => [site_id, swisId, activityId, metric_id, value, value_text]));
const swisDetailUnit = new Map(SWIS_DETAILS_CATALOGUE.map((m) => [m.metric_id, m.unit]));
// The facts about Newby Island's inspections on file: restricted, as the counts are.
const SWIS_ON_FILE_ROWS = [
  ['newby-island', 'swis_inspections_on_file', 400, null],
  ['newby-island', 'swis_first_inspection', null, '1993-01-05'],
  ['newby-island', 'swis_newest_inspection', null, '2026-09-30'],
];
const swisOnFileUnit = new Map(SWIS_ON_FILE_CATALOGUE.map((m) => [m.metric_id, m.unit]));
// The air pollutants a landfill's facility record lists in CARB's emission inventory (ADR 0033),
// worded as config/metrics.yaml words them. One inventory year, shown as a list.
const CARB_TONS = 'short tons/yr';
const CARB_CATALOGUE = [
  { metric_id: 'carb_facility_record', unit: 'text', source: 'carb-criteria', label: 'Facility record', caveat: "The record's name, address, facility number and air district as CARB lists them. One record can cover more of the site than the landfill, such as a recycling yard; separate records at the same address, such as an energy plant, are not added in." },
  { metric_id: 'carb_tog', unit: CARB_TONS, source: 'carb-criteria', label: 'Total organic gases (TOG)', caveat: 'All gases made of carbon and hydrogen, with or without other elements. Methane is included.' },
  { metric_id: 'carb_rog', unit: CARB_TONS, source: 'carb-criteria', label: 'Reactive organic gases (ROG)', caveat: 'Organic gases without methane, ethane and a few other slow-reacting gases.' },
  { metric_id: 'carb_co', unit: CARB_TONS, source: 'carb-criteria', label: 'Carbon monoxide (CO)', caveat: null },
  { metric_id: 'carb_nox', unit: CARB_TONS, source: 'carb-criteria', label: 'Nitrogen oxides (NOx)', caveat: 'Mostly nitric oxide and nitrogen dioxide, counted as nitrogen dioxide.' },
  { metric_id: 'carb_sox', unit: CARB_TONS, source: 'carb-criteria', label: 'Sulfur oxides (SOx)', caveat: 'Sulfur dioxide and sulfur trioxide, counted as sulfur dioxide.' },
  { metric_id: 'carb_pm10', unit: CARB_TONS, source: 'carb-criteria', label: 'Particles 10 micrometres across or smaller (PM10)', caveat: null },
  { metric_id: 'carb_pm25', unit: CARB_TONS, source: 'carb-criteria', label: 'Fine particles, 2.5 micrometres across or smaller (PM2.5)', caveat: null },
  ...[
    ['carb_h2s', 'Hydrogen sulfide'],
    ['carb_benzene', 'Benzene'],
    ['carb_vinyl_chloride', 'Vinyl chloride (chloroethene)'],
    ['carb_toluene', 'Toluene (methylbenzene)'],
    ['carb_xylenes', 'Xylenes (dimethylbenzenes)'],
    ['carb_ethylbenzene', 'Ethylbenzene'],
    ['carb_perc', 'Perc (tetrachloroethylene)'],
    ['carb_hexane', 'Hexane'],
  ].map(([metric_id, label]) => ({ metric_id, unit: 'lb/yr', source: 'carb-toxics', label, caveat: null })),
];
// EPA's National Emissions Inventory for the same kind of record (ADR 0050), worded as
// config/metrics.yaml words them. One inventory year, shown as a list; the source is open.
const NEI_TONS = 'short tons/yr';
const NEI_CATALOGUE = [
  { metric_id: 'nei_facility_record', unit: 'text', source: 'epa-nei-criteria', label: 'Facility record', caveat: "The record's name, address and EPA facility number as the inventory lists them, with the state's own facility key. Separate records at the same address, such as an energy plant, are not added in." },
  { metric_id: 'nei_voc', unit: NEI_TONS, source: 'epa-nei-criteria', label: 'Volatile organic compounds (VOC)', caveat: "Organic gases that take part in forming smog. EPA's definition (40 CFR 51.100(s)) leaves out methane, ethane and some other slow-reacting gases, so this is not the landfill's methane." },
  { metric_id: 'nei_co', unit: NEI_TONS, source: 'epa-nei-criteria', label: 'Carbon monoxide (CO)', caveat: null },
  { metric_id: 'nei_nox', unit: NEI_TONS, source: 'epa-nei-criteria', label: 'Nitrogen oxides (NOx)', caveat: null },
  { metric_id: 'nei_so2', unit: NEI_TONS, source: 'epa-nei-criteria', label: 'Sulfur dioxide (SO2)', caveat: null },
  { metric_id: 'nei_pm10', unit: NEI_TONS, source: 'epa-nei-criteria', label: 'Particles 10 micrometres across or smaller (PM10)', caveat: "EPA's primary figure: particles emitted as particles, plus those that form from the exhaust as it cools." },
  { metric_id: 'nei_pm25', unit: NEI_TONS, source: 'epa-nei-criteria', label: 'Fine particles, 2.5 micrometres across or smaller (PM2.5)', caveat: "EPA's primary figure: particles emitted as particles, plus those that form from the exhaust as it cools." },
  ...[
    ['nei_vinyl_chloride', 'Vinyl chloride (chloroethene)', null],
    ['nei_h2s', 'Hydrogen sulfide', "Not on EPA's list of hazardous air pollutants; the inventory carries it as another pollutant."],
    ['nei_hexane', 'Hexane', null],
    ['nei_perc', 'Perc (tetrachloroethylene)', null],
    ['nei_ethylbenzene', 'Ethylbenzene', null],
    ['nei_tce', 'Trichloroethylene', null],
    ['nei_edc', 'Ethylene dichloride (1,2-dichloroethane)', null],
  ].map(([metric_id, label, caveat]) => ({ metric_id, unit: 'lb/yr', source: 'epa-nei-toxics', label, caveat })),
];
// Yearly counts from CARB's satellite methane dashboard (ADR 0034), worded as
// config/metrics.yaml words them. The source's terms are not settled, so every count is
// restricted: a review build shows them and a public build must show no trace of the section.
const CALSMP_CATALOGUE = [
  { metric_id: 'carb_plume_events', label: 'Plumes seen by satellite that CARB told the operator about', caveat: "Plume events on the state air board's satellite methane dashboard placed at this landfill, counted by the day the satellite saw each one; two plumes seen in one pass are two events. A 0 means the dashboard lists none that year, not that there was no plume: the satellites look only at chosen areas, on some days, and see only large plumes. The plume sizes the dashboard shows come from its data provider and are not repeated here." },
  { metric_id: 'carb_plume_events_repair', label: 'Of these, the operator reported a repair, done or under way', caveat: "CARB's note says the operator repaired the source, or that repairs were in progress. This is the operator's own statement to the state, not a finding by CARB or by this project. One plume can carry more than one kind of answer." },
  { metric_id: 'carb_plume_events_no_exceedance', label: 'Of these, the operator reported finding no exceedance', caveat: "CARB's note says the operator checked and found no reading over the rule's limit, or one below it. This is the operator's own statement to the state, not a finding by CARB or by this project." },
  { metric_id: 'carb_plume_events_temporary', label: 'Of these, the operator reported a temporary activity', caveat: "CARB's note says the operator put the plume down to a temporary activity on the day it was seen, such as work on the landfill. This is the operator's own statement to the state." },
  { metric_id: 'carb_plume_events_no_answer', label: 'Of these, no answer from the operator listed yet', caveat: "CARB's note says only that it told the operator. An answer may be added later, so this count can fall from one copy to the next." },
];
// The State Water Board's water-monitoring records (ADR 0052), as config/metrics.yaml words them.
const WATER_CATALOGUE = [
  { metric_id: 'water_record', unit: 'text', label: 'Land disposal record', caveat: 'The record\'s name, street and town, its GeoTracker number and the regional water board in charge, as the State Water Board lists them.' },
  { metric_id: 'water_status', unit: 'text', label: 'Case status', caveat: "In the State Water Board's own words." },
  { metric_id: 'water_points', unit: 'count', label: 'Wells and sampling points listed', caveat: "Points listed under the record in the state's groundwater database (GAMA). The landfill may have more points than this." },
  { metric_id: 'water_pfas_year', unit: 'year', label: 'Newest year with a PFAS test on file', caveat: "PFAS are a large family of man-made chemicals. They are the only substances whose tests the board's open files list." },
  { metric_id: 'water_pfas_samples', unit: 'count', label: 'PFAS samples on file for that year', caveat: 'Each point sampled on each day counts once.' },
  { metric_id: 'water_pfas_substances', unit: 'count', label: 'PFAS substances tested for that year', caveat: "The board's files list only substances its database has standardised, so the laboratory may have tested for more." },
];
const metric_catalogue = PUBS.flatMap((pub) => [
  ...CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, unit: 't CO2e', kind: 'reported', source: 'ghgrp', sort_order: i + 1,
  })),
  ...GHGRP_DETAIL_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'reported', source: 'ghgrp-detail', sort_order: CATALOGUE.length + i + 1,
  })),
  ...CO2_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, unit: 'count', kind: 'observed', source: 'carbonmapper-co2', sort_order: CATALOGUE.length + GHGRP_DETAIL_CATALOGUE.length + i + 1,
  })),
  ...LMOP_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'reported', source: 'epa-lmop', sort_order: CATALOGUE.length + GHGRP_DETAIL_CATALOGUE.length + CO2_CATALOGUE.length + i + 1,
  })),
  ...CES_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'context', source: 'calenviroscreen', sort_order: CATALOGUE.length + GHGRP_DETAIL_CATALOGUE.length + CO2_CATALOGUE.length + LMOP_CATALOGUE.length + i + 1,
  })),
  ...AQS_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'context', source: 'epa-aqs', sort_order: CATALOGUE.length + GHGRP_DETAIL_CATALOGUE.length + CO2_CATALOGUE.length + LMOP_CATALOGUE.length + CES_CATALOGUE.length + i + 1,
  })),
  ...WEBFIRE_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, unit: 'count', kind: 'reported', source: 'epa-webfire', sort_order: CATALOGUE.length + GHGRP_DETAIL_CATALOGUE.length + CO2_CATALOGUE.length + LMOP_CATALOGUE.length + CES_CATALOGUE.length + AQS_CATALOGUE.length + i + 1,
  })),
  ...NOTICES_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, unit: 'count', kind: 'reported', source: 'baaqmd-notices', sort_order: CATALOGUE.length + GHGRP_DETAIL_CATALOGUE.length + CO2_CATALOGUE.length + LMOP_CATALOGUE.length + CES_CATALOGUE.length + AQS_CATALOGUE.length + WEBFIRE_CATALOGUE.length + i + 1,
  })),
  ...CARB_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'reported', sort_order: CATALOGUE.length + GHGRP_DETAIL_CATALOGUE.length + CO2_CATALOGUE.length + LMOP_CATALOGUE.length + CES_CATALOGUE.length + AQS_CATALOGUE.length + WEBFIRE_CATALOGUE.length + NOTICES_CATALOGUE.length + i + 1,
  })),
  ...NEI_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'reported', sort_order: CATALOGUE.length + GHGRP_DETAIL_CATALOGUE.length + CO2_CATALOGUE.length + LMOP_CATALOGUE.length + CES_CATALOGUE.length + AQS_CATALOGUE.length + WEBFIRE_CATALOGUE.length + NOTICES_CATALOGUE.length + CARB_CATALOGUE.length + i + 1,
  })),
  ...CALSMP_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, unit: 'count', kind: 'reported', source: 'carb-calsmp', sort_order: CATALOGUE.length + GHGRP_DETAIL_CATALOGUE.length + CO2_CATALOGUE.length + LMOP_CATALOGUE.length + CES_CATALOGUE.length + AQS_CATALOGUE.length + WEBFIRE_CATALOGUE.length + NOTICES_CATALOGUE.length + CARB_CATALOGUE.length + NEI_CATALOGUE.length + i + 1,
  })),
  ...HISTORY_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, unit: 'count', kind: 'observed', source: 'carbonmapper-history', sort_order: 1000 + i + 1,
  })),
  ...UNEP_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, unit: 'count', kind: 'observed', source: 'unep-plumes', sort_order: 3000 + i + 1,
  })),
  ...PLUME_FLIGHTS_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'context', source: 'cusworth-2024-flights', sort_order: 4000 + i + 1,
  })),
  ...EARLIER_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'observed', source: 'carbonmapper-history', sort_order: 2000 + i + 1,
  })),
  ...AQI_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'context', source: 'epa-aqi', sort_order: 1000 + HISTORY_CATALOGUE.length + i + 1,
  })),
  ...WATER_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'reported', source: 'geotracker', sort_order: 1000 + HISTORY_CATALOGUE.length + AQI_CATALOGUE.length + i + 1,
  })),
  ...CT_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'context', source: 'climate-trace', sort_order: 1000 + HISTORY_CATALOGUE.length + AQI_CATALOGUE.length + WATER_CATALOGUE.length + i + 1,
  })),
  ...FLIGHTS_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'context', sort_order: 1000 + HISTORY_CATALOGUE.length + AQI_CATALOGUE.length + WATER_CATALOGUE.length + CT_CATALOGUE.length + i + 1,
  })),
  ...SWIS_INSPECTIONS_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'reported', source: 'calrecycle-inspections', sort_order: 1000 + HISTORY_CATALOGUE.length + AQI_CATALOGUE.length + WATER_CATALOGUE.length + CT_CATALOGUE.length + i + 1,
  })),
  ...SWIS_DETAILS_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'reported', source: 'calrecycle-site-details', sort_order: 1000 + HISTORY_CATALOGUE.length + AQI_CATALOGUE.length + WATER_CATALOGUE.length + CT_CATALOGUE.length + SWIS_INSPECTIONS_CATALOGUE.length + i + 1,
  })),
  ...SWIS_ON_FILE_CATALOGUE.map((m, i) => ({
    publish_id: pub.publish_id, ...m, kind: 'reported', source: 'calrecycle-inspections-on-file', sort_order: 1000 + HISTORY_CATALOGUE.length + AQI_CATALOGUE.length + WATER_CATALOGUE.length + CT_CATALOGUE.length + SWIS_INSPECTIONS_CATALOGUE.length + SWIS_DETAILS_CATALOGUE.length + i + 1,
  })),
]);
// Made-up counts from made-up reports. Newby Island has two reports, one with a kind the
// operator listed nothing for; Sonoma Central's one report gives a period that ends before it
// starts, kept as written; Kiefer (a screened landfill, review copy only) comes through a
// match nobody has checked by hand; the other landfills have no report on file.
const WEBFIRE_REPORTS = [
  ['newby-island', '900001', true, '2025-02-01/2025-07-31', [1234, 8, 2, null]],
  ['newby-island', '900002', true, '2025-08-01/2026-01-31', [12, 30, null, 4]],
  ['sonoma-central', '900003', true, '2026-06-01/2025-11-30', [5, null, null, 1]],
  ['kiefer', '900004', false, '2025-07-01/2025-12-31', [40, 3, 1, 2]],
];
const WEBFIRE_ROWS = WEBFIRE_REPORTS.flatMap(([site_id, document, confirmed, period, counts]) =>
  WEBFIRE_CATALOGUE.map((m, i) => [site_id, document, confirmed, period, m.metric_id, counts[i], counts[i] == null ? 'none listed' : null]));
// Made-up yearly counts of the air district's notices. Newby Island has a year with none (a
// true 0: the table covers the whole year); Shoreline comes through a match nobody has checked
// by hand; Altamont (a screened landfill, review copy only) has one year; the other landfills
// are not matched.
const NOTICE_YEARS = [
  ['newby-island', true, '2022', [4, 2]],
  ['newby-island', true, '2023', [0, 0]],
  ['newby-island', true, '2024', [7, 3]],
  ['newby-island', true, '2025', [2, 1]],
  ['shoreline', false, '2024', [0, 0]],
  ['shoreline', false, '2025', [5, 1]],
  ['altamont', true, '2025', [1, 1]],
];
const NOTICE_ROWS = NOTICE_YEARS.flatMap(([site_id, confirmed, period, counts]) =>
  NOTICES_CATALOGUE.map((m, i) => [site_id, confirmed, period, m.metric_id, counts[i]]));
// Made-up yearly counts from CARB's satellite methane dashboard: plumes, then of these a repair,
// no exceedance, a temporary activity, no answer yet. Newby Island has one covered year;
// Potrero Hills has plumes only in a year not yet covered, so its covered year is a true 0;
// Kiefer (a screened landfill, review copy only) has one year; the dashboard lists nothing at
// the other landfills, so they get no row.
const CALSMP_YEARS = [
  ['newby-island', '2025', [3, 1, 1, 0, 1]],
  ['potrero-hills', '2025', [0, 0, 0, 0, 0]],
  ['kiefer', '2025', [2, 0, 1, 1, 0]],
];
const CALSMP_ROWS = CALSMP_YEARS.flatMap(([site_id, period, counts]) =>
  CALSMP_CATALOGUE.map((m, i) => [site_id, period, m.metric_id, counts[i]]));
// Made-up figures. Newby Island has every figure; the state gives Sonoma Central's own tract no
// score, so only its neighbours' range is listed; Kiefer (a screened landfill, review copy
// only) has a provisional outline; the other landfills have nothing on file.
const CES_ROWS = [
  ['newby-island', '06085000001', true, 'ces_tract', null, '06085000001'],
  ['newby-island', '06085000001', true, 'ces_tract_population', 1500, null],
  ['newby-island', '06085000001', true, 'ces_score_percentile', 61.5432, null],
  ['newby-island', '06085000001', true, 'ces_pollution_percentile', 72.5, null],
  ['newby-island', '06085000001', true, 'ces_population_percentile', 44.5, null],
  ['newby-island', '06085000001', true, 'ces_tracts_nearby', 3, null],
  ['newby-island', '06085000001', true, 'ces_nearby_lowest', 35.0499, null],
  ['newby-island', '06085000001', true, 'ces_nearby_highest', 61.5432, null],
  ['sonoma-central', '06097000002', true, 'ces_tract', null, '06097000002'],
  ['sonoma-central', '06097000002', true, 'ces_tract_population', 40, null],
  ['sonoma-central', '06097000002', true, 'ces_pollution_percentile', 22.5, null],
  ['sonoma-central', '06097000002', true, 'ces_tracts_nearby', 2, null],
  ['sonoma-central', '06097000002', true, 'ces_nearby_lowest', 18.5, null],
  ['sonoma-central', '06097000002', true, 'ces_nearby_highest', 18.5, null],
  ['kiefer', '06067000003', false, 'ces_tract', null, '06067000003'],
  ['kiefer', '06067000003', false, 'ces_tract_population', 1800, null],
  ['kiefer', '06067000003', false, 'ces_score_percentile', 40, null],
  ['kiefer', '06067000003', false, 'ces_tracts_nearby', 2, null],
  ['kiefer', '06067000003', false, 'ces_nearby_lowest', 12.5, null],
  ['kiefer', '06067000003', false, 'ces_nearby_highest', 40, null],
];
const cesUnit = new Map(CES_CATALOGUE.map((m) => [m.metric_id, m.unit]));
// Made-up figures at made-up monitors. Newby Island has a monitor for both pollutants, from
// different years; Sonoma Central has no fine-particle monitor close enough; Kiefer (a screened
// landfill, review copy only) has a provisional outline; the other landfills have no monitor
// close enough for either.
const AQS_ROWS = [
  ['newby-island', '06-085-9001-88101-3', true, 'aqs_pm25_monitor', null, 'Sample Street (06-085-9001)'],
  ['newby-island', '06-085-9001-88101-3', true, 'aqs_pm25_distance', 12.0412, null],
  ['newby-island', '06-085-9001-88101-3', true, 'aqs_pm25_year', 2024, null],
  ['newby-island', '06-085-9001-88101-3', true, 'aqs_pm25_days', 355, null],
  ['newby-island', '06-085-9001-88101-3', true, 'aqs_pm25_mean', 8.0449, null],
  ['newby-island', '06-085-9001-42602-1', true, 'aqs_no2_monitor', null, 'Sample Street (06-085-9001)'],
  ['newby-island', '06-085-9001-42602-1', true, 'aqs_no2_distance', 12.0412, null],
  ['newby-island', '06-085-9001-42602-1', true, 'aqs_no2_year', 2022, null],
  ['newby-island', '06-085-9001-42602-1', true, 'aqs_no2_days', 359, null],
  ['newby-island', '06-085-9001-42602-1', true, 'aqs_no2_mean', 9.5, null],
  ['sonoma-central', '06-097-9002-42602-1', true, 'aqs_no2_monitor', null, 'Example Avenue (06-097-9002)'],
  ['sonoma-central', '06-097-9002-42602-1', true, 'aqs_no2_distance', 3, null],
  ['sonoma-central', '06-097-9002-42602-1', true, 'aqs_no2_year', 2022, null],
  ['sonoma-central', '06-097-9002-42602-1', true, 'aqs_no2_days', 362, null],
  ['sonoma-central', '06-097-9002-42602-1', true, 'aqs_no2_mean', 3.6, null],
  ['kiefer', '06-067-9003-88101-3', false, 'aqs_pm25_monitor', null, 'Test Road (06-067-9003)'],
  ['kiefer', '06-067-9003-88101-3', false, 'aqs_pm25_distance', 2.5, null],
  ['kiefer', '06-067-9003-88101-3', false, 'aqs_pm25_year', 2025, null],
  ['kiefer', '06-067-9003-88101-3', false, 'aqs_pm25_days', 30, null],
  ['kiefer', '06-067-9003-88101-3', false, 'aqs_pm25_mean', 6.25, null],
];
const aqsUnit = new Map(AQS_CATALOGUE.map((m) => [m.metric_id, m.unit]));
// Made-up figures for made-up county rows. Newby Island's county is listed for 2024 and Sonoma
// Central's for 2025; Potrero Hills' county has no row in any year searched, so only its name
// is given; Kiefer (a screened landfill, review copy only) has a provisional outline, which the
// county does not depend on; the other landfills have nothing on file.
const AQI_COUNTIES = [
  ['newby-island', 'Santa Clara County', '06-085', [2024, 360, 45, 62, 108, 30, 320, 10, 0, 0]],
  ['sonoma-central', 'Sonoma County', '06-097', [2025, 365, 12, 20, 41, 0, 0, 0, 365, 0]],
  ['potrero-hills', 'Solano County', '06-095', null],
  ['kiefer', 'Sacramento County', '06-067', [2025, 365, 50, 70, 120, 200, 165, 0, 0, 0]],
];
const AQI_ROWS = AQI_COUNTIES.flatMap(([site_id, county, fips, figures]) => [
  [site_id, fips, 'aqi_county', null, county],
  ...(figures ?? []).map((value, i) => [site_id, fips, AQI_CATALOGUE[i + 1].metric_id, value, null]),
]);
const aqiUnit = new Map(AQI_CATALOGUE.map((m) => [m.metric_id, m.unit]));
// Made-up figures. Newby Island has every figure; Sonoma Central has a waste figure with no
// year, no gas figures and no running project; Kiefer (a screened landfill, review copy only)
// comes through a match nobody has checked by hand; the other landfills are not matched.
const LMOP_ROWS = [
  ['newby-island', '225', true, 'lmop_waste_in_place', 30000000, null],
  ['newby-island', '225', true, 'lmop_waste_in_place_year', 2022, null],
  ['newby-island', '225', true, 'lmop_gas_system', null, 'Yes'],
  ['newby-island', '225', true, 'lmop_gas_collected', 4.5, null],
  ['newby-island', '225', true, 'lmop_gas_flared', 1.234, null],
  ['newby-island', '225', true, 'lmop_projects_running', 2, null],
  ['newby-island', '225', true, 'lmop_project_types', null, 'Reciprocating Engine'],
  ['sonoma-central', '1929', true, 'lmop_waste_in_place', 12000000, null],
  ['sonoma-central', '1929', true, 'lmop_gas_system', null, 'Yes'],
  ['sonoma-central', '1929', true, 'lmop_projects_running', 0, null],
  ['kiefer', '265', false, 'lmop_waste_in_place', 20000000, null],
  ['kiefer', '265', false, 'lmop_gas_system', null, 'Yes'],
  ['kiefer', '265', false, 'lmop_projects_running', 1, null],
];
const lmopUnit = new Map(LMOP_CATALOGUE.map((m) => [m.metric_id, m.unit]));
// Newby Island was searched in two years, with one plume found in the second; Potrero Hills has
// a plume in a year with no listed pass; the other landfills were not searched.
const CO2_COUNTS = [
  ['newby-island', 'cm_co2_passes', '2024', 6],
  ['newby-island', 'cm_co2_plumes', '2024', 0],
  ['newby-island', 'cm_co2_passes', '2025', 4],
  ['newby-island', 'cm_co2_plumes', '2025', 1],
  ['potrero-hills', 'cm_co2_plumes', '2025', 1],
];
// Made-up counts of older aircraft passes. Newby Island was flown over in 2017 (plumes on two
// days) and 2020 (none), and has a plume day in 2018 with no counted pass; Potrero Hills was
// flown over once in 2020; the other landfills were not flown over.
const HISTORY_COUNTS = [
  ['newby-island', 'cm_history_passes', '2017', 3],
  ['newby-island', 'cm_history_plume_days', '2017', 2],
  ['newby-island', 'cm_history_plume_days', '2018', 1],
  ['newby-island', 'cm_history_passes', '2020', 2],
  ['newby-island', 'cm_history_plume_days', '2020', 0],
  ['potrero-hills', 'cm_history_passes', '2020', 1],
  ['potrero-hills', 'cm_history_plume_days', '2020', 0],
];
// Made-up counts of days UNEP lists a plume. Potrero Hills has three days in 2023 and one in 2026;
// no other landfill has any.
const UNEP_COUNTS = [
  ['potrero-hills', 'unep_plume_days', '2023', 3],
  ['potrero-hills', 'unep_plume_days_emit', '2023', 2],
  ['potrero-hills', 'unep_plume_days_enmap', '2023', 1],
  ['potrero-hills', 'unep_plume_days_not_in_cm', '2023', 1],
  ['potrero-hills', 'unep_plume_days', '2026', 1],
  ['potrero-hills', 'unep_plume_days_emit', '2026', 1],
  ['potrero-hills', 'unep_plume_days_not_in_cm', '2026', 0],
];
// Made-up estimates for the earlier period: one landfill with a range, one with too few passes.
const EARLIER_ROWS = [
  ['newby-island', 'cm_earlier_total', 6100, '3,200 to 11,000'],
  ['newby-island', 'cm_earlier_share', 72, '45 to 91'],
  ['newby-island', 'cm_earlier_rate', 980, '610 to 1,600'],
  ['newby-island', 'cm_earlier_passes', 14, null],
  ['newby-island', 'cm_earlier_passes_with_plume', 5, null],
  ['potrero-hills', 'cm_earlier_total', null, 'insufficient data: too few usable passes (1; at least 8 needed)'],
  ['potrero-hills', 'cm_earlier_passes', 1, null],
  ['potrero-hills', 'cm_earlier_passes_with_plume', 0, null],
];
const MEASURES = [
  ['newby-island', '1006179', 'epa_landfill_ch4', '2022', 58640],
  ['newby-island', '1006179', 'epa_landfill_ch4', '2023', 55555],
  ['sonoma-central', '1004123', 'epa_landfill_ch4', '2022', 25100],
  ['sonoma-central', '1004123', 'epa_landfill_ch4', '2023', 24690],
  ['sonoma-central', '1004123', 'epa_combustion_biogenic_co2', '2022', 9800],
  ['sonoma-central', '1004123', 'epa_combustion_biogenic_co2', '2023', 10200],
  ['sonoma-central', '1004123', 'epa_combustion_ch4', '2023', 15.5],
  ['sonoma-central', '1004123', 'epa_combustion_n2o', '2023', 36.2],
  ['potrero-hills', '1007345', 'epa_landfill_ch4', '2023', 30862],
  ['potrero-hills', '1007345', 'epa_combustion_co2', '2018', 412],
];
// Made-up figures. Newby Island has two years, one with no HH-6 result filed, so that cell reads
// "not reported"; Sonoma Central has only the total and the model's figure, as a landfill without
// a gas collection system would; the other landfills have nothing on file.
const GHGRP_DETAIL_ROWS = [
  ['newby-island', '1006179', '2023', [2222.2, 8000, 6000, 0.7136, 200.5, 2222.2]],
  ['newby-island', '1006179', '2022', [2100, 7900, 5500, 0.7395, null, 2100]],
  ['sonoma-central', '1004123', '2023', [1500, 5000, null, null, null, null]],
].flatMap(([site_id, facility, period, figures]) => GHGRP_DETAIL_CATALOGUE
  .map((m, i) => [site_id, facility, period, m.metric_id, m.unit, figures[i]])
  .filter((row) => row[5] != null));
// Made-up inventory figures (ADR 0033). CARB's terms are not settled, so every row is restricted
// and appears in the review build only. Newby Island's record lists every criteria pollutant and
// seven of the eight substances (hexane reads "not listed"), one of them too small to round to
// zero; Shoreline's record is matched by name only and lists no toxic substance.
const CARB_URL = 'https://www.arb.ca.gov/app/emsinv/iframe/facinfo/facdet.php';
const CARB_ROWS = [
  ['newby-island', 'BA-0001', true, 'carb_facility_record', null, 'MADE-UP DISPOSAL CO, 1 EXAMPLE RD, MILPITAS (facility 0001, BAY AREA AQMD)'],
  ...[['carb_tog', 4321.5], ['carb_rog', 98.7], ['carb_co', 45.6], ['carb_nox', 23.4], ['carb_sox', 12.3], ['carb_pm10', 8.9], ['carb_pm25', 2.1]]
    .map(([metric_id, value]) => ['newby-island', 'BA-0001', true, metric_id, value, null]),
  ...[['carb_h2s', 12345.6], ['carb_benzene', 123.4], ['carb_vinyl_chloride', 0.0000463], ['carb_toluene', 2345.6], ['carb_xylenes', 2100], ['carb_ethylbenzene', 987.6], ['carb_perc', 65.4]]
    .map(([metric_id, value]) => ['newby-island', 'BA-0001', true, metric_id, value, null]),
  ['shoreline', 'BA-0002', false, 'carb_facility_record', null, 'MADE-UP CITY LANDFILL, 2 SAMPLE BLVD, MOUNTAIN VIEW (facility 0002, BAY AREA AQMD)'],
  ['shoreline', 'BA-0002', false, 'carb_tog', 543.2, null],
  ['shoreline', 'BA-0002', false, 'carb_co', 0, null],
];
// Made-up inventory figures (ADR 0050). EPA's terms allow showing them, so the rows are open
// and appear in the public build too. Newby Island's record lists every criteria pollutant and
// five of the seven substances (perc and ethylene dichloride read "not listed"), one of them
// too small to round to zero, and a 0 that stays 0. Other landfills have no confirmed match.
const NEI_URL = 'https://www.epa.gov/air-emissions-inventories/2023-nei-supporting-data-and-summaries';
const NEI_ROWS = [
  ['newby-island', 'nei_facility_record', null, 'MADE-UP DISPOSAL CO, 1 EXAMPLE RD, MILPITAS (EIS facility 9000011; CARB facility key 4313039001)'],
  ...[['nei_voc', 87.6], ['nei_co', 45.6], ['nei_nox', 23.4], ['nei_so2', 0], ['nei_pm10', 8.9], ['nei_pm25', 2.1]]
    .map(([metric_id, value]) => ['newby-island', metric_id, value, null]),
  ...[['nei_vinyl_chloride', 0.0000463], ['nei_h2s', 23456.7], ['nei_hexane', 345.6], ['nei_ethylbenzene', 98.7], ['nei_tce', 12.3]]
    .map(([metric_id, value]) => ['newby-island', metric_id, value, null]),
];
const neiSource = new Map(NEI_CATALOGUE.map((m) => [m.metric_id, m.source]));
const neiUnit = new Map(NEI_CATALOGUE.map((m) => [m.metric_id, m.unit]));
// Made-up modelled figures (ADR 0053). Newby Island has every figure, one of them too small to
// round to zero; Kiefer (a screened landfill, review copy only) has a provisional outline and no
// confidence label; the other landfills have no confirmed match.
const CT_URL = 'https://climatetrace.org/explore/#admin=&gas=co2e&year=2025&timeframe=100&sector=&asset=';
const CT_ROWS = [
  ['newby-island', '90000001', true, [['ct_source_name', null, 'Made-Up Island Landfill'], ['ct_release', null, 'v9.9.9'], ['ct_ch4', 12345.6, null], ['ct_ch4_confidence', null, 'high'], ['ct_nmvoc', 89.1, null], ['ct_pm25', 0.0183, null]]],
  ['kiefer', '90000002', false, [['ct_source_name', null, 'Made-Up County Landfill'], ['ct_release', null, 'v9.9.9'], ['ct_ch4', 2345.6, null], ['ct_nmvoc', 16.9, null], ['ct_pm25', 0.00347, null]]],
].flatMap(([site_id, sourceId, confirmed, cells]) => cells.map(([metric_id, value, value_text]) => [site_id, sourceId, confirmed, metric_id, value, value_text]));
const ctUnit = new Map(CT_CATALOGUE.map((m) => [m.metric_id, m.unit]));
// Made-up whole-landfill flights (ADR 0058). Newby Island has three in the open study and, in the
// reports, two usable ones (one below zero) and one that gives no figure; Sonoma Central has a
// single flight, so no middle value; Kiefer (a screened landfill, review copy only) is in the
// reports alone; Shoreline has none.
const FLIGHTS = [
  ['newby-island', 'guha', [['2016-03-04', 1234, 321, null], ['2017-05-06', 2345, 432, null], ['2018-07-08', 4321, 543, null]], 0],
  ['newby-island', 'carb', [['2020-02-03', -12, 34, null], ['2021-01-02', 876, 98, 'the report calls this figure a likely underestimate']], 1],
  ['sonoma-central', 'guha', [['2018-09-10', 567, 89, null]], 0],
  ['kiefer', 'carb', [['2019-04-05', 1500, 250, null], ['2020-06-07', 1700, 260, null]], 0],
];
const FLIGHT_SOURCE = { guha: ['guha-2020-flights', '2016 to 2019', 'Guha et al. 2020'], carb: ['carb-flights', '2017 to 2021', 'CARB report 99XX999'] };
const flightUnit = new Map(FLIGHTS_CATALOGUE.map((m) => [m.metric_id, m.unit]));
const FLIGHT_ROWS = FLIGHTS.flatMap(([site_id, who, flights, unusable]) => {
  const [source, span, label] = FLIGHT_SOURCE[who];
  const rates = flights.map(([, rate]) => rate).sort((x, y) => x - y);
  const half = Math.floor(rates.length / 2);
  const middle = rates.length % 2 ? rates[half] : (rates[half - 1] + rates[half]) / 2;
  return [
    ['flights', span, flights.length, null],
    ['flight_years', span, null, [...new Set(flights.map(([day]) => day.slice(0, 4)))].join(', ')],
    ...(flights.length > 1 ? [['ch4_median', span, middle, null], ['ch4_low', span, rates[0], null], ['ch4_high', span, rates[rates.length - 1], null]] : []),
    ...(who === 'carb' ? [['flights_unusable', span, unusable, null]] : []),
    ...flights.flatMap(([day, rate, pm, note]) => [['flight_ch4', day, rate, null], ['flight_ch4_pm', day, pm, null], ['flight_report', day, null, note ? `${label}; ${note}` : label]]),
  ].map(([name, period, value, value_text]) => ({ site_id, source, metric_id: `${who}_${name}`, period, value, value_text }));
});
// Made-up figures for the published table of plume flights (ADR 0066). Potrero Hills has plumes with
// no rate, so no average; the other landfills are not in the table.
const PLUME_FLIGHT_ROWS = [
  ['newby-island', '9000011', 'cusworth_days_flown', 9], ['newby-island', '9000011', 'cusworth_days_with_plume', 8],
  ['newby-island', '9000011', 'cusworth_rate', 5432.1], ['newby-island', '9000011', 'cusworth_rate_pm', 1234.6],
  ['potrero-hills', '9000012', 'cusworth_days_flown', 3], ['potrero-hills', '9000012', 'cusworth_days_with_plume', 2],
];
const plumeFlightUnit = new Map(PLUME_FLIGHTS_CATALOGUE.map((m) => [m.metric_id, m.unit]));
const carbSource = new Map(CARB_CATALOGUE.map((m) => [m.metric_id, m.source]));
// Made-up water-monitoring counts. Newby Island has every figure; Sonoma Central lists wells but
// no PFAS test, so those rows read "none listed"; the other landfills have no confirmed match.
const WATER_ROWS = [
  ['newby-island', 'water_record', null, 'SAMPLE LANDFILL, 1 SAMPLE ROAD, MILPITAS (GeoTracker record L00000000001, SAN FRANCISCO BAY RWQCB (REGION 2))', 'https://data.ca.gov/dataset/ground-water-water-quality-regulatory-information'],
  ['newby-island', 'water_status', null, 'Open - Operating', 'https://data.ca.gov/dataset/ground-water-water-quality-regulatory-information'],
  ['newby-island', 'water_points', 1234, null, 'https://data.ca.gov/dataset/ground-water-water-quality-results'],
  ['newby-island', 'water_pfas_year', 2019, null, 'https://data.ca.gov/dataset/ground-water-water-quality-results'],
  ['newby-island', 'water_pfas_samples', 8, null, 'https://data.ca.gov/dataset/ground-water-water-quality-results'],
  ['newby-island', 'water_pfas_substances', 24, null, 'https://data.ca.gov/dataset/ground-water-water-quality-results'],
  ['sonoma-central', 'water_record', null, 'SAMPLE DISPOSAL SITE, 2 SAMPLE ROAD, PETALUMA (GeoTracker record L00000000002, NORTH COAST RWQCB (REGION 1))', 'https://data.ca.gov/dataset/ground-water-water-quality-regulatory-information'],
  ['sonoma-central', 'water_status', null, 'Open - Operating', 'https://data.ca.gov/dataset/ground-water-water-quality-regulatory-information'],
  ['sonoma-central', 'water_points', 91, null, 'https://data.ca.gov/dataset/ground-water-water-quality-results'],
];
const waterUnit = new Map(WATER_CATALOGUE.map((m) => [m.metric_id, m.unit]));
const carbUnit = new Map(CARB_CATALOGUE.map((m) => [m.metric_id, m.unit]));
const site_metrics = PUBS.flatMap((pub) => MEASURES.map(([site_id, facility, metric_id, period, value]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period, source: 'ghgrp', value, value_text: null, unit: 't CO2e', kind: 'reported',
  confirmed: true, source_id: facility, url: 'https://enviro.epa.gov/', restricted: false, display_only: false, public_scope: true,
})).concat(GHGRP_DETAIL_ROWS.map(([site_id, facility, period, metric_id, unit, value]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period, source: 'ghgrp-detail', value, value_text: null, unit, kind: 'reported',
  confirmed: true, source_id: facility, url: `https://data.epa.gov/efservice/HH_GAS_COLLECTION_SYSTEM_DETLS/facility_id/=/${facility}`, restricted: false, display_only: false, public_scope: true,
}))).concat(CO2_COUNTS.map(([site_id, metric_id, period, value]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period, source: 'carbonmapper-co2', value, value_text: null, unit: 'count', kind: 'observed',
  confirmed: true, source_id: null, url: null, restricted: true, display_only: false, public_scope: true,
}))).concat(UNEP_COUNTS.map(([site_id, metric_id, period, value]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period, source: 'unep-plumes', value, value_text: null, unit: 'count', kind: 'observed',
  confirmed: true, source_id: null, url: null, restricted: true, display_only: false, public_scope: true,
}))).concat(HISTORY_COUNTS.map(([site_id, metric_id, period, value]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period, source: 'carbonmapper-history', value, value_text: null, unit: 'count', kind: 'observed',
  confirmed: true, source_id: null, url: null, restricted: true, display_only: false, public_scope: true,
}))).concat(EARLIER_ROWS.map(([site_id, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2017 to 2022', source: 'carbonmapper-history', value, value_text,
  unit: EARLIER_CATALOGUE.find((m) => m.metric_id === metric_id).unit, kind: 'observed',
  confirmed: false, source_id: 'fit-fixture-earlier', url: null, restricted: true, display_only: false, public_scope: true,
}))).concat(PLUME_FLIGHT_ROWS.map(([site_id, facility, metric_id, value]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2016 to 2022', source: 'cusworth-2024-flights', value, value_text: null,
  unit: plumeFlightUnit.get(metric_id), kind: 'context',
  confirmed: true, source_id: facility, url: 'https://doi.org/10.23719/1531980', restricted: true, display_only: false, public_scope: true,
}))).concat(LMOP_ROWS.filter(([site_id]) => pub.publish_id === REVIEW || !SCREEN_SITES.some((s) => s.site_id === site_id)).map(([site_id, landfill, confirmed, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2024-09', source: 'epa-lmop', value, value_text, unit: lmopUnit.get(metric_id), kind: 'reported',
  confirmed, source_id: landfill, url: 'https://www.epa.gov/lmop/project-and-landfill-data-state', restricted: false, display_only: false,
  public_scope: !SCREEN_SITES.some((s) => s.site_id === site_id),
}))).concat(CES_ROWS.filter(([site_id]) => pub.publish_id === REVIEW || !SCREEN_SITES.some((s) => s.site_id === site_id)).map(([site_id, tract, confirmed, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '5.0', source: 'calenviroscreen', value, value_text, unit: cesUnit.get(metric_id), kind: 'context',
  confirmed, source_id: tract, url: 'https://data.ca.gov/dataset/calenviroscreen-5-0', restricted: true, display_only: false,
  public_scope: !SCREEN_SITES.some((s) => s.site_id === site_id),
}))).concat(AQS_ROWS.filter(([site_id]) => pub.publish_id === REVIEW || !SCREEN_SITES.some((s) => s.site_id === site_id)).map(([site_id, monitor, confirmed, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2021-2025', source: 'epa-aqs', value, value_text, unit: aqsUnit.get(metric_id), kind: 'context',
  confirmed, source_id: monitor, url: 'https://aqs.epa.gov/aqsweb/airdata/download_files.html', restricted: false, display_only: false,
  public_scope: !SCREEN_SITES.some((s) => s.site_id === site_id),
}))).concat(AQI_ROWS.filter(([site_id]) => pub.publish_id === REVIEW || !SCREEN_SITES.some((s) => s.site_id === site_id)).map(([site_id, fips, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2021-2025', source: 'epa-aqi', value, value_text, unit: aqiUnit.get(metric_id), kind: 'context',
  confirmed: true, source_id: fips, url: 'https://aqs.epa.gov/aqsweb/airdata/download_files.html', restricted: false, display_only: false,
  public_scope: !SCREEN_SITES.some((s) => s.site_id === site_id),
}))).concat(WEBFIRE_ROWS.filter(([site_id]) => pub.publish_id === REVIEW || !SCREEN_SITES.some((s) => s.site_id === site_id)).map(([site_id, document, confirmed, period, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period, source: 'epa-webfire', value, value_text, unit: 'count', kind: 'reported',
  confirmed, source_id: document, url: `https://cfpub.epa.gov/webfire/FIRE/view/dspERTDocumentDetails.cfm?ID=${document}`, restricted: false, display_only: false,
  public_scope: !SCREEN_SITES.some((s) => s.site_id === site_id),
}))).concat(NOTICE_ROWS.filter(([site_id]) => pub.publish_id === REVIEW || !SCREEN_SITES.some((s) => s.site_id === site_id)).map(([site_id, confirmed, period, metric_id, value]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period, source: 'baaqmd-notices', value, value_text: null, unit: 'count', kind: 'reported',
  confirmed, source_id: null, url: 'https://www.baaqmd.gov/Rules-and-Compliance/Compliance-Assistance/Notices-of-Violations/NOVs-Issued', restricted: true, display_only: false,
  public_scope: !SCREEN_SITES.some((s) => s.site_id === site_id),
}))).concat(CARB_ROWS.map(([site_id, record, confirmed, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2024', source: carbSource.get(metric_id), value, value_text, unit: carbUnit.get(metric_id), kind: 'reported',
  confirmed, source_id: record, url: CARB_URL, restricted: true, display_only: false, public_scope: true,
}))).concat(NEI_ROWS.map(([site_id, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2023', source: neiSource.get(metric_id), value, value_text, unit: neiUnit.get(metric_id), kind: 'reported',
  confirmed: true, source_id: '9000011', url: NEI_URL, restricted: false, display_only: false, public_scope: true,
}))).concat(CT_ROWS.filter(([site_id]) => pub.publish_id === REVIEW || !SCREEN_SITES.some((s) => s.site_id === site_id)).map(([site_id, sourceId, confirmed, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2025', source: 'climate-trace', value, value_text, unit: ctUnit.get(metric_id), kind: 'context',
  confirmed, source_id: sourceId, url: `${CT_URL}${sourceId}`, restricted: true, display_only: false,
  public_scope: !SCREEN_SITES.some((s) => s.site_id === site_id),
}))).concat(FLIGHT_ROWS.filter(({ site_id }) => pub.publish_id === REVIEW || !SCREEN_SITES.some((s) => s.site_id === site_id)).map((r) => ({
  publish_id: pub.publish_id, ...r, unit: flightUnit.get(r.metric_id), kind: 'context',
  confirmed: false, source_id: null, url: 'https://example.org/flights.pdf', restricted: r.source === 'carb-flights', display_only: false,
  public_scope: !SCREEN_SITES.some((s) => s.site_id === r.site_id),
}))).concat(CALSMP_ROWS.filter(([site_id]) => pub.publish_id === REVIEW || !SCREEN_SITES.some((s) => s.site_id === site_id)).map(([site_id, period, metric_id, value]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period, source: 'carb-calsmp', value, value_text: null, unit: 'count', kind: 'reported',
  confirmed: true, source_id: null, url: 'https://ww2.arb.ca.gov/our-work/programs/california-satellite-methane-project/calsmp-dashboard', restricted: true, display_only: false,
  public_scope: !SCREEN_SITES.some((s) => s.site_id === site_id),
}))).concat(WATER_ROWS.map(([site_id, metric_id, value, value_text, url]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2026-12', source: 'geotracker', value, value_text, unit: waterUnit.get(metric_id), kind: 'reported',
  confirmed: true, source_id: null, url, restricted: false, display_only: false, public_scope: true,
}))).concat(SWIS_COUNT_ROWS.map(([site_id, period, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period, source: 'calrecycle-inspections', value, value_text, unit: 'count', kind: 'reported',
  confirmed: true, source_id: '43-AN-0003', url: 'https://www2.calrecycle.ca.gov/SolidWaste/SiteInspection/Index/9001', restricted: true, display_only: false,
  public_scope: true,
}))).concat(SWIS_DETAIL_ROWS.map(([site_id, swisId, activityId, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2026-12-19', source: 'calrecycle-site-details', value, value_text, unit: swisDetailUnit.get(metric_id), kind: 'reported',
  confirmed: true, source_id: null, url: `https://www2.calrecycle.ca.gov/SolidWaste/SiteActivity/Details/${activityId}?siteID=${swisId}`, restricted: false, display_only: false,
  public_scope: true,
}))).concat(SWIS_ON_FILE_ROWS.map(([site_id, metric_id, value, value_text]) => ({
  publish_id: pub.publish_id, site_id, metric_id, period: '2026-12-19', source: 'calrecycle-inspections-on-file', value, value_text, unit: swisOnFileUnit.get(metric_id), kind: 'reported',
  confirmed: true, source_id: '43-AN-0003', url: 'https://www2.calrecycle.ca.gov/SolidWaste/SiteInspection/Index/9001', restricted: true, display_only: false,
  public_scope: true,
}))));

const population = PUBS.flatMap((pub) => SITES.flatMap((s, i) => [1, 3, 5].map((r) => ({
  publish_id: pub.publish_id, site_id: s.site_id, radius_km: r, residents: (i + 1) * 1000 * r * r, label: 'residents nearby (context only)',
}))));

const site_features = PUBS.flatMap((pub) => SITES.map((s) => ({
  publish_id: pub.publish_id, site_id: s.site_id, closed: s.status === 'closed', area_km2: 0.785, ghgrp_reporter: Boolean(s.ghgrp), dist_neighbor_m: s.site_id === 'newby-island' ? 1800 : null,
})));
site_features.push(...SCREEN_SITES.map((s) => ({
  publish_id: REVIEW, site_id: s.site_id, closed: false, area_km2: 1.767, ghgrp_reporter: false, dist_neighbor_m: null, public_scope: false,
})));

// The Sentinel-2 cloud model's held-out test (ADR 0013), copied from what `mw publish` reads in
// reports/validation/s2-cloud-model/ (values rounded to 4 decimals).
const CLOUD_MODEL_CHECKS = [
  {
    "run_id": "s2-cloud-model-20261031T224123Z",
    "superseded": false,
    "created_at": "2026-10-31T22:41:24.338978+00:00",
    "report_id": "s2-cloud-model-20261031T224123Z-claim1",
    "gate": "s2_cloud_usable",
    "result": "pass",
    "metrics": {
      "n_patches": 1095,
      "n_sites": 219,
      "n_truly_unusable": 684,
      "n_tile_rule_scored": 1088,
      "rates": {
        "tile_rule": {
          "false_usable": [
            0.3691,
            0.3397,
            0.3997
          ],
          "false_unusable": [
            0.2623,
            0.226,
            0.2979
          ]
        },
        "threshold": {
          "false_usable": [
            0.5161,
            0.482,
            0.5516
          ],
          "false_unusable": [
            0.1922,
            0.1565,
            0.2295
          ]
        },
        "sen2cor": {
          "false_usable": [
            0.3567,
            0.328,
            0.3872
          ],
          "false_unusable": [
            0.0925,
            0.0678,
            0.1194
          ]
        },
        "s2cloudless": {
          "false_usable": [
            0.3026,
            0.2766,
            0.3296
          ],
          "false_unusable": [
            0.0341,
            0.0196,
            0.049
          ]
        },
        "model": {
          "false_usable": [
            0.0848,
            0.0678,
            0.1017
          ],
          "false_unusable": [
            0.0487,
            0.0318,
            0.0663
          ]
        }
      },
      "comparisons": {
        "tile_rule": {
          "false_usable_diff": [
            -0.2853,
            -0.3187,
            -0.254
          ],
          "false_unusable_diff": [
            -0.2132,
            -0.2512,
            -0.1754
          ],
          "passed": true
        },
        "threshold": {
          "false_usable_diff": [
            -0.4313,
            -0.4697,
            -0.3936
          ],
          "false_unusable_diff": [
            -0.1436,
            -0.1845,
            -0.1017
          ],
          "passed": true
        },
        "sen2cor": {
          "false_usable_diff": [
            -0.2719,
            -0.3026,
            -0.2424
          ],
          "false_unusable_diff": [
            -0.0438,
            -0.0695,
            -0.0194
          ],
          "passed": true
        },
        "s2cloudless": {
          "false_usable_diff": [
            -0.2178,
            -0.2456,
            -0.1928
          ],
          "false_unusable_diff": [
            0.0146,
            -0.0048,
            0.0331
          ],
          "passed": true
        }
      },
      "west_coast": {
        "n_patches": 155,
        "n_sites": 31,
        "n_truly_unusable": 104,
        "n_tile_rule_scored": 155,
        "rates": {
          "tile_rule": {
            "false_usable": [
              0.2596,
              0.1942,
              0.3333
            ],
            "false_unusable": [
              0.2157,
              0.1224,
              0.3036
            ]
          },
          "threshold": {
            "false_usable": [
              0.5192,
              0.422,
              0.6139
            ],
            "false_unusable": [
              0.2157,
              0.0909,
              0.3478
            ]
          },
          "sen2cor": {
            "false_usable": [
              0.2885,
              0.2165,
              0.36
            ],
            "false_unusable": [
              0.0588,
              0.0182,
              0.1132
            ]
          },
          "s2cloudless": {
            "false_usable": [
              0.2788,
              0.21,
              0.3433
            ],
            "false_unusable": [
              0.0196,
              0.0,
              0.0577
            ]
          },
          "model": {
            "false_usable": [
              0.0481,
              0.019,
              0.0811
            ],
            "false_unusable": [
              0.0196,
              0.0,
              0.0577
            ]
          }
        },
        "comparisons": {
          "tile_rule": {
            "false_usable_diff": [
              -0.2115,
              -0.2925,
              -0.1359
            ],
            "false_unusable_diff": [
              -0.1961,
              -0.2857,
              -0.1064
            ],
            "passed": true
          },
          "threshold": {
            "false_usable_diff": [
              -0.4712,
              -0.5714,
              -0.3711
            ],
            "false_unusable_diff": [
              -0.1961,
              -0.3396,
              -0.0638
            ],
            "passed": true
          },
          "sen2cor": {
            "false_usable_diff": [
              -0.2404,
              -0.3107,
              -0.1683
            ],
            "false_unusable_diff": [
              -0.0392,
              -0.1053,
              0.02
            ],
            "passed": true
          },
          "s2cloudless": {
            "false_usable_diff": [
              -0.2308,
              -0.2941,
              -0.1666
            ],
            "false_unusable_diff": [
              0.0,
              -0.0417,
              0.0426
            ],
            "passed": true
          }
        }
      },
      "band_means": {
        "bands": [
          "B01",
          "B02",
          "B03",
          "B04",
          "B05",
          "B06",
          "B07",
          "B08",
          "B8A",
          "B09",
          "B10",
          "B11",
          "B12"
        ],
        "clear": [
          0.1833,
          0.1615,
          0.1508,
          0.1531,
          0.1733,
          0.2299,
          0.2568,
          0.248,
          0.2744,
          0.0946,
          0.0054,
          0.194,
          0.1318
        ],
        "cloud": [
          0.3173,
          0.2994,
          0.2816,
          0.2918,
          0.3049,
          0.3487,
          0.3747,
          0.3598,
          0.3899,
          0.16,
          0.0224,
          0.283,
          0.2154
        ],
        "shadow": [
          0.1806,
          0.1501,
          0.1298,
          0.1228,
          0.1317,
          0.1663,
          0.1838,
          0.1715,
          0.191,
          0.0609,
          0.0053,
          0.119,
          0.0803
        ],
        "pixels": {
          "clear": 36710623,
          "cloud": 27238692,
          "shadow": 6695705
        }
      },
      "bay_area": [
        {
          "site": "ROI_00787",
          "date": "20190902",
          "true_clear": 1.0,
          "clear_model": 0.9632,
          "clear_sen2cor": 0.9908,
          "clear_s2cloudless": 0.9938,
          "clear_threshold": 0.9855,
          "tile_cloud_cover": 40.3929
        },
        {
          "site": "ROI_00787",
          "date": "20200305",
          "true_clear": 0.0,
          "clear_model": 0.5388,
          "clear_sen2cor": 0.2047,
          "clear_s2cloudless": 0.2957,
          "clear_threshold": 0.99,
          "tile_cloud_cover": 79.0177
        },
        {
          "site": "ROI_00787",
          "date": "20200320",
          "true_clear": 0.8373,
          "clear_model": 0.8443,
          "clear_sen2cor": 0.9434,
          "clear_s2cloudless": 0.9213,
          "clear_threshold": 0.9578,
          "tile_cloud_cover": 8.7463
        },
        {
          "site": "ROI_00787",
          "date": "20200325",
          "true_clear": 0.144,
          "clear_model": 0.1577,
          "clear_sen2cor": 0.2689,
          "clear_s2cloudless": 0.1719,
          "clear_threshold": 0.3149,
          "tile_cloud_cover": 47.4957
        },
        {
          "site": "ROI_00787",
          "date": "20200519",
          "true_clear": 0.3956,
          "clear_model": 0.3543,
          "clear_sen2cor": 0.5293,
          "clear_s2cloudless": 0.3717,
          "clear_threshold": 0.662,
          "tile_cloud_cover": 49.4438
        },
        {
          "site": "ROI_00911",
          "date": "20190525",
          "true_clear": 0.029,
          "clear_model": 0.0803,
          "clear_sen2cor": 0.1592,
          "clear_s2cloudless": 0.1408,
          "clear_threshold": 0.2651,
          "tile_cloud_cover": 47.9689
        },
        {
          "site": "ROI_00911",
          "date": "20190629",
          "true_clear": 0.5482,
          "clear_model": 0.7852,
          "clear_sen2cor": 0.9301,
          "clear_s2cloudless": 0.9762,
          "clear_threshold": 0.903,
          "tile_cloud_cover": 22.6673
        },
        {
          "site": "ROI_00911",
          "date": "20200325",
          "true_clear": 0.4903,
          "clear_model": 0.5932,
          "clear_sen2cor": 0.7407,
          "clear_s2cloudless": 0.8011,
          "clear_threshold": 0.8192,
          "tile_cloud_cover": 19.9889
        },
        {
          "site": "ROI_00911",
          "date": "20200424",
          "true_clear": 1.0,
          "clear_model": 0.9816,
          "clear_sen2cor": 0.9991,
          "clear_s2cloudless": 1.0,
          "clear_threshold": 0.9459,
          "tile_cloud_cover": 0.0
        },
        {
          "site": "ROI_00911",
          "date": "20200529",
          "true_clear": 0.5208,
          "clear_model": 0.3661,
          "clear_sen2cor": 0.662,
          "clear_s2cloudless": 0.7933,
          "clear_threshold": 0.8708,
          "tile_cloud_cover": 69.7357
        },
        {
          "site": "ROI_00927",
          "date": "20190629",
          "true_clear": 0.0486,
          "clear_model": 0.0474,
          "clear_sen2cor": 0.0077,
          "clear_s2cloudless": 0.1917,
          "clear_threshold": 0.917,
          "tile_cloud_cover": 22.6673
        },
        {
          "site": "ROI_00927",
          "date": "20190828",
          "true_clear": 0.4911,
          "clear_model": 0.6864,
          "clear_sen2cor": 0.9606,
          "clear_s2cloudless": 0.936,
          "clear_threshold": 0.9743,
          "tile_cloud_cover": 15.2732
        },
        {
          "site": "ROI_00927",
          "date": "20191027",
          "true_clear": 1.0,
          "clear_model": 0.9908,
          "clear_sen2cor": 0.9674,
          "clear_s2cloudless": 1.0,
          "clear_threshold": 0.9904,
          "tile_cloud_cover": 3.0244
        },
        {
          "site": "ROI_00927",
          "date": "20200204",
          "true_clear": 0.1585,
          "clear_model": 0.1236,
          "clear_sen2cor": 0.0009,
          "clear_s2cloudless": 0.0841,
          "clear_threshold": 0.6572,
          "tile_cloud_cover": 62.3718
        },
        {
          "site": "ROI_00927",
          "date": "20200325",
          "true_clear": 0.9578,
          "clear_model": 0.948,
          "clear_sen2cor": 0.9628,
          "clear_s2cloudless": 0.9705,
          "clear_threshold": 0.9725,
          "tile_cloud_cover": 19.9889
        }
      ],
      "reference": {
        "n_patches": 975,
        "rates": {
          "model": {
            "false_usable": [
              0.0899,
              0.0706,
              0.1094
            ],
            "false_unusable": [
              0.0535,
              0.035,
              0.0732
            ]
          },
          "unetmobv2_v2": {
            "false_usable": [
              0.0466,
              0.032,
              0.0622
            ],
            "false_unusable": [
              0.0374,
              0.0222,
              0.0528
            ]
          }
        }
      }
    },
    "note": "Sentinel-2 cloud model, held-out test (ADR 0013): cloudy windows wrongly counted as usable."
  },
  {
    "run_id": "s2-cloud-model-20261031T224123Z",
    "superseded": false,
    "created_at": "2026-10-31T22:41:24.338978+00:00",
    "report_id": "s2-cloud-model-20261031T224123Z-claim2",
    "gate": "s2_cloud_detections",
    "result": "pass",
    "metrics": {
      "n_sites": 217,
      "n_targets": 868,
      "n_plumes": 2131,
      "rates": {
        "none": {
          "cloud_caused_per_target": [
            21.9101,
            19.5229,
            24.1873
          ],
          "detection_share": [
            0.2454,
            0.2173,
            0.2738
          ]
        },
        "threshold": {
          "cloud_caused_per_target": [
            15.6532,
            13.7137,
            17.6305
          ],
          "detection_share": [
            0.2384,
            0.2071,
            0.2704
          ]
        },
        "sen2cor": {
          "cloud_caused_per_target": [
            12.2304,
            10.5667,
            13.9275
          ],
          "detection_share": [
            0.2013,
            0.1758,
            0.2285
          ]
        },
        "s2cloudless": {
          "cloud_caused_per_target": [
            12.6221,
            11.0313,
            14.233
          ],
          "detection_share": [
            0.2421,
            0.2129,
            0.2731
          ]
        },
        "model": {
          "cloud_caused_per_target": [
            8.28,
            7.1923,
            9.4578
          ],
          "detection_share": [
            0.2562,
            0.2268,
            0.2871
          ]
        }
      },
      "comparisons": {
        "none": {
          "cloud_caused_diff": [
            -13.6302,
            -15.3595,
            -11.9037
          ],
          "detection_share_diff": [
            0.0108,
            -0.0084,
            0.0293
          ],
          "passed": true
        },
        "threshold": {
          "cloud_caused_diff": [
            -7.3733,
            -8.749,
            -6.023
          ],
          "detection_share_diff": [
            0.0178,
            0.0,
            0.0349
          ],
          "passed": true
        },
        "sen2cor": {
          "cloud_caused_diff": [
            -3.9505,
            -5.0876,
            -2.812
          ],
          "detection_share_diff": [
            0.0549,
            0.0376,
            0.0736
          ],
          "passed": true
        },
        "s2cloudless": {
          "cloud_caused_diff": [
            -4.3422,
            -5.3018,
            -3.3718
          ],
          "detection_share_diff": [
            0.0141,
            0.0,
            0.0291
          ],
          "passed": true
        }
      },
      "amplitude": 0.12,
      "reference": {
        "model": {
          "cloud_caused_per_target": [
            8.1438,
            7.0179,
            9.4135
          ],
          "detection_share": [
            0.2603,
            0.2291,
            0.2949
          ]
        },
        "unetmobv2_v2": {
          "cloud_caused_per_target": [
            3.6762,
            3.1372,
            4.2916
          ],
          "detection_share": [
            0.2918,
            0.2586,
            0.3278
          ]
        }
      }
    },
    "note": "Sentinel-2 cloud model, held-out test (ADR 0013): false detections caused by clouds."
  }
];

// The cloud model's check on 2025 landfill passes (ADR 0014), copied from what `mw publish`
// reads in reports/validation/s2-cloud-recent/ (values rounded to 4 decimals).
const CLOUD_RECENT_CHECKS = [
  {
    "run_id": "s2-cloud-recent-20261107T010417Z",
    "report_id": "s2-cloud-recent-20261107T010417Z",
    "gate": "s2_cloud_recent",
    "result": "fail",
    "metrics": {
      "windows": {
        "site_days": 501,
        "acquisition_days": 157,
        "scored": 493,
        "read_errors": 2,
        "partial": 6,
        "no_scl": 20,
        "scl_collections": {
          "sentinel-2-c1-l2a": 499
        },
        "platforms": {
          "sentinel-2c": 203,
          "sentinel-2b": 202,
          "sentinel-2a": 96
        },
        "baselines": {
          "N0511": 501
        }
      },
      "reference": {
        "R1": 0.058,
        "R2": 0.087,
        "source": "s2-cloud-model held-out windows"
      },
      "criteria": {
        "1_scale": {
          "water_b12_median": 0.0144,
          "water_b12_p05_p95": [
            0.0022,
            0.0895
          ],
          "water_pixels": 1769618,
          "limits": [
            -0.02,
            0.03
          ],
          "passed": true,
          "land_pixels": 14819096
        },
        "2_clear_kept": {
          "value": 0.0,
          "interval": [
            0.0,
            0.0
          ],
          "n_windows": 261,
          "n_days": 102,
          "limit": 0.158,
          "passed": true
        },
        "3_cloudy_rejected": {
          "value": 0.0286,
          "interval": [
            0.0062,
            0.0614
          ],
          "n_windows": 140,
          "n_days": 66,
          "limit": 0.187,
          "passed": true
        },
        "4_platform": {
          "value": 0.0153,
          "interval": [
            -0.0121,
            0.042
          ],
          "mean_diff_s2c": -0.0191,
          "mean_diff_s2ab": -0.0344,
          "n_s2c": 186,
          "n_s2ab": 291,
          "limit": 0.05,
          "passed": true
        },
        "5_false_clouds": {
          "sites": {
            "acme-fill": {
              "n_clear_days": 45,
              "area_share_flagged": 0.0658,
              "site_share_flagged": 0.0224,
              "median_flag_share": 0.0,
              "passed": false
            },
            "newby-island": {
              "n_clear_days": 47,
              "area_share_flagged": 0.2324,
              "site_share_flagged": 0.0464,
              "median_flag_share": 0.0213,
              "passed": false
            },
            "potrero-hills": {
              "n_clear_days": 44,
              "area_share_flagged": 0.0101,
              "site_share_flagged": 0.0372,
              "median_flag_share": 0.0,
              "passed": false
            },
            "shoreline": {
              "n_clear_days": 44,
              "area_share_flagged": 0.1455,
              "site_share_flagged": 0.0173,
              "median_flag_share": 0.0227,
              "passed": false
            },
            "sonoma-central": {
              "n_clear_days": 81,
              "area_share_flagged": 0.0085,
              "site_share_flagged": 0.1029,
              "median_flag_share": 0.0,
              "passed": false
            }
          },
          "passed": false
        },
        "6_eye": {
          "status": "scored",
          "disagreements": 16,
          "model_matches_eye": 12,
          "sen2cor_matches_eye": 4,
          "agreements": 8,
          "agreements_against_eye": 0,
          "passed": true
        }
      },
      "verdict": {
        "holds": false,
        "model_sites": [],
        "sen2cor_sites": [
          "acme-fill",
          "newby-island",
          "potrero-hills",
          "shoreline",
          "sonoma-central"
        ]
      }
    },
    "superseded": false,
    "note": "Sentinel-2 cloud model on 2025 pilot passes (ADR 0014): a transfer check against Sen2Cor and a blind look by eye, not a second held-out test.",
    "created_at": "2026-11-07T01:04:18.118655+00:00"
  }
];

// The method checks are the project's real ones; their numbers come from reports/validation.
const validation_results = PUBS.flatMap((pub) => [
  ...CLOUD_MODEL_CHECKS.map((r) => ({ publish_id: pub.publish_id, ...r })),
  ...CLOUD_RECENT_CHECKS.map((r) => ({ publish_id: pub.publish_id, ...r })),
  { publish_id: pub.publish_id, report_id: 'synthetic-20261003T223204Z', gate: 'gate3', run_id: 'synthetic-20261003T223204Z', result: 'pass', metrics: { coverage_f: 0.91, coverage_qbar: 0.9, coverage_e: 0.895, diag_fail_frac: 0.07, replicates: 200, sites: 10, target: [0.85, 0.95] }, superseded: false, note: 'Gate 3: 90% ranges contain the simulated truth 85 to 95% of the time.', created_at: '2026-10-03T22:32:04Z' },
  { publish_id: pub.publish_id, report_id: 'synthetic-20261024T013708Z', gate: 'gate3', run_id: 'synthetic-20261024T013708Z', result: 'pass', metrics: { coverage_f: 0.898, coverage_qbar: 0.888, coverage_e: 0.889, diag_fail_frac: 0.045, replicates: 200, sites: 10, target: [0.85, 0.95], covariates: ['closed', 'log_area'] }, superseded: false, note: 'Gate 3 with site covariates.', created_at: '2026-10-24T01:37:08Z' },
  { publish_id: pub.publish_id, report_id: 'holdout-synthetic-20261004T001513Z', gate: 'holdout', run_id: 'holdout-synthetic-20261004T001513Z', result: 'pass', metrics: { share_inside: 0.98, folds: 50, target: 0.8 }, superseded: false, note: 'Dry run on simulated data, not Gate 4.', created_at: '2026-10-04T00:15:13Z' },
  { publish_id: pub.publish_id, report_id: "holdout-20261206T011950Z", gate: "holdout", run_id: "holdout-20261206T011950Z", result: "pass", metrics: {"share_inside": 1.0, "folds": 25, "target": 0.8}, superseded: true, note: "Hold-out prediction on real detections. It refits the passes of model run fit-20261122T211406Z. Left out because no plume search has run on their passes: Sentinel-2. This is a check of an earlier fit, fit-20261122T211406Z.", created_at: "2026-12-06T01:19:50Z" },
  { publish_id: pub.publish_id, report_id: "holdout-20261210T022729Z", gate: "holdout", run_id: "holdout-20261210T022729Z", result: "pass", metrics: {"share_inside": 1.0, "folds": 25, "target": 0.8}, superseded: false, note: "Hold-out prediction on real detections. It refits the passes of model run fit-20261209T063654Z. Left out because no plume search has run on their passes: Sentinel-2.", created_at: "2026-12-10T02:27:29Z" },
  { publish_id: pub.publish_id, report_id: "holdout-20261210T023111Z", gate: "holdout", run_id: "holdout-20261210T023111Z", result: "pass", metrics: {"share_inside": 0.996, "folds": 255, "target": 0.8}, superseded: false, note: "Hold-out prediction on real detections. It refits the passes of model run fit-20261209T063713Z. Refitted with the run's site covariates (region). By region: Bay Area 99% of 160 site-folds, North Valley 100% of 95. Left out because no plume search has run on their passes: Sentinel-2.", created_at: "2026-12-10T02:31:11Z" },
  { publish_id: pub.publish_id, report_id: "operator-20261210T022732Z", gate: "operator", run_id: "operator-20261210T022732Z", result: "pass", metrics: {"years_compared": 4, "outside_range": 4, "unexplained": 0}, superseded: false, note: "Comparison with the methane operators reported to EPA, for model run fit-20261209T063654Z. A year outside the model's 90% range is a question to explain, not proof that either figure is wrong; the check asks that each has a written explanation.", created_at: "2026-12-10T02:27:32Z" },
  { publish_id: pub.publish_id, report_id: "placebo-20261210T022931Z", gate: "placebo", run_id: "placebo-20261210T022931Z", result: "dry-run", metrics: {"n_sites": 5, "n_tried": 125, "n_qualified": 20, "n_failed_diagnostics": 8, "n_judged": 12, "n_called": 0, "n_independent": 2, "min_independent_units": 35, "max_false_call_share": 0.1, "call_probability": 0.975, "false_call_share": 0.0, "wilson": [0.0, 0.243], "instruments": ["aircraft", "NASA EMIT", "Tanager-1"]}, superseded: false, note: "Not judged: too few passes. 2 judged fake dates with windows that do not overlap, 35 needed. Gate 5 on the real pass schedules: fake check dates at the landfills of model run fit-20261209T063654Z. Provisional: detection curves not yet confirmed.", created_at: "2026-12-10T02:29:31Z" },
  { publish_id: pub.publish_id, report_id: "sensitivity-20261210T022757Z", gate: "sensitivity", run_id: "sensitivity-20261210T022757Z", result: "dry-run", metrics: {"scenarios": 3, "same_order": 3, "largest_change_factor": 1.7, "lowest_rank_correlation": 1.0, "largest_change_factor_with_detection": 1.49}, superseded: false, note: "Report only, no pass mark. The passes of model run fit-20261209T063654Z are refitted with each detection limit halved and doubled, then with 85% and 70% of real plumes released. It counts the scenarios in which the order of the landfills by annual total stays the same, and gives the largest factor by which any landfill's middle estimate moves. The second factor is for landfills where at least one pass detected a plume; the others rest on what the passes could have seen and move most. 1 scenario(s) failed the sampler checks and are not counted. Provisional: detection curves not yet confirmed.", created_at: "2026-12-10T02:27:57Z" },
  { publish_id: pub.publish_id, report_id: "sensitivity-20261210T023259Z", gate: "sensitivity", run_id: "sensitivity-20261210T023259Z", result: "dry-run", metrics: {"scenarios": 3, "same_order": 0, "largest_change_factor": 2.52, "lowest_rank_correlation": 0.96, "largest_change_factor_with_detection": 2.03}, superseded: false, note: "Report only, no pass mark. The passes of model run fit-20261209T063713Z are refitted with each detection limit halved and doubled, then with 85% and 70% of real plumes released. It counts the scenarios in which the order of the landfills by annual total stays the same, and gives the largest factor by which any landfill's middle estimate moves. The second factor is for landfills where at least one pass detected a plume; the others rest on what the passes could have seen and move most. Refitted with the run's site covariates (region). 1 scenario(s) failed the sampler checks and are not counted. Provisional: detection curves not yet confirmed.", created_at: "2026-12-10T02:32:59Z" },
  { publish_id: pub.publish_id, report_id: "reproduce-20261213T194320Z", gate: "reproduce", run_id: "reproduce-20261213T194320Z", result: "pass", metrics: {"landfills": 5, "figures_compared": 60, "figures_that_differ": 0}, superseded: false, note: "The passes of model run fit-20261209T063654Z were fitted again with the same settings, and every stored figure was compared with the refit's. A figure counts as the same only if it is equal to the last digit. The check also confirms the fit's passes are still the ones in the pass table. Provisional: detection curves not yet confirmed.", created_at: "2026-12-13T19:43:20Z" },
  { publish_id: pub.publish_id, report_id: "reproduce-20261213T194337Z", gate: "reproduce", run_id: "reproduce-20261213T194337Z", result: "pass", metrics: {"landfills": 52, "figures_compared": 624, "figures_that_differ": 0}, superseded: false, note: "The passes of model run fit-20261209T063713Z were fitted again with the same settings, and every stored figure was compared with the refit's. A figure counts as the same only if it is equal to the last digit. The check also confirms the fit's passes are still the ones in the pass table. Provisional: detection curves not yet confirmed.", created_at: "2026-12-13T19:43:37Z" },
  { publish_id: pub.publish_id, report_id: 'repair-synthetic-20261003T234738Z-placebo', gate: 'placebo', run_id: 'repair-synthetic-20261003T234738Z', result: 'dry-run', metrics: { false_positive_rate: 0.02, wilson: [0.007, 0.056], fits: 153, worlds: 40, threshold: 0.1, call_probability: 0.975 }, superseded: false, note: 'Dry run on simulated data, not Gate 5.', created_at: '2026-10-03T23:47:38Z' },
  { publish_id: pub.publish_id, report_id: 'repair-synthetic-20261003T234738Z-power', gate: 'power', run_id: 'repair-synthetic-20261003T234738Z', result: 'dry-run', metrics: { p_drop_by_factor: { '0.1': 0.214, '0.25': 0.429, '0.5': 0.143, '0.75': 0 }, target: 0.8 }, superseded: false, note: 'No tested drop reached 80% power; a 90% drop was called in 21% of fits.', created_at: '2026-10-03T23:47:38Z' },
  { publish_id: pub.publish_id, report_id: 'repair-synthetic-20261003T232115Z-placebo', gate: 'placebo', run_id: 'repair-synthetic-20261003T232115Z', result: 'dry-run', metrics: { false_positive_rate: 0.129, wilson: [0.084, 0.193], fits: 147 }, superseded: true, note: 'Earlier call rule (90% interval excludes 0); superseded by ADR 0006.', created_at: '2026-10-03T23:21:15Z' },
]);

const update_log = [
  { publish_id: 'fixture-public-0001', item_order: 1, kind: 'new-model-run', site_id: null, event_date: '2026-10-01', count: null, text: 'First sample model run published.', data_through: '2026-09-01' },
  { publish_id: 'fixture-public-0001', item_order: 2, kind: 'note', site_id: null, event_date: '2026-10-01', count: null, text: 'Site outlines are provisional 500 m circles around the CalRecycle reference points.', data_through: '2026-09-01' },
  { publish_id: 'fixture-review-0002', item_order: 1, kind: 'new-plumes', site_id: 'newby-island', event_date: '2026-09-18', count: 3, text: 'Three new plumes near Newby Island in September 2026.', data_through: '2026-09-20' },
  { publish_id: 'fixture-review-0002', item_order: 2, kind: 'new-record', site_id: 'sonoma-central', event_date: '2026-09-25', count: 1, text: 'One air district record added for Sonoma Central.', data_through: '2026-09-20' },
];

const snapshot = {
  about: 'Sample data in the shape of the publishing database. Not real results. Made by fixtures/make-fixture.mjs.',
  publications: PUBS,
  runs: RUNS,
  data_terms: DATA_TERMS,
  boundaries: BOUNDARIES,
  sites,
  neighbours,
  passes: [...gen1.passes, ...gen2.passes, ...gen3.passes],
  plumes: [...gen1.plumes, ...gen2.plumes, ...gen3.plumes],
  site_estimates,
  checks,
  check_results,
  operator_reports,
  population,
  site_features,
  site_metrics,
  metric_catalogue,
  validation_results,
  update_log,
};

const out = path.join(here, 'snapshot.json');
await writeFile(out, JSON.stringify(snapshot));
console.log(`make-fixture: wrote ${path.relative(process.cwd(), out)} with ${snapshot.passes.length} passes and ${snapshot.plumes.length} plumes`);
