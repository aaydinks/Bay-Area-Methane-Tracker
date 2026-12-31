# 0059: UNEP's plume list is a second list of detections, set beside the project's and never in the model

- **Status:** accepted
- **Date:** 2026-12-30

## Context

The project's plumes come from Carbon Mapper, and NASA's reviewed EMIT outlines are listed beside
them. UNEP's International Methane Emissions Observatory (IMEO) runs its own review of satellite
scenes, the Methane Alert and Response System (MARS), and publishes the plumes it lists on its
Eye on Methane site. The owner asked for a check by someone else: how often does another reviewer
see a plume at a landfill on a day the project recorded none?

Checked live on 2026-12-30:

- **The file.** One zip at a fixed address, open, no login, 11.8 MB, dated 2026-12-30 02:45 UTC.
  It is replaced in place. It holds a plume CSV (32,988 rows for the world, 24 columns), a source
  CSV, a data dictionary and the licence text. The website's own pages turn away scripts, so
  they were not read.
- **What a row is.** One plume in one scene: the satellite, the time, the sector, who detected it,
  the scene's name and, for most, a rate.
- **The point is the source's, not the plume's.** The dictionary defines `lat` and `lon` as the
  source's location. Every plume of one source has the same point, so UNEP has already decided
  which facility each plume belongs to.
- **Not every row is UNEP's own sighting.** The dictionary's "detection institution" names NASA
  JPL's EMIT team for 698 rows, Carbon Mapper for 172, and other groups for the coarser satellites.
- **Detections only.** The file does not say which scenes were searched. But the dictionary
  defines a source's "persistency" as plumes "compared to the number of high-quality
  observations", and mentions "validated plume-free" observations. So UNEP appears to hold a list
  of searched scenes that the file leaves out.
- **Rates move.** The dictionary says the plumes of most satellites were requantified after
  2026-02-20, and several of the plumes here were added or changed in mid-2026.
- **Licence.** The licence file and the dictionary both say Creative Commons BY-NC-SA 4.0. A
  reading of 2026-12-29 found "CC BY-NC" on the website's terms page, which could not be read
  again.

## Decision

1. **`mw ingest unep-plumes` saves the zip and reads the newest copy only.** UNEP replaces the
   whole list, so merging copies would keep plumes it has withdrawn. The manifest records the
   file's date and tag, because its address carries no version. Only the four expected files are
   taken out of the zip, by exact name, into a folder of their own.
2. **Satellites with a ground pixel of 60 m or finer are kept:** EMIT, EnMAP, PRISMA, Sentinel-2,
   Landsat and Tanager. **TROPOMI, GOES, VIIRS and Sentinel-3 are left out:** one of their pixels
   (500 m to 7 km) is at least as wide as the 500 m margin of the attribution rule, so a point
   cannot be tied to one landfill. Pixel sizes are from Tiemann et al. (arXiv:2408.15122), Tables 1
   and 3. A satellite on neither list stops the read.
3. **Plumes are placed by the project's own rule** (`attribution.py`, 0022): inside an outline or
   within 500 m, never when another landfill or known source is as close, or when the sector is
   not waste. UNEP's word for the sector is "Waste". The box is the one the other pulls use: the
   registry's outlines plus 5 km.
4. **A plume credited to Carbon Mapper is not counted.** It is the project's own source again.
   One credited to NASA is counted, and the cross-check says how many there are.
5. **Four counts per landfill and year**, of kind `observed`: days UNEP lists a plume; of these,
   by EMIT and by EnMAP; and of these, days with no Carbon Mapper plume at the landfill. They are
   days, not plumes, for the reason 0035 gives.
6. **No zero for a gap.** The list does not say who looked when, so a year or satellite with no
   plume has no row. The page says "none listed", never "not searched". The one 0 that can appear
   is in the last count: Carbon Mapper lists a plume on every one of UNEP's days that year.
7. **`mw validate unep-plumes` writes the cross-check.** For each UNEP landfill-day it finds what
   the project holds for the same satellite: a pass with a plume, a pass with none, a pass set
   aside, a held-back scene (0057), or nothing. EMIT scenes are matched on their start time. The
   committed report has overall counts only; the rows per landfill and day go to
   `data/interim/unep_plumes/cross_check.csv`, which git ignores. The website leaves the report out.
8. **Nothing enters the model.** The tables are under `data/interim/unep_plumes/`, which no model
   step reads. The held-back EMIT scenes stay held back: a list of plumes cannot say that the
   other held-back scenes were searched. A test builds the pass and detection tables before and
   after, and checks they are byte for byte the same.
