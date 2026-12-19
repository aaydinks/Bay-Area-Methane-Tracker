# 0052: A landfill's page counts the water-monitoring records it files with the State Water Board

- **Status:** accepted
- **Date:** 2026-12-19

## Context

The owner asked for more data per landfill beyond air. California landfills monitor the
groundwater under and around them, and the leachate (the liquid that drains through the waste),
and report it to their regional water board. The State Water Resources Control Board keeps these
records in GeoTracker, under its land disposal program.

What was checked live on 2026-12-19:

- **GeoTracker's pages turn away scripts.** `geotracker.waterboards.ca.gov` and the board's
  groundwater site `gamagroundwater.waterboards.ca.gov` answer a script, and a browser opened by
  a script, with a browser check (HTTP 403, "Just a moment..."). This project does not work
  around such a check. So the page that lists GeoTracker's downloads by county could not be
  read, and the names of its county files of monitoring results are not known: check. The
  challenge covers the site's pages: one path tried from memory,
  `/data_download/GeoTrackerDownload.zip`, answered a header request with a zip file of
  37,878,883 bytes dated 2026-12-18, and two guessed county file names answered with a short
  web page, not a zip. That zip's name was not read from the source's own page and the file was not
  opened, so what it holds is not known (check). A file name guessed from memory is not used.
  Nothing in this step requests those two hosts.
- **The board publishes open copies on the state data portal**, `data.ca.gov`, whose API needs
  no login or key (`https://data.ca.gov/api/3/action/`; the portal answers from
  `publish.data.ca.gov`). Two of the board's datasets hold what this step needs. Each file is
  named by the portal's own resource id, and its rows can be filtered on the portal, so only the
  rows of matched landfills are downloaded:
  - "Ground Water - Water Quality Regulatory Information": one file, "GeoTracker Sites"
    (`dc042197-e538-4a8b-9266-9c288aa72dcd`, a 73 MB CSV updated monthly, last on 2026-12-07).
    One row per GeoTracker record: `GLOBAL_ID`, `BUSINESS_NAME`, `STREET_NUMBER`, `STREET_NAME`,
    `CITY`, `COUNTY`, `CASE_TYPE`, `STATUS`, `STATUS_DATE`, `LEAD_AGENCY` and more. A landfill
    is a record of case type `Land Disposal Site`; the file lists 2,048 of them statewide, 367
    in the project's counties. The file carries no CalRecycle number.
  - "Ground Water - Water Quality Results" (GAMA): "GAMA - All Wells (Location data only)"
    (`805e6762-1b82-48d9-b68f-5d79cca06ace`, 71 MB, 2026-10-13) lists the wells and sampling
    points GAMA holds, with their source; which points it leaves out is not stated (check). A point from GeoTracker is named `<record id>-<point name>`,
    with data source `GeoTracker` and dataset `WB_CLEANUP`. "GAMA - PFAS (Statewide)"
    (`c7cd50a2-2a68-44a1-8d40-4e767f363964`, 476 MB, 2026-10-13) has one row per test for a
    PFAS substance: `gm_well_id`, `gm_chemical_vvl` (a substance code), `gm_chemical_name`,
    `gm_samp_collection_date`, `src_well_category`, and the result columns `gm_result`,
    `gm_result_modifier`, `gm_reporting_limit` and `src_result`.
- **PFAS are the only GeoTracker test results found in the open copies.** A search of the
  portal for "geotracker" finds three datasets: the two above and the board's volumetric report
  of wastewater and recycled water. None of the board's 61 datasets on the portal is named for
  GeoTracker's monitoring results. The point names of five matched landfills were looked for in
  five of the GAMA dataset's other result files (GAMA, Local Groundwater Projects, Department of
  Water Resources, Irrigated Lands, and the recharge study): none holds a row for them. The
  drinking-water, USGS, pesticide and Los Angeles replenishment files were not searched, since
  their points are named by other ids. The dataset's description says results are limited to untreated
  samples, and that "other chemicals have been analyzed for but are not included in GAMA
  downloads". Of the 1,231 points listed under the 52 candidate records, 183 have a PFAS test.
- **Terms.** Both datasets' pages give "Rights: No Restrictions on Public Use" and name no
  licence. The Water Boards' Conditions of Use (dated May 9, 2001), under "Ownership": "In
  general, information presented on this web site, unless otherwise indicated, is considered in
  the public domain. It may be distributed or copied as permitted by law." The portal's own
  Conditions of use say the same of the portal. Both ask anyone using information "not owned or
  created by" them to ask its owner. CalEnviroScreen's datasets carry the same "No restrictions
  on public use" line and stay unconfirmed (ADR 0026), because OEHHA's own conditions say
  nothing about reuse; the Water Board's say public domain.

## Decision

