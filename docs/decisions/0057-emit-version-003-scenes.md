# 0057: EMIT scenes after August 2026 are recorded, but are not passes until a plume search covers them

- **Status:** accepted
- **Date:** 2026-12-30

## Context

NASA's list of EMIT scenes is where the project's EMIT passes come from. The code read version
002 of that list only and refused any other. NASA has since moved to version 003, so the
project's EMIT record stopped at 2026-08-21 without a word.

Checked live against NASA's catalogue (CMR, no login) on 2026-12-30, for the project's box:

| Product | Version | Ends | Scenes in the project's box |
|---|---|---|---|
| Scene list, `EMITL2BCH4ENH` | 002 | 2026-08-31 01:26 UTC | 457, the newest on 2026-08-21; none after 2026-08-31 |
| Scene list, `EMITL2BCH4ENH` | 003 | ongoing | 20 after 2026-08-31, on six days: 09-26, 10-04, 10-11, 10-15, 10-23 and 11-28 |
| Reviewed plumes, `EMITL2BCH4PLM` | 002 | 2026-08-31 23:59 UTC | none after 2026-08-31, in the box or anywhere |

- **Version 003 does not replace version 002 for earlier dates.** In a slightly larger box
  (-123.64, 36.7, -120.0, 39.0) it held 381 scenes up to 2026-08-31 against 481 in version 002. One of
  the 381, on 2023-04-04, is not in version 002; it is not read either.
- **There is no version 003 plume product.** Carbon Mapper's own list of EMIT scenes, in the
  project's downloads, ends on 2025-08-22.
- **So nothing the project reads has searched the later scenes for plumes.** A usable pass with
  no plume enters the model as "looked and saw nothing" (decision 0016). For these scenes nobody
  the project reads has looked. An outside list (UNEP's, read 2026-12-29 and not rechecked for
  this record) reports EMIT plumes at one landfill on 2026-09-26 and 2026-10-04, two of the six
  days, so some of them may hold plumes.

Counted as passes, the 20 scenes would add 67 passes, 41 of them usable, at 26 landfills, all
of them recorded as passes with no plume.

## Decision

1. **Scenes up to 2026-08-31 come from version 002, later ones from version 003.** Version 002
   is still asked for the whole window, exactly as before.
2. **Scenes after the last day a plume search covers are recorded but are not passes.** The day
   is `ingest.emit_plume_search_through` in `config/project.yaml`, set to 2026-08-31, where the
   reviewed plume product ends. Later scenes go to
   `data/interim/emit_scenes_not_searched.parquet`, which no later step reads. The rule goes by
   the scene's date, whichever version it came from.
3. **The two dates are kept apart.** Which version to read is a fact about NASA's catalogue and
   sits in the code with its source. The last searched day will move when a search covers later
   scenes; the first will not.
4. **The number held back is reported** each time by `mw ingest emit`, `mw refresh` and
   `mw rebuild`, with the reason.
5. **A scene in both versions counts once, from version 002.** The versions name a scene
   differently but give it the same start time, so they are matched on that.
6. **An unexpected version still stops the build:** anything but 002 or 003, or version 003 dated
   2026-08-31 or earlier.
7. **The committed scene list (`datasets/emit/scenes.geojson`) leaves held-back scenes out**, since
   it is described as the list passes are built from.

## Options turned down

- **Count the later scenes as passes.** It would lower the estimates with looks nobody checked.
- **Keep refusing version 003.** Safe, but the record stays silently out of date, and the scenes
  would have to be found again once a plume search exists.
- **Read version 003 for every date.** It lacks about a fifth of the earlier scenes, and would
  change passes that published fits were made from.
- **Take the UNEP list as the plume search for these days.** It may turn out to be one. Whether it
  lists every scene searched, or only those with plumes, has not been checked, and nor have its
  terms.

## Consequences

- **This adds no countable passes today.** EMIT's passes still end on 2026-08-21, and no estimate
  changes. Rebuilt from the 68 EMIT downloads on disk, the scene table and the plume outlines are
  byte for byte the ones in use.
- **What would let the held-back scenes count** is a plume search that covers them:
  - a version 003 plume product from NASA;
  - Carbon Mapper resuming its EMIT processing; or
  - another reviewed plume list that says which scenes it searched.

  Each needs its own decision record, a source for its plumes in `data/interim/plumes`, and then a
  later date in config.
- **Nothing announces a new plume product.** The plume search still asks for version 002 only, so
  someone has to look for a version 003.

## What this does not settle

- **EMIT passes between 2025-08-23 and 2026-08-21 rest on NASA's plume product alone.** Carbon
  Mapper's EMIT list had ended, and NASA's plumes are listed but do not enter the model
  (decision 0007). The pass table has 73 usable EMIT passes in that time, all recorded with no
  plume. For one, at Kiefer on 2026-04-18, NASA lists a plume outline that touches the landfill or
  its 500 m margin. These passes are left as they were; whether they should count needs its own
  decision.
- **NASA's catalogue no longer lists 25 of 43 plume outlines** in the project's box: 43 until
  2026-11-30, 18 since 2026-12-07. Why is not known. The project keeps every outline it ever downloaded, so its
  table still has all 43.
