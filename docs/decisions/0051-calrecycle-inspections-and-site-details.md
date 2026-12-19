# 0051: CalRecycle's inspection records and landfill details on a landfill's page

- **Status:** accepted
- **Date:** 2026-12-19

## Context

The owner asked for more data on each landfill. CalRecycle's Solid Waste Information System
(SWIS) is already the source of the site list (`calrecycle`, ADR 0007). For each site it also
lists every inspection the local enforcement agency has filed, the items the inspector noted,
and the landfill activity's own record. None of that was read.

Everything below was checked live on 2026-12-19, with no login, on
`https://www2.calrecycle.ca.gov/SolidWaste`. The addresses are the ones SWIS's own pages read
their tables from.

| What | Address | What it gives |
|---|---|---|
| Site lookup | `POST /Site/_GridRead`, `filter=SWISNumber~eq~'<number>'`; several numbers joined by `~or~` in one call | SWIS's internal site id (`ID`), name, statuses, enforcement agency |
| Activities | `POST /SiteActivity/_GridRead`, `siteID=<id>` | Each activity at the site (landfill, transfer station, compost facility), with its own id |
| Landfill details | `GET /SiteActivity/Details/<activity id>?siteID=<id>` | A page of labelled fields: statuses, closure date and whether it is an estimate, inspection frequency, permitted throughput and capacity with their units, remaining capacity and its date, total and disposal acreage |
| Inspections | `POST /SiteInspection/_GridRead`, `siteID=<id>` | One row per inspection: date, date CalRecycle received it, activity, agency, type, status, and two yes-or-no columns: a state standard noted as not met, an area of concern noted |
| Items noted | `POST /SiteInspection/_SiteInspectionViolationsGridRead` and `.../_SiteInspectionAreasofConcernGridRead`, `id=<inspection id>` | Each item, with the section of the regulations it falls under (`Regulation`) and its title |

Facts that shape the choice:

- **SWIS is slow, and fails deep in a long list.** In the morning every answer took about 20
  seconds, whatever its size (a page of 10 rows 21 s, of 500 rows 34 s); later the same calls
  took under 5 seconds. SWIS's own inspection table asks for 100 rows a page. Asked for rows
  far down a long list, it answers with a server error after about 30 seconds: one landfill lists
  over 1,400 inspections, and every page after its first 100 rows failed, with or without
  sorting.
  The inspection table takes a `filter` on activity, status and date, which keeps each list
  short. The first full read stopped twice on that error before the filter was used.
- **The internal id is not in the registry**, but one lookup per 20 SWIS numbers finds it.
  Spot checks: Newby Island 3388, Acme Fill 217, Sonoma Central 3621, Shoreline 3374, Potrero
  Hills 3591, the ids found on 2026-12-01.
- **Some sites have more than one activity.** Sonoma Central also lists an absorbed transfer
  station; Altamont and Hay Road an asbestos disposal site; Clover Flat a compost facility.
  Inspections of those activities are in the same list.
- **What an inspection covers.** The local enforcement agency inspects under the state's solid
  waste standards (Title 27 of the California Code of Regulations, and the Public Resources
  Code). Title 27's Article 6, "Gas Monitoring and Control at Active and Closed Disposal Sites",
  runs from section 20917 to 20939 (read on the Legal Information Institute's copy of the
  regulations, 2026-12-19). Section 20921 limits methane to 5% at the landfill's boundary and
  1.25% inside buildings on the site, read at probes. None of this is a survey of methane at
  the landfill's surface, which the air district's rule and CARB's landfill methane rule cover.
- **SWIS's heading for the first kind of item** is a word the website's wording check bans.
  The pages follow 0032: they say whose statement it is and describe it plainly.
- **No landfill gas control field.** The site page, its summary page and the landfill
  activity's page list no field saying whether gas is collected or controlled; none of the 52
  landfill activity pages read in the first pull mentions gas at all. That is not read here;
  EPA's landfill database (ADR 0025) already gives it.
- **Potrero Hills' number.** Earlier notes disagreed on whether 48-AA-0075 is a SWIS number or
  a permit number. SWIS's site table lists Potrero Hills Landfill under `SWISNumber`
  48-AA-0075 with internal id 3591, and its site page (`/Site/Details/3591`) shows "SWIS
  Number: 48-AA-0075". So SWIS itself uses 48-AA-0075 as Potrero Hills' SWIS number. The
  registry already holds that number; nothing in it was changed.
