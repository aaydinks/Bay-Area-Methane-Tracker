# PR #96: Proposed dated records for the before/after test, from the reports to EPA

**Status:** merged 2026-12-04 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/96)

## In one sentence

The project now turns the dated rows in landfills' own reports to the US Environmental
Protection Agency (EPA) into a short list of proposed records, which a person checks against
each report before entering it for the before/after test.

## Why it was needed

The before/after test asks whether measured methane changed after a dated event at a
landfill: new gas wells, or a survey whose leaks were put right. It needs a list of such
events, each tied to a source document, and that list was still empty. The project's rule is
that every entry is typed in by hand from a document.

PR #94 found the events in the reports landfills file with EPA twice a year: about 1,400
dated rows that could date a repair, and thousands more that could not. Typing those in one
by one is not workable. Entering them by machine would break the rule that a person has
looked at every record.

## What it adds

- A step that groups the rows into events. Wells one report lists within 14 days of each
  other are one installation campaign. Surface readings over the 500 ppm limit that carry an
  end date, found within 14 days of each other, are one survey, dated from the first reading
  found to the last end date.
- Rows that cannot date a repair are left out and counted: readings with no end date (the
  day a leak was found is not the day it was dealt with), readings taken at a single well,
  wells listed twice or with no date, and dates that are plainly slips in the operator's
  spreadsheet.
- A file of proposals laid out like the list of records, so an accepted row can be pasted
  in, followed by the evidence a person needs to check it: how many report rows stand behind
  it, their dates, a link to EPA's copy of the report, and a warning when the landfill's match
  to EPA's listing has not been checked by hand.
- A guard: the step never writes the list of records itself, and the publishing step stops
  if anyone pastes a proposal with its evidence still attached.
- A short how-to for checking a proposal, and decision record 0030.

## What we learned

- The first pull gives 141 proposals from all 15 landfills with reports: 74 well campaigns
  and 67 surveys, at most 16 at one landfill. 105 come from landfills whose match to EPA's
  listing still needs a hand check.
- Of the pilots, Newby Island has 16 proposals, Potrero Hills 12 and Sonoma Central 8. Sonoma
  Central gives no end date for any reading, so all of its proposals are well campaigns.
- None of the rows that became proposals had a date that was plainly a slip. Two reports give
  a reporting period that ends before it starts; their rows are kept, checked only against
  the date the report was filed, and marked.
- The test will struggle with these dates. Only 83 of the 141 have a full year of
  observations after them yet. With the instruments the official estimate uses, 43 have
  the 5 usable satellite or aircraft passes the test needs on each side. Every proposal has
  other work at the same landfill within a year of it, so most results will read "not enough
  data" or "no clear change".

## Still to do

- The owner checks proposals against their reports and enters the ones that hold up,
  starting with large, isolated events at the pilots.
- Confirm the twelve landfill matches not yet checked by hand.
- Find out whether a reading's end date means it was back under the limit or only that the
  record was closed; the report's spreadsheet does not say.
