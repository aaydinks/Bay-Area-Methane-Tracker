# 0061: NASA's reviewed EMIT plumes count as detections where Carbon Mapper has none

- **Status:** accepted and in use. NASA's files were read on 2027-01-02 (UTC) with a new Earthdata
  token: 1 of the 18 complexes still listed has a rate and 17 say "NA". Four passes changed from
  no plume to a plume with no rate (Forward three, Kiefer one), as expected below.
- **Date:** 2026-12-30

## Context

The model's EMIT passes come from NASA's scene list. Its EMIT detections came only from Carbon
Mapper's copy of EMIT plumes, and Carbon Mapper's EMIT list ends on 2025-08-22. NASA's own
reviewed plumes (`EMITL2BCH4PLM`, version 002, ending 2026-08-31) were downloaded as outlines and
never reached the model. So 73 usable EMIT passes from 2025-08-23 to 2026-08-21 all read "looked
and saw nothing", although NASA had searched them and listed a plume at Kiefer on 2026-04-18
(0057).

NASA calls each item a plume complex: one plume, or several that overlap. Three reviewers must
agree before it is published, and a doubtful one is left out.

### Why the list went from 43 to 18

Checked live in NASA's catalogue (CMR, no login) on 2026-12-30.

- **NASA deleted them.** The catalogue's list of deleted records shows complexes of this product
  deleted on 2026-12-02 between 17:51 and 17:57 UTC. That list gives ten records an answer, so it
  could be read only in part: at least 392 worldwide, six of them among the project's 25. The
  record numbers of all 25 now answer "could not be found".
- **All 25 had been added twelve days earlier.** NASA loaded a large batch on 2026-11-20 and 21.
  Of the 29 it added in the project's box, 25 were deleted and four are still listed. None of the
  14 complexes published in February 2026 was touched.
- **The reason is not known.** The product's catalogue record, NASA's user guide and algorithm
  document, and a web search give none. NASA's product and notices pages turn away automated
  readers, so they were not read: check them by hand.

### What NASA's metadata files hold

Each complex has a small file with its rate, behind a free Earthdata login. Seven were downloaded
in October. **Six of the seven give the rate as "NA"**; the seventh is 7.6 km from any landfill.
NASA leaves the rate out when a plume has several origins, comes from a large spread-out source,
or the wind is still. The first two may often be true of a landfill.

## Decision

1. **Follow NASA on withdrawals, and keep the record.** Every complex ever listed stays in
   `data/interim/emit_plume_outlines.parquet`, marked with whether it is still listed, the day it
   was last listed and the day it was first missing. Only those still listed can count or be
   shown. A complex is withdrawn only when the newest search that should have returned it did not:
   its place and day must be inside that search, and an empty answer proves nothing. One that
   comes back counts again.
2. **The rate is NASA's own, unconverted.** The files give kg/hr. The uncertainty is one standard
   deviation from wind and instrument noise only; NASA calls it "a lower bound". "NA" stays
   missing, and "NASA gives no rate" is kept apart from "the file has not been read". A changed
   layout stops the step.
3. **A complex goes by its outline.** The files give no source point. The point of highest
   methane is not one, and the middle of a long outline can be kilometres downwind. So:
   - touching the landfill's outline is `inside`, and within 500 m is `buffer`;
   - another landfill or known source within 500 m of the plume's outline makes it `ambiguous`,
     even when it touches the landfill, because an outline over both does not say which it is.
4. **Carbon Mapper wins when both have the plume.** If Carbon Mapper has an EMIT plume tied to a
   landfill on a day, NASA's complexes there that day are set aside in
   `emit_plumes_repeated.parquet`. This keeps every existing detection as it was. It holds when
   Carbon Mapper gives no rate. It also holds when Carbon Mapper's plume is ambiguous, so that one
   held back by its sector tag (0022) does not return through a list with no tags.
