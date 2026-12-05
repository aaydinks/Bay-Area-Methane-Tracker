# 0031: The figures behind a landfill's reported methane get their own yearly table

- **Status:** accepted
- **Date:** 2026-12-04

## Context

One of the project's three questions is how the satellite estimates compare with what
operators report. Until now a landfill's page showed the operator's one total a year, in
t CO2e (ADR 0019). That total is the last line of a calculation the operator makes with EPA's
method under 40 CFR part 98 subpart HH. Envirofacts also publishes the lines before it.

What was checked on 2026-12-04:

- **Four Envirofacts tables answer a query by facility id**: `HH_SUBPART_LEVEL_INFORMATION`,
  `HH_LANDFILL_INFO`, `HH_GAS_COLLECTION_SYSTEM_DETLS` and `HH_HIST_WASTE_QTY_METHOD`, at
  `https://data.epa.gov/efservice/<table>/facility_id/=/<id>/JSON`. Adding a year to the
  query path fails (found on 2026-12-01), so every year of a facility is downloaded.
- **Envirofacts' own metadata does not describe the columns.** Its pages
  (`https://enviro.epa.gov/envirofacts/metadata/table/ghg/<table>`) list each table's
  columns, but the table's description reads "No information provided", and so does the
  column page checked (`equation_hh8_result`). The old metadata page describes `HH_GAS_COLLECTION_SYSTEM_DETLS` only as "data
  elements reported by landfills with gas collection systems including details about the
  gas collection system, the gas collected, and the results of the methane generation and
  emission equations", and lists no columns.
- **The meaning of each column used here was read from the rule**: 40 CFR 98.343
  (calculations) and 98.346 (what each annual report must contain), in the eCFR editions of
  2017-01-01 (the earliest the eCFR's point-in-time service gives), 2023-06-01 and
  2026-12-03. The 2017 and 2023 editions read the same on every point used here: Table HH-3
  sets 60%, 75% and 95% by cover type, 0.75 is the value to use when the areas are not known,
  and 98.346(j)(13) has the operator choose HH-6 or HH-8. The 2026 edition carries EPA's 2024
  change (89 FR 31938), which lowered Table HH-3 to 50%, 65% and 85%. The rule as it stood
  for reporting years 2010 to 2015 was not read: check. The column names
  follow the rule's wording (`annual_qty_recoverd_ch4_eq_hh4` is the quantity from equation
  HH-4, `equation_hh8_result` is the result of equation HH-8, and so on).
- **The reading was checked by arithmetic on the pilot landfills' rows**, every year:
  - the subpart total (`ghg_quantity`, gas `METHANE`) equals the HH-6 result or the HH-8
    result, never anything else. Where the operator used the gas collected as the input to
    HH-6 (`ch4_gen_input_to_equation_hh6` = "EQUATION HH-4"), the total is the HH-8 result,
    as 98.346(j)(13) requires;
  - the HH-5 result equals the modelled generation times 0.90 or 0.75, which is one minus
    an oxidation fraction of Table HH-4 (0.10 or 0.25);
  - for Newby Island in 2013 the HH-7 result (17,155.3 t) is the gas collected (14,263.3 t)
    divided by the collection efficiency (0.749391) and the share of hours the system ran
    (8,747 of 8,760), times 0.90;
  - EPA's t CO2e total (ADR 0019) is exactly 25 times the t CH4 total, for every year of
    all four landfills. So EPA applied a GWP of 25 to these years, the value the project's
    operator comparison already uses (`config/impact.yaml` is not changed here).
- **Envirofacts holds 2010 to 2023.** The three tables the measures come from were each
  downloaded whole: none has a year after 2023 for any landfill in the country. A query of the
  fourth for 2024 returned no rows.
- **Coverage.** Only the four landfills matched by hand in `operator_crosswalk.csv` are
  pulled: Newby Island, Sonoma Central and Potrero Hills for 2010 to 2023, Shoreline for
  2010 to 2018 (its reports end there). Acme Fill has no GHGRP record. None of the other 47
  landfills in the registry has a GHGRP facility id yet, so 4 of 52 have rows. Every one of
  the 51 landfill-years has all six figures, and every year says a gas collection system is
  in place.
- **Terms.** The same program and service as the `ghgrp` source. EPA's website terms, read on
  2026-12-04 (`https://www.epa.gov/web-policies-and-procedures/epa-disclaimers`): documents
  "may be freely distributed and used for non-commercial, scientific and educational
  purposes".

## Decision

1. **A new step, `mw ingest ghgrp-detail`**, pulls the four tables for each matched facility
   into `data/raw/ghgrp-detail/<pull>/<table>/<id>.json` with a manifest, and writes them to
   `data/interim/ghgrp_detail/` (`totals`, `landfill`, `gas_collection`, `waste_history`)
   with every column as EPA wrote it, beside typed keys. `--offline` rebuilds from the newest
   pull. The `ghgrp` step is left as it is, so rerunning one never rewrites the other's
   output.
