// Fixed text and labels. Anything that is a figure comes from the published snapshot, never
// from here.

export const SITE_NAME = 'Bay Area Landfill Methane Watch';
export const SHORT_NAME = 'Methane Watch';
export const TAGLINE = 'A retrospective tracker of landfill methane from public satellite and aircraft data.';
export const FRAMING =
  'Screening indications only: not compliance findings, live monitoring or health claims.';

// The public repository: code, method, decision records and the change summaries.
export const REPO_URL = 'https://github.com/aaydinks/Bay-Area-Methane-Tracker';

export const NAV = [
  { href: '/', label: 'Home' },
  { href: '/map/', label: 'Map' },
  { href: '/checks/', label: 'Checks' },
  { href: '/sites/', label: 'Landfills' },
  { href: '/updates/', label: 'Updates' },
  { href: '/methods/', label: 'Methods' },
  { href: '/how-to-read/', label: 'How to read' },
  { href: '/data/', label: 'Data' },
] as const;

// Region names as config/project.yaml gives them; tests/test_web_regions.py keeps the two in step.
// The order here is the order the pages list them in.
export const REGION: Record<string, string> = {
  'bay-area': 'Bay Area',
  'north-valley': 'North Valley',
};

// How closely a landfill is followed (the registry's tier).
export const TIER: Record<string, string> = {
  pilot: 'Studied in depth',
  screen: 'Screened',
};

export const EXPECTED = {
  publication: 'Nothing has been published yet. The first data update is expected in November 2026.',
  estimates:
    'An estimate appears once a landfill is part of a model fit and has enough usable passes for one.',
  checks:
    'Results appear as dated records arrive from regulators and operators. The first requests were filed in October 2026 and responses can take 45 days or more.',
  plumes: 'Plume and pass counts appear with the first published data update.',
  updates: 'The update log starts with the first published data update.',
  operator: "No report to EPA's Greenhouse Gas Reporting Program is matched to this landfill.",
};

export type ResultColour = 'red' | 'orange' | 'yellow' | 'green' | 'grey';

export const RESULT: Record<ResultColour, { label: string; icon: string }> = {
  red: { label: 'Severe increase, strong evidence', icon: 'triangle' },
  orange: { label: 'Moderate increase, strong evidence', icon: 'diamond' },
  yellow: { label: 'Increase, small or uncertain', icon: 'circle' },
  green: { label: 'No increase indicated', icon: 'down' },
  grey: { label: 'Not enough data', icon: 'ring' },
};

// Landfills fall under several air districts (ADR 0020), so a record's label names its own:
// `label` follows the regulator's name, as in "Bay Area AQMD inspection". `checkLabel` in
// lib/data.ts builds it; the full text here is used when the district is not known.
export const CHECK_TYPE: Record<string, { label: string; icon: string; record?: string }> = {
  'air-district-inspection': { label: 'Air district inspection', icon: 'clipboard', record: 'inspection' },
  'air-district-notice': { label: 'Air district notice', icon: 'document', record: 'notice' },
  'operator-repair': { label: 'Operator repair', icon: 'wrench' },
  'carb-plume-notice': { label: 'CARB plume notice', icon: 'satellite' },
  other: { label: 'Other record', icon: 'dot' },
};

// Air districts by the name CARB's district outlines give them (the name a site carries), with
// the name CARB's list of districts uses (ww2.arb.ca.gov/california-air-districts, read
// 2026-11-23). tests/test_web_regions.py checks every key is a name in those outlines.
export const AIR_DISTRICT: Record<string, string> = {
  'Bay Area': 'Bay Area AQMD',
  'Northern Sonoma': 'Northern Sonoma County APCD',
  'Sacramento Metro': 'Sacramento Metro AQMD',
  'San Joaquin Valley Unified': 'San Joaquin Valley APCD',
  'Yolo-Solano': 'Yolo-Solano AQMD',
};

export const EVIDENCE: Record<string, string> = {
  strong: 'strong evidence',
  weak: 'weak evidence',
  none: 'not enough data',
};

export const INSTRUMENT: Record<string, string> = {
  emit: 'NASA EMIT',
  sentinel2: 'Sentinel-2',
  tanager1: 'Tanager-1',
  aircraft: 'Aircraft',
};

export const SOURCE_LABEL: Record<string, string> = {
  'emit-v2': 'NASA EMIT',
  's2-local': 'Sentinel-2',
  carbonmapper: 'Carbon Mapper',
};

export const DATE_CONFIDENCE: Record<string, string> = {
  exact: 'exact date',
  week: 'to the week',
  month: 'to the month',
};

// The sentence each counted source adds to its table's caption (ADR 0024, ADR 0035), so a
// sentence about one gas or one period never appears under another source's counts.
export const OBSERVED_NOTE: Record<string, string> = {
  'carbonmapper-co2': 'CO2 is not estimated here.',
  'carbonmapper-history':
    'An aircraft campaign flew over a place on a few days in a few years. These earlier passes are not part of the methane estimate above.',
};

