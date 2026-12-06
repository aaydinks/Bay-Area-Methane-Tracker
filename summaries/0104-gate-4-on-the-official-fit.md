# PR #104: The hold-out and operator checks, run on the official fit

**Status:** merged 2026-12-05 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/104)

## In one sentence

The two checks that make up Gate 4 have now been run on the fit behind the website's figures,
and their public reports no longer carry a row of model figures per landfill.

## Why it was needed

- **Gate 4 had only ever run on simulated data.** It has two parts:
  - the hold-out check: fit the model on 80% of the passes and see whether it predicts the
    detections in the other 20%;
  - the operator comparison: set the model's yearly range beside the methane each operator
    reported to EPA, and explain every gap in writing.
- **The hold-out check could not find the right passes.** It read the whole pass table. That
  table now holds 52 landfills in two regions. The official fit covers the five studied
  landfills. A run would have pooled all 52 and said nothing about the published figures.
- **Its reports would have published too much.** Both checks wrote a table with a row per
  landfill into the public reports folder. The real fit rests on Carbon Mapper's passes, whose
  figures may be shown on the website but not republished as tables.

## What it adds

- **The hold-out check now checks a named fit.** It takes the exact passes that fit used, splits
  them, refits and predicts. By default it checks the official fit. It refuses a fit that used
  site traits such as the region term, because it cannot refit those yet.
- **Public reports give overall figures only.** The row per landfill, and the model's own
  figures in the operator comparison, are written to a folder that is not committed.
- **A written explanation for each operator gap,** kept in the registry and printed in the
  report. Each gives possible reasons in plain words. None says either figure is wrong.
- **The operator comparison appears on the website's methods page** with a plain label.

## What we learned

- **Hold-out: passed.** The held-out detections fell inside the model's 90% range for 25 of 25
  site-folds (5 landfills, 5 folds, 95 usable passes). The target is 80%.
  - One of the five refits failed its own diagnostics.
  - With so few passes per landfill the ranges are wide, so passing is weak evidence. In 15 of
    the 25 site-folds the model expected less than half a detection and none was seen.
- **Operator comparison: four years, four gaps.** Only two landfills have both a usable estimate
  and reported figures for the years the passes cover.
  - Newby Island, 2022 and 2023: the model's range sits above the reported figure.
  - Potrero Hills, 2022 and 2023: the model's range sits below it.
  - Likely reasons: the model gives one average for August 2022 to September 2026, with most
    passes in 2024; it counts only methane above 18 kg/hr seen in daytime and clear sky; the
    reported figures are calculated with EPA's method, not measured.
- **The gate passes as a documentation gate.** That means every gap has an explanation. It does
  not mean the figures agree.

## What comes next

- The owner should read the four explanations in `data/registry/operator_gap_notes.csv` and
  change any that do not match what they know of the sites.
- The 52-landfill screening fit has no hold-out check until the check can refit the region term.
- Gate 5 (the placebo test on real passes) is the next gate.
