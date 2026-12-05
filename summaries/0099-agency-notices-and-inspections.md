# PR #99: The air district's notices and EPA's inspection records

**Status:** merged 2026-12-04 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/99)

## In one sentence

The project now reads two public lists of agency records: the Bay Area Air District's table of
the notices it has issued, and the inspections and actions EPA's ECHO service lists. From them it
counts notices per landfill and year, and proposes dated records for the before/after test.

## Why it was needed

The before/after test needs dated records of what happened at a landfill. The records requests
to the air district had not been answered. Both lists are already public, so nothing here waits
on a reply.

## What it adds

- **A pull of both lists.** The air district's table holds every notice it issued in the past
  five years, with the date issued and the rule section cited. ECHO's file holds the inspections
  and actions that air districts and EPA record in EPA's Clean Air Act database.
- **Two hand-kept match files.** One links each landfill to the site number the air district
  uses for it, the other to ECHO's id for its air permit. A gas or energy plant beside a
  landfill has its own number and is left out. Where an id may still cover a neighbouring plant,
  it is marked. Newby Island's EPA record, for example, also covers the recyclery next door.
- **Two yearly counts on a landfill's page:** notices the air district issued, and of those,
  how many cite its landfill gas rule (Regulation 8, Rule 34). The page says each count is the
  agency's own record, not a finding by this project. It also says a notice can be contested,
  corrected or settled, and that the counts do not compare landfills.
- **Proposed records for a person to check.** The air district's notices become proposed
  notice records. Inspections at the landfill become proposed inspection records. Notices from
  districts outside the Bay Area, which publish no table of their own, are proposed from ECHO.
  Nothing is entered until a person has checked it against the source.

## What we learned

- **No date for what a notice is about.** The table gives the day each notice was issued,
  and nothing more.
- **The table covers whole years only from 2022.** It starts in December 2021, and 2026 is not
  over, so on this pull only 2022 to 2025 are counted. In those years a landfill with no notice
  shows 0, because the table lists every notice. A year the table does not cover in full gets
  no row.
- **The terms are unclear, so counts stay in review copies.** The air district's terms say
  permission to reproduce may be required. The counts stay there until the district says they
  may be shown.
- **EPA's per-landfill report service was down for most of the day,** so ECHO's bulk file was
  used. When the service came back, it listed the same records. The bulk file has one advantage:
  it keeps each plant's records apart, while EPA's report for Newby Island mixes in the
  recyclery's.
- **Overall counts from the first run:**
  - The air district's table lists 5,832 notices. 301 are under the 18 Bay Area landfills
    matched to a site number.
  - 26 of the 52 landfills have an ECHO record, 17 of them confirmed by address.
  - The step proposed 242 dated records at 25 landfills: 145 notices, 85 air district
    inspections, and 12 inspections by EPA or the state.

## Still to do

- Ask the air district whether counts made from its table may be shown.
- Check the matches not yet confirmed by address.
- Check the proposals by hand and enter the ones that hold up in the registry of dated records.
