// The fine-particle layer on the map (ADR 0036): context about the region's air, under the
// landfills, off until the reader turns it on.
//
// The picture and its key are committed beside each other in public/context/ and written by
// `mw context pm25-layer`. The picture is fetched only when the layer is first turned on.
// The sentences below are fixed here so that the map page renders them as text too, where the
// wording check reads them (the map itself is drawn in the browser).

import meta from '../../public/context/pm25.json';

export interface AirLayerMeta {
  year: number;
  unit: string;
  coordinates: number[][]; // top left, top right, bottom right, bottom left; [lon, lat]
  ramp: { min: number; max: number; colours: string[]; values: number[]; ticks: number[] };
  licence: { name: string; url: string };
  credit: string;
  citation: string;
  source: { name: string; page: string };
}

export const AIR_LAYER: AirLayerMeta = meta as AirLayerMeta;
export const AIR_LAYER_IMAGE = '/context/pm25.png';
// How opaque the layer is drawn: light enough for the basemap's place names to stay readable.
export const AIR_LAYER_OPACITY = 0.6;

export const AIR_LAYER_TITLE = `Fine particles (PM2.5), ${AIR_LAYER.year} average`;
export const AIR_LAYER_TOGGLE = `Fine particles in the air, ${AIR_LAYER.year} average (context)`;
export const AIR_LAYER_UNIT = 'micrograms per cubic metre';
export const AIR_LAYER_SENTENCES = [
  'Fine particles come from many sources, such as traffic, wood burning, industry and wildfire smoke.',
  'This layer shows the air across the region. It is not a measure of what any landfill emits and is not attributed to the landfills on this map.',
  'It is an estimate from satellite data, a model of the atmosphere and ground monitors, about 1 km across, so it does not show differences over shorter distances. Open ocean far from shore has no estimate.',
] as const;
// The credit the licence asks for, shown wherever the layer is shown.
export const AIR_LAYER_SOURCE = `${AIR_LAYER.credit} (Shen et al., 2024), ${AIR_LAYER.year} average`;
// The licence asks users to say what they changed.
export const AIR_LAYER_CHANGES = 'Clipped to the region, resampled and coloured for this map.';
