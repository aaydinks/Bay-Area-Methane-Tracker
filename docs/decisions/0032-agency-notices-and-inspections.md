# 0032: Agency notices and inspections are read from public lists and proposed as dated records

- **Status:** accepted
- **Date:** 2026-12-04

## Context

The before/after test (0006, 0010) needs dated records at a landfill. The records requests to
the air district have not been answered. 0030 proposes dated records from the operators' own
reports to EPA; this step adds records kept by agencies. `checks.csv` already has the types
`air-district-notice` and `air-district-inspection`.

Two public sources were checked live on 2026-12-04.

**The Bay Area Air District's table of the notices it has issued**
(`https://www.baaqmd.gov/Rules-and-Compliance/Compliance-Assistance/Notices-of-Violations/NOVs-Issued`).

- The page says the table holds every notice the district issued "over the past five years".
  On 2026-12-04 it held 5,832. The oldest was issued on 2021-12-06 and the newest on
  2026-12-03. One more row is dated 2026-12-29, after the day it was read: a slip.
- The page's own script draws the table. Its download button returns the whole table as one
  CSV file of about 1 MB. The JSON file the page used to read directly (over 16 MiB) is no
  longer served to the public.
- Each row gives:
  - the date the notice was issued and its number;
  - the facility's name, city, county and address as the district lists them;
  - the district's facility number and site number;
  - the status, with the date it was set;
  - the rule section the notice cites;
  - a penalty.
- There is **no date for what the notice concerns**. The issue date is the only date.
- The statuses on file were Pending (3,308), Resolved (2,319), Cancelled (129) and No Further
  Action (76). The page says Cancelled means "further investigation showed no violations
  occurred".
- The district's site number (A9013, A2254 and so on) names one permitted plant. A
  gas-to-energy plant at a landfill's address has its own site number.
- **Terms.** The page says the table is offered "so that members of the public can access
  information" about notices issued in their communities. The district's terms of use say
  content "may be protected under U.S. and international copyright laws. Permission to
  reproduce may be required."

**EPA's ECHO service.**

- Its per-facility report service
  (`echodata.epa.gov/echo/dfr_rest_services.get_dfr?p_id=<registry id>`) gave no reply for
  most of the day; every call timed out. It answered again at the end of the day.
- ECHO also publishes the records behind that report as one file: the ICIS-Air dataset,
  `https://echo.epa.gov/files/echodownloads/ICIS-AIR_downloads.zip`. It is about 70 MB, has
  no login, and is rebuilt weekly. The copy read was built on 2026-11-28.
- When the report service came back, one pilot's Clean Air Act section was compared with the
  file. It lists the same records, under the same ids and dates. It reaches back only five
  years, while the file goes back to the 1990s.
- In the file, each Clean Air Act record belongs to an **air programme id**. For a Bay Area
  plant, that id ends in the district's site number: `CABAA00006085A9013` is site A9013.
- One EPA registry id can hold several programme ids. Newby Island's registry id
  110006533117 holds the landfill (A9013) and the recyclery next door (A5472). Its report
  mixes the two plants' records: 4 of the 48 notices it lists, and both of its EPA
  inspections, are the recyclery's.
- Keller Canyon's and Vasco Road's registry ids also hold an Ameresco gas plant, and Yolo
  County Central's holds the NEO Yolo gas plant.
- The files read:
  - inspections and evaluations: who did it (local air district, state, or EPA), on site or
    not, the type, and the date it was finished;
  - informal actions: the air district's notices again, and warning letters;
  - formal actions: orders and settlements.
- Not every landfill has Clean Air Act records in the file: 26 of the project's 52 do. The
  rest were searched for by name and address and not found.
- **Terms.** EPA's website terms, read the same day, say its documents "may be freely
  distributed and used for non-commercial, scientific and educational purposes".

## Decision

1. **One hand-run pull, `mw ingest notices`.**
   - It saves two things in their own raw folders, each with a manifest:
     - the notices page, and the table as its download button gives it;
     - ECHO's ICIS-Air file as served.
   - The download address is read from the page on every pull. It is never written into the
     code.
   - `--offline` rebuilds from the newest pull of each.
   - It writes to `data/interim/notices/`:
     - `district_notices.parquet`: the notices under a matched site number;
     - `echo_events.parquet`: ECHO's dated records under a matched programme id, one row per
       record (ECHO repeats rows);
     - `district_unmatched.csv`: facilities in the table that look like a landfill and are not
       matched, for a person to check.
   - The penalty column is not read.
   - ECHO's case histories with their priority flags, its stack tests with their pass or fail,
     and every compliance status are never read.
