# 0028: Landfills' own reports to EPA are read from WebFIRE, by machine

- **Status:** accepted
- **Date:** 2026-12-01

## Context

The before/after test (0006, 0010) needs dated records at a landfill: a leak found, a re-check,
work on the gas system. The plan was to get them from air district records requests and from
operators. By December 2026 neither had answered, and `data/registry/checks.csv` held no rows.

The same kind of record is already public. A landfill under the federal landfill air rule
(40 CFR part 63 subpart AAAA) files a report every six months through EPA's electronic
reporting system (§63.1981(h)), and EPA posts each one in its WebFIRE report search. What was
checked live on 2026-12-01:

- **No account is needed.** The search is at
  `https://cfpub.epa.gov/webfire/reports/esearch.cfm`. It is three pages in one session:
  choose "Air Emissions Reports", then the state, rule part and subpart, then read one table.
- For California and subpart AAAA it listed 196 reports. The oldest was submitted on
  2025-01-30 and covers the second half of 2024.
- Each row links to `dspERTDocumentDetails.cfm?ID=<number>`, which returns the filed zip
  archive. An archive holds EPA's spreadsheet template and sometimes the operator's own PDF
  report. Archives run from under 1 MB to over 20 MB, and the server sends about 200 KB a
  second.
- The template (versions 2.00 and 3.00 were seen) has one sheet per kind of record. One row
  holds EPA's field keys, the rows under it that start with "e.g.:" are EPA's examples, and
  the operator's rows follow. Version 2.00 has no field for the concentration of a surface
  reading.
- The rule itself (§63.1960(c)(4)) says a surface reading of 500 ppm or more above background
  is recorded with its location, the cover or the nearby wells are adjusted, and the spot is
  re-checked within 10 days. It also says the reading does not break the operating limit as
  long as those steps are taken.
- The listing's facility names are EPA's registry names, not the landfill's everyday name, and
  its county column is unreliable: some rows read "not provided" or "UNITED STATES".

## Decision

1. **One hand-run pull, `mw ingest webfire`.** It runs the search, saves the page of results,
   and downloads the filed archive of every report by a matched facility into its own raw
   folder, `data/raw/epa-webfire/`. A filed document does not change, so a later pull links
   the ones already on disk and downloads only new ones. A pull that fails part-way removes
   its folder. `--offline` rebuilds the tables from the newest pull.
2. **Reports are matched to landfills by a hand-kept file,**
   `data/registry/webfire_crosswalk.csv`: the facility name and city exactly as EPA lists
   them. A landfill listed under two names has two rows. A match is marked checked only when
   the report's own address is the address on record for the landfill; that holds today for
   Newby Island, Potrero Hills and Sonoma Central. The other twelve are matched by name and
   city and wait for a hand check.
3. **Only matched facilities are downloaded.** Facilities the listing puts in one of the
   project's counties, or gives no county for, and that no landfill is matched to are written
   to `data/interim/webfire/unmatched.csv` for a person to look at.
4. **Two pilots have no reports here.** Acme Fill is not in the listing. The listing has
   reports for "Shoreline Amphitheatre" in Mountain View, a separate facility on the closed
   Shoreline landfill; they are left unmatched until a person decides whether they describe
   the landfill.
5. **Only EPA's template is read, by field key.** The operator's PDF is kept in the raw
   folder and not read. Three sheets are read: the facility and reporting period, the readings
   and wellhead measurements listed as over a limit, and the wells or collection system
   expansions listed as installed.
6. **Three tables, in `data/interim/webfire/`:**
   - `filings`: one row per report, with its reporting period, template version, the
     facility name and state facility number the operator wrote, and EPA's address for the
     document.
   - `over_limit`: one row per listed reading or measurement: which limit (surface methane,
     wellhead temperature, wellhead pressure), the start date, the end date where given, and
     for a surface reading its position and concentration where given.
   - `wells`: one row per listed well or expansion, with its installation date and position
     where given.
