# 0066: A published table of plume flights is a record and a check, never new passes

- **Status:** accepted
- **Date:** 2026-12-31

## Context

The owner asked for more data on each landfill. Cusworth et al. 2024 (Science 383:1499,
[doi 10.1126/science.adi7735](https://doi.org/10.1126/science.adi7735)) flew imaging
spectrometers over US landfills between 2016 and 2022. The paper's Data S1 lists, for each
landfill where a plume was seen, the days flown, the days with a plume and an average rate. EPA
hosts a copy ([file](https://pasteur.epa.gov/uploads/10.23719/1531980/science.adi7735_data_s1.xlsx),
[record](https://doi.org/10.23719/1531980)). It was downloaded and read on 2026-12-31.

- **The same flights.** They are the AVIRIS-NG and Global Airborne Observatory flights the
  project already counts as `carbonmapper-history` (0035) and fits as the earlier period (0060).
  So the table adds no pass.
- **Three sheets:** averages (107 landfills), daily rates, and single plumes. All rates are in
  kg/h, so the conversion to kg/hr is a factor of 1. Landfills are named only by EPA's facility
  number.
- **How the average is made.** The workbook does not say. Its own sheets show it: the mean of the
  daily rates, times the days with a plume over the days flown. So a day with no plume counts as
  zero. The uncertainty is made the same way from the daily ones.
- **What the rates are.** Plume rates, not a landfill's total.
- **Who is missing.** Every landfill in the table has at least one day with a plume. One that is
  not listed may have been flown over with nothing seen.
- **One misprint.** The plume sheet gives Guadalupe's number as 7837. The other sheets have
  1007837 for the same day, and the plumes start on Guadalupe's outline.

**The licence is not plain.** What was read on 2026-12-31:

| Where | What it says |
|---|---|
| EPA's record of the workbook, on data.gov | Licence: EPA's ScienceHub licence page. The "rights" field is empty. The rates were "quantified by Carbon Mapper" |
| [That licence page](https://pasteur.epa.gov/license/sciencehub-license.html) | "Unless otherwise specified, all data produced by the U.S EPA is by default in the public domain" |
| [USA.gov on government works](https://www.usa.gov/government-copyright) | "Not everything that appears on a federal government website is a government work" |
| [The University of Arizona's record of the paper](http://hdl.handle.net/10150/672389) | The authors hold the copyright, "some rights reserved", with the journal's publisher as exclusive licensee |
| The journal's page and its page of supplementary files | Not read: both turn away scripts |

EPA's sentence covers data EPA produced. The record says someone else produced these rates.

## Options considered

1. **Add the flights to the passes or a fit.** Rejected: each flight would count twice.
2. **Treat EPA's copy as public domain and open the source.** Rejected for now. It is a fair
   reading, but not a plain one, and the same flights are under unconfirmed terms as Carbon
   Mapper data.
3. **Show the table's daily rates as well.** Rejected: they add little to the average, and would
   sit on the page like passes.
4. **Keep the days and the average as a record, and use the table as a check** (chosen).

## Decision

1. **`mw ingest published-flights`** saves the workbook with a manifest, and `--offline` rebuilds
   from the newest copy. It stops if a sheet, a column or a unit changes, if the sheets disagree
   about days, or if an average it keeps is not made as described above.
2. **Landfills are matched in a file,** `data/registry/published_flights_crosswalk.csv`. A match
   is confirmed where the name agrees with EPA's facility record and either the street address is
   CalRecycle's or EPA's point is inside the outline. All 12 matches are confirmed: 11 by address,
   Ox Mountain by its point. Each run checks them again with the plumes' own points. It stops if
   most plumes of a matched facility start elsewhere, or if an unmatched facility has a plume on a
   landfill of the registry.
3. **Four figures for each landfill,** in the existing `site_metrics` table: days flown, days with
   a plume, the average rate and its uncertainty. The kind is `context`, the nearest the database
   allows. The page shows them in their own section, after the plume counts. It says that they are
   the same flights, plume rates only, and part of no estimate.
4. **Terms: not confirmed.** The rows stay in review copies. No rate, day count or date from the
   workbook is in this repository, and the test workbook is made up.
5. **`mw validate published-flights` compares the table** with the project's own count of the same
   flights and with the earlier-period fit. There is no pass mark. It prints the result and writes
   it to `data/interim/published_flights/`, which git ignores, not to `reports/validation/`.
6. **It never enters a fit,** a pass count, the hold-out test or a ranking.

## What the comparison shows

Figures are left out here because of the terms. Run the command to see them.

- **Days agree.** The counts of days flown are within two at every landfill, and nearly every plume
  day is in both lists. That is expected of two readings of the same flights. The project counts fewer days as passes, because
  it needs one scene to cover 80% of the landfill.
- **The fit's middle values are higher than the table's averages** at all four landfills that have
  an estimate. The table's average is inside the 90% range at three, and a little below it at
  the fourth.
- **Two likely reasons:**
  - *Adding up plumes.* The project adds every plume in a scene. The table appears to treat plumes
    a few hundred metres apart as one source, and to average them. That was worked out from its
    sheets. The paper's supplement, which should describe it, has not been read.
  - *Processing version.* Where Carbon Mapper lists the version `jpl`, its plume rates are the
    table's. Where it lists `v1`, its rate for the same plume nearly always differs, more often
    higher than lower. Record 0060 left open whether the two versions agree: for these plumes they
    do not.

This is a check of the processing and the model, not a second measurement.

## Consequences

- **No database migration, no change to a fit.**
- **To load the data** after the merge: `uv run mw ingest published-flights --offline`, then
  `uv run mw validate published-flights`, in the main checkout.
- **For the owner to settle:**
  - Ask EPA (the contact on its record) and Carbon Mapper whether the workbook is in the public
    domain, and whether its figures for each landfill may be shown with credit. If so, set
    `confirmed` and the publishing flags in `config/data_terms.yaml`.
  - Decide whether the fits should go on adding every plume in a scene, and which processing
    version the earlier period should use. Either would be its own decision record, and the first
    bears on the current estimates too.