9. **Terms: not confirmed, so review copies only, and no rate anywhere.** Both licence texts
   allow non-commercial use with credit, but they differ on share-alike, and one could not be
   read. The rates stay in the working table. To ask UNEP (unep-mars@un.org):
   - Which licence governs the plume file, BY-NC-SA or BY-NC?
   - Does share-alike reach yearly counts shown on a website, and if so must the page carry the
     same licence?
   - May the day and rate of single plumes be shown, with credit?
   - Will UNEP share the list of scenes it searched, with or without a plume?

   The last of the four counts also reads Carbon Mapper's list, so 0017 applies to it whatever
   UNEP answers.

## What the first run gave (UNEP's file of 2026-12-30)

| | |
|---|---|
| Plumes in the registry's box | 74: 40 from fine-pixel satellites, 34 left out as too coarse (TROPOMI 32, VIIRS 2) |
| At a registry landfill | 39 (EMIT 36, EnMAP 3), at 6 landfills, on 39 landfill-days; none ambiguous |
| With a Carbon Mapper plume that day | 17; with none, 22 |

An earlier look found 42 waste plumes and 24 new days in a wider box. The difference is three
plumes at a landfill outside the project's counties, about 26 km from the nearest registry
landfill; Carbon Mapper has a plume there on one of the three days.

**The cross-check:**

| UNEP lists a plume and the project has | Landfill-days | Carbon Mapper also lists one | NASA's outlines only | Neither |
|---|---|---|---|---|
| (a) an EMIT pass recorded with no plume | 18 | 4 | 5 | 9 |
| an EMIT pass recorded with a plume | 11 | 11 | 0 | 0 |
| an EMIT pass set aside as not usable | 3 | 2 | 0 | 1 |
| (b) an EMIT scene held back (0057) | 4 | 0 | 0 | 4 |
| no such satellite (EnMAP) | 3 | 0 | 0 | 3 |
| (c) **all** | **39** | **17** | **5** | **17** |

- **The 18 are out of 566 usable EMIT passes recorded with no plume.** They fall at 4 landfills.
  One is credited to NASA, so 17 are UNEP's own sightings.
- **Four of the 18 are plumes Carbon Mapper lists with no rate.** The detection step needs a rate,
  so it records the pass as having no plume.
- **Five of the 18 come after 2025-08-22,** when Carbon Mapper's EMIT list ends. The project has 73
  usable EMIT passes after that day, all recorded with no plume. 0057 left open whether they
  should count; this is evidence that some should not.
- **UNEP's list is not complete either.** It has 11 of the 17 EMIT passes on which the project
  recorded a plume.
- On 17 of the 18, UNEP's rate is at or above 1,060 kg/h, the rate the project assumes EMIT
  detects 90% of the time (unconfirmed).

**This is not a miss rate.** Nobody outside UNEP can say how many scenes it searched, and its
plumes can be wrong too.

## Options turned down

- **Feed UNEP's EMIT plumes into the detections.** It would add plumes only where UNEP looked and
  found one, with no record of where it looked and found none. The share of time a landfill emits
  would come out too high.
- **Drop the 18 passes from the model.** Removing passes because a plume was seen on them is a bias
  of its own. It needs its own decision, for all passes under one rule.
- **Count EnMAP as passes.** Three detections and no list of the scenes that found nothing.
- **Name landfills and days in the committed report.** The terms are not confirmed, and the rows
  pair UNEP's days with Carbon Mapper's.
- **Show a zero for landfills UNEP lists nothing at.** It would read as "UNEP looked".

## What it would take to use UNEP's detections in the model

Each is an open question.

- **Which scenes did UNEP search?** A list of every EMIT and EnMAP scene reviewed over these
  landfills, with or without a plume. Without it there is no denominator. It would also settle
  whether the held-back EMIT scenes can count.
- **What can UNEP's review see?** A detection curve for UNEP's own processing of EMIT scenes. The
  project's EMIT curve is from another group's processing and may not fit. Does UNEP publish one,
  or a controlled-release test?
- **Is EnMAP a new instrument?** It would need its own key in `config/instruments.yaml`, a sourced
  detection curve and measurement error, and a list of its scenes over the landfills.
- **Whose plume counts when two lists read one scene?** One scene is one look. A rule is needed
  for a scene where one list has a plume and the other has none, and for two rates.
- **How independent is it?** Does UNEP's review start from NASA's or Carbon Mapper's plumes? The
  file credits some to NASA; it does not say whether the rest were prompted by another list.
- **How should a high outlier be treated?** One rate here is far above the others at its landfill.

## Consequences

- No new dependency and no database migration. The four counts use the `site_metrics` path.
- `mw ingest unep-plumes --offline` recounts after the registry or the Carbon Mapper plumes change.
  Neither command is part of the scheduled run.
- The rows per landfill and day are the useful working list: each of the 18 can be looked at by
  hand.
- UNEP's list grows and changes, so the counts can move between copies in either direction.