- **Terms.** SWIS's pages link to CalRecycle's Conditions of Use
  (`https://calrecycle.ca.gov/help/conditionsofuse/`), read 2026-12-19; the page shows no date.
  It says: "In general, information presented on the CalRecycle website, unless otherwise
  indicated, is considered in the public domain and may be copied and distributed as permitted
  by law." Under "Ownership": "In order to use any information on this web site not owned or
  created by CalRecycle, you must seek permission directly from the owning (or holding)
  sources." It also recommends CalRecycle's written permission before using a CalRecycle
  publication, "especially if you intend to modify the publication, reproduce only a portion of
  it". SWIS's footer reads "Copyright © State of California". The site's Information and
  Disclaimers page says information is provided "AS IS" and grants nothing more. Both pages
  were read through a page reader: CalRecycle's main site refused a plain download with a
  security check, which was not got around.

## Options considered

- **Count notes by item.** One inspection can list several items. A count of items would
  mostly show how a given inspector writes them up. Inspections are counted once instead.
- **Show 0 where nothing is listed.** SWIS holds what the agency posted; agencies post weeks or
  months late. A 0 reads as "none happened". Pages say "none listed", as in 0029.
- **Count the current year.** It is not over, and recent inspections are not yet posted.
- **Classify gas items by title only.** Most gas items name gas in their title, but a section
  of Article 6 can carry a title without the word. Both are used.
- **Propose inspections as dated records for `checks.csv`.** An inspection is a visit, not a
  repair. Left for later, with a hand check, as 0032 did for ECHO.
- **Mark everything open, or everything review-only.** The public-domain sentence covers
  CalRecycle's own information; the inspection reports are written by the local agencies.

## Decision

