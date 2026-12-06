# PR #106: Gate 5 on the real pass schedules

**Status:** merged 2026-12-05 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/106)

## In one sentence

The check that asks how often the repair test calls a change that never happened now runs on the
real satellite and aircraft passes, and on today's data it honestly reports that there are too
few passes to judge.

## Why it was needed

The repair test compares a landfill's methane before and after a dated record, such as a repair
or an inspection. Before any such result is published, the plan requires Gate 5: give the test
dates when nothing is known to have happened, and show that it calls a "drop" or "rise" at no
more than 10% of them. Until now this had only been tried on simulated data (2% false calls over
40 simulated worlds). The real version had never been built.

## What it adds

- **Fake dates on the real passes.** Each landfill of the official fit (today the five pilot
  landfills) gets a fake check date on the first of every month, wherever a full year of passes
  fits on both sides. The test is exactly the one used for real records: the same windows, the
  same rule of at least 5 usable passes in each window, and the same bar for calling a change.
  The landfill being tested is never one of its own comparison sites.
- **Real records are kept apart.** A fake date close to a real dated record at the same landfill
  is not used. The registry has no real records yet, so this was tested with made-up rows.
- **A rule for when the answer counts.** Fake dates a month apart at one landfill reuse almost the
  same passes, so they are close to one piece of evidence, not many. The share of false calls is
  judged only when at least 35 tested dates have separate windows. That is the fewest for which a
  run with no false calls at all could show the rate is under 10%. Below it the result reads "too
  few passes to judge", never a pass.
- **What is published.** The public report gives overall counts only: dates tried, dates that
  qualified, fits that failed their checks, dates judged, dates called, and the range around the
  share. No landfill's own figure appears. The full table stays in a folder that is not published.
- **The website.** The methods page's table of checks picks up the result as a placebo row. The
  database only knows "pass", "fail" and "dry-run", so a result that cannot be judged shows as
  "dry-run" with a note that says "Not judged: too few passes". Showing it under its own name
  would need a database change, which this does not make.

## What we learned

- On the five pilots, 125 fake dates were tried and 20 had enough passes, all at two landfills.
  Six fits failed their checks and 14 were judged. None was called a drop or rise.
- Those 14 come down to only 2 dates with separate windows, against the 35 needed. **The gate
  cannot be judged yet.**
- More landfills alone would not fix this. Counting with no fits, all 33 Bay Area landfills
  together give at most 14 such dates. The project needs more passes: Sentinel-2's plume search,
  or Carbon Mapper's lists of passes that saw no plume.
- The plan says no repair result is published until Gate 5 passes. That stays true, and this
  result shows it is still far off.

## Still to do

- Run the gate again when the passes grow or the registry gains dated records.
- Look at why three in ten fits failed their checks before the share is ever read as a verdict.
- If the owner wants "not judged" shown under its own name on the website, add that value to the
  database in a migration.
