# PR #100: What operators told the state after each satellite plume notice

**Status:** merged 2026-12-04 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/100)

## In one sentence

The project now reads the public file behind the state air board's satellite methane dashboard:
each large plume a satellite saw at a facility, which the board (CARB) told the operator about,
and what the operator reported back.

## Why it was needed

The before/after test needs dated records of what happened at a landfill, and the records
requests and emails had brought nothing. CARB already publishes what operators said after each
plume notice, so nothing here waits on a reply.

## What it adds

- **A pull of CARB's file.** The file's name changes with each update, so it is found through
  the dashboard's own workbook each time. The plume sizes and plume names in the file come from
  CARB's data provider, Carbon Mapper, whose values may not be republished. They are never read.
- **Matching by place.** Each plume is placed at a landfill with the same rule the project uses
  for its own plumes: inside the outline or within 500 m, and never when it lies beside another
  source.
- **Five yearly counts on a landfill's page:** plumes CARB told the operator about, and of
  these, how many the operator answered with a repair (done or under way), with finding no
  reading over the limit, or with a temporary activity, and how many have no answer listed
  yet. The page says the answers are the operator's own statement to the state, not a finding
  by CARB or by this project, and that a 0 does not mean there was no plume. Only whole years
  are counted, so 2025 for now, and only landfills the file lists get a row.
- **Proposed records for a person to check.** Each plume at a landfill becomes a proposed CARB
  plume notice, dated by the day the plume was seen.
- **Review copies only.** CARB asks that its information not be placed on other websites, and
  the detections are Carbon Mapper's, so the counts stay off the public site until CARB says
  they may be shown.

## What we learned

- CARB's file held 238 plume events across the state, seen from May 2025 to October 2026. 77
  of them were at 11 of the project's landfills, and none was ambiguous. Every one of the 77
  matches a plume already in the project's own Carbon Mapper table, on the same day.
- Of the 77, operators reported a repair for 26, no reading over the limit for 14 and a
  temporary activity for 7; 34 have no answer listed yet.
- Among the pilots, Newby Island and Potrero Hills have plume events; Acme Fill, Sonoma Central
  and Shoreline have none. Figures per landfill are left out here until CARB's terms are clear.
- The file gives no date for the notice, the operator's answer or any repair. CARB keeps those
  dates but does not publish them. So the records are dated by the plume, and none can date a
  repair.
- The step proposes 48 records from the 77 plumes; plumes seen within two weeks at one
  landfill are one record.

## Still to do

- Ask CARB whether counts made from its file may be shown on the public site.
- Ask CARB whether it would publish the notice and reply dates, which would date these records
  better.
- A person checks each proposal against the dashboard before it enters the test, and holds
  them until CARB's terms are clear, because the checks page shows every entered record. A
  notice follows a large plume, so a drop afterwards may partly be a return to the usual level.
