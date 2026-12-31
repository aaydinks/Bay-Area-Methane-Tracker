# PR #138: Two tests that failed at certain times of day

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/138)

## In one sentence

Two tests could fail depending on the clock; they no longer can.

## Why it was needed

- Two tests check that no landfill's own estimate reaches a public report. In their made-up
  data that estimate is 900, so they look for "900" in the report.
- A report's name carries the time it was made. A report made at 01:19:00 has "011900" in its
  name, and the tests failed although nothing was wrong.
- This happened on the last run of PR 133, which was merged with that check red. The failure
  was traced to this before anything else was merged.

## What it adds

- Both tests take the report names out of the text before looking for the estimate.

## What we learned

- The failing run of PR 133 was this flaw, not PR 133's change: its other checks passed and
  the same tests pass at any other time.

## Still to do

- Nothing.
