# 0038: Gate 4 checks a named fit, and its public reports carry no per-landfill model figures

- **Status:** accepted
- **Date:** 2026-12-05

## Context

Gate 4 has two parts: the hold-out check (fit on 80% of the passes, predict the detections in
the other 20%) and the comparison with what operators report to EPA. Both were built and tried on
simulated data. Neither had run on the real fit.

Two things stood in the way.

1. **The hold-out check did not know which fit it was checking.** It read the whole pass table.
   Since the registry grew to 52 landfills in two regions, that table holds far more than the
   official fit, which covers the five studied landfills. A run would have pooled all 52 with no
   region term (decision record 0023 forbids that for a fit), and its result would have said
   nothing about the figures on the website.
2. **Both reports wrote a table with a row per landfill into `reports/validation/`.** Everything
   in that folder is public and is read into the website. The real fit rests on Carbon Mapper
   passes, which may be shown but not republished as data tables or individual values (decision
   record 0017). The website's own downloads already leave the model's figures out.

## Options considered

1. **Give the hold-out command the same site and tier options as `mw model fit`.** It works, but
   the person running it has to repeat the fit's choices by hand, and nothing ties the result to
   a fit.
2. **Check a named model run** (chosen). A run keeps the exact passes it was fitted to. The
   hold-out check splits and refits those, so the sites, instruments and passes are the run's own.
3. **Commit the full tables anyway.** Rejected: it would publish, as a file, figures the website
   withholds from its downloads.
4. **Commit no report for a real run.** Rejected: the gate results are part of what the project
   promises to show.

## Decision

- **The hold-out check on real passes is a check of one model run.** `mw validate holdout`
  checks the official fit named in `config/project.yaml`; `--run-id` names another. It refits the
  passes saved with that run. The report names the run, how many passes and landfills it holds,
  and the instruments the run left out.
- **What it will not do.** A run fitted with site covariates (the region term included) is
  refused, because the check cannot refit those yet. `--include-unsearched` cannot be combined
  with a run. With `--include-unsearched` and no run named, the older path still builds its own
  selection from the pass table, and stops when the registry holds landfills of several tiers.
- **Public reports from real passes carry overall figures only.**
  - Hold-out: the share of site-folds inside the range, the calibration table by size of
    prediction, and how many fold fits failed their diagnostics. The row for each landfill and
    fold goes to `data/processed/validation/holdout/`.
  - Operator comparison: each compared year, the operator's figure, whether the model's 90% range
    sits above, below or around it, and the written explanation. The model's median, range and
    ratio go to `data/processed/validation/operator/`.
  - `data/processed/` is not committed.
- **Explanations live in `data/registry/operator_gap_notes.csv`**, one per landfill and year. An
  explanation gives possible reasons in plain words and no figure from the model. The gate fails
  while a gap has none.

## Consequences

- The hold-out result now describes the fit the website shows.
- The screening fit (52 landfills, with the region term) has no hold-out check until the check
  can refit covariates.
- A reader of the repository sees the direction of each operator gap and its explanation, not the
  model's figures. Those are on the website, where the display terms allow them. If Carbon
  Mapper's written terms turn out to allow tables, this can be relaxed.
- With few passes per landfill the predictive ranges are wide, so a pass of the hold-out check is
  weak evidence. The report gives the calibration table so a reader can see that.
- The simulated hold-out dry run is unchanged and still writes its rows beside its report.
