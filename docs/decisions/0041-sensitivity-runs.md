# 0041: Sensitivity runs refit a named fit with one assumed input changed, and carry no pass mark

- **Status:** accepted
- **Date:** 2026-12-08

## Context

Two inputs of the model are not fitted to this project's data. They are taken from published
figures and written into `config/instruments.yaml`, all marked unconfirmed:

1. **Each instrument's detection curve.** Its midpoint, `q50`, is the leak rate the instrument
   sees half the time. It decides how much a pass that saw nothing counts.
2. **The release probability.** Some real plumes are held back in manual review and never
   published. The model assumes every real plume is released (1.0).

The plan (section 6.5) asks for a rerun with `q50` halved and doubled and with the release
probability at 0.7 and 0.85, and for a report of whether the order of the landfills holds. That
had not been built. The website's figures rest on these two assumptions, so a reader needs to
know how much the figures depend on them.

## Options considered

1. **Add options to `mw model fit` and compare the runs by hand.** It leaves five full runs in
   the run folder, any of which could later be mistaken for an official fit, and nothing ties
   the comparison together.
2. **A check of one named model run** (chosen), as decision record 0038 did for the hold-out
   check. It refits the passes saved with that run, so the sites, instruments and passes are the
   run's own, and writes one report.
3. **Set a pass mark,** for example "the order must not change". Rejected: the plan asks for a
   report, and a mark chosen now, with the result a minute away, would not be a real test. The
   reader is given the size of the movement instead.

## Decision

- **`mw validate sensitivity` checks one model run:** the official fit in `config/project.yaml`,
  or the one `--run-id` names. It refits that run's saved passes five times, with the run's own
  sampler settings: once as configured (the baseline), then with every instrument's `q50` times
  0.5 and times 2, then with every instrument's release probability at 0.85 and at 0.7. One
  input changes at a time. A run fitted with site covariates is refused, as in the hold-out
  check.
- **Every scenario is compared with the baseline refit,** not with the stored estimates, so the
  only difference is the changed input. The report also says how close the baseline's medians
  are to the stored ones, which shows the refit reproduces the run.
- **What is reported, per scenario:** whether the fit passed the sampler checks; Spearman's rank
  correlation of the median annual totals; whether the order of the landfills and the top
  landfill are unchanged; how many landfills' medians stay inside the baseline's 90% range; and
  the smallest and largest ratio of scenario median to baseline median over the landfills, for
  the annual total, the emitting share and the mean rate. A scenario whose fit failed the
  sampler checks is listed and not counted.
- **No pass mark.** The command exits 0 when the report is written. The website's result column
  takes pass, fail or dry-run, so the row is stored as dry-run and the methods page shows it as
  "report only", with a note that says so.
- **Overall figures only in the public report** (decision record 0038). No landfill is named.
  The table with a row per scenario and landfill goes to
  `data/processed/validation/sensitivity/`, which is not committed.
- **The scenario fits are not model runs.** Nothing is written to the run folder, so none can be
  published or named as the official fit.

## Consequences

- **First run (2026-12-08), on the official fit `fit-20261122T211406Z`:** 95 usable passes at
  five landfills, all five fits passed the sampler checks, and the baseline gave the stored
  medians back. The order of the landfills by annual total was the same in all four scenarios.
  No landfill's median annual total moved by more than a factor of 1.81 (detection limit
  doubled), and every scenario's medians stayed inside the baseline's 90% ranges.
- **The annual total is steadier than its two parts.** Halving or doubling `q50` moved the
  emitting share by up to a factor of about 3 and the mean rate by up to about 2, in opposite
  directions, so their product moved less. The emitting share and the mean rate of a landfill
  should be read with more caution than its annual total.
- **Fewer plumes released means higher estimates.** At 70% released the median annual totals
  rose by 14% to 56%.
- The detection curves stay unconfirmed, so the report is stamped provisional.
- A run with site covariates (the 52-landfill screening fit) cannot be checked this way yet.
- The scenarios change every instrument together. A curve that is wrong for one instrument only
  is not tested.
