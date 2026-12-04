# 0030: Dated records are proposed from the reports to EPA, and entered only by hand

- **Status:** accepted
- **Date:** 2026-12-04

## Context

The before/after test (0006, 0010) runs on the rows of `data/registry/checks.csv`, and the
file has none. 0010 says every row is entered by hand from a source document. 0028 reads
the reports landfills file with EPA twice a year and found thousands of dated rows in them,
too many to enter one by one. It said a machine-read row can be *proposed* for the registry,
and a person checks it against the report before entering it.

What a row of `checks.csv` needs for the test: a site, a start date and an end date, how
exact they are, a type, and a source document. The test drops passes from 14 days before
the start to 14 days after the end, then compares the 12 months before with the 12 months
after, each needing at least 5 usable passes.

What the first pull of reports holds (0028): 945 surface readings over the 500 ppm limit
with an end date (from 9 landfills), 2,500 without one, 2,419 wellhead measurements over a
limit, and 469 wells or expansions, 466 of them dated. Readings cluster on survey dates:
one survey lists a dozen or more readings found over a few days. Wells cluster the same way,
in installation campaigns.

## Options considered

1. **One proposal per report row.** Rejected: about 1,400 rows, with up to dozens on the
   same day at one landfill. Nobody can check that by hand, and the test would see dozens
   of records with the same date.
2. **Enter the grouped rows straight into `checks.csv`.** Rejected: 0010 still holds. A
   machine cannot tell a slip in the operator's spreadsheet from a real date.
3. **Group rows into events, write them as proposals beside the report tables, and let a
   person enter the ones that check out.** Chosen.

## Decision

1. **`mw repair propose`** reads the three report tables in `data/interim/webfire/` and
   writes `data/interim/webfire/proposed_checks.csv` (git-ignored). It never writes the
   registry. It exits with code 2 and says why when the report tables are missing.
2. **What becomes a proposal.** All are `operator-repair` rows with `date_confidence`
   `exact`, because the operator gives each date to the day:
   - **Wells and expansions**, grouped into installation campaigns, are `well-field`
     proposals, dated from the first installation to the last.
   - **Surface readings that carry an end date**, grouped by the date they were found (one
     survey), are `leak-repair` proposals, dated from the first reading found to the last
     end date. The test then compares the year before the survey with the year starting 14
     days after the last reading ended.
3. **The grouping rule.** Within one report, rows whose dates are at most 14 days apart are
   one event (each date is compared with the one before it). A proposal never spans two
   reports, so each cites one document. 14 days matches the test's own gap and is close to
   the rule's 10-day re-check. The count of proposals barely moves with the choice:

   | Days | 7 | 14 | 21 | 30 |
   |---|---|---|---|---|
   | Well-field proposals | 89 | 74 | 70 | 67 |
   | Leak-repair proposals | 73 | 67 | 64 | 51 |

4. **What gives no proposal, and why.**
   - A surface reading with no end date. The day it was found is not the day anything was
     done, so it cannot date a repair.
   - Wellhead pressure and temperature readings. Each is put right by adjusting that one
     well as part of running the system; it is not an event at the scale of the landfill.
   - A well listed twice in the same report with the same date counts once, and a well with
     no date gives nothing.
5. **Rows whose dates are plainly slips are left out and counted.** A row is a slip when a
   date falls after the report was submitted, when it falls more than 92 days (one quarter)
   outside the report's period, or when it ends before it starts. Surface monitoring is
   quarterly, so a reading may carry over from the survey before the period; in the first
   pull no surface reading starts more than 62 days before its period unless the period
   itself is wrong. **A report whose own period is missing, given twice, or ends before it
   starts** (two in the first pull) is not thrown out: its rows are checked only against
   the date it was submitted, and each proposal from it says so in `period_note`.
