# PR #119: The two fits are remade with the new Tanager passes and named

**Status:** merged 2026-12-19 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/119)

## In one sentence

The two fits behind the website's figures are replaced by refits that include 14 more usable
Tanager passes, and every check was run again on the new ones.

## Why it was needed

- **The pass table grew.** PR 118 reads scenes from a second Tanager platform as Tanager
  passes, which added 18 passes (14 usable) and 2 detections.
- **A fit keeps the passes it was made from.** The two named fits were made before those
  passes existed, so the repeat check failed for them and scheduled runs could not carry
  their figures.
- **A fit is named only after it has been checked.** The checks on record were of the old fits.

## What it adds

- **Two new named fits,** made from a clean checkout with the same settings as before:
  - official, the five studied landfills: `fit-20261219T082716Z` (99 usable passes, was 95);
  - screening, all 52 landfills: `fit-20261219T082728Z` (923 usable passes, was 909).
- **Every check rerun on them:** the repeat check, hold-out, comparison with operators'
  reports, sensitivity, the false-call test and the detection-limit comparison.
- **Earlier checks are kept.** The website shows a check of a fit that no longer supplies its
  figures as "superseded".

## What we learned

- **The figures barely moved.** The two landfills with a public estimate changed by less than
  9%: Newby Island from 14,496 to 14,285 t/yr and Potrero Hills from 1,431 to 1,312 t/yr.
  No published status changed.
- **The checks came out as before.**

  | Check | Official fit | Screening fit |
  |---|---|---|
  | Repeat check | pass | pass |
  | Hold-out (target 80%) | pass: 100% of 25 | pass: 99.6% of 255 (Bay Area 100%, North Valley 98.9%) |
  | Operators' reports | pass: 4 years compared, 4 outside the range, all explained | not run |
  | Sensitivity, ranking | order unchanged in 4 of 4 | rank correlation at least 0.96 |
  | Sensitivity, largest change | 1.77 times (1.48 where a plume was detected) | 2.52 times (2.10) |
  | False-call test (Gate 5) | not judged: too few passes | not run |

  - For the screening fit one sensitivity scenario, detection limits doubled, failed its
    sampler checks and is listed, not counted.
  - Gate 5 again had 2 fake dates with separate windows against the 35 it needs. None of the
    17 it could judge was called.
- **Carbon Mapper's own detection limits still sit above the assumed ones:** 1.49 times for
  aircraft, 2.08 for EMIT and 3.86 for Tanager (4.07 before the new passes).

## Still to do

- The public website keeps its earlier copy until a new one is promoted.
- Which detection limits to use is still the owner's choice (decision record 0047).
- Gate 5 cannot be judged until there are more passes.