2. **Matching is by hand-kept files, as in 0028.**
   - `data/registry/notices_crosswalk.csv` holds the district's site number, name and address
     for each Bay Area Air District landfill.
   - `data/registry/echo_crosswalk.csv` holds ECHO's programme id and registry id for all 52
     landfills. A landfill with no match has a blank id and the reason.
   - A match is `confirmed` only when the agency's street number and street are those of
     CalRecycle's address for the landfill. Differences in town, suffix or spelling are allowed
     and written in `notes`.
   - ECHO's ids beyond the five pilots were looked up in ECHO's own facility list in the same
     file.
3. **Neighbouring plants are kept out, and marked where they cannot be.**
   - Records are matched by programme id, so the recyclery's records never reach Newby
     Island.
   - Gas and energy plants at a landfill's address have their own site numbers and are not
     matched. Each is named in `notes`.
   - `shared` is true for an id that may still concern a neighbour:
     - its registry id also holds another plant, or
     - it is a record EPA opened at an address shared with another plant.
   - A proposal from a shared id says to check that the record concerns the landfill.
   - The district's own site numbers are never shared: A9013 is the landfill's permit alone.
     ECHO's A9013 rows are still marked, because their registry id is shared and ECHO's
     page for it lists both plants together. The caution is deliberate.
   - In the site's pages and on the checks page, an agency's address appears only as a
     link's target, never as visible text, so the district's page address (which contains
     its own name for a notice) passes the website's wording check. The fixture carries a
     record with that address to prove it.
4. **The landfill's page: two yearly counts from the district's table.**
   - The counts are: notices issued under the landfill's site numbers, and of those, how many
     cite the landfill gas rule (Regulation 8, Rule 34).
   - They are written to `data/interim/site_metrics/baaqmd-notices.parquet` as `reported`
     measures.
   - Notices the district cancelled are left out.
   - Each count is shown under the year the notice was issued.
5. **A 0 is a true zero, and only where the table covers the whole year.**
   - A year counts when all of these hold:
     - it starts on or after both the oldest notice listed and the day five years before the
       pull;
     - it ended at least 31 days before the pull, so late postings are in.
   - Dates after the pull are slips and do not count as the oldest or newest notice.
   - For a matched site number, a covered year with no notice is 0, because the table holds
     every notice of those years. A year not covered has no row. A landfill with no site number
     has no row at all.
   - The covered years are worked out on each pull, never written in. On this pull they are
     2022 to 2025. A pull in 2028 will drop 2022.
6. **Proposals: `mw repair propose` also writes `data/interim/notices/proposed_checks.csv`.**
   - It keeps 0030's columns, order and guard: nothing writes `checks.csv`, and a table with a
     `hand_check` column is refused as checks.
   - Records at one landfill at most 14 days apart are one proposal, as in 0030.
   - The proposals:
     - **The district's notices** become `air-district-notice`, regulator `Bay Area`.
     - **Inspections ECHO lists** become proposals when ECHO marks them on site and they are
       not a review of the operator's records:
       - by the air district: `air-district-inspection`, with the district named from ECHO's
         code for it;
       - by EPA: `other`, regulator `US EPA`;
       - by the state: `other`, with no regulator.
       `checks.csv` has no type for EPA or state inspections, and adding one would need a
       database change.
     - **Notices of other air districts** that ECHO lists become `air-district-notice`.
       Districts outside the Bay Area publish no table like the Bay Area's, so ECHO's entry is
       the only public record. It gives no rule section.
   - What gives no proposal, counted with the reason:
     - a cancelled notice;
     - ECHO's copies of Bay Area notices (the district's own table is cited instead);
     - other informal actions;
     - orders and settlements, which are dated when they were entered and are not events at
       the landfill;
     - evaluations done away from the landfill, and reviews of records;
     - a record dated after the pull;
     - a record whose test "after" window ends before the satellite record starts
       (`ingest.start`), because the test could never run on it.
   - Pasted text is the project's own:
     - "Bay Area Air District notice A64531A";
     - "One or more notices the air district issued ...".
     The district's formal name for a notice may appear only in `source_doc_title`, which is
     left for the person who enters the row.
   - The proposal is dated on the day the notice was issued. Its description says that what
     the notice concerns may be earlier.
