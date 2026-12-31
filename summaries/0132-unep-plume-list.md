# PR #132: UNEP's plume list as a second list of detections

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/132)

## In one sentence

The project now reads the United Nations Environment Programme's (UNEP) own list of methane plumes
seen from space, and checks how often UNEP lists one at a landfill on a day the project recorded
none.

## Why it was needed

The project's plumes come almost entirely from one group, Carbon Mapper. When a satellite passes a
landfill and that group lists no plume, the project counts it as "looked and saw nothing". A
second reviewer, working from some of the same satellite scenes, is a way to test that.

## What it adds

- **A new download.** UNEP's file is saved, and its plumes are placed at the landfills by the same
  rule the project uses for its own. Satellites whose view is too coarse to pick out one landfill
  are left out.
- **Yearly counts for each landfill:** the days UNEP lists a plume, and how many of those have no
  Carbon Mapper plume.
- **A cross-check report** that sets each UNEP day beside what the project had recorded.

UNEP's list holds plumes only. It does not say which days were looked at and found clear. So it
adds nothing to the methane estimates, and a landfill with no UNEP plume reads "none listed", never
zero.

## What we learned

- UNEP lists a plume on 39 landfill-days at 6 landfills. On 22 of them Carbon Mapper has none.
- **On 18 of the 566 usable passes of NASA's EMIT instrument that the project recorded with no
  plume, UNEP lists one.** On 4 of the 18 Carbon Mapper also saw a plume but gave no amount, so the
  project's step dropped it. NASA alone outlined a plume on 5. On 9, only UNEP lists one.
- Four more UNEP days fall on recent EMIT scenes the project had set aside because nobody it reads
  had searched them.
- It works the other way too: UNEP lists only 11 of the 17 EMIT passes on which the project
  recorded a plume. Neither list is complete.

This is not a miss rate, because nobody outside UNEP knows how many scenes it searched.

## Still to do

- Ask UNEP which licence applies to the file, and whether counts and rates may be shown. The two
  statements found differ. Until then the counts appear only in private review copies, and no rate
  is shown.
- Ask UNEP for the list of scenes it searched. With it, its plumes could be considered for the
  estimates.
- Look at the 18 passes by hand, and decide how the project should treat a pass where a plume was
  seen but no amount was given.
