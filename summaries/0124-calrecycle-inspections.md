# PR #124: CalRecycle's inspection records and landfill details

**Status:** merged 2026-12-19 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/124)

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

- **A step that reads SWIS for every landfill**, with no login. SWIS can be slow, so each
  landfill is written to disk as it is read, and a read that stops picks up where it stopped.
- **Yearly counts on a landfill's page:** inspections, and of those, inspections where the
  inspector noted a state standard as not met, an area of concern, or an item under a landfill
  gas standard. A year with none reads "none listed", never 0. The page says these are the
  agency's own records and the inspector's note on the day, not findings by this project, and
  not a survey of methane at the landfill's surface. Landfills are not compared.
- **The landfill's details as a list**, as of the day they were read.
- **Decision record 0051**, with what SWIS shows and why each choice was made.

## What we learned

- **Every landfill is in SWIS.** All 52 SWIS numbers name exactly one site, each with one
  landfill activity. SWIS has 18,473 published inspections of them on file, back to 1991.
- **In the five counted years, 2021 to 2025,** agencies inspected the 52 landfills 2,127 times.
  At 304 of those inspections the inspector noted a state standard as not met, at 420 an area
  of concern, and at 202 an item under a landfill gas standard (at 26 landfills). Most gas items
  concern the limits for gas at the landfill's edge and in buildings, read at probes.
- **SWIS fails deep in a long list.** Asked for rows far down a landfill's full list (one lists
  over 1,400 inspections), it answers with a server error. The step now asks only for the years
  it counts, which also makes it much faster: the whole read took 22 minutes. Earlier that
  morning SWIS took 20 seconds a call, which would stretch the same read to about 6 hours.
- **Agencies post inspections late:** half within 21 days, nearly all within a few months. So a
  year is counted only once it ended at least 90 days before the read.
- **Potrero Hills' number.** Earlier notes disagreed on whether 48-AA-0075 is a SWIS number or a
  permit number. SWIS itself lists it as the landfill's SWIS number.
- **Terms differ by part.** CalRecycle's Conditions of Use call its own information public
  domain, so the landfill details are open. The inspection reports are written by the local
  agencies, and the same page sends readers to the owner of such material, so their counts stay
  on the review site.
- **SWIS has no field for landfill gas control.** EPA's landfill database already gives it.

## Still to do

- **Ask CalRecycle** whether counts made from the inspection records may be shown. Until then
  they stay on the review site. The landfill details are open.
- **Load the data in the owner's copy**: run the step there, or copy this read's raw files and
  rebuild from them in seconds.
- **Rerun a few times a year.** Agencies post inspections late, and the five counted years move
  on each spring.