// Counted sources that list detections only and do not say which scenes were searched (ADR 0059).
// For them a year with no row, or a landfill with none, is "none listed", never "not searched".
// The text stands in for the caption's sentence about years that are not listed.
export const DETECTIONS_ONLY: Record<string, string> = {
  'unep-plumes':
    'This list holds plumes only and does not say which days were searched, so a year that is not listed means no plume is listed, not that there was none. It is a second list beside the methane estimate above, not part of it.',
};

// The estimate made from the older aircraft passes (ADR 0060): its measures, in the order shown,
// and the text above them. They share the older passes' source, so they are drawn in its
// section, but under their own heading and never in its table of yearly counts.
export const EARLIER_ESTIMATE: { measures: string[]; note: string } = {
  measures: [
    'cm_earlier_total',
    'cm_earlier_share',
    'cm_earlier_rate',
    'cm_earlier_passes',
    'cm_earlier_passes_with_plume',
  ],
  note: 'This is a separate estimate for a different period, made from different instruments whose detection limits are not confirmed. It is not comparable digit for digit with the current estimate above, and a difference between the two does not show that the landfill changed.',
};

// Sources whose reported figures are one inventory year for one facility record (ADR 0033).
// Such a source asks for a list of measure and figure for its newest year, not a row a year.
// The text beside each is printed above its list and says whose figures they are.
export const YEAR_LIST: Record<string, string> = {
  'carb-criteria':
    "The figures the landfill's air district reported to the California Air Resources Board (CARB) for the facility record matched to this landfill. The operator and the district work them out, by calculation or by measurement, from what the facility does. They are not measurements by CARB or by this project.",
  'carb-toxics':
    'The same facility record, for eight substances that nearly every landfill record lists, as the air district reported them to CARB. CARB notes that many facilities update their toxic figures only every few years, so a figure may date from an earlier inventory year, and that the figures are best read as upper values that may since have gone down.',
  'epa-nei-criteria':
    "The figures in EPA's National Emissions Inventory for the facility record matched to this landfill, as the California Air Resources Board submitted them to EPA. The operator and the air district work them out, by calculation or by measurement; they are not measurements by EPA or by this project. Where EPA filled a gap with its own estimate, the figure is left out here and reads \"not listed\".",
  'epa-nei-toxics':
    "The same record in EPA's inventory, for seven substances that most landfill records list, as the state submitted them. Figures EPA estimated itself, such as its landfill estimates made from reported methane, are left out and read \"not listed\".",
};

// Sources that are another group's model of the landfill itself (ADR 0053). Their rows are
// stored as context, but they get their own section on a landfill's page, never the section
// about the area around it and never beside the project's estimate or the operator's figures.
// The text beside each is printed at the top of its section.
export const MODELLED: Record<string, string> = {
  'climate-trace':
    "Climate TRACE, a coalition of research groups, publishes its own model of each landfill's emissions. These are its figures, not measurements and not this project's estimate. They are shown here as outside context only: they are not part of this project's estimate above, not compared with it and not used to rank landfills.",
};

// Published flights that measured a landfill's whole methane emission on one day (ADR 0058).
// Their rows are stored as context, but they get their own section on a landfill's page, never
// the section about the area around it. `note` is printed at the top of a source's list, and
// `none` where that source has no flight at the landfill: it speaks for that source only,
// because a public build leaves the other one out.
export const WHOLE_SITE_FLIGHTS: Record<string, { note: string; none: string; licence?: { name: string; url: string } }> = {
  'guha-2020-flights': {
    note: 'A published study flew an aircraft around ten Bay Area landfills and measured all the methane leaving each one on the day.',
    none: 'This study did not fly around this landfill.',
    licence: { name: 'Creative Commons Attribution-NonCommercial 4.0', url: 'https://creativecommons.org/licenses/by-nc/4.0/' },
  },
  'carb-flights': {
    note: 'More flights by the same method, from reports to the California Air Resources Board.',
    none: 'These reports list no further flight around this landfill.',
  },
};

// The published table of landfill plume flights (ADR 0066). Its rows are stored as context, but
// they get their own section on a landfill's page: they are about the landfill, not the area
// around it, and they are plume rates, not whole-landfill totals. `note` is printed first, and
// `none` where the table does not list the landfill.
export const PUBLISHED_FLIGHTS: Record<string, { note: string; none: string }> = {
  'cusworth-2024-flights': {
    note: 'A published study flew aircraft with methane cameras over US landfills and counted the days it saw a plume. These are the same flights as the earlier aircraft passes this project counts, with rates worked out by the authors, so they are not extra passes. They are not part of any estimate here.',
    none: 'The study does not list this landfill. It lists only landfills where it saw a plume, so this one may have been flown over with no plume seen, or not flown over at all.',
  },
};
