# 0033: A landfill's page lists the air pollutants its own facility record reports, one year at a time

- **Status:** accepted
- **Date:** 2026-12-04

## Context

The owner asked to go beyond methane and CO2 to air pollutants. Landfills hold air permits, and
their air districts report each permitted facility's emissions to the California Air Resources
Board (CARB) every year. The rule the owner agreed for this step: show one year, the landfill's
own permit or facility record only, no health-risk columns, no trends.

What was checked live on 2026-12-04:

- **CARB's Facility Search Tool** (`https://ww2.arb.ca.gov/applications/facility-search-tool`,
  which frames `https://www.arb.ca.gov/app/emsinv/iframe/facinfo/facinfo.php`) reads CARB's
  emission inventory database, CEIDARS. Its form offers one database year at a time; 2024 is
  the newest and is selected by default.
  - A county's list export, `faccrit_output.csv?dbyr=<year>&co_=<county>&all_fac=C&...`, gives
    each facility record's county, air basin, district, facility id, name, street, city, zip and
    industry code (SIC), with totals for seven criteria pollutants.
  - A facility's detail export, `facdet_output.csv?dbyr=<year>&co_=<county>&ab_=<basin>&dis_=<district>&facid_=<id>&sort=C`
    (criteria) or `sort=T` (toxics), gives one row per pollutant: for criteria the pollutant
    id, name and "EMISSIONS_TONS_YR"; for toxics the CAS number, name and "EMISSIONS_LBS_YR".
    PM, PM10 and PM2.5 share one pollutant id there, so the name tells them apart. A record that
    lists no toxic substance gets a few blank lines with no header.
  - The tool's other export, `factox_output.csv`, carries a prioritisation score, cancer risk and
    two hazard indices per facility, and no substance figures. It is never requested.
  - A facility id is assigned by the district, so a record is keyed by county, basin, district
    and id together.
- **Units, in CARB's words.** The tool's headings say "Tons/Yr" and "Lbs/Yr". CARB's 2026
  Emission Inventory Reporting Guidelines for Air Districts say criteria pollutants and organic
  gases "must be reported in tons per year", toxics "in pounds per year", and give the
  conversion between them as "2000 lbs in a ton". So the tons are short tons.
- **How the figures are made, in the sources' words.** The detail page says "TOXIC DATA MAY COME
  FROM VARIOUS YEARS", that many facilities "are only required to update their toxic emission
  data if there has been an increase in emissions", and that the toxic data "should generally
  be viewed as maximum emission values which may have decreased". CARB's notes on its pollution
  mapping tool (May 2024) say criteria data "is collected by thirty-five local air districts
  that subsequently report to CARB", and that for toxics operators submit a plan "indicating
  how they will measure or calculate emissions" and most "are only required to update their
  emission inventory every four years". The Air District's workbook says its inventories "are
  based on throughput data, emission and abatement factors, and calculation procedures".
- **What each criteria pollutant is, in CARB's notes in the tool.** Total organic gases (TOG)
  are "all hydrocarbons", so methane is included. Reactive organic gases (ROG) leave out
  methane, ethane and a few slow-reacting gases. NOx is counted as nitrogen dioxide and SOx as
  sulfur dioxide.
- **The Bay Area Air District's "Toxic Air Contaminant Inventory for 2024"** (xlsx, posted
  2026-06-16, linked from its Toxic Air Contaminants page) lists every permitted facility's
  toxic emissions in pounds a year, by facility number, with its address, "as reported to the
  California Air Resources Board". Its main sheet carries no risk column.
- **Terms.** CARB's Privacy & Conditions of Use (effective 2026-06-25) grant no reuse right:
  "we ask you not to lift information from this site for placement on another website. If you
  do lift information, do not attribute that lifted information to CARB", and they ask sites
  to link to CARB's own pages. The Air District's Terms of Use say its content "may be protected
  under U.S. and international copyright laws. Permission to reproduce may be required." Neither
  is clear permission.

## Decision

1. **A new step, `mw ingest pollutants`**, pulls for each matched record CARB's two detail
   exports and the county lists that name the record, for the newest database year the form
   offers, into `data/raw/carb-inventory/<pull>/` with a manifest that records the year and both
   requests; and the Air District's workbook into `data/raw/baaqmd-tac/<pull>/`. Every export
   is checked for its exact header line before anything is written, so an error page or an
   outage stops the pull and leaves nothing. `--offline` rebuilds from the newest pulls.
2. **Landfills are matched by hand** in `data/registry/carb_facility_crosswalk.csv`, one line
   per registry site with the reason. A match is confirmed only where the street number and
   street name on CARB's record are those CalRecycle gives for the landfill (a direction letter,
   a street-type abbreviation, the town name or a one-letter spelling may differ). A record that
   covers more than the landfill (a whole factory, a treatment plant, a campus) is not matched.
   Separate records at the same address (an energy plant, a compost site, a transfer station)
   are named in the notes and never added in.
3. **Sixteen measures, in CARB's units, nothing converted**, for the newest year, written to
   `data/interim/site_metrics/carb-criteria.parquet` and `carb-toxics.parquet`:
   - the facility record itself, as text: name, street, city, facility id and district, so the
     page says whose figures these are;
   - seven criteria pollutants in short tons a year: TOG, ROG, CO, NOx, SOx, PM10, PM2.5
     (CARB's total PM is left out to keep the list short; CARB defines PM10 as the part of it
     10 micrometres across or smaller);
   - eight toxic substances in pounds a year: hydrogen sulfide, benzene, vinyl chloride,
     toluene, xylenes, ethylbenzene, perc (tetrachloroethylene) and hexane.