1. **One hand-run pull, `mw ingest swis-records`.**
   - It reads every landfill in `data/interim/sites.parquet` that has a SWIS number: one site
     lookup per 20 numbers, then per site its activities, its landfill activity's page, the
     landfill activity's published inspections in the years counted (filtered by SWIS, with a
     day's margin at each end), two one-row calls for the number on file with the oldest and
     newest, and the items of each inspection in the years counted. One call at a time, a pause
     of a second between calls, a plain client name, and up to eight tries with a growing wait
     when SWIS answers with an error.
   - Each landfill is written to `data/raw/calrecycle-inspections/<pull>/sites/` as soon as it
     is read. A pull that stops is picked up where it stopped by the next run; only a pull with
     a manifest is ever read.
   - `--offline` rebuilds the tables from the newest finished pull.
   - It writes `data/interim/swis_records/sites.parquet`, `inspections.parquet` (the landfill
     activity's published inspections in the years counted) and `items.parquet`. The inspector's name and the item's free text are never read into a
     table.
2. **Only the landfill activity counts.** Inspections of another activity on the same site are
   not read. A site with no activity named "Solid Waste Landfill"
   gets no rows; a site with two stops the build until someone chooses.
3. **Yearly counts on the landfill's page** (`calrecycle-inspections`):
   - inspections of the landfill listed;
   - of these, inspections where the inspector noted a state standard as not met;
   - of these, inspections where the inspector noted an area of concern;
   - of these, inspections with a noted item of either kind under a landfill gas standard: a
     title that names gas, or a section from 20917 to 20939 of Title 27.
   - Only published inspections count, by the day of the inspection in California.
   - The years are the five newest whole years that ended at least 90 days before the pull, so
     that late postings are in: 2021 to 2025 on this pull.
   - A count of none reads "none listed", never 0.
4. **Details as of the day read** (`calrecycle-site-details`): operational and regulatory
   status, the date the landfill stopped or is expected to stop taking waste and whether that
   date is an estimate, inspection frequency, permitted throughput, permitted and remaining
   capacity with SWIS's own unit, the remaining capacity's date, and total and disposal
   acreage. The period is the day read (`2026-12-19`). A field SWIS leaves blank gives no row
   and reads "not listed". A figure SWIS lists with no unit is left out, never given a guessed
   one.
   - The number, oldest and newest of the landfill's published inspections on file are counted
     from the inspections, so they are written under their own source,
     `calrecycle-inspections-on-file`, with the same day as period and the inspections' terms.
5. **The page.** The counts get their own yearly table, which says they are the agency's own
   records, the inspector's note on the day, not findings by this project and not a survey of
   surface methane, and that the counts do not compare landfills. The details get a list of
   measure and figure under the day read, and so do the facts about the inspections on file.
   Each links to SWIS's own page for the landfill. No
   count is coloured, ranked, totalled or drawn as a trend.
6. **Terms.** Three new source keys; the existing `calrecycle` entry is left as it is.
   - `calrecycle-site-details` is open: it is CalRecycle's own record, which the Conditions of
     Use call public domain.
   - `calrecycle-inspections` and `calrecycle-inspections-on-file` are `confirmed: false`: the
     reports are written by the local agencies, and the page sends a reader to the owning
     source for such material. Their figures reach review copies only until CalRecycle confirms
     they may be shown. The website's public build checks that neither has a section on a
     public page.
   - The fixtures and tests use made-up rows.
7. **No database migration.** The rows use the existing measures table and catalogue (0019).

## What the first run gave (pull of 2026-12-19 UTC)

| | |
|---|---|
| Landfills asked for | 52; SWIS lists every SWIS number exactly once, and every site has exactly one "Solid Waste Landfill" activity |
| Calls and time | about 1,000 calls in 22 minutes, at under 5 seconds a call that morning; at 20 seconds a call the same read takes about 6 hours |
| Published inspections of the landfills on file | 18,473, from 1991-08-19 to 2026-12-09; every landfill has some |
| Years counted for pages | 2021 to 2025 (1,040 rows: 52 landfills, 5 years, 4 counts; 516 of them read "none listed") |
| Inspections in those years | 2,127, at all 52 landfills |
| of which a state standard noted as not met | 304, at 34 landfills |
| of which an area of concern noted | 420 |
| of which an item under a gas standard | 202, at 26 landfills |
| Items read | 1,000 (386 standards noted as not met, 614 areas of concern), 206 of them under a gas standard |
| Landfill details | 52 landfills, 663 rows with the facts on file; permitted capacity is blank for 19 landfills and remaining capacity for 21 |
| Time from inspection to posting | median 21 days; 90% within 32 days, 99% within 137 days, longest 511 days |

Every standard an item fell under, and how it was read:

- **Gas standards (206 items):** 27 CCR 20921 "Gas Monitoring and Control" (167), 20925
  "Perimeter Monitoring Network" (20), 20934 "Reporting" (8), 20923 "Gas Monitoring" (5),
  20937 "Reporting and Control of Excessive Gas Concentrations" (4), 20931 "Structure
  Monitoring" (2). Two of them ("Perimeter Monitoring Network", "Reporting") are found only by
  their section, not their title.
- **Not gas (794 items):** sections 20510 to 20890 of Title 27 (site records, signs, security,
  cover, grading, maintenance, nuisance, leachate, dust, vectors, drainage, litter, traffic,
  hazardous waste), its closure and postclosure sections 21110 to 21890 and 22103, 14 CCR
  17370.2, and Public Resources Code 44004(a) and 44014(b). Every citation was written as
  "27 CCR", "14 CCR" or "PRC" and a number; none named Article 6 another way.

The 90-day margin keeps a year out until nearly every inspection of it is posted: in this pull,
10 inspections of 2025 were posted more than 90 days after the visit. Figures per landfill are
not given here while the inspection records' terms are unconfirmed.

The pull's manifest lists SWIS's own addresses, one of which contains SWIS's heading for the
first kind of item. Manifests are never shown on a page.

## Consequences

- No new dependency and no database migration.
- A full pull took 22 minutes, but can take about 6 hours when SWIS is slow. Rerun it a few
  times a year: agencies post inspections late, and the window of five years rolls each spring.
- A count can move from one pull to the next as late inspections are posted.
- Still to check:
  - whether CalRecycle allows counts made from the inspection records to be shown (until then,
    review copies only);
  - whether the existing `calrecycle` entry should cite the same Conditions of Use (it is
    marked confirmed with no terms address);
  - whether any landfill's inspections are posted under an activity other than "Solid Waste
    Landfill" (none of the 52 lists a second landfill activity today).