5. **Where only NASA has a plume, it counts,** including on days Carbon Mapper covered.
6. **Reading the files is a step of its own,** `mw ingest emit-plumes`, never part of a refresh:
   an expired login must not stop the scene list. A refused login saves nothing. `mw rebuild` and
   `mw refresh` use the files already saved. With none saved there is no NASA plume table, and
   the pass table is exactly what it was.
7. **The website lists one row per plume,** by the same rules, since the map counts a landfill's
   plumes by row.

## What it changes

**Nothing in the pass table or the detections yet.** Rebuilt from the saved downloads, both are
identical to the ones in use. A fit made on today's tables stops matching only if one of the
four passes below turns into a detection once NASA's files are read.

Of the 18 complexes still listed, three are more than 5 km from any landfill and 15 touch one:

- **Eleven repeat a Carbon Mapper plume** and are set aside. Forward: 2024-04-01, 2024-08-03,
  2024-08-07, 2024-09-30, 2024-10-04 and 2024-10-11. Hay Road: 2023-08-22 and 2024-08-03.
  Altamont: 2023-08-22 and 2024-08-07. Newby Island: 2024-08-07. On two of these days (Forward
  2024-10-11, Hay Road 2024-08-03) neither list is known to give a usable rate.
- **Four are NASA's alone,** each on a usable pass now recorded as "no plume":

  | Landfill | Day | NASA's rate |
  |---|---|---|
  | Forward | 2023-06-22 | "NA" on NASA's public EMIT map; the file itself is not read |
  | Forward | 2025-06-15 | not read |
  | Forward | 2025-08-22 | not read |
  | Kiefer | 2026-04-18 | not read |

So at most four passes can change. Kiefer's plume is confirmed as still listed by NASA, with an
outline of 22 km² that touches the landfill. It is not confirmed as a detection.

On the website, the next publication would show 7 NASA plumes instead of 43: 25 are withdrawn and
11 repeat a Carbon Mapper plume.

## What this does not settle

- **A plume with no rate still leaves its pass reading "looked and saw nothing".** (Settled since
  by 0064: such a pass is a detection with no rate.) The model can
  only take a detection with a rate. That is wrong for these passes, and already so for Carbon
  Mapper's plumes with no rate. The choices are to leave such passes out of the fit or to teach
  the model "a plume of unknown size". Either changes estimates and needs its own decision. It
  matters more here because most of NASA's landfill plumes seem to have no rate.
- **NASA gives no sector.** Seven Kiefer plumes are held back because Carbon Mapper tags them
  "Other" (0022). A NASA plume there cannot be checked that way, and no neighbouring source is
  listed in the registry.
- **The two sources' uncertainties are not alike.** NASA's leaves out more, so a NASA rate would
  look surer than it is.
- **An open recount can differ from the model's.** The website counts EMIT passes again from open
  sources alone, so a rated NASA plume set aside for an ambiguous Carbon Mapper one would mark a
  pass there. No current case.

## Options turned down

- **Keep counting withdrawn complexes.** NASA no longer stands behind them. If it says why, or
  lists them again, the record is there.
- **Use the point of highest methane, or the middle of the outline, as the source.** By its
  middle, the Kiefer plume would be "nearby" and never count.
- **Let NASA win where both have a plume.** It would replace rates with "NA" and undo detections
  that published fits use.
- **Take the rates from NASA's public EMIT map.** It needs no login and shows the same fields, but
  it lacks the four complexes added in November, three of which are the ones that matter.

## Sources

- NASA's catalogue record for `EMITL2BCH4PLM` version 002 (C3242707413-LPCLOUD), read 2026-12-30.
- EMIT L2B trace gas algorithm document, sections 4.2.4, 4.2.5 and 6.3, and user guide:
  https://github.com/emit-sds/emit-sds-tgp/tree/main/docs, read 2026-12-30.
- NASA's public EMIT plume map data
  (https://earth.jpl.nasa.gov/emit-mmgis-lb/Missions/EMIT/Layers/coverage/combined_plume_metadata.json),
  read 2026-12-30. Used for the one rate marked in the table, and in no data table.
- Terms: see `emit-v2` in `config/data_terms.yaml`.