6. **The file's columns.** The 14 columns of `checks.csv` come first, in the same order, so
   an accepted row is pasted as it is. In them:
   - `description` is the project's own words, the same for every proposal of a kind, with
     no counts.
   - `source_doc` is "EPA WebFIRE report" and the document number, `source_url` is EPA's
     address for it, and `source_page` names the spreadsheet and the sheet to open.
   - `regulator`, `source_doc_title` and `entered_on` are left blank for the person who
     enters the row.

   Evidence columns follow, and are never pasted: how many report rows stand behind the
   proposal, the first and last dates among them, how many readings of the same survey have
   no end date, the document number and address again, the report's period and any note on
   it, whether the landfill's match to EPA's listing is confirmed in
   `webfire_crosswalk.csv` (a landfill listed under two names needs both confirmed), the
   last day of the test's after window, and `hand_check`, which says what to check. A
   proposal from an unconfirmed match says first to check the report's address.
7. **A guard.** The checks schema refuses any table with a `hand_check` column, and
   `mw publish build` stops on a `checks.csv` that has one. So a proposal reaches the test
   or the website only as a row someone pasted without its evidence. Nothing else in the
   code reads the proposals file.
8. **Nothing is published by this step.** No measure, no catalogue entry, no change to the
   terms, the website or the database.

## What the first run gave (2026-12-04, pull of 2026-12-01)

| | |
|---|---|
| Proposals | 141, from all 15 landfills with reports; at most 16 at one landfill |
| of which well-field | 74, from 14 landfills |
| of which leak-repair | 67, from 9 landfills |
| Report rows behind them | 1,408 (945 surface readings, 463 wells) |
| From a match not yet confirmed by hand | 105 |
| From a report whose own period is unusable | 8 |
| Left out: surface readings with no end date | 2,500 |
| Left out: wellhead readings | 2,419 |
| Left out: wells listed twice / with no date | 3 / 3 |
| Left out as slips under point 5 | 0 |

The pilots with reports: Newby Island has 16 proposals (12 well-field, 4 leak-repair),
Potrero Hills 12 (9 and 3), Sonoma Central 8 (all well-field: none of its readings has an
end date). All three matches are confirmed.

The odd dates 0028 counted are in the two reports with a period that ends before it starts,
among rows that give no proposal anyway, or within a quarter of their period. Under point 5
none of the rows that would become a proposal is a slip.

## What a reader should expect from the test

Counted on 2026-12-04 from the usable passes in the overpass table, without running the
test, so the numbers are close to but not the same as what the test will see:

- **Many after windows are not complete yet.** 83 of the 141 proposals have their full year
  after the record behind them today. A record from 2026 cannot have one until 2027, and
  the satellite sources publish about 30 days late.
- **Few have enough passes.** With the instruments the official fit uses (aircraft, EMIT
  and Tanager; Sentinel-2's plume search has not run, 0016), 43 proposals reach 5 usable
  passes on both sides, 34 of them with a full after window. Counting Sentinel-2's passes
  would give 66. Among the pilots: Newby Island 9 of 16, Potrero Hills 4 of 12, Sonoma
  Central none of 8.
- **The records are not separate events.** Every proposal has another at the same landfill
  inside its own two windows (8 is typical). Surveys are monthly or quarterly and wells go
  in through the year, so a "before" year always holds other work. The person choosing
  which proposals to enter should prefer the large, isolated ones (a big campaign, a survey
  with many readings) and expect most results to be "insufficient data" or "inconclusive".

## Consequences

- The owner can now fill `checks.csv` from public documents, one checked row at a time.
  `data/registry/README.md` says how.
- Rerun `mw repair propose` after each `mw ingest webfire`. Proposal ids
  (`webfire-<document>-<wells|leaks>-<first date>`) stay the same between runs, so a
  proposal already entered is easy to spot.
- A reader can reverse four choices without touching the rest: the 14-day grouping, the
  92-day margin, keeping the two reports with an unusable period, and leaving wellhead
  readings out.
- Still to check: the twelve matches not confirmed by hand (0028) and whether a survey's end
  dates mean the readings were back under the limit or only that the record was closed. The
  report's spreadsheet does not say which.
