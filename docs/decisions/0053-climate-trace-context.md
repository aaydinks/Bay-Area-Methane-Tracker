# 0053: Climate TRACE's modelled landfill emissions are shown as another group's model, in review copies only

- **Status:** accepted
- **Date:** 2026-12-19

## Context

The owner asked for more data and more pollutants for each landfill. Climate TRACE, a coalition
of research groups, publishes modelled emissions for each landfill it knows of. Research on
2026-12-01 noted it as modelled, licensed CC BY 4.0, and suitable as context at most. It was not
yet in the project.

What was checked live on 2026-12-19:

- **The no-login way in.** Climate TRACE's public API, version 7, at
  `https://api.climatetrace.org/v7`. Its OpenAPI file (`/v7/docs/openapi.json`, API version
  7.3.0) lists the endpoints used here, and none needs an account:
  - `/v7/metadata` names the data release (`dataVersion` v5.13.0, released 2026-11-23) and
    the months covered (2015-01 to 2026-09). The newest full year is therefore 2025.
  - `/v7/admins?name=California&level=1` gives California's area id, `USA.5_1`.
  - `/v7/sources?subsectors=solid-waste-disposal&gadmId=USA.5_1&year=2025&gas=<gas>&limit=1000`
    lists 203 California landfills, each a "Sanitary Landfill" with an id, a name and a point.
    It takes one gas per call; a comma list is refused.
  - `/v7/sources/<id>?start=2021&end=2025&timeGranularity=year&gas=ch4` gives one landfill's
    yearly figures and Climate TRACE's confidence labels for each year.
  - The older version 6 API and the website's own download address
    (`api.c10e.org/v7/app/download/...`) were seen but not used. The bulk download packages
    on `downloads.climatetrace.org` under `latest/country_packages/` were still release v5.10.0
    (files dated 2026-08-22), so they were read only for the check below.
- **Which gases and pollutants, and their units.** For 2025, every California landfill has a
  figure above zero for three of them, all in tonnes:
  - methane (`ch4`);
  - non-methane volatile organic compounds (`nmvoc`);
  - fine particles (`pm2_5`).

  The two CO2-equivalent totals (`co2e_100yr`, `co2e_20yr`) are methane times a warming factor.
  Climate TRACE uses 27.0 over 100 years; EPA's reported totals use 25 (ADR 0031). They are not
  read. CO2 and N2O read 0 at every landfill, although the method says the sector does not
  estimate them. Black carbon, organic carbon, CO, NOx, NH3 and SO2 also read 0 everywhere, and
  the sector's method does not describe them. `pm10`, `h2s` and `vocs` give no list. None of
  these is read, so no page shows a 0 that may only mean "not estimated".
- **How the figures are made.** The solid-waste method is v5.12.0, October 2026, by RMI and
  WattTime, in Climate TRACE's `emissions-methodology` repository on GitHub. It works in three
  ways:
  - A US landfill that reports to EPA's Greenhouse Gas Reporting Program gets its reported
    methane. The last reported year is repeated in later years. Envirofacts ends in 2023, so
    for these landfills 2024 and 2025 repeat 2023.
  - Other landfills are modelled from waste and area with EPA's SWEET model.
  - Where plumes were detected in at least five separate months, the estimate is multiplied by a
    factor fitted to them. Across 149 such landfills worldwide the median factor was 1.8. The
    plumes come from Carbon Mapper's Tanager, EMIT, Global Airborne Observatory and AVIRIS
    data, and from SRON/GHGSat and IMEO.

  The cross-sector air-pollutant method (v5.12.0) sets a landfill's other pollutants as a ratio
  times its methane. The pull bears this out: in 2025 NMVOC is 0.0072 times the methane and fine
  particles 1.5 millionths of it, at every one of the 203 landfills. So these two add no separate
  information about a landfill. They are shown because the owner asked for more pollutants, and
  each caveat says so plainly.
- **Confidence.** Climate TRACE labels each figure. Its method sets the methane label from the
  figure's relative uncertainty: high below 0.5, medium from 0.5 to 1, low at 1 or more. Only
  the methane label is shown. For fine particles the method's table says "medium", but the API
  labels other gases "very low", so those labels disagree (check). All 37 landfills near a site
  are labelled "high" for methane in 2025.
- **Which landfills were scaled to plumes is not published.** Neither the API nor the v5.10.0
  download says which landfills were scaled. The download's "Emissions estimation method"
  column reads only "projected from reported emissions" or "modeled by rmi from ...". Its 2025
  methane equals the v5.13.0 API's figure at all 203 California landfills. The figures show the
  scaling only indirectly. At the landfills matched below that also have an operator figure in
  the project, Climate TRACE's methane for 2021 to 2023 either equals the operator's reported
  figure to the hundredth of a tonne, or is a steady multiple of it, about 1.8, in every year.
  The steady multiple is what the plume scaling would produce.
