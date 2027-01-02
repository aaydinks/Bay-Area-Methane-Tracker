# PR #146: The fits are remade on the new EMIT passes, and named

**Status:** open · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/146)

## In one sentence

The two fits behind the current figures are replaced by refits that use 400 more passes by NASA's
EMIT instrument and 14 more passes with a plume, and every check was run again.

## Why it was needed

- **The pass table grew.** EMIT passes are now judged by the cloud over the landfill itself
  (PR 134), and NASA's own list of EMIT plumes counts where Carbon Mapper has none (PR 133, whose
  files could only be read once the NASA login was renewed).
- **Usable passes rose from 953 to 1,353,** and passes with a plume from 176 to 190.
- **A fit keeps the passes it was made from,** so the two named fits no longer matched the table.

## What it adds

- **Two new named fits,** made from a clean checkout:
  - official, the five studied landfills: `fit-20270102T081635Z` (168 usable passes, was 103; 48
    with a plume, was 42);
  - screening, all 52 landfills: `fit-20270102T081656Z` (1,353 usable passes; 190 with a plume).
- **Every check rerun on them,** with the reports.
- **Refreshed written explanations** for the gaps between the estimates and operators' reports,
  since they quote pass counts, and three new ones: Kirby Canyon in 2023 and Ox Mountain in 2022
  and 2023.
- **NASA's plume files are read.** NASA gives a rate for 1 of the 18 plumes it still lists here.
  The other 17 say "NA" and count as a plume of unknown size.

The earlier-period fit is unchanged. Its aircraft passes are from before EMIT flew.

## What we learned

- **Most estimates moved a little, and a few moved a lot.**

  | Landfill | Before (t/yr) | After (t/yr, 90% range) | What changed |
  |---|---|---|---|
  | Newby Island | 15,740 | 12,840 (10,200 to 16,170) | 16 more EMIT passes, 11 with no plume |
  | Potrero Hills | 2,240 | 2,280 (1,490 to 3,290) | 12 more EMIT passes, one with a plume |
  | Forward | 11,990 | 14,420 (10,520 to 19,820) | four more passes with a plume |
  | Keller Canyon | 5,920 | 4,300 (2,860 to 6,090) | 12 more EMIT passes, none with a plume |
  | Ox Mountain | 5,720 | 2,320 (570 to 5,400) | 8 more EMIT passes, none with a plume |

  The first two rows are from the official fit, the others from the 52-landfill fit.
- **Ox Mountain now has an estimate.** It was marked "insufficient data" because its range was too
  wide. No other landfill changed status.
- **Ranges are narrower at 41 of the 52 landfills,** mostly by a small amount.
- **The checks:**

  | Check | Official fit | Screening fit |
  |---|---|---|
  | Repeat check | pass | pass |
  | Hold-out (target 80%) | pass: 100% of 25 | pass: 98.8% of 260 |
  | Operators' reports | pass: 4 years compared, 3 outside the range, all explained | pass: 26 compared, 19 outside, all explained |
  | Sensitivity, ranking | order unchanged in 4 of 4 | rank correlation at least 0.97; order changed in 4 of 4 |
  | Sensitivity, largest change | 1.77 times (1.47 where a plume was detected) | 13.57 times (2.33) |
  | False-call test (Gate 5) | not judged: too few passes | not run |

- **The false-call test is closer to being judged.** It has 7 independent fake dates of the 35
  it needs, up from 2. One of 86 fake dates was called.
- **The estimates lean more on EMIT passes that saw nothing.** EMIT sees only very large plumes,
  and the size it can see is assumed, not confirmed. Carbon Mapper rates its own EMIT scenes as
  about 2.25 times less sensitive than the project assumes. If the assumed limit is doubled, the
  five landfills' totals rise by 1.13 to 1.69 times.

## Still to do

- **A sourced detection limit for EMIT.** It now matters more than before.
- **Replace the five outlines that take in water,** where EMIT passes are only partly judged.
- **Build a review copy from the new fits,** and rebuild the hosted review site, with the owner's
  go-ahead.