4. **The toxic list is chosen by how often landfill records list a substance, not by amount or
   toxicity.** Of the 35 matched records, 34 list toxic substances (one lists none). Benzene,
   hexane, toluene and xylenes are listed by 33 of the 34, ethylbenzene, perc and vinyl
   chloride by 32, and hydrogen sulfide by 31, the one sulfur gas among the most listed. The
   next ones (1,1,1-trichloroethane, ethyl chloride, methylene chloride, vinylidene chloride,
   each 31) would push the list past ten rows. Each substance is keyed by its CAS number.
5. **A pollutant the record does not list gives no row**, and the page reads "not listed",
   never 0. A 0 that CARB lists stays 0. A pollutant listed twice for one record, or a figure
   that is not a number, gives no row and is written to
   `data/interim/pollutants/left_off_pages.csv`. In the first pull there were none.
6. **The Air District's workbook is a check, not a second table.** For every record in the Bay
   Area district the step compares CARB's toxic rows with the district's 2024 rows, substance by
   substance, and writes `data/interim/pollutants/toxics_check.csv`. None of the workbook's
   figures is shown.
7. **The page shows one list per source, for one year.** A plain year such as `2024` would
   otherwise fall into the yearly table, one row with eight columns, which does not fit a
   phone. A source asks for the list by being named in `YEAR_LIST` in `web/src/config.ts`,
   with the note printed above its list. The list is headed by that note, which says these are
   the figures the district reported to CARB for the record matched to the landfill, worked out
   by calculation or by measurement, and not measurements by CARB or this project; the toxics
   note adds CARB's own warnings about older and upper values. Its caption gives the inventory
   year. Figures keep three significant figures, so a very small amount never reads as 0.
   Long pollutant names wrap, so each figure stays in view at phone width. Every other source
   keeps its layout, including a source with a single year (a browser test covers it).
8. **No source is open yet.** `carb-criteria`, `carb-toxics` and `baaqmd-tac` are in
   `config/data_terms.yaml` as not confirmed, so the rows are restricted and appear in review
   copies only. As ADR 0032 set, a reported source is left out of a page unless the copy holds a
   figure from it. A public build drops these rows, so its pages show no section for these
   sources, rather than "No figures from this source are on file", which would be untrue when
   the figures are only withheld. The CI public build checks this for the CARB lists.
9. **Nothing is compared, coloured, ranked, totalled across landfills or drawn as a trend**, and
   no figure is set against a standard or a threshold.

## What the first pull holds

| | Count |
|---|---|
| CARB database year | 2024 |
| Registry sites matched to a CARB facility record | 35 of 52 (23 Bay Area, 12 North Valley) |
| Matches confirmed by address | 25 |
| Matches made by name, place or industry code, not yet checked by hand | 10 |
| Sites with no match | 17 (no record found, the record covers more than the landfill, or two records fit) |
| Matched records with any toxic substance | 34 |
| Bay Area district records checked against the district's 2024 workbook | 22 |
| Of those, with the same substances and figures | 22 |
| Measure rows | 539 |

Of the five landfills studied in depth, Newby Island, Acme Fill, Sonoma Central and Potrero
Hills are confirmed by address. Shoreline is matched by name only: CARB's record gives
2600 Shoreline Boulevard, CalRecycle 1780 Amphitheater Parkway. Newby Island's record is in the
operator's name and may also cover the recycling facility at the same address.

## Options turned down

- **CARB's toxics list export.** It is all risk and prioritisation scores, which this project
  never shows.
- **Every substance a record lists.** Up to 61 rows a landfill, most of them small and listed by
  only a few records.
- **Showing the Air District's table beside CARB's.** For every Bay Area record checked, its
  figures are CARB's figures, so a second table would repeat the first. CARB covers the North
  Valley too.
- **Adding the energy plant's record to the landfill's.** Another company's equipment, with its
  own permit. The owner's rule is the landfill's own record only.
- **A row a year, or more than one year.** The owner asked for one year and no trends.
- **A layout chosen by the shape of the data** (for example, one year and many measures). It
  would switch other sources' tables for a landfill with a single year.
- **A new field in the database for the layout.** It needs a migration; the list of sources in
  the web code does not.
- **Converting tons to tonnes or pounds to kilograms.** The project shows figures in the
  source's units.

## Consequences

- No database migration: `site_metrics` and `metric_catalogue` carry any measure.
- After the merge, `mw ingest pollutants` writes the two measure files in a checkout. Either file
  sitting on a checkout without this change would stop `mw publish build`, because its measures
  and sources would be unknown there.
- The rows reach review copies at the next publish. They reach the public site only once CARB
  confirms that its figures may be shown with credit, and a newer copy is made public.
- The public list of sources gains the two CARB lines and the Air District line the next time a
  copy is loaded, marked as not yet open.
- To do by hand: confirm the ten unchecked matches; settle the five unmatched landfills with a
  candidate record named in the notes (Contra Costa Sanitary, Sunnyvale, Dixon Pit, Harney Lane,
  Sacramento City); ask CARB's emission inventory staff and the Air District's webmaster about
  reuse.
- A newer inventory year is picked up from CARB's form on the next run. The Air District's
  workbook address is fixed in the code and changes with each year: check its page.
