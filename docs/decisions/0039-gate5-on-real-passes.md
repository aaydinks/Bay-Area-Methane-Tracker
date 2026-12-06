# 0039: Gate 5 runs at fake monthly dates on the real passes, and is judged only with enough separate evidence

- **Status:** accepted
- **Date:** 2026-12-05

## Context

Gate 5 asks how often the repair test calls a change that did not happen (PLAN sections 7 and
8.5). The pass mark is at most 10% of fake check dates called "drop" or "rise", under the call
rule of 0006. Until now only the dry run on simulated data existed (`mw validate
repair-synthetic`: 0.020 over 40 simulated worlds). `mw validate placebo` stopped with "not
implemented".

The real pass schedules are thin. The official fit covers the five pilot landfills with 95 usable
passes from aircraft, NASA EMIT and Tanager-1 over four years (Sentinel-2 is left out until its
plume search runs, 0016). The test needs at least 5 usable passes in each 12-month window at the
landfill being tested. Fake dates a month apart at one landfill share 11 of their 12 window
months, so they reuse almost the same passes and are close to one piece of evidence, not many.

## Decision

**Which landfills.** The same choice `mw repair run` makes for its controls (0021): the sites of
a model run (`--fit`), or `--tier` and `--site`. With no choice, the official fit's sites
(`publish.official_model_run`), today the five pilots. Each landfill gets fake dates and serves as
a control for the others, and is left out of its own controls. A choice spanning several regions
stops: the repair test carries no region term (0023), and pooling Bay Area and North Valley sites
without one would test a model nobody runs.

**Which dates.** A fake date on the first of every month at every chosen landfill, wherever both
windows fit inside the span of the passes. This replaces PLAN section 7's 200 random dates: on
data this thin every testable date can be tested, the count of dates that meet the window rule is
exact, and the run needs no random draw of dates. The step is fixed in config
(`repair.placebo.step_months: 1`) so the count cannot be raised by packing dates closer.

**The same test.** `mw repair run`'s test unchanged: 12-month windows, the 14-day gap, at least 5
usable passes in each window at the landfill given the fake date, the 0.975 call rule, the
instruments `select_searched` keeps, and the configured site covariates (none today). Sampler
seeds come from `model.sampler.seed`. At most `repair.placebo.max_fits` (200) dates are fitted; a
seeded draw picks them when more qualify, and a date's seed does not depend on the cap.

**Real dated checks.** A fake date is not used if it sits inside a real check's windows at the
same landfill, or a real check's dates sit inside its windows. The registry has no checks today;
the rule is tested with made-up rows. A real check at a control landfill is not screened, the same
as in `mw repair run`.

**When the share is judged.** The share is over judged dates: fitted, and the fit passed its
sampler checks. Fits that fail those checks are counted apart. The share is judged only when at
least 35 judged dates have windows that do not overlap (counted per landfill, earliest first, two
windows and the gap apart). 35 is the fewest for which a run with no false calls at all has a 95%
Wilson upper bound under 10%; below it, even a perfect run could not show the rate is under the
mark. The minimum is on dates with separate windows, not on all dates, so it cannot be met by
counting the same passes many times. Below it the report reads "too few passes to judge", never
PASS, and the command exits 2. The share, its Wilson interval (optimistic, since dates share
passes) and every count are still reported.

**What is public.** The report under `reports/validation/placebo/` is published as a method check,
so it holds overall figures only: dates tried, near a real check, meeting the window rule,
qualifying, fitted, failing sampler checks, judged, called (drop and rise), and judged with
separate windows; the share and interval; instruments used and left out; the landfill choice. No
landfill's own count, effect or interval. The table with one row per fake date goes to
`data/processed/validation/placebo/<run_id>.parquet`, with the full run manifest beside it. PLAN section 7
also asks for the rate per landfill and a bootstrap over landfills. The first is a figure for one
landfill and stays in the private table. The second says little with the few landfills that have
judged dates today, so it waits until the gate can be judged.

**The website row.** `publish/validation.py` reads the report's run manifest into a `placebo` row
of the method-check table, so the existing label applies and no web change is needed. A judged run
is `pass` or `fail`. The table's result column accepts only pass, fail and dry-run, so a run that
cannot be judged is shown as `dry-run` with a note starting "Not judged: too few passes". A value
of its own would need a database migration; this mapping can be changed then.

## First run

On the five pilot landfills (official fit `fit-20261122T211406Z`; aircraft, EMIT and Tanager-1;
Sentinel-2 left out; detection curves unconfirmed, so provisional), report
`placebo-20261206T013533Z`: **not judged, too few passes.**

- 125 fake dates tried (5 landfills x 25 months), none near a real check (the registry has none).
- 20 met the window rule, at 2 of the 5 landfills. All 20 were fitted.
- 6 fits failed their sampler checks; 14 were judged.
- 0 of the 14 were called (Wilson 0.000 to 0.215).
- Those 14 come down to 2 dates with separate windows, against the 35 needed.

The run took about 70 seconds, and two more runs gave the same counts.

## Options turned down

- **200 random dates, as PLAN section 7 said.** On thin data it either repeats the same dates or
  misses some, and the count of dates says nothing about how much evidence there is.
- **A minimum on all qualifying dates.** A weekly step would turn 20 qualifying dates into about
  85 from the same passes.
- **Reporting a share below the minimum as a pass or a fail.** A share of 0 from two separate
  windows says nothing about a 10% rate.
- **All 52 registry sites.** The repair test has no region term, and the screening fit is not the
  fit whose figures a repair result would be read against.

## Consequences

- PLAN section 7 says no repair result is published before Gate 5 passes. On the official fit's
  five landfills that is a long way off: the pilots have about one usable pass a quarter each.
  More landfills alone do not close the gap. A count with no fits on 2026-12-05 found that over
  all 33 Bay Area sites at most 14 dates with separate windows meet the window rule (at 14
  sites), and over the 19 North Valley sites at most 15; even both regions together, with a region
  term the repair test does not yet have, would stay under 35. What could change it: the
  Sentinel-2 plume search (0016), scene lists from Carbon Mapper that include passes with no
  plume, and more years of passes.
- When `checks.csv` gains rows, the gate must be run again; dates near those checks drop out.
- Six of the 20 fits failed their sampler checks. The fits use the same sampler as the model fit;
  once the gate can be judged, a failure rate like this would need a look before the share is
  read, because a fit that fails is left out rather than counted either way.
