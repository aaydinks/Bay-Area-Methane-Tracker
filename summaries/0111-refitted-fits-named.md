# PR #111: The refitted fits become the official and screening fits

**Status:** merged 2026-12-09 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/111)

## In one sentence

The two fits behind the website's figures are replaced by refits that can be rebuilt exactly,
and every check was run again on the new ones.

## Why it was needed

- **The old fits could not be rebuilt exactly.** PR 109 found that a fit's draws depended on
  what compiled code was already on the computer, and fixed it. Both fits behind the website
  were made before that fix.
- **The owner chose to replace them** after looking at a review copy built from the refits.
- **A fit is named only after it has been checked.** The checks on record were of the old fits.

## What it adds

- **Two new named fits,** made on exactly the same passes as the ones they replace:
  - official, the five studied landfills: `fit-20261209T063654Z` (95 usable passes);
  - screening, all 52 landfills: `fit-20261209T063713Z` (909 usable passes).
- **Every check rerun on them:** hold-out, comparison with operators' reports, sensitivity and
  the false-call test.
- **Earlier checks are kept and marked.** The website now shows a check of a fit that no longer
  supplies its figures as "superseded" and says which fit it checked.

## What we learned

- **The new fits rebuild exactly.** In the sensitivity check, the refit with unchanged settings
  matched each stored fit to the last digit. Before PR 109 the screening fit was off by up to
  6.9%.
- **The figures moved by sampling noise only.** Middle estimates are within 3.3% (official) and
  7.0% (screening) of the old ones, and within 0.4% and 2.1% where a plume was detected.
- **The checks came out as before.**

  | Check | Official fit | Screening fit |
  |---|---|---|
  | Hold-out (target 80%) | pass: 100% of 25 | pass: 99.6% of 255 (Bay Area 99.4%, North Valley 100%) |
  | Operators' reports | pass: 4 years compared, 4 outside the range, all explained | not run |
  | Sensitivity, ranking | order unchanged in 3 of 3 | rank correlation at least 0.96 |
  | Sensitivity, largest change | 1.70 times (1.49 where a plume was detected) | 2.52 times (2.03) |
  | False-call test (Gate 5) | not judged: too few passes | not run |

  - In each fit one sensitivity scenario failed its sampler checks and is listed, not counted:
    85% of plumes released for the official fit, detection limits doubled for the screening
    fit.
  - Gate 5 again had 2 fake dates with separate windows against the 35 it needs. None of the 12
    it could judge was called.
- **One studied landfill sits on the edge of the "insufficient data" rule.** With the new
  official fit it shows an estimate where it showed "insufficient data" before. It has 18
  usable passes and no detected plume, and its range is just under the rule's limit of two
  orders of magnitude. In each counted sensitivity scenario one landfill crossed that line.

## Still to do

- Decide whether the "insufficient data" rule needs a margin, so that sampling noise cannot
  move a landfill across it.
- The public website keeps its earlier copy until the owner promotes a new one.
- Gate 5 cannot be judged until there are more passes.
