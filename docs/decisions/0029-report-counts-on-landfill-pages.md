# 0029: A landfill's page shows counts from its reports to EPA, one row per report

- **Status:** accepted
- **Date:** 2026-12-02

## Context

0028 reads the reports landfills file with EPA twice a year into tables and publishes
nothing. It left two things open: how a figure from a report is described when it is shown
(its point 11 gives the rule), and whether the terms allow showing one.

Three facts shape the choice:

- **A report covers a span of dates, not a year.** Each landfill files on its own six-month
  cycle: one from February to July, another from April to September. The measures table
  (0019) shows one row a year, and the file-of-facts list (0025) shows one edition of a
  file. Neither fits.
- **A count of zero would say more than the report does.** What is read is EPA's
  spreadsheet. A sheet with no rows means the operator listed none there. Some operators
  attach their own documents to a report, and those are not read.
- **Operators fill in the spreadsheet unevenly** (0028). In the first pull, two reports give
  a period that ends before it starts, and many rows carry a date outside the report's
  period.

EPA's terms were read on 2026-12-02 on its page for the electronic reporting system the
reports are filed through
(`https://www.epa.gov/electronic-reporting-air-emissions/cedri`). It says: "EPA will make
all the information submitted through CEDRI available to the public without further notice
to you"; copies of the reports are "sent to WebFIRE where the reports are available for
public access"; and under Clean Air Act section 114(c) emissions data "will be made
publicly available". EPA's general disclaimer adds that permission to reproduce copyrighted
items EPA did not produce "must be secured from the copyright owner".

The limits named on the page were read the same day from the rule (40 CFR 63.1958 and
63.1960(c)(4), eCFR edition of 2026-10-01): suction at each wellhead, with listed
exceptions; gas at each wellhead under 62.8 °C (145 °F) unless a higher value is approved;
methane under 500 parts per million above background at the surface, where a reading at or
over that level is not a breach as long as the operator takes the steps the rule sets out.

## Decision

1. **Four counts per report**, written by `mw ingest webfire` to
   `data/interim/site_metrics/epa-webfire.parquet` as `reported` measures:
   surface methane readings listed as over the limit, wellhead pressure measurements listed
   as over the limit, wellhead temperature measurements listed as over the limit, and gas
   wells or extensions listed as added.
2. **The period is the report's own**, written `start/end` as two dates
   (`2025-08-01/2026-01-31`). The page shows a table headed "Reporting period", newest
   first. A period that ends before it starts is shown as written, with a line saying so.
3. **Every row the operator listed is counted, whatever its date.** The count is of the
   report's rows, not of readings inside the period.
4. **Nothing listed reads "none listed", never 0.** The table's caption says the report's
   spreadsheet lists none and that attached documents are not read.
5. **Only a report that stands is counted**: read, with one reporting period, and not
   replaced by a later report for the same period. The others are written to
   `data/interim/webfire/left_off_pages.csv` with the reason.
6. **The page says whose statement it is.** The section opens with: these are the
   operator's own records of what its surveys and measurements found, not findings by EPA
   or by this project. The caption says landfills differ in how much they survey and how
   fully they fill in the report, so the counts do not show how one landfill compares with another.
   The surface-reading note says a reading over the limit is not by itself a breach. No
   count is coloured, ranked, totalled across landfills or drawn as a trend.
7. **Each report is linked.** Under the table, each period links to EPA's own copy of the
   filed report. The project does not republish the filed documents.
8. **An unchecked match is marked.** Twelve landfills are matched to EPA's listing by name
   and city only (0028). Their pages carry the same line the landfill gas file uses: the
   match has not yet been checked by hand.
9. **The source is open for counts.** `epa-webfire` goes into `config/data_terms.yaml` as
   confirmed, with counts publishable and the filed documents themselves not. Rows reach a
   public copy only for landfills inside the public scope (0021), and only when a newer
   copy is made public.

## Options turned down

- **One row a year.** A report's six months straddle two years for most landfills, so a
  yearly figure would have to split or guess.
- **Showing 0 where nothing is listed.** It reads as "none happened".
- **Counting only rows dated inside the period.** That corrects the operator's report, which
  0028 rules out, and drops rows whose date is a slip.
- **Showing each reading with its date, position and concentration.** That is a data table
  of several thousand rows; a count and a link to the report serve a reader better. The
  dated rows are for the before/after test.
- **A count of readings with an end date.** Six landfills never fill that field in, so the
  figure would mostly show who fills in the form.
- **Keeping the source restricted until someone at EPA confirms in writing.** EPA's own page
  says everything filed is made public.

## Consequences

- No database migration: the period is already text.
- The website gains a third layout for reported figures, chosen by the shape of the period.
  A copy made before this change shows no such table.
- Fifteen landfills get the table; three of them are among the five studied in depth (Newby
  Island, Potrero Hills, Sonoma Central). The other landfills read "No figures from this
  source are on file".
- The counts move when an operator files a corrected report: the later one stands.
- Still to do: propose dated records for `data/registry/checks.csv` from the same tables
  (0010 needs a hand check of each); the twelve matches; the Shoreline Amphitheatre reports.
