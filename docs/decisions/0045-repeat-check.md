# 0045: A repeat check refits each named fit and requires its figures back exactly

- **Status:** accepted
- **Date:** 2026-12-13

## Context

The plan's definition of done starts with this line: `make all` reproduces every published
number from cached raw data on a clean checkout. Until now `make all` built the site table and
the pass table and stopped there.

Three things made a real check possible this month:

- **Fits repeat.** Since 0043, model code is compiled with exact arithmetic, so the same passes
  and settings give the same draws.
- **A fit keeps what it was made from.** Each run stores its passes, its sampler settings, its
  covariates and its library versions.
- **The named fits were remade after that fix** (PR 111), so they are expected to repeat.

The published figures come from two named fits. A figure can stop being reproducible in two
ways: the passes behind it change (a source renames a code, a filter changes, an outline
moves), or the same passes stop giving the same answer (a library or a setting changes).

## Decision

1. **One command, `mw validate reproduce`,** checks each fit named in `config/project.yaml`
   (or one given with `--run-id`). It asks two questions of each:
   - **Are its passes still in the pass table?** The passes the fit stored are compared with
     today's table, for the fit's own landfills and instruments, on the model's input columns.
   - **Does a refit give the stored figures back?** The stored passes are fitted again with
     the fit's recorded sampler settings and covariates, and every stored figure is compared.
2. **Equal means equal to the last digit.** No tolerance. A tolerance would have hidden the
   compile-cache problem of 0043, whose effect was a few percent.
3. **What is compared:** for each landfill, the middle value and both ends of the 90% range for
   the emitting share, the mean rate and the annual total; the three sampler diagnostics; the
   pass and detection counts; and the status under today's insufficient-data rule on both
   sides (0044).
4. **It has a pass mark.** PASS needs both answers to be yes for the fit. The command exits 1
   on a FAIL and 2 when a fit or the pass table is missing.
5. **One report per fit,** under `reports/validation/reproduce/`, with overall figures only
   (0038). The methods page lists it, and marks it superseded once another fit supplies the
   figures, like every other check of a fit.
6. **`make all` ends with it.** It no longer runs the Gate 1 report, whose output lists counts
   that must stay out of the repository.
7. **The report notes what could explain a failure:** library versions that differ from the
   fit's, and a fit made before exact arithmetic.

## What this does not cover

- **Raw pulls to pass table.** The check compares the fit's passes with the pass table as it
  stands. It does not rebuild that table from the cached raw pulls first. `mw refresh` does
  that, but not every source can yet be rebuilt without the network.
- **Fit to published copy.** A publication's tables are assembled from the fits and the other
  tables by code with no randomness; the check does not rebuild a publication and compare it.
- **Another computer.** Exact equality is shown on one machine and one set of library
  versions. A different processor or library build may differ in the last digits; the report
  would then show a small largest difference, which is the signal to look at.

## Consequences

- **Naming a fit has a test.** A fit should pass this check before it is named, and again
  before a release is tagged.
- **A change that moves published figures shows up as a FAIL** with its size, instead of being
  found by accident.
- **The check costs one fit per named fit** (about half a minute each today).
