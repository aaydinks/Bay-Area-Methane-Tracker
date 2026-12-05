# 0036: A fine-particle layer on the map, as context, from Washington University's satellite estimate

- **Status:** accepted
- **Date:** 2026-12-04

## Context

The owner asked for a map of air quality, laid over the landfill map. Until now 0020 kept context
off the methane map: figures about a landfill's surroundings were shown in tables, without colour.
The owner agreed to change that rule, and 0020 now carries a dated amendment that says when
context may be drawn on the map: off by default, labelled as context in its key, never joined to
a landfill, and coloured only with one neutral sequential ramp.

The site has no tile server, and a picture cannot sensibly go through the database. The map is
drawn with MapLibre from files the static site serves.

What was checked live on 2026-12-04:

- **The source.** The Atmospheric Composition Analysis Group at Washington University in
  St. Louis publishes satellite-derived surface fine particles (PM2.5) as SatPM. Its newest
  global version, V6.GL.03, combines satellite aerosol retrievals with a chemistry model and
  calibrates them to ground monitors. The North America folder of its public bucket
  (`satpmdata.s3.amazonaws.com`, prefix `V6GL03/CNNPM25/Annual/NA/`) holds one annual file a year
  from 1998 to 2024, about 90 MB each. No login is needed.
- **The file.** `V6GL03.CNNPM25.NA.202401-202412.nc` holds one variable, `PM25`, in `ug/m3`, on a
  grid of 0.01 degree in latitude and longitude (cell centres at x.xx5). Open water far from
  shore holds -999.9, and the file names no fill value. The bay and the ocean near the shore
  have estimates.
- **The terms.** The version page says the data "are licensed under CC BY 4.0". The bucket's
  README asks users to cite the paper named on that page: Shen, S., Li, C., van Donkelaar, A.,
  Jacobs, N., Wang, C. and Martin, R. V. (2024), *ACS ES&T Air*, doi:10.1021/acsestair.3c00054.
- **The source's own caveat.** The version page says the 0.01 degree grid is "unlikely to fully
  resolve" differences at that size, because some inputs are coarser.

## Decision

1. **One hand-run command, `mw context pm25-layer`.** It reads the bucket's listing, downloads the
   newest annual file (or the year named with `--year`) into `data/raw/satpm/<pull id>/` with a
   manifest, and checks the variable, the unit, the grid spacing and the year before the pull is
   recorded. `--offline` rebuilds from the newest file on disk.
2. **Clipped to one box, on whole cells.** The box is `context.pm25_layer_bbox` in
   `config/project.yaml`, `-123.64, 36.7, -120.0, 39.0`: both regions, widened to whole 0.01 degree
   cells. Config refuses a box that does not hold every region. 230 by 364 cells.
3. **Two small committed files, served as they are.** `web/public/context/pm25.png` (the picture)
   and `web/public/context/pm25.json` (its key: corners, year, unit, ramp, range over the box,
   source, file checksum, licence, citation). `web/public/data/` is rewritten on every build and
   is git-ignored, and `public/og/` is the preview images' folder; `context/` is touched by neither
   `fetch-data.mjs` nor `make-previews.mjs`. Because the files are committed, the layer reaches
   the public map when this change is merged, without a new copy of the data.
4. **Resampled to Web Mercator rows.** A map picture is stretched linearly between its corners in
   Web Mercator, while the grid is regular in latitude. Over 2.3 degrees that would put the middle
   of the picture about 1 km off. Each row of the picture is placed evenly in Web Mercator and
   takes the grid row under its centre (nearest neighbour, so no value is blended with a cell that
   has no estimate). There are twice as many picture rows as the grid needs, 583, so each grid
   row's edges land within a quarter of a cell of their place. The corners are the outer edges of
   the edge cells, not their centres.
5. **One calm ramp.** Five steps of ColorBrewer's "Purples" (without its near-white first step),
   continuous from 3 to 13 µg/m³ in 0.1 steps, which holds every 2024 value in the box (3.4 to
   12.9). It changes in lightness, so it reads for colour-blind readers, and it is clear of the
   red of the plumes and the green of the landfills. The anchors are evenly spaced (3, 5.5, 8,
   10.5, 13) and the key's ticks are 3, 8 and 13. No stop or tick sits at a standard or guideline
   (5, 9, 12, 15 or 35 µg/m³): a break there would compare the map with the standard by another
   route.