2. **Six yearly `reported` measures**, in EPA's units, nothing converted, written to
   `data/interim/site_metrics/ghgrp-detail.parquet`:

   | Measure | Column | Rule | Unit |
   |---|---|---|---|
   | Reported total methane | `ghg_quantity` (METHANE) | 98.346(i), (j)(13) | t CH4 |
   | Methane made, by EPA's model | `annual_modeled_ch4_generation` | HH-1, 98.346(g) | t CH4 |
   | Methane caught by the gas system | `annual_qty_recoverd_ch4_eq_hh4` | HH-4, 98.346(j)(6)(v)(B) | t CH4 |
   | Share counted as caught | `est_gas_collection_efficiency` | Table HH-3, 98.346(j)(7)(ii) | fraction |
   | Methane emitted by equation HH-6, from the model | `equation_hh6_result` | 98.346(j)(11) | t CH4 |
   | Methane emitted by equation HH-8, from the gas caught | `equation_hh8_result` | 98.346(j)(12) | t CH4 |

3. **A blank gives no row**, so the page reads "not reported", never 0. A 0 that EPA
   publishes stays 0. A figure that is not a number, or a year a table lists twice for one
   facility, gives no row and is written to `data/interim/ghgrp_detail/left_off_pages.csv`
   with the reason. In the first pull there were none.
4. **Each caveat says whose figure it is**: the operator's own calculation with EPA's
   method, not a measurement. The gas caught is worked out from the operator's own meters,
   so its caveat says it is not measured by EPA or by this project rather than "not
   measured". The collection efficiency caveat gives the rule's set value of 0.75 as
   published from 2017 until EPA lowered the set values in 2024, and claims nothing about the
   rule's earlier text. The HH-6 caveat says why it can be small: when more gas is caught than
   the model gives, the rule starts from the gas caught and then requires HH-8 as the total.
5. **Their own table.** The measures carry their own source key, `ghgrp-detail`, with its own
   row in `config/data_terms.yaml` (open) and `DATA_TERMS.md`. The website groups reported
   figures by source, so the detail becomes a second yearly table under the GHGRP one, with
   no new page code. Its columns differ in unit, so each heading ends with its unit, "(t CH4)"
   or "(fraction)". In `config/metrics.yaml` the six follow the GHGRP measures, so the table
   comes right after the GHGRP one.
6. **Nothing else changes**: not the model, the hold-out test, the operator comparison or
   `config/impact.yaml`.

## Options turned down

- **Adding the six to the GHGRP table.** Eleven columns in three units are unreadable on a
  phone and hard on a desktop.
- **A new page layout for the detail.** The yearly table already handles mixed units and
  blanks; a second source key needed no new code.
- **Showing the collection efficiency as a percent.** That converts EPA's figure.
- **Also showing generation after the soil cover (HH-5, HH-7), the gas flow, the methane
  content, wells and hours.** They are steps inside the two emission results and would double
  the columns without helping a reader.
- **A "gas collection system in place" column.** Every year of all four landfills says yes;
  the gas caught column already shows it.
- **Annual waste buried and the area under each cover type.** These four tables do not hold
  them. `HH_LANDFILL_INFO` gives only the total area containing waste, and
  `HH_HIST_WASTE_QTY_METHOD` only how waste from before 2010 was estimated.

## What this detail can and cannot explain about a gap

It can explain:

- **Which calculation the reported figure is.** The total is the result of HH-6 or HH-8,
  chosen by the operator under the rule. The two can differ several times over. In 2022 and
  2023 Potrero Hills' HH-6 result is three to five times its reported HH-8 result; at Sonoma
  Central one and a half to two times. Sonoma Central reported HH-6 until 2013 and HH-8 from
  2014: its total fell from 6,213 t to 2,348 t that year, while its modelled generation fell
  by a tenth and its gas caught barely moved. Potrero Hills reported HH-6 until 2015 and
  Shoreline until 2011.
- **How much rests on one assumed share.** HH-8 scales the gas caught by the collection
  efficiency. The efficiencies reported lie between 0.62 and 0.77, and 14 of the 51
  landfill-years use exactly 0.75, the value the rule's 2017 text sets for intermediate cover
  and for unknown areas (all of Shoreline's years, Sonoma Central's 2010 to 2014). A small change in that share moves the emitted figure a lot,
  because the emitted figure is the small difference between two large ones.
- **When the model and the meters disagree.** At Newby Island in 7 of 14 years the gas caught
  is more than the model says the landfill makes, so its HH-6 result is about 200 t and the
  rule requires HH-8.

It cannot explain:

- **A different quantity.** The reported figure is a modelled annual total, all day and all
  year. The project's estimate is methane above the detection floor, seen in daytime,
  clear-sky passes (`E` in PLAN section 6), not a landfill's total. Neither is a check on
  the other's number; a gap is a reason to look, not a finding.
- **Leaks the method does not see.** Neither equation uses any measurement of methane at the
  surface. A leak from a cracked cover or a failed well changes the reported figure only
  through the gas caught.
- **Recent years.** Envirofacts stops at 2023. The project's satellite record starts in
  August 2022, so the two overlap for 2022 and 2023 only, and for three landfills (Shoreline's
  reports end in 2018).
- **Landfills not yet matched.** 4 of 52 landfills have a GHGRP facility id in the registry.

## Consequences

- No database migration: `site_metrics` and `metric_catalogue` carry any measure.
- After the merge, `mw ingest ghgrp-detail` writes the measures in a checkout. A
  `site_metrics/ghgrp-detail.parquet` sitting on a checkout without this change would stop
  `mw publish build`, because its measures and source would be unknown there.
- The rows reach the public site only when a newer copy is made public.
- Matching more landfills to GHGRP (17 Bay Area landfills reported under subpart HH in 2023)
  is a hand check in `operator_crosswalk.csv`; this step then picks them up on its next run.