7. **Terms.**
   - `baaqmd-notices` is a new source key, not the existing `baaqmd` (public records, marked
     open). Its display name is "Bay Area Air District, table of notices it has issued".
   - Its terms are not clear, so it is `confirmed: false`. Its counts reach review copies only
     until the district confirms that counts may be shown. The fixtures and tests use made-up
     rows.
   - ECHO is open under EPA's terms. Nothing from it is shown in this step, so it is not
     listed as a source on the website. Its terms are quoted in `config/data_terms.yaml` and
     `DATA_TERMS.md`.
8. **How the page words it.**
   - It is a count "from the agency's own public list", and the agency's own records, not
     findings by this project.
   - A notice is "the air district's statement that it believes one of its rules was broken",
     which the operator can contest and which can be corrected or settled.
   - A 0 means the list holds none for that year.
   - The counts are not compared between landfills. They are never ranked, coloured, totalled
     or drawn as a trend.
   - A reported source with no row in a copy now gives no section. So a public copy, which
     drops these restricted rows, shows no trace of it.

## What the first run gave (pulls of 2026-12-05 UTC)

| | |
|---|---|
| Notices in the district's table | 5,832, issued 2021-12-06 to 2026-12-03, and one slip dated 2026-12-29 |
| Bay Area landfills with a district site number | 18 of 29 in the district: 16 with notices in the table, 2 found only through ECHO (marked unchecked) |
| of which confirmed by address | 11 |
| Notices at matched landfills | 301, 2 of them cancelled; 116 of the other 299 cite the landfill gas rule |
| Years counted for pages | 2022, 2023, 2024, 2025 (144 rows: 18 landfills, 4 years, 2 counts) |
| Landfills with an ECHO programme id | 26 of 52; 17 confirmed by address; 4 with a shared id |
| ECHO records at matched ids | 2,151 from 1995 to 2026-11-02: 972 evaluations (903 marked on site), 754 informal and 425 formal actions |
| Proposals | 242 at 25 landfills, from 458 records |
| of which `air-district-notice` | 145: 112 from the district's table, 33 from ECHO for districts outside the Bay Area |
| of which `air-district-inspection` | 85 |
| of which `other` | 12: 11 by EPA, 1 by the state |
| From a match not confirmed by hand | 74 |
| That may concern a neighbouring plant | 11 |
| Left out | 2 cancelled notices; from ECHO, 640 too early for the test, 624 copies of Bay Area notices, 425 orders and settlements, 226 reviews of records, 69 evaluations away from the landfill, 8 other informal actions |

All five pilots have both notice and inspection proposals. Figures per landfill from the
district's table are not given here while its terms are unconfirmed.

## Options turned down

- **The ECHO report per registry id, as first planned.** It was down for most of the day. It
  also reaches back only five years, and it merges a landfill's records with those of any
  plant sharing its registry id. The bulk file has the same records under each plant's own id.
- **Proposing ECHO's copies of Bay Area notices.** The district's table has the same notices
  with the rule section. Proposing both would count each notice twice.
- **Counting cancelled notices.** The district itself says nothing was found. They are
  counted as left out, and an owner who prefers to count them can change one line.
- **A count for 2026 so far, or for December 2021.** Neither is a whole year. Shown next to
  whole years, a part-year count reads as a drop.
- **Showing ECHO's figures on the page.** Its inspection counts depend on how each district
  reports to EPA. Outside the Bay Area, most of what it marks as on-site work since mid-2021 is a
  review of records (136 of 182). The district table is cleaner for the Bay Area, and ECHO adds most where there
  is no table, which is outside the public scope today.
- **A new check type for EPA or state inspections.** It would need a database migration.
  `other` with the regulator named does the job.

## Consequences

- No new dependency and no database migration.
- The pull is quick: about 1 MB from the district and 70 MB from ECHO. Rerun it monthly.
  ECHO rebuilds its file weekly, and the district adds notices as it issues them.
- A notice's status can change, and the five-year window rolls. So a count can move from one
  pull to the next. The newest pull stands.
- The notices table goes back only to December 2021. ECHO's notices go back further but give
  no rule section, and before 2021 there is no satellite record for the test to use.
- Still to check:
  - whether the district allows counts made from its table to be shown (until then, review
    copies only);
  - the matches not confirmed by address (7 site numbers in the notices file, 9 landfills in
    the ECHO file);
  - whether the Shoreline site number A2740 covers the whole closed landfill;
  - whether ECHO's evaluation date is the day of the visit or the day the evaluation was
    closed (ECHO calls it the date the evaluation was finished).
