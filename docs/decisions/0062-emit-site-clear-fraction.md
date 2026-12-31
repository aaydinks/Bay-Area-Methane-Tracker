# 0062: An EMIT pass is judged by the cloud over the landfill, not over the whole scene

- **Status:** proposed. The step is built and tried on the five pilot landfills. It changes no table until
  the files for all 52 landfills have been read, which needs a new Earthdata token.
- **Date:** 2026-12-30

## Context

A pass counts as usable when the scene covers at least 80% of the landfill and at least 70% of the
view is clear. For EMIT, "clear" came from one cloud figure for the whole scene, about 72 km across.

- **Most EMIT passes set aside are set aside on that figure alone.** Of 1,271 EMIT landfill-passes on
  2026-12-30, 583 are usable and 688 are not. 42 of the 688 lack footprint coverage. The other 646 fail
  only on the scene's cloud figure.
- **The figure says little about one landfill, and is often not about cloud.** NASA's quick-look
  picture of the scene of 2026-02-12 (listed as 98% cloud) is mostly open ocean with scattered cloud, and
  NASA's newer mask product lists the same scene as 3%. In the scene of 2025-04-14 (96%) most of the
  picture is blank, and the strip that was sent down is clear around the bay.
- **Plumes were thrown away.** Eight EMIT plumes with a rate, attributed to landfills, were left out of the
  fits because their pass was "not usable".

Sentinel-2 passes have used the clear share around each landfill since decision 0014.

## What says a pixel is clear

Read on 2026-12-30 from NASA's documents and code:

- **The methane file is already masked.** The EMIT L2B trace gas algorithm document
  (`EMIT_L2B_TRACE_GAS_ATBD.md`, `emit-sds/emit-sds-tgp`) says so three times: section 4.2.1 (pixels flagged
  as cloud or water in the L2A mask, and very bright pixels, are left out of the matched filter's
  results), section 4.2.4 (clouds and water are masked with the L2A mask) and section 5, item 1 (cloud,
  water and saturation masks are in place).
- **How.** `parallel_mf.py` in `emit-sds/emit-ghg` sets a pixel to no-data (-9999) in all three layers when any of
  the L2A mask's first three bands (cloud, cirrus, water) is set. That line is the same in the five
  versions that made the project's scenes (v0.3.3, 0.3.4, 0.3.6, 0.3.7 and 0.3.8).
- **So a pixel with an enhancement is a pixel a plume search could use,** and the separate L2A mask need
  not be read. NASA's reviewers look at this masked file when they search for plumes.
- **The mask is not perfect.** The same document (4.2.4) says some cloud, mostly edges, gets through.
  NASA's version 1.0.1 masks cloud only where the old test and a newer one agree, so the mask used here
  is not looser on cloud than NASA's own current choice.

## Decision

1. **Clear share = the part of the landfill's outline where the enhancement file has data.** Parts the
   file does not reach count as not clear.
2. **Water inside an outline is not scored.** NASA blanks water as it blanks cloud. 23 landfills have only a
   provisional circle for an outline, and two of those take in much of the Bay: by the Census water map,
   40% of Burlingame's circle and 38% of Third Avenue's is water (no other outline in the nine Bay Area
   counties is above 20%; the water map on disk does not cover the North Valley). They would have failed
   0.7 on most passes. A point is left out when it has data less than half as often, over all of the
   landfill's passes, as the outline's best-seen point: cloud comes and goes over the whole landfill,
   water stays. The table records how much of each outline was scored (`outline_scored`).
3. **The pass mark stays at 0.7.** The documents give no reason for another.
4. **All of a day's scenes are read together.** A point is clear if any of them shows it. This matters:
   a scene's file can be empty over a landfill that lies inside its catalogue outline. On 14 of the 17
   pilot passes with two scenes, one file is empty there and the other shows the landfill whole. If one
   of the day's scenes has not been read, the pass has no share.
5. **Only passes with enough footprint coverage are read:** 1,229 of 1,271, from 400 scenes, 1,421 small
   windows in all (the outline's bounding box plus 1 km). The others cannot be usable either way.
6. **`mw ingest emit-clear` reads the windows,** four scenes at a time, asking again only after a temporary
   error. A refused login stops the run at once. A stopped run is picked up where it was, and counts for
   nothing until it finishes.
7. **A pass with no saved window is missing, not given the scene figure.** This is Sentinel-2's rule in a
   rebuild (decision 0046): the step stops and says how many. One exception, also Sentinel-2's: if NASA's
   server has no file for a scene, that answer is saved and the pass keeps the scene figure, marked
   `scene`.
8. **Until a first read has finished, nothing changes.** `mw rebuild` and `mw refresh` then say that EMIT
   passes keep the scene figure. `mw rebuild --through` an earlier date also gives the old table.
9. **`mw refresh` never downloads these files.** It uses the saved ones. EMIT's countable passes end on
   2026-08-31 (decision 0057), and Earthdata tokens last 60 days, so a download there would mostly fail.
10. **The pass table says which figure was used:** `valid_frac_source` is `site-emit`, and the scene figure
   is kept in `valid_frac_scene`. The website's database accepts only the three older names (migration
   0006), so a published pass leaves the name empty until a migration adds it.