- **Licence**, read on 2026-12-19:
  - Climate TRACE's terms page (`https://climatetrace.org/terms`) says its emissions data is
    "made available via Climate TRACE under the Creative Commons Attribution 4.0 International
    License".
  - In the terms' own summary, anyone may copy, change and share the data with credit to Climate
    TRACE and a note of any changes.
  - The exceptions cover country-level totals taken from other inventories (EDGAR for solid
    waste), not the landfill-level figures read here.
  - The release's guide, "About the data" (v5.13.0, `downloads.climatetrace.org/latest/
    about_the_data/about_the_data.pdf`, dated 2026-11-24), says the same. It gives the citation
    "Climate TRACE (2026), Climate TRACE Emissions Inventory v5.13.0, https://climatetrace.org".
- **Carbon Mapper's terms.** Carbon Mapper's figures are display-only for this project (ADR
  0017). The brief for this step said that if Climate TRACE draws on Carbon Mapper data, those
  landfills' figures stay review-only.

## Options considered

1. **Leave Climate TRACE out.** The owner asked for more data per landfill, and it is open data.
2. **Open the source, and hold back only the landfills scaled to plumes.** Not possible:
   Climate TRACE does not say which landfills were scaled, and the comparison above suggests at
   least one matched landfill was.
3. **Infer the scaled landfills from the project's own Carbon Mapper pass counts, or from a
   steady multiple of the operator's figure.** Rejected. It guesses at Climate TRACE's inputs,
   it rests on Carbon Mapper data the project may not republish, and the multiple only works
   where the project holds an operator figure.
4. **Show it, with the whole source held to review copies until Climate TRACE says which
   landfills were scaled** (chosen).
5. **Show the CO2-equivalent totals as well.** Rejected: they are the methane figure times a
   warming factor that differs from EPA's.

## Decision

1. **One hand-run pull, `mw ingest climate-trace`.**
   - It reads the release, then one list per gas (methane, NMVOC, fine particles) for
     California's landfills in the newest full year. It then reads the record of each Climate
     TRACE landfill within 3 km of a registry outline (37 on 2026-12-19), with a short pause
     between calls, as the beta API asks.
   - It reads the release again at the end and refuses the pull if it changed.
   - A list that is full (1,000 rows), names a landfill twice, or gives another subsector, gas,
     year or unit stops the pull. So does a record without the year's methane. A stopped pull
     writes nothing.
   - The files go to `data/raw/climate-trace/<pull>/` with a manifest. `--offline` rebuilds from
     the newest pull.
   - The release and year are read from each pull, never written into the code.
2. **The match is a file in the registry**, `data/registry/climate_trace_crosswalk.csv`, with one
   line per landfill. A match is `confirmed` only when all of these hold:
   - Climate TRACE's point lies inside the outline, with no buffer;
   - the names agree once generic words are dropped (landfill, lf, slf, sanitary, disposal,
     site, facility, recycling, county, city, of, the, and, at, inc, company, solid, waste,
     resource, recovery, center, rubbish, with "&" read as "and");
   - no other landfill or point claims the same match.

   Anything weaker is `check` and awaits a hand check. `none` means no Climate TRACE landfill
   lies within 3 km. A person who checks a `check` line against the source and finds it right
   sets it to `confirmed-by-hand`, with the reason in `notes`. Only `confirmed` and
   `confirmed-by-hand` lines are shown. Each run checks the rule again:
   - a `confirmed` line that no longer holds is left out, with its reason;
   - a `confirmed-by-hand` line is not checked against the rule; it needs only to be in the
     release's list, and the pull also reads its record if it lies beyond 3 km;
   - `data/interim/climate_trace/suggested_crosswalk.csv` shows what the rule would say now,
     and the step names the lines where it differs from the crosswalk (hand matches aside).

   A match by the rule through a provisional outline is shown, but its rows are not marked
   confirmed. The page then says the match may change once the outline is drawn.
3. **Six measures per confirmed landfill, for the newest full year**, in
   `data/interim/site_metrics/climate-trace.parquet`:
   - Climate TRACE's name for the landfill;
   - the data release;
   - methane in t/yr;
   - Climate TRACE's confidence label for the methane figure;
   - NMVOC in t/yr;
   - fine particles in t/yr.

   Figures are as Climate TRACE publishes them, in tonnes a year. The landfill's Climate TRACE
   id is kept as `source_id`, with a link to its page on Climate TRACE's map.
4. **Stored as `context`, shown in their own section.**
   - The measures table allows three kinds, and a new kind would need a migration. These rows
     use `context`, the nearest.
   - The page never puts them under "The area around this landfill", whose fixed sentence says
     its figures are not attributed to the landfill. The site lists them in `MODELLED` in
     `web/src/config.ts`, and the landfill's page shows them in a section of their own, "Another
     group's model of this landfill".
   - The section opens with a note: these are Climate TRACE's figures, not measurements and
     not this project's estimate; they are not compared with it and not used to rank landfills.
   - It names the year and release, and gives each caveat, the credit line and the link.
   - Methane's caveat says a recent year may repeat the operator's figure from an earlier year,
     and that some estimates are scaled to plume detections.
   - Figures keep three significant figures, so a small amount never reads as 0.
5. **Nothing else reads them.** They are not used by the model, the operator comparison, the
   hold-out test, any ranking or any chart.
6. **The source is in `config/data_terms.yaml` as `climate-trace`, not confirmed.**
   - The licence allows sharing with credit, so `raw_publishable` and `derived_publishable` are
     true.
   - `confirmed` is false only because of the unlabelled plume scaling. The rows are therefore
     restricted and appear in review copies only.
   - A public build has no section for the source (the CI public build checks this).
   - The credit line names Climate TRACE, CC BY 4.0, and the changes made: one year per landfill,
     figures rounded. The section links the licence, as CC BY 4.0 asks, and Climate TRACE's
     terms; its caption names the release.

## What the first pull holds

Pull `climate-trace-20261219T084309Z`: release v5.13.0, year 2025, 203 California landfills, 37
of them within 3 km of a registry outline.

| | Landfills |
|---|---|
| Confirmed, with figures | 28 (7 through a provisional outline) |
| Awaiting a hand check | 13 |
| No Climate TRACE landfill within 3 km | 11 |

- **Studied landfills.** Of the five studied in depth, Newby Island and Sonoma Central are
  confirmed. The other three await a hand check:
  - Acme Fill: point 594 m outside the outline.
  - Potrero Hills: point 528 m outside the outline.
  - Shoreline: the nearest point is Palo Alto's landfill, 2.5 km away.
- **Other hand checks:**
  - Points outside their outlines: Foothill (9 m), Yolo County Central (39 m), Redwood (916 m),
    Dixon Pit (1,111 m) and Annapolis (1,865 m).
  - Zanker Material Processing and Zanker Road: one point lies inside the first outline and
    names the second.
  - UC Davis: the names differ.
  - Harney Lane: the nearest point is North County's.
  - West Marin: a point with the same name lies 3.5 km outside the provisional outline.
- **Repeated years.** For 16 of the 28 confirmed landfills, 2025 repeats 2023. These are
  landfills whose figure is the operator's reported figure carried forward.
- **How they were made.** By the v5.10.0 labels, 23 of the 28 are "projected from reported
  emissions" and 5 are modelled from reported incoming waste.

**One overall comparison with the operators' EPA figures.** The project holds an operator's
figure for two confirmed landfills, for 2021 to 2023, in t CH4.

- At one, Climate TRACE's methane equals the operator's reported figure in every year.
- At the other it is about 1.8 times the operator's figure in every year.
- (Potrero Hills, which awaits a hand check, also equals the operator's figure.)

This is not independent agreement. For landfills that report to EPA, Climate TRACE starts from
the operator's own figure, so a match only shows that it did so. A steady gap points to the plume
scaling, not to a second estimate.

## Consequences

- **No database migration.** The measures table and its catalogue (ADR 0019) take the rows
  as they are. No migration file was written.
- **To load the data**, run `mw ingest climate-trace` in the main checkout after the merge. The
  rows then reach review copies at the next publish.
- **A stale file can stop a build.** A `site_metrics/climate-trace.parquet` on a checkout
  without this change would stop `mw publish build`: its measures and source would be unknown
  there.
- **Rerun after each release.** The pull is not part of the twice-weekly run. Climate TRACE
  releases monthly, and the bucket already lists a v5.14.0 summary file, so rerun after a
  release. A registry change needs only `--offline`.
- **To do by hand:**
  - check the 13 `check` lines in the crosswalk, and set each that is right to
    `confirmed-by-hand`;
  - ask Climate TRACE (coalition@climatetrace.org) which California landfills were scaled to
    plume detections in the current release, and whether its fine-particle confidence label is
    "medium" or "very low".
- **Going public.** The source can be confirmed once Climate TRACE answers. A split by landfill
  (scaled or not) would then need a second source key.
