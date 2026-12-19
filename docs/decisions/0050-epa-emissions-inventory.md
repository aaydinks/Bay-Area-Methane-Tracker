# 0050: A landfill's page lists its record in EPA's National Emissions Inventory, as the state submitted it

- **Status:** accepted
- **Date:** 2026-12-19

## Context

The owner asked to keep adding pollutants. ADR 0033 added CARB's emission inventory, but CARB's
terms grant no reuse right, so those lists appear in review copies only. EPA's National
Emissions Inventory (NEI) is a federal publication built largely from the same state
submissions. It could be shown on the public site. The owner also asked whether any landfill
files reports to EPA's Toxics Release Inventory (TRI).

What was checked live on 2026-12-19:

- **The newest inventory is 2023.** EPA's NEI page links "2023 Air Emissions Data". The 2023
  NEI "Supporting Data and Summaries" page (last updated 2026-10-28) links a "Facility-level by
  Pollutant" file:
  `https://gaftp.epa.gov/air/nei/2023/data_summaries/eis_report_38234_2023NEI_facility_summary_21jul2026.zip`
  (38.7 MB, served with Last-Modified 2026-07-22, no login). A second link under the same words,
  to an older name, answers 404.
- **What the file holds.** A settings file (`criteria_38234.txt`: data set 2023NEI, annual,
  routine emissions) and one CSV of 709 MB for the whole country, one row per facility and
  pollutant. Each row carries the facility's EIS id, the program system that submitted it, the
  agency's own facility id, name, address, the pollutant code, name and type, the total, its
  unit (`TON` or `LB`), the data set, the source data set list, and four outlier columns.
  California's rows hold 29,743 facility records, every one submitted by CARB.
- **CARB's key is in the agency id.** For a CARB record the agency facility id is CARB's county
  (two digits), air basin (two), district (two) and the district's facility id, run together:
  Newby Island is `43|13|03|9013`, Kiefer `34|16|24|196`, Hay Road `48|16|35|5341`, Billy
  Wright `24|14|30|5018`. The basin and district codes (SF 13, SJV 14, SV 16; BA 03, SAC 24,
  SJU 30, YS 35) were read off every record that `carb_facility_crosswalk.csv` matches by
  address, and the step checks every confirmed match against them.
- **Who made each figure.** EPA's technical support document for the 2023 NEI (section 3.2.2,
  table 3.1) names the data sets. `2023CARB` is California's own submission. `2023EPA_LF` is
  "Landfill emissions developed by EPA using methane data from the EPA's GHG reporting rule
  program": section 3.6 says EPA took each landfill's reported methane and applied default gas
  concentrations from AP-42 for carbon monoxide and 28 hazardous air pollutants.
  `2023EPA_HAPAug` is "HAP data computed from S/L/T agency criteria pollutant data using HAP/CAP
  EF ratios", and `2023EPA_PMaug` fills in parts of particulate matter. A list such as
  `2023CARB&2023EPA_HAPAug` mixes the state's figure with EPA's. In the 25 confirmed records,
  California's own submission is the only data set for 718 of the 1,146 figures.
- **EPA also files its own landfill records.** Four California records carry only EPA's landfill
  estimate and no agency id, at landfills in the registry: Recology Hay Road (2170411),
  American Canyon (2170111), All Purpose (2339211) and Billy Wright (1338611). They are EPA's
  calculation, not the landfill's submission.
- **Units, in EPA's words.** Section 3.6 turns metric tonnes into tons by "multiplied by
  1.1023", so `TON` is the short ton. `LB` is the pound.
- **Particulate matter.** Section 1.7 says users "should use the primary species of particulate
  matter (PM10-PRI and PM25-PRI)", because the filterable and condensable parts are incomplete.
- **VOC is not methane.** EPA's definition of volatile organic compounds (40 CFR 51.100(s),
  eCFR edition of 2026-12-01) lists methane and ethane among the compounds left out.
- **Not a copy of CARB's 2024 lists.** For the 25 confirmed records, the state's 2023 NEI
  figures in pounds were set beside CARB's 2024 toxic figures (ADR 0033) for the same record
  and substance: 16 of 527 pairs are equal. So the two sources are different years of
  inventory, not one list shown twice. CARB warns that the toxic figures in its tool "may come
  from various years"; whether that also holds for what it submits to the NEI is not stated on
  EPA's pages: check.
