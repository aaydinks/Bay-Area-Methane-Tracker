# PR #129: Newer NASA EMIT scenes are recorded, but not yet counted as passes

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/129)

## In one sentence

NASA moved its list of EMIT scenes to a new version, so the project's EMIT record had stopped in
August 2026; the newer scenes are now recorded, but kept out of the estimates until someone has
searched them for plumes.

## Why it was needed

- **The record stopped without a word.** EMIT is an instrument on the International Space Station.
  The project read version 002 of NASA's scene list, which ends on August 31, 2026. Newer scenes
  are only in version 003.
- **Simply adding them would have been wrong.** The estimates treat a clear pass with no plume as
  "looked and saw nothing". NASA's reviewed list of plumes also ends on August 31, so nobody the
  project reads has looked at the newer scenes. An outside list, not rechecked here,
  reports plumes on two of those days.

## What it adds

- **Newer scenes are read** from version 003. Scenes up to August 31 still come from version 002,
  because version 003 is missing about a fifth of them.
- **They are held back.** They go into a table of their own and never become passes. Each run says
  how many were held back and why.
- **A setting for the last searched day,** with its source, to be moved when a plume search covers
  later scenes.
- **Decision record 0057,** with what would let these scenes count.

## What we learned

- **20 scenes are held back so far,** on six days from September 26 to November 28, 2026. Counted
  as passes, they would have added 41 clear passes at 26 landfills, all marked "no plume".
- **Nothing already built changes.** The scene table remade from the saved downloads is identical
  to the one in use. No pass is added and no estimate moves.
- **An older gap came to light.** 73 clear EMIT passes between August 23, 2025 and August 21, 2026
  rest on NASA's plume list alone, and that list does not feed the estimates. For one of them, at
  Kiefer on April 18, 2026, NASA lists a plume outline touching the landfill or its 500 m margin,
  while the project's table says no plume.
- **NASA's plume list got shorter.** Its list for the project's area went from 43 to 18 in early
  December 2026. Why is not known. The project's table still has all 43.

## Still to do

- **Find a plume search for the newer scenes:** a new NASA plume list, Carbon Mapper resuming its
  EMIT work, or another reviewed list. Each needs its own decision.
- **Decide what to do about the 73 older passes and the plumes no longer listed.** Neither is changed here.
