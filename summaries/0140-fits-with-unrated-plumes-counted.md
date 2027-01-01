# PR #140: The fits are remade with unrated plumes counted as detections, and named

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/140)

## In one sentence

The three fits behind the figures are replaced by refits in which a pass with a listed plume
counts as a detection even when no emission rate was published, and every check was run again.

## Why it was needed

- **Twenty-nine passes were entered the wrong way round.** Carbon Mapper lists some plumes
  without a rate. The pass table dropped those plumes, so a pass whose only plumes had no rate
  was stored as "looked and saw nothing". PR 139 corrected the rule (decision record 0064).
- **Detections rose from 147 to 176,** and nothing else in the tables changed.
- **A fit keeps the passes it was made from,** so the three named fits no longer matched.

## What it adds

- **Three new named fits,** made from a clean checkout:
  - official, the five studied landfills: `fit-20261231T015026Z` (103 usable passes, 42 with a
    plume, was 34);
  - screening, all 52 landfills: `fit-20261231T015038Z` (953 usable passes, 176 with a plume,
    was 147);
  - earlier period, 2017 to 2022: `fit-20261231T015119Z` (117 passes, 52 with a plume, was 49).
- **Longer runs for every fit:** 2,000 draws per chain, up from 1,000 (see below).
- **Every check rerun on them.**

## What we learned

- **Estimates rose where the corrected passes were, and no status changed.**

  | Landfill | Passes with a plume | Before (t/yr) | After (t/yr, 90% range) |
  |---|---|---|---|
  | Newby Island | 27 to 30 | 14,040 | 15,740 (13,020 to 19,260) |
  | Potrero Hills | 7 to 12 | 1,310 | 2,240 (1,430 to 3,310) |
  | Forward | 13 to 17 | 9,190 | 11,990 (8,470 to 16,810) |
  | Altamont | 21 to 26 | 3,840 | 4,760 (3,730 to 6,060) |
  | Hay Road | 11 to 14 | 3,110 | 4,010 (2,830 to 5,510) |
  | Highway 59 | 1 to 4 | 280 | 1,360 (610 to 2,570) |

  The first two rows are from the official fit, the others from the 52-landfill fit. In the
  earlier period the same four landfills have an estimate as before.
- **The five-landfill fit needed more draws.** At 1,000 per chain it passed its r-hat check by
  a hair on these tables (1.00995 against a limit of 1.01). At 2,000 it is 1.004. More draws
  change no assumption of the model.
- **The checks:**

  | Check | Official fit | Screening fit |
  |---|---|---|
  | Repeat check | pass | pass |
  | Hold-out (target 80%) | pass: 100% of 25 | pass: 99.6% of 258 |
  | Operators' reports | pass: 4 years compared, 3 outside the range (was 4), all explained | not run |
  | Sensitivity, ranking | order unchanged in 4 of 4 | rank correlation at least 0.97; order changed in 3 of 3 |
  | Sensitivity, largest change | 1.74 times (1.45 where a plume was detected) | 12.75 times (2.25) |
  | False-call test (Gate 5) | not judged: too few passes | not run |

  - The earlier-period fit repeats exactly too.
  - Potrero Hills in 2022 now agrees with the operator's report; it sat below it before.
  - For the screening fit one sensitivity scenario (70% of plumes released) failed its sampler
    checks and is listed, not counted. The largest change, 12.75 times, is at a landfill with no
    detected plume when detection limits are doubled.
  - Gate 5 again had 2 fake dates with separate windows against the 35 it needs. None of the
    17 it could judge was called.
- **Carbon Mapper's own detection limits still sit above the assumed ones:** 1.49 times for
  aircraft, 2.08 for EMIT and 4.29 for Tanager.

## Still to do

- The public website keeps its earlier copy until a new one is promoted.
- The model takes a missing rate as saying nothing about a plume's size. The evidence for that
  is weak (decision record 0064).
- Two more sources wait on a renewed NASA login and would change the pass table again: the
  cloud over each landfill on EMIT passes (PR 134) and NASA's AVIRIS-3 images (PR 135).
- Which detection limits to use is still the owner's choice (decision record 0047).