1. **Read the open copies, not GeoTracker.** `mw ingest geotracker` asks the portal for each
   file's name and date (and stops if a resource id now names another file or no longer serves
   rows), then for every land disposal record statewide (about 750 kB), and for the wells and
   PFAS rows of the matched records only, 20 records a request with the portal's SQL filter on
   the part of a point's name before the first hyphen. Only the columns named above are
   requested; the four result columns are never requested, and the manifest lists them as
   such. An answer the portal cuts short stops the pull. Everything is checked before anything
   is written to `data/raw/geotracker/<pull>/` (three JSON files and a manifest that records
   the files' addresses and dates, the columns and the record ids). `--offline` rebuilds from
   the newest pull. A requests client that names no person or project is used.
2. **Landfills are matched by hand** in `data/registry/geotracker_crosswalk.csv`, one line per
   registry site, with the record's name and street as the file wrote them and the reason. A
   match is confirmed only where the record's street number and street name are those
   CalRecycle gives for the landfill (a direction letter, a street-type word, the town or a
   one-letter spelling may differ, as in ADR 0033). Every other match is by name and place: it
   is written down for a hand check, its rows are downloaded so the check has them, and it gives
   no figure. Separate records at the same address (a compost site, a treatment unit, a
   neighbouring company) are named in the notes and never added in. A confirmed record whose
   name or street in the file has changed since the match gives no figure and is listed in
   `data/interim/geotracker/records_to_check.csv`; records in the project's counties that no
   landfill is matched to go to `unmatched.csv`.
3. **Six measures, counts only**, for each confirmed match, in
   `data/interim/site_metrics/geotracker.parquet`, all with the month the files were read as
   their period:
   - the record itself, as text: name, street, town, GeoTracker number and regional board;
   - the case status in the board's words (such as "Open - Operating");
   - the number of wells and sampling points GAMA lists under the record;
   - the newest year with a PFAS test, the samples that year (each point and day once) and the
     distinct PFAS substances tested that year (a substance listed twice for one point and day
     is one test).
4. **What a landfill has no figure for reads "none listed"**, never 0: a landfill with no point
   or no PFAS test in the files gets no row for it.
5. **The page section** is headed with the source's name, "Water-monitoring records filed with
   the State Water Board (GeoTracker)". A note says these are the landfill's groundwater and
   leachate monitoring records, filed with its regional water board, counted by this project
   from the board's open files, and that no test result is shown and nothing is compared with
   any limit or standard. The caption gives the month the files were read and says the open
   files hold PFAS tests only. It links the two datasets' pages.
6. **The source is open for counts** (`confirmed: true`, `derived_publishable: true`,
   `raw_publishable: false`), on the Water Board's public-domain statement and the datasets'
   "No Restrictions on Public Use". The files are the board's own compilation, and only counts
   made from them are shown, never a test row; the rows are not republished. This is a
   judgement: the portal's metadata names no licence, and the same conditions ask anyone using
   information "not owned or created by" the board to ask its owner, while the test results
   come from operators' laboratories. Setting `confirmed: false` keeps the counts on review
   copies only.

### Why no result, limit or trend

A concentration set beside a drinking-water standard or any other limit is a statement about
compliance or health, which this project does not make. Groundwater results at a landfill also
need context a page cannot give: background levels, which wells are upgradient, laboratory
reporting limits that change from one sample to the next, and the board's own reading of them.
A count of what is on file needs none of that. For the same reasons there is no series over
years (ADR 0033, 0029: one period, the landfill's own record only).

## What the first pull holds

Pull `geotracker-20261219T083251Z`, about 2.1 MB of answers in 14 seconds.

| | Count |
|---|---|
| Land disposal records in the file, statewide / in the project's counties | 2,048 / 367 |
| Registry sites with a candidate record | 52 of 52 |
| Matches confirmed by address | 24 (14 Bay Area, 10 North Valley) |
| Matches by name and place, awaiting a hand check | 28 |
| Landfills with figures | 24 |
| Of those, with wells or sampling points listed | 21 |
| Of those, with a PFAS test on file | 17 (newest year 2019 or 2020 for each) |
| Measure rows | 120 |
| Records in the project's counties matched to no landfill | 315 |

Of the five landfills studied in depth, Newby Island, Acme Fill, Sonoma Central and Potrero
Hills are confirmed by address. Shoreline is matched by name only: its record gives "North end
of N Shoreline Blvd", CalRecycle 1780 Amphitheater Parkway.

## Options turned down

- **GeoTracker's own county downloads.** Their page sits behind a browser check, so their names
  cannot be read; getting past the check is not something this project does.
- **Showing results, or the substances with the highest results.** See above.
- **Every substance or a list of PFAS names.** A count says how much testing is on file; a list
  of 20 to 30 chemical names adds length and no plain meaning.
- **Figures for name-only matches, marked as unchecked.** The owner's rule for this source is
  that a name-only match is not shown until a person has checked it.
- **The whole PFAS file.** 476 MB for a few thousand rows; the portal's filter gives the rows
  needed in seconds.

## Consequences

- No database migration: `site_metrics` and `metric_catalogue` carry any measure.
- After the merge, `mw ingest geotracker` writes the measure file in a checkout. The file sitting
  on a checkout without this change would stop `mw publish build`, because its measures and
  source would be unknown there.
- The rows reach review copies at the next publish, and the public site when a newer copy is
  made public, since the source is marked open.
- To do by hand: check the 28 name-only matches (the notes say what to compare); settle the two
  places where two records fit (Casa Grande, UC Davis) and whether the EchoWater record covers
  more than the closed grit and screenings landfill.
- Not settled: the names of GeoTracker's county files of all monitoring results, and whether
  the board would allow scripted downloads of them. Until then only PFAS tests are counted.
