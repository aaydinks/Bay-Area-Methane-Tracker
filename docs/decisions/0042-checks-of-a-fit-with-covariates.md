# 0042: The hold-out and sensitivity checks refit a run with the covariates it recorded

- **Status:** accepted
- **Date:** 2026-12-08

## Context

The website shows figures from two fits. The official fit covers the five studied landfills.
The screening fit covers all 52 landfills in two regions and carries a region term, a site
covariate that lets the North Valley differ from the Bay Area (decision record 0023).

The hold-out check (decision record 0038) and the sensitivity runs (decision record 0041) check
a named model run by refitting its saved passes. Both refused a run fitted with site covariates,
because they built the model without any. So the screening fit, which supplies the estimate for
47 of the 52 landfills, had no check on real passes at all.

## Options considered

1. **Refit the screening fit without its region term.** Rejected: that is a different model, and
   decision record 0023 forbids pooling two regions without the term.
2. **Read the covariates from today's configuration.** Rejected: the configuration may have
   changed since the fit. A check must refit the model that produced the published figures.
3. **Rebuild the covariates the run recorded, and stop if they no longer come out the same**
   (chosen).

## Decision

- **Both checks take a run's own model settings from its run manifest:** the names of its
  covariates and the sampler settings (a pooled fit runs longer chains). A run that recorded no
  sampler settings is refitted with those in `config/model.yaml`, as before.
- **The covariates are rebuilt from the site table over the run's sites, and must match.** The
  manifest records how each covariate was centred and scaled. If the rebuilt values differ, the
  site table has changed since the fit, a refit would not be the same model, and the check
  stops and says so.
- **Every fold of the hold-out check uses the covariates as standardized over all of the run's
  sites,** not over the fold's training passes, so each fold fits the same model as the run.
- **The hold-out report adds the share inside the range for each region,** when the run's sites
  span more than one. These are overall figures; no landfill is named.
- **The sensitivity report gains three figures,** because 52 landfills cannot be read like
  five: the lowest rank correlation with the baseline; how many landfills move between an
  estimate and "insufficient data"; and the largest change in a median annual total, given
  separately for landfills where at least one pass detected a plume and for those where none
  did. The exact order of 52 landfills, many of them close together, is too strict a question
  on its own.
- The website note for either check says when a run was refitted with its covariates.

## Consequences

First runs on the screening fit `fit-20261125T045806Z` (2026-12-08): 909 usable passes at 52
landfills.

- **Hold-out: pass.** The observed detections fell inside the 90% predictive range in 99.6% of
  255 site-folds (target 80%): 99.4% of 160 in the Bay Area and 100% of 95 in the North Valley.
  One of the five fold fits failed the sampler checks.
- **The pass is easy, and the report shows why.** Most site-folds (197 of 255) held no
  detection, and a range that starts at zero contains zero. Where the model predicted under
  half a detection it predicted 16 in total and 6 were seen, so it leans high at quiet
  landfills. The check does not show the ranges are tight.
- **Sensitivity: the ranking is steady.** In the three scenarios whose fits passed the sampler
  checks, the rank correlation with the baseline was 0.97 or more, the top landfill never
  changed, and at least 50 of 52 medians stayed inside the baseline's 90% ranges. The exact
  order of 52 landfills changed in every scenario. No median annual total moved by more than a
  factor of 2.53; where a plume was detected, 2.07.
- **With the detection limits doubled the fit failed the sampler checks** (r-hat 1.02, bulk
  sample size 223 against the 400 needed), so that scenario is listed and not counted. Its
  listed figures point the same way as the rest: a factor of 1.94 where a plume was detected
  and 7.00 where none was. A screening estimate for a landfill with no detection depends on the
  assumed detection limit more than on the data.
- **The baseline refit did not reproduce the stored screening fit exactly.** Its medians are
  within 6.9% of the stored ones (1.8% where a plume was detected). The official fit, which has
  no covariates, is reproduced exactly. Refits of the screening fit repeat exactly from one
  process to the next on an idle machine, but a trial run made while other jobs were running
  gave slightly different draws. The cause is not confirmed (check: the order of sums in
  threaded linear algebra). The differences are the size of sampling noise, but a fit near the
  limit of a sampler check can fall on either side of it.
- **Later:** the cause was found and fixed in decision record 0043. It was the state of the
  compile cache, not machine load.
- A fit whose site table has since changed cannot be checked until it is refitted.
