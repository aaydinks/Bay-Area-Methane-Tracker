import type { FeatureCollection } from 'geojson';

// What the map says about its county and air district lines (ADR 0040). The words come from
// the lines that were loaded, so the toggle and key never name a kind of line that is not there.
// `mw publish boundaries` loads a kind only when its source's terms are confirmed.

export interface BoundaryKey {
  /** The layer toggle's label, or null when no line is loaded. */
  toggle: string | null;
  /** The key entry beside the dashed swatch. */
  key: string | null;
  /** The sentences under the key: what the lines are for, their sources and the district date. */
  note: string[];
  /** The credit for the map's attribution line. */
  credit: string;
}

function month(asOf: string): string {
  const d = new Date(`${asOf.slice(0, 7)}-01T00:00:00Z`);
  return Number.isNaN(d.getTime()) ? asOf : d.toLocaleString('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' });
}

export function boundaryKey(fc: FeatureCollection): BoundaryKey {
  const props = fc.features.map((f) => f.properties ?? {});
  const counties = props.some((p) => p.kind === 'county');
  const districts = props.filter((p) => p.kind === 'air-district');
  const sources = [...new Set(props.map((p) => p.source).filter((s): s is string => Boolean(s)))];
  const credit = sources.join('; ');
  if (!counties && !districts.length) return { toggle: null, key: null, note: [], credit };
  const toggle = counties && districts.length ? 'County and air district lines' : counties ? 'County lines' : 'Air district lines';
  const key = counties && districts.length ? 'County and air district' : counties ? 'County' : 'Air district';
  const note = ['Lines are for reference only. No landfill figure is worked out from them.'];
  if (sources.length) note.push(`Lines: ${credit}.`);
  const dates = [...new Set(districts.map((p) => p.as_of).filter((d): d is string => Boolean(d)))].sort();
  if (districts.length) {
    note.push(
      dates.length
        ? `Air district lines are as of ${dates.map(month).join(' and ')}: check them against the current district.`
        : 'Air district lines are of unknown date: check them against the current district.',
    );
  }
  return { toggle, key, note, credit };
}