7. **Everything is kept as the operator wrote it.** Dates lose their time of day and nothing
   else is changed. A date outside the reporting period, an end before a start, or a longitude
   without its minus sign is kept, not corrected. Later steps that use a row decide what to
   leave out, and say so.
8. **The last report for a period stands.** Where a landfill filed twice for the same period,
   the earlier report is marked superseded and its rows are left out of the other two tables.
9. **A report that cannot be read is recorded, not dropped.** It keeps its row in `filings`
   with the reason, and the step prints how many there are.
10. **Nothing is published by this step.** No figure reaches a review or public copy, the
    source is not yet in `config/data_terms.yaml`, and no row is added to
    `data/registry/checks.csv`. Showing counts on a landfill's page, and proposing dated
    records for the before/after test, are separate changes.
11. **How these figures will be described when they are shown.** A count is "readings the
    operator reported over the rule's limit", with the period it covers. It is the operator's
    own statement, not a finding by EPA or by the project. It is never ranked or compared
    between landfills, because operators differ in how much they monitor and how fully they
    fill in the template.

## What the first pull holds

| | |
|---|---|
| California landfill reports listed | 196 |
| Reports from registry landfills | 56, from 15 of the 52 landfills (3 to 5 each) |
| Template version | 3.00 in 50 reports, 2.00 in 6 |
| Reports replaced by a later one for the same period | 2 |
| Reports that could not be read | 0 |
| Periods covered | 2024-01-01 to 2026-09-30 |
| Surface readings listed as over 500 ppm | 3,445 (3 to 174 per report, median 54) |
| of which with a position | 3,438 |
| of which with a concentration | 3,183 |
| of which with an end date | 945, from 9 landfills; 4 landfills give one for every reading |
| Wellhead measurements listed as over a limit | 2,419 (2,012 pressure, 407 temperature) |
| Wells or expansions listed | 469 (466 with a date, 362 with a position) |

For the three pilots with reports: Newby Island and Potrero Hills each have four reports
covering August 2024 to July 2026, and so does Sonoma Central.

Rows that look wrong and are kept as written: 105 start more than 200 days before their
report's period, 47 start after it ends, 2 end before they start, and 2 surface readings have a
positive longitude.

## Options turned down

- **Reading the operators' PDF reports.** They hold more (re-check dates, what was done at
  each well), but each operator lays them out differently. The template is the same for all.
- **Downloading every California report.** 196 archives for 15 landfills' worth of use, from
  a slow server.
- **EPA's bulk download and CSV buttons on the results page.** They need the page's own
  form state, and the single-document address gives the same file.
- **Waiting for the records requests.** They may still arrive and would add the air
  district's own inspections, which these reports do not hold. Nothing here replaces them.
- **Entering these rows by hand, as 0010 requires for `checks.csv`.** At several thousand
  rows a year that is not workable. 0010 still governs `checks.csv`: a machine-read row can be
  proposed for it, and a person checks it against the report before it is entered.
- **Correcting obvious slips** (a missing minus sign, a date in the wrong year). A corrected
  value is no longer the operator's statement.

## Consequences

- No new dependency and no database migration.
- The pull is not part of the twice-weekly run. Reports arrive twice a year per landfill, on
  each landfill's own schedule; the pull is worth rerunning every month or two.
- The first pull took about an hour and 592 MB. Later pulls download only new reports.
- The reports start with the second half of 2024, so they cannot date anything earlier.
- Only landfills under the federal rule file them: 15 of the project's 52 today.
- Two thirds of the surface readings have no end date, so "found on" is known far more often
  than "cleared on". The before/after test will mostly be able to use survey dates and
  well-installation dates, not the date a single leak was cleared.
- A landfill that changes its listed name stops being matched until its new name is added to
  the crosswalk. The unmatched list is where that shows up.
- Still to check: the twelve matches made by name and city; whether the Shoreline
  Amphitheatre reports describe the Shoreline landfill; EPA's terms for reuse of documents
  filed by operators, before any figure from them is shown.