- **Terms.** EPA's disclaimers page (last updated 2026-09-21) says: "These documents may be
  freely distributed and used for non-commercial, scientific and educational purposes." It
  also says permission is needed for "copyrighted items not produced by the EPA". The NEI is
  EPA's own product, built under the federal Air Emissions Reporting Requirements; the figures
  shown originate with CARB. This is the same basis as `epa-aqs`, whose readings state agencies
  also submit.
- **TRI.** EPA's TRI facility table in Envirofacts (`data.epa.gov/efservice/tri_facility`) lists
  5,146 California facilities. Matched by EPA registry id (the 29 ids in `echo_crosswalk.csv`),
  by name, and by street number with ZIP code against the landfills' addresses, one landfill
  files TRI reports: Forward (`9533WFRWRD9999S`, registry id 110000610116). Its forms for 2020
  to 2025 are metals and a few other chemicals placed in the landfill itself (on-site landfill
  disposal). For 2023, 2024 and 2025, every form marks both air releases (fugitive and stack) as
  not applicable. Aerojet's TRI record covers the whole plant, not the landfill. The NEI's own
  TRI id column is blank for every matched record.

## Decision

1. **A new step, `mw ingest nei`**, saves the facility-level file as served into
   `data/raw/epa-nei/<pull>/` with a manifest that records the address, the inventory year and
   the server's date. The file is checked for both members and for its exact header line before
   the pull is kept; a failed pull leaves nothing. The step reads California's rows in chunks,
   drops the four outlier columns as it reads, and writes `data/interim/nei/`: every California
   record (`state_records.parquet`, for hand checks), the matched records, every figure for
   them with its data sets, the figures left off pages, and any matched record the file lacks.
   `--offline` rebuilds from the newest pull.
2. **Landfills are matched in `data/registry/nei_facility_crosswalk.csv`**, one line per registry
   site with the reason. A match is confirmed only where the NEI record carries the key of a CARB
   record that is matched to the landfill by address: in `carb_facility_crosswalk.csv` (ADR
   0033), or, for a Bay Area record, in `echo_crosswalk.csv` under the air district's site with
   the same number (ECHO's Bay Area programme ids end in the district's site number, ADR 0032).
   The step refuses a confirmed row that breaks this. The second route confirms one landfill,
   Kirby Canyon: CARB's address leaves out "Golf", while ECHO gives CalRecycle's full address
   for site A1812. The notices and LMOP crosswalks confirm none of the others. A record matched by name or place is kept as not confirmed: it waits on
   a hand check and gives no row at all, so it is not shown, even in review copies. EPA's own
   landfill estimate records and other records at the same address (energy plants, a compost
   site, a transfer station) are named in the notes and never added in.
3. **Only the state's own figures are shown.** A figure reaches a page only when California's
   submission is its only data set (`2023CARB`). A figure EPA estimated, or added to, gives no
   row and is counted in `left_off_pages.csv` with the reason; the page reads "not listed". This
   keeps the page true to its framing: figures the landfill's record reports.
4. **Fourteen measures, in EPA's units, nothing converted**, for the newest inventory year, in
   `data/interim/site_metrics/epa-nei-criteria.parquet` and `epa-nei-toxics.parquet`:
   - the record itself, as text: name, street, city, EIS id and CARB's key;
   - six criteria pollutants in short tons a year: VOC, CO, NOx, SO2, PM10 and PM2.5 (the
     primary figures). Ammonia (9 of 25 records) and lead (8, in pounds) are left out to keep
     the list short;
   - seven other substances in pounds a year: vinyl chloride, hydrogen sulfide, hexane,
     perc, ethylbenzene, trichloroethylene and ethylene dichloride. These are the substances
     that at least 19 of the 25 confirmed records list in the state's own submission (22, 21,
     20, 20, 19, 19, 19), chosen by how often they are listed, not by amount or toxicity. The
     next four are listed by 18 each. Benzene, toluene and xylenes are listed by most records,
     but for many of them EPA added its own estimate, so the state's own figure stands alone in
     only 15, 14 and 13. Hydrogen sulfide is not a hazardous air pollutant; the inventory carries
     it under "other", and its caveat says so.
