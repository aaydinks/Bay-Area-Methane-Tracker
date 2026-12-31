# 0035: Carbon Mapper's older aircraft passes are counted beside the estimate, never in it

- **Status:** accepted; amended by [0060](0060-earlier-period-fit.md) (2026-12-30): the passes
  now have a fit of their own period, with a sourced but unconfirmed curve for each instrument,
  and pass totals are kept for that fit. They are still never part of the current estimate
- **Date:** 2026-12-04

## Context

The methane model reads Carbon Mapper's plumes and scenes from August 2022, when the project's
window opens (`ingest.start`). Carbon Mapper's API also serves aircraft campaigns flown before
then, and it lists the scenes they flew as well as the plumes they found. So both halves of
"flown over on N days, a plume on M of them" can be read from its public lists for those years.

What the lists hold in the box around the registry's 52 landfills, checked live on 2026-12-04:

| | Count |
|---|---|
| Scene-level methane collections listed (`l2b-ch4-*`) | 20; 8 have a time span that starts before August 2022 |
| Collections holding a scene in the box before August 2022 | `l2b-ch4-mf-v1` (289 scenes) and `l2b-ch4-mf-v3` (1 scene, also in `mf-v1`) |
| Scenes, by instrument as Carbon Mapper names it | AVIRIS-NG 221 (2016, 2017, 2018, 2020, 2022); Global Airborne Observatory 68 (2020, 2021) |
| First and last day | 2016-09-19 and 2022-05-14; nothing was flown in 2019 |
| Plumes | 471: AVIRIS-NG 431 (provider "NASA-JPL AVIRIS-NG"), Global Airborne Observatory 40 (provider "ASU GDCS") |
| Plumes tagged Solid Waste (6A) | 383 |
| Plumes whose flight line is not in the scene list | 1 |

The collection `l2c-ch4-jpl` (504 items in the wider project box) holds plume points, not
scenes, and is not read. In the wider box (`-123.64, 36.7, -120.0, 39.0`) the plume list holds
504 plumes, 393 of them tagged as waste, and `l2b-ch4-mf-v1` holds 317 scenes.

A plume's id is the name of its flight line, a dash and a letter. One flight line often lists
several lettered plumes on one landfill, and on a busy day two overlapping lines can see the
same plume again. These older scenes carry no detection quantiles (`cm:pod`); their pixels are
1.8 to 5.3 m (AVIRIS-NG) and 3.5 to 4.5 m (Global Airborne Observatory).

## Decision

1. **A separate source,** `carbonmapper-history`. Raw pulls live under
   `data/raw/carbonmapper-history/`, which no methane step reads, and the tables under
   `data/interim/carbonmapper_history/`, never `interim/footprints/` or `interim/plumes/`, which
   `coverage build` reads. The instruments keep Carbon Mapper's names and are never mapped to the
   keys of `config/instruments.yaml`: `gao` there means the model's aircraft passes. No emission
   rate is kept past the raw pull.
2. **The window ends the day before `ingest.start`** (2022-07-31) and starts on 2014-01-01,
   before the oldest collection's first scene. The step refuses a later end, and a pull or table
   holding anything later stops, so no plume is counted both here and in the model.
