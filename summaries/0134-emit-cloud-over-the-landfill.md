# PR #134: EMIT passes are judged by the cloud over the landfill

**Status:** open · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/134)

## In one sentence

The project can now tell whether the sky over a landfill itself was clear when NASA's EMIT instrument
passed, instead of relying on one cloud figure for a scene about 72 km across; it is not in use yet.

## Why it was needed

- **Good passes were being set aside.** EMIT is an instrument on the International Space Station. A pass
  counts only if the view was at least 70% clear. Of 688 EMIT passes set aside, 646 failed only on the cloud
  figure for the whole scene.
- **That figure says little about one landfill.** One scene listed as 98% cloud is mostly open ocean, with the
  landfill beside it in clear view.
- **Real plumes were left out.** Eight plumes measured at landfills were ignored because their pass was "not
  clear".

## What it adds

- **A cloud check per landfill.** NASA's methane file is blank wherever NASA saw cloud or water. The new step
  measures how much of each landfill's outline has data.
- **Care with water.** Some outlines are rough circles that take in part of the Bay. Water is left out, so it is
  not mistaken for cloud.
- **Saved files,** so the pass table can be rebuilt later without the internet.
- **Decision record 0062,** with the evidence and what is still open.

## What we learned

- **At the five studied landfills, usable EMIT passes go from 41 to 110 of 126.** None is lost. This used files
  saved in October.
- **The rule agrees with known plumes.** All 10 passes with a listed plume are clear by the new rule, and six of
  them are thrown out today.
- **More passes are not the same as more certainty.** EMIT sees only very large plumes, so a pass with no plume
  narrows the ranges a little for large emitters and says little about small ones.
- **The other 47 landfills are not done.** The login token for NASA's files expired on December 16, 2026.
  Nothing in the tables or estimates has changed.

## Still to do

- **Decide about very cloudy scenes.** If nobody searched such a scene for plumes, a clear landfill in it should
  not count as "looked and saw nothing". This comes before the next step.
- **Get a new NASA token and read the files** for all 52 landfills. The part that reads NASA's files has not yet
  been tried on the live server.
- **Fit and check both models again** afterwards, since they will no longer match the pass table.