5. **The page shows one list per source, for one year**, in the style of ADR 0033 (`YEAR_LIST`
   in `web/src/config.ts`). Each note says whose figures they are: what CARB submitted to EPA
   for the matched record, worked out by calculation or measurement, not measured by EPA or by
   this project, with EPA's own estimates left out. The VOC caveat says it leaves out methane.
6. **The sources are open.** `epa-nei-criteria` and `epa-nei-toxics` are confirmed in
   `config/data_terms.yaml` on EPA's terms, so the lists appear on the public site once a copy
   with them is published. The CI public build checks that the NEI section is there and the
   CARB sections are not.
7. **No health-risk column, no trend, no comparison.** One inventory year. Nothing is coloured,
   ranked, totalled across landfills or set against a standard. The figures are not compared
   with CARB's 2024 lists or with the project's methane estimate.
8. **Nothing is built for TRI.** One landfill of 52 files TRI reports, and for its three newest
   years it reports no release to air.

## What the first pull holds

| | Count |
|---|---|
| Inventory year | 2023 |
| California facility records in the file | 29,743 |
| Registry sites matched to an NEI record | 36 of 52 |
| Confirmed (the CARB record matched by address; one of them through ECHO's match) | 25 |
| Waiting on a hand check (CARB's match is by name or place, or a name or place match here) | 11 |
| Matched records not in the file | 0 |
| Landfills with figures on their page | 25 |
| Figures in the 25 confirmed records | 1,146 |
| Of those, the state's own submission alone | 718 |
| Measure rows written (25 record rows, 280 figures) | 305 |
| Figures of the thirteen measures left off because EPA made them | 3 (one each of CO, hexane and ethylbenzene) |

Of the five landfills studied in depth, Newby Island, Acme Fill, Sonoma Central and Potrero
Hills are confirmed. Shoreline waits on the same hand check as its CARB match (CARB's record
gives 2600 Shoreline Boulevard, CalRecycle 1780 Amphitheater Parkway). Bonzi's CARB record has
no 2023 NEI record under its key. Sacramento City and Harney Lane have a record named or placed
like the landfill, which CARB's match left open; both wait on a hand check.

## Options turned down

- **ECHO's combined air emissions file.** It joins NEI, GHGRP, TRI and Clean Air Markets by
  EPA registry id, but it is a second-hand copy (197 MB), it shows NEI figures in pounds rather
  than EPA's tons, and it does not say which data set made a figure.
- **Showing every figure the NEI holds for the record.** Many are EPA's estimates. A page that
  calls them the landfill's reported figures would be untrue.
- **Matching EPA's own landfill records.** They are EPA's calculation from reported methane and
  default concentrations, not a submission by or for the landfill.
- **Confirming a match because the NEI id matches CARB's key.** The key only says the NEI record
  is CARB's record. Whether CARB's record is the landfill's is the hand check ADR 0033 left open.
- **Showing unconfirmed matches with a "not checked" mark**, as the CARB lists do. The owner
  asked that a name-only match not be shown.
- **The outlier columns.** They set a figure against a threshold, which this project never does.
- **A TRI table for Forward.** Its reports hold no air release for the newest three years; a
  table of material placed in the landfill is not an air pollutant list.

## Consequences

- No database migration: `site_metrics` and `metric_catalogue` carry any measure.
- After the merge, `mw ingest nei` writes the two measure files in a checkout. Either file on a
  checkout without this change would stop `mw publish build`, because its measures and sources
  would be unknown there.
- The rows reach the review copy at the next publish and the public site once a newer copy is
  made public. The public list of sources gains the two NEI lines.
- To do by hand: the eleven matches waiting on a check (nine follow ADR 0033's open CARB
  matches; Sacramento City and Harney Lane are new candidates).
- A newer inventory (2026) is a new address on EPA's page: change `DOWNLOAD` in
  `src/methanewatch/ingest/nei.py`, and the step reads the year from the file.
