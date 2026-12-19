# PR #124: CalRecycle's inspection records and landfill details

**Status:** open · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/124)

## In one sentence

Each landfill's page can now show how often its local enforcement agency inspected it and what
the inspectors noted, year by year, beside the landfill's own record in the state's solid waste
database: its status, permit limits, remaining capacity, area and closure date.

## Why it was needed

- **The owner asked for more data on each landfill.** The state's Solid Waste Information
  System (SWIS), run by CalRecycle, was already the source of the landfill list, but only for
  names, places and status.
- **SWIS holds much more.** Every landfill is inspected by a county or city office, the local
  enforcement agency, which files each inspection in SWIS with the items the inspector noted.
  SWIS also keeps each landfill's permit figures.

## What it adds

- **A step that reads SWIS for every landfill**, with no login. SWIS answers slowly, about 20
  seconds a request, so a full read takes hours. Each landfill is saved as it is read, and a
  read that stops picks up where it stopped.
- **Yearly counts on a landfill's page:** inspections, and of those, inspections where the
  inspector noted a state standard as not met, an area of concern, or an item under a landfill
  gas standard. A year with none reads "none listed", never 0. The page says these are the
  agency's own records and the inspector's note on the day, not findings by this project, and
  not a survey of methane at the landfill's surface. Landfills are not compared.
- **The landfill's details as a list**, as of the day they were read.
- **Decision record 0051**, with what SWIS shows and why each choice was made.

## What we learned

FIRST_RUN_SUMMARY

## Still to do

- **Ask CalRecycle** whether counts made from the inspection records may be shown. Until then
  they stay on the review site. The landfill details are open.
- **Load the data in the owner's copy**: run the step there, or copy this read's saved files and
  rebuild from them in seconds.
- **Rerun a few times a year.** Agencies post inspections late, and the five counted years move
  on each spring.