3. **Two counts per landfill and year**, as `site_metrics` rows of kind `observed`:
   - `cm_history_passes`: days on which one scene covered at least 80% of the outline
     (`coverage.min_coverage_frac`, the rule for the model's passes). Same-day scenes count once.
   - `cm_history_plume_days`: days with at least one plume assigned to the landfill by the model's
     own rule (`attribution.py`, ADR 0022): inside the outline or within 500 m, and not as close
     to another landfill or a neighbouring source, nor tagged with a sector other than waste.
     Ambiguous plumes are never counted. The step prints how many there were and their tags.
4. **Days with a plume, not plumes.** Because one flight line lists several lettered plumes on
   one landfill, and overlapping lines see the same plume again, a count of plumes grows with how
   the aircraft flew. A count of days does not. The step prints the plume count too.
5. **Zero means flown over.** A year with a pass gets both counts, so a zero there reads "flown
   over, no plume listed". A year with no pass gets no row, which the page shows as not searched.
   A plume day in a year with no counted pass keeps its count, with no pass count beside it: a
   flight that crossed only part of a landfill can still find a plume there.
6. **The scene collections are read from the API at each pull**, skipping those whose span starts
   after the window, and written into the pull's manifest.
7. **The counts are review-only for now.** The source is its own entry in
   `config/data_terms.yaml`, unconfirmed, so every row is restricted. Nobody has asked whether the
   display terms reported on 2026-11-08 cover these older campaigns, and most of their plumes
   name NASA-JPL as the provider. The owner asks Carbon Mapper (data@carbonmapper.org): may
   yearly counts of days flown over and days with a plume, from the 2016 to 2022 AVIRIS-NG and
   Global Airborne Observatory data in the API, be shown on the website under the same display
   terms? And do the plumes listed with provider "NASA-JPL AVIRIS-NG" fall under Carbon Mapper's
   terms or NASA's? Until then no count, and no section for this source, reaches the public site.
8. **The pull is run by hand** (`mw ingest carbonmapper-history`, or `--offline` to recount after
   the registry changes). It is not part of the scheduled run, and the older lists change rarely.

## Options turned down

- **Count plumes.** See decision 4.
- **Count a day as a pass when same-day scenes together cover 80% of the outline.** It would add
  a few landfill-days, but the model's passes count one scene at a time. Keeping the same rule
  means these days are counted as the model would count them if they ever enter it.
- **Count nearness, as the CO2 count does (ADR 0024).** Methane plumes have the model's own
  attribution rule, so it is used. A plume beside two landfills is counted for neither.
- **Reuse the `carbonmapper` source, or pull the older years into the methane tables.** Its
  rows are display-only, and these passes have no detection limit (see below).

## What it would take to bring these passes into the model

- **Instruments.** AVIRIS-NG (2016 to 2018, 2020 and 2022 here, most plumes processed by
  NASA-JPL, emission version `jpl`) and the Global Airborne Observatory (2020 and 2021, version
  `v1`). Each needs its own key in `config/instruments.yaml`, not `aircraft`, which today stands
  for later GAO and AVIRIS-3 flights.
- **A sourced detection limit for each** (PLAN section 6, ADR 0015): a probability-of-detection
  curve, the rate at 50% and its width, from controlled releases or a published completeness
  analysis, for that instrument at the altitude and pixel size it flew here, with the processing
  version used. Candidates to read and check: Ayasse et al. 2023 (AMT 16:6065) for the Global
  Airborne Observatory's 2021 releases; Conrad et al. 2023 (RSE 288:113499) for AVIRIS-NG at
  3000 m; Duren et al. 2019 (Nature 575:180) for how the 2016 to 2018 California survey was
  flown. Pixel sizes here vary from 1.8 to 5.3 m, so one curve may not fit every flight, and the
  scenes give no per-scene detection quantiles. Each curve stays `confirmed: false` until a
  person checks it against the paper.
- **A window that can change.** The model treats a landfill's emitting share and rate as fixed
  over its window. Adding 2016 to 2022 would need a term for the period, or a separate fit.
- **What it would add.** Up to six years of earlier passes for the 22 landfills flown over, 12 of
  them with a plume day, including Newby Island and Potrero Hills over several years, Acme Fill
  and Sonoma Central on a few days, and nothing for Shoreline. It would add nothing for the other
  30 landfills, and nothing between 2019 and mid-2022 apart from a few flights.

## Consequences

- A landfill's page in a review copy gains a second table in its "Plumes searched for near this
  landfill" section, under its own heading, with a sentence of its own: aircraft flew over on a
  few days in a few years, and these passes are not part of the estimate above. The CO2
  sentence moves to the CO2 table only.
- Run on 2026-12-04: 22 of the 52 landfills were flown over at least once (117 landfill-days,
  1 to 10 each); 12 had a plume day (77 landfill-days, 377 plumes); 7 plumes on or beside a
  landfill were left ambiguous (6 tagged wastewater, 1 "Other"); 25 plume days fell on a day
  with no counted pass.
- A test builds the methane tables and the passes and detections before and after an older pull,
  and checks they are byte-for-byte the same, so the official fit and the scheduled run cannot
  see these passes.
- The counts depend on each landfill's outline, so they are recounted when the registry changes.
