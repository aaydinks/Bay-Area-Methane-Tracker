# PR #108: The hold-out and sensitivity checks, run on the 52-landfill screening fit

**Status:** merged 2026-12-08 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/108)

## In one sentence

The fit behind the estimates for 47 of the 52 landfills now has the same two checks as the
official fit, and they show its ranking is steady while its figures for landfills with no
detected plume depend heavily on an assumed input.

## Why it was needed

- **The website's figures come from two fits.** The official fit covers the five studied
  landfills. The screening fit covers all 52, in two regions, and supplies the estimate for the
  other 47.
- **The screening fit had no check on real passes.** It carries a region term, which lets the
  North Valley differ from the Bay Area. The hold-out check and the sensitivity runs could not
  refit a model with such a term, so they refused it.

## What it adds

- **Both checks can now refit the screening fit as it was fitted.** They read from the fit's
  own record which site traits it used and how long its chains were, and rebuild the same
  model. If the site table has changed since the fit, so that the model would differ, they
  stop and say so.
- **The hold-out report gives its result for each region.**
- **The sensitivity report adds three figures,** because 52 landfills cannot be read like five:
  how closely the ranking matches the baseline, how many landfills move to or from
  "insufficient data", and the largest change given separately for landfills with and without
  a detected plume.
- Public reports still give overall figures only. No landfill is named.

## What we learned

The run used 909 usable passes at 52 landfills.

- **Hold-out: pass, but an easy one.** The held-out detections fell inside the model's 90%
  range in 99.6% of 255 cases (target 80%): 99.4% in the Bay Area, 100% in the North Valley.
  - In 197 of the 255 cases no plume was detected, and a range that starts at zero contains
    zero.
  - Where the model expected almost nothing, it expected 16 detections in total and 6 were
    seen. It leans high at quiet landfills.
  - So the check shows the ranges are not too narrow. It does not show they are tight.
- **The ranking is steady.** In the three scenarios whose fits passed the sampler checks, the
  ranking stayed close to the baseline (rank correlation 0.97 or more), the top landfill never
  changed, and at least 50 of 52 middle estimates stayed inside the baseline's ranges.
- **Landfills with no detected plume depend on the assumed detection limit.**

  | Largest change in a middle estimate | With a detection | No detection |
  |---|---|---|
  | Detection limits halved | 2.07 times | 2.53 times |
  | Detection limits doubled (fit failed its checks; not counted) | 1.94 times | 7.00 times |
  | 85% of real plumes released | 1.26 times | 1.24 times |
  | 70% of real plumes released | 1.67 times | 1.54 times |

  A screening estimate for a landfill where nothing was detected says more about what the
  instruments could have seen than about the landfill.
- **With the detection limits doubled, the fit failed its sampler checks,** so that scenario is
  listed and not counted.
- **The screening fit is not reproduced exactly.** A refit gives middle estimates within 6.9%
  of the stored ones (1.8% where a plume was detected). The official fit is reproduced exactly.
  Refits repeat exactly on an idle machine, but a trial made while other jobs were running came
  out slightly different. The cause is not confirmed.

## Still to do

- Find why a fit with the region term can come out slightly different from one run to the next,
  and record which sampler library made each fit. The plan promises that every published
  number can be reproduced.
- Decide how the website should word estimates for landfills with no detected plume, given how
  much they depend on the detection limit.
- Both results appear on the website with the next copy that is built and published.
