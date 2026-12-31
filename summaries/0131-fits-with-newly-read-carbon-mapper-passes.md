# PR #131: The two fits are remade with the newly read Carbon Mapper passes and named

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/131)

## In one sentence

The two fits behind the website's figures are replaced by refits that include 30 more usable
passes, and every check was run again on the new ones.

## Why it was needed

- **The pass table grew.** PR 128 made the download read every Carbon Mapper scene collection.
  That added 30 usable passes: 13 by aircraft in April 2024 and 17 by Tanager in November 2026.
  A plume was detected on 10 of them.
- **A fit keeps the passes it was made from.** The two named fits were made before those passes
  existed, so scheduled runs could no longer carry their figures.
- **A fit is named only after it has been checked.** The checks on record were of the old fits.

## What it adds

- **Two new named fits,** made from a clean checkout:
  - official, the five studied landfills: `fit-20261231T002119Z` (103 usable passes, was 99);
  - screening, all 52 landfills: `fit-20261231T002334Z` (953 usable passes, was 923).
- **Longer runs for the 52-landfill fit:** 6,000 draws per chain, up from 3,000 (see below).
- **Every check rerun on them:** the repeat check, hold-out, comparison with operators'
  reports, sensitivity, the false-call test and the detection-limit comparison.

## What we learned

- **The figures moved little, and no published status changed.** Newby Island went from 14,285
  to 14,040 t/yr in the official fit. The largest move in the 52-landfill fit was Altamont, up
  22% from about 3,140 to 3,840 t/yr: its four new passes all showed a plume.
- **The 52-landfill fit needed more draws.** At 3,000 per chain it just missed its sampler
  checks on the new passes (r-hat 1.012 against a limit of 1.01, bulk ESS 406 against 400, no
  divergences), which would have left every landfill without an estimate. At 6,000 it passes
  (r-hat 1.005, bulk ESS 898), and the figures above are from that run.
- **The checks:**

  | Check | Official fit | Screening fit |
  |---|---|---|
  | Repeat check | pass | pass |
  | Hold-out (target 80%) | pass: 96.0% of 25 (was 100%) | pass: 99.2% of 258 |
  | Operators' reports | pass: 4 years compared, 4 outside the range, all explained | not run |
  | Sensitivity, ranking | order unchanged in 2 of 2 | rank correlation at least 0.96; order changed in 4 of 4 |
  | Sensitivity, largest change | 1.70 times (1.32 where a plume was detected) | 8.18 times (2.18) |
  | False-call test (Gate 5) | not judged: too few passes | not run |

  - For the official fit two sensitivity scenarios (fewer plumes released) failed their sampler
    checks and are listed, not counted. Before, all four counted.
  - For the screening fit all four sensitivity scenarios now count; before, the scenario with
    detection limits doubled failed its sampler checks and was left out. That scenario is the
    one that moves landfills with no detected plume by up to 8 times, as an earlier run of it
    (7 times) had shown.
  - Gate 5 again had 2 fake dates with separate windows against the 35 it needs. None of the
    16 it could judge was called.
- **Carbon Mapper's own detection limits still sit above the assumed ones:** 1.49 times for
  aircraft, 2.08 for EMIT and 4.29 for Tanager (3.86 before the new passes).

## Still to do

- The public website keeps its earlier copy until a new one is promoted.
- More passes are on the way from other sources, so these fits will be remade again.
- Which detection limits to use is still the owner's choice (decision record 0047).
- Gate 5 cannot be judged until there are more passes.