6. **Drawn see-through, under the names, under the landfills.** The layer is drawn at 60%
   opacity, below the basemap's first label layer, so place names stay on top and readable, and
   below every layer of the methane map, so outlines, plumes and markers draw over it. The
   picture's only transparent cells are those with no estimate.
7. **Off by default, fetched only when turned on.** The toggle is the last item under "Layers" in
   "More map options". The picture is requested the first time the layer is turned on, never
   with the page. The key's figures come from the JSON, bundled with the map's own script.
8. **The key, under the map, never over it.** It sits below the map, so it covers no control on a
   phone and its text sits on white. Its words are fixed in `web/src/lib/air-layer.ts`:
   - Title: "Fine particles (PM2.5), 2024 average"; unit "µg/m³ (micrograms per cubic metre)";
     the ramp with its ticks.
   - "Fine particles come from many sources, such as traffic, wood burning, industry and wildfire
     smoke."
   - "This layer shows the air across the region. It is not a measure of what any landfill emits
     and is not attributed to the landfills on this map."
   - "It is an estimate from satellite data, a model of the atmosphere and ground monitors, about
     1 km across, so it does not show differences over shorter distances. Open ocean far from
     shore has no estimate."
   - The credit, linked to the version page, "Licensed under CC BY 4.0", linked to the
     licence, and "Clipped to the region, resampled and coloured for this map.", because the
     licence asks users to "indicate if changes were made".
   The map page's "About this map" repeats the title, the sentences, the credit and the full
   reference as text, marked as context, so the wording check reads them and requires the
   sentence that the layer is not attributed to the landfills.
9. **Never joined to a landfill.** The command reads no site table and writes no measure. A click
   or hover on the layer gives no value. The public-output check fails a build whose layer key
   names a site.
10. **The source is open.** It is in `config/data_terms.yaml` as confirmed and publishable, with
    its credit line. The website's list of sources gains it with the next copy of the data.

## What the first run holds

The 2024 file, pulled 2026-12-04 (`satpm-20261205T021025Z`): 83,720 cells in the box, 10,422 of
them with no estimate (open ocean west of -122.0 and south of 38.5). Values run from 3.4 to
12.9 µg/m³. The picture is 364 by 583 pixels, 33,274 bytes; its key 1,827 bytes. The highest
values in the box are over the water of San Francisco and San Pablo bays, as the source gives
them; the darkest shading is there.

## Options turned down

- **Leave context off the map.** The owner asked for the layer and agreed to change 0020.
- **A tile server or the database.** Neither exists for pictures; two static files do the job.
- **Air quality index categories or a red-to-green ramp.** They judge the air, which 0020 rules
  out and the project cannot support.
- **Breaks at standards or guidelines.** See decision 5.
- **A value at the landfill, in a pop-up or on its page.** It would be a per-landfill figure from a
  context layer, which 0020 rules out.
- **Drawing the grid without resampling.** About 1 km off in the middle of the box.
- **Viridis, magma or inferno.** Viridis passes through green and the other two through red, the
  colours that already mean landfills and plumes.
- **The key over the map.** On a phone it would cover the controls, the site panel or the credit.
- **SatPM V6.NA.01.** The group recommends it for North America, but it ends in 2023; V6.GL.03 has
  2024 at the same 0.01 degree grid.
- **EPA's monitors drawn as points.** Already shown in each landfill's context table (0027);
  points on the map would invite reading a monitor against the landfill beside it.

## Consequences

- No database migration and no new measure. The layer is the same for every copy of the data.
- Rerun `mw context pm25-layer` when the group publishes a newer year, then commit the two files.
  The key's year and title follow the JSON.
- The bay is the darkest part of the layer, as the source gives it. The key does not explain why,
  because the source's page does not say.
- `pillow` and `netcdf4` become main dependencies (both were already installed).