## What was found

**The full read has not been done.** The Earthdata token in use expired on 2026-12-16 at 19:15 UTC. On
2026-12-30 NASA's server answered 401 for the enhancement, uncertainty and sensitivity files and for the
L2A mask. Results for the other 47 landfills are not known.

**The five pilot landfills could be judged** from windows saved in October 2026 (`datasets/emit/windows`), which
cover all 126 of their passes with enough footprint. `mw ingest emit-clear --trial` repeats this with no
network:

| Landfill | Passes | Usable by the scene figure | Usable by the landfill | Gained | Lost |
|---|---|---|---|---|---|
| Acme Fill | 27 | 10 | 23 | 13 | 0 |
| Newby Island | 25 | 5 | 22 | 17 | 0 |
| Potrero Hills | 29 | 14 | 26 | 12 | 0 |
| Shoreline | 23 | 4 | 22 | 18 | 0 |
| Sonoma Central | 22 | 8 | 17 | 9 | 0 |
| **All five** | **126** | **41** | **110** | **69** | **0** |

- **"None lost" is a pilot result.** It may not hold at the other 47. The step's output lists every
  landfill's gains and losses, and every outline that was only partly scored.
- **The water rule was tried on made-up circles at the Bay's edge**, with the same windows. All five pilot
  outlines are scored whole. Around Acme Fill, a circle that is 40% water would have 12 usable passes with
  every point scored and 22 with water left out; the landfill itself has 23. Around Shoreline, circles
  over salt ponds had only a quarter of their points scored and 15 usable passes against the landfill's 22.
  A low `outline_scored` is therefore a sign that the outline needs replacing.
- **Every pass with a listed plume is clear by the new rule.** There are 10, with shares of 0.96 to 1.00.
  Six of them were not usable before. This is the best check of the rule, because the plumes were found by
  people who did not use it.
- **What the 69 are.** Five carry a plume with a rate (four at Newby Island, one at Potrero Hills) and 64
  enter as passes with no plume.
- **The share is nearly all or nothing.** 118 of the 126 are below 0.02 or above 0.98, so the exact pass
  mark hardly matters.
- **The pictures agree where they were checked.** Four passes are clear over the landfill in scenes listed
  as 96% or 98% cloud. NASA's public pictures of those three scenes, matched to the landfills by eye, show
  Shoreline clear in all three. At Newby Island on 2024-04-05 there is broken cloud, and a strip with no
  picture, close by.

## To decide before `mw ingest emit-clear` is run

Once the command finishes, the next `mw coverage build`, `mw refresh` or scheduled run uses the new shares by
itself. So this comes first:

**Was a very cloudy scene searched for plumes at all?** A usable pass with no plume enters the model as
"looked and saw nothing" (decision 0016). NASA's first reviewer sets flags on scenes "overwhelmingly
dominated by cloudiness" (section 4.2.4), so some may have been passed over. What the downloads show:

- The cloudiest scene with a published plume at a landfill is listed at 85% (Newby Island, 2023-03-31, from
  Carbon Mapper's list). NASA's own 43 plume outlines all come from scenes listed at 42% or less.
- Carbon Mapper's list of EMIT scenes has 155 of the 345 scenes up to 2025-08-22: 104 of the 167 listed at
  30% cloud or less, and 13 of the 64 listed above 80%, six of those above 95%.
- Of the 646 passes that could be gained, 178 are in scenes listed above 85%. At the pilots, 4 of the 69 are.

The scene figure is a poor guide to real cloud, as shown above, so no limit is set here. The owner may
prefer to leave out passes in scenes above some figure, or to count only scenes known to have been
searched. The second would also remove passes that count today. Either needs a small code change first.

## Options turned down

- **Read the L2A mask as well.** Its newer cloud test may catch thin cloud the old one misses. It is a
  second, much larger file per scene, and NASA's plume search did not use it for these versions. It is worth
  a comparison once a token works; none was made here.
- **Use the pilot windows now.** The five pilots would be judged by one rule and the other 47 landfills by
  another, in one table and one screening fit.
- **Give a pass with no window the scene figure.** The two figures differ too much to mix unseen.

## Consequences

- **Merging this changes no pass and no estimate.** Rebuilt on 2026-12-30, the pass table and the
  detections are byte for byte the ones in use.
- **Once the full read is used, the named fits no longer match the pass table.** The official fit's
  landfills gain the 69 passes above; the gain for the screening fit's 52 is known only after the read. Both
  must be fitted and checked again, and scheduled review copies wait until then.
- **More passes are not the same as more certainty.** EMIT sees only very large plumes (assumed 50%
  detection near 600 kg/hr), so passes with no plume narrow the ranges of large emitters a little and say
  little about small ones.
- **A plume with no rate still counts as "no plume".** One of the 69 (Newby Island, 2023-03-27) has such a
  plume. Seven EMIT passes counted today have the same problem. This record does not change that.
