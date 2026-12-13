# PR #113: A check that the published figures can be made again

**Status:** merged 2026-12-13 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/113)

## In one sentence

A new check fits each of the two model runs behind the website again and passes only if every
stored figure comes back equal to the last digit; both runs pass.

## Why it was needed

- **The plan's first test of "done"** is that the published numbers can be reproduced. Nothing
  tested it. The command meant to do so, `make all`, rebuilt two tables and stopped.
- **It was not true until this month.** The same fit used to give slightly different answers
  from one run to the next (fixed in PR 109), and a source renaming a code quietly removed
  passes (fixed in PR 110). Both were found by accident.
- **A figure can stop being reproducible in two ways:** the passes behind it change, or the
  same passes stop giving the same answer. The check looks at both.

## What it adds

- **`mw validate reproduce`.** For each model run named in the config it:
  - compares the passes the run was made from with today's pass table;
  - fits those passes again with the run's own recorded settings;
  - compares every stored figure with the new one, with no tolerance.
- **One report per model run,** with overall figures only, listed on the website's methods page
  beside the other checks.
- **`make all` now ends with this check.** It no longer writes the plume and pass count report,
  whose table must stay out of the repository.
- **Decision record 0045,** which also says what the check does not cover.

## What we learned

- **Both named runs repeat exactly.** The official fit (5 landfills, 95 usable passes): 60 of
  60 figures identical. The screening fit (52 landfills, 909 usable passes): 624 of 624.
- **Their passes are unchanged** in today's pass table.
- **The check fails when it should.** Tried on the earlier official fit, made before PR 109, it
  reported 55 of 60 figures different, the largest by 52%, and said why that fit is not
  expected to repeat. That trial's report is not kept.
- **It is cheap:** under half a minute per model run.

## Still to do

- **Raw downloads to pass table.** The check starts from the pass table. Rebuilding that table
  from the saved downloads with no network does not yet work for every source.
- **Another computer.** Exact equality is shown on one machine. A different processor or
  library build may differ in the last digits; the report would show how much.
- **Run it before naming a fit** and before tagging a release.
