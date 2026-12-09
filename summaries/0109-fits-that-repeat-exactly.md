# PR #109: A fit now gives the same answer every time it is run

**Status:** merged 2026-12-08 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/109)

## In one sentence

The same fit, run twice with the same passes and settings, could come out slightly different;
the cause was found and removed, so a fit can now be repeated exactly on any machine.

## Why it was needed

- **PR 108 found that a refit did not match.** Refitting the 52-landfill screening fit gave
  middle estimates up to 6.9% away from the stored ones, with nothing changed.
- **The project promises reproducible numbers.** Its definition of done says every published
  number can be rebuilt from a clean copy of the repository.

## What it adds

- **The cause.** Before sampling, the model is turned into fast machine code, and that code is
  kept on disk so the next run can skip the step. By default the compiler was allowed to
  reorder long sums to save time. Which order it picked depended on how much of the code was
  already on disk. Sums added in a different order differ in the last decimal place, and over
  thousands of sampling steps that grows into a different set of draws.
- **The fix.** Reordering is turned off for all model code. The sums are now added the same way
  every time.
- **A record.** Each run now writes down that the setting is off, and the versions of the two
  libraries that compile and sample the model.
- **A test.** It fits the same simulated data twice, once with nothing on disk and once with
  everything on disk, and requires identical draws. It fails on the code before this change.

## What we learned

- **What it was not.** Tests on the real fits ruled out a changed model (today's model gives
  the stored fits' own values to 13 decimal places), a different sampler, a busy machine, and
  the number of processor threads.
- **Each state repeated exactly on its own.** Two runs from a clean disk matched each other,
  and two runs from a full disk matched each other. That is why refits looked reproducible
  until the stored code changed.
- **The official fit matched only by luck.** Its code happened to be on disk both times. From a
  clean disk it did not match either.
- **The fix costs nothing in speed.** The screening fit takes about 21 seconds either way.
- **The differences were the size of sampling noise.** Refitted with the fix:

  | Fit | Largest change in a middle estimate | Where a plume was detected |
  |---|---|---|
  | Official (5 landfills) | 3.3% | 0.4% |
  | Screening (52 landfills) | 7.0% | 2.1% |

  The order of the five studied landfills did not change.
- **One studied landfill sits on the edge of the "insufficient data" rule.** Sampling noise
  alone moves it across. This was there before; the refit made it visible.

## Still to do

- **The fits behind the website were made before this change,** so they cannot be rebuilt
  exactly from a clean copy. The fit that is frozen for publication should be made after it.
  Naming a new official fit is the project owner's decision.
- Look at the landfill that sits on the edge of the "insufficient data" rule, and at whether
  the rule should have a margin.
- The slow statistical tests pass with the change (6 of 6). The committed reports of the checks
  on simulated data were not rerun; they do not depend on exact draws.
