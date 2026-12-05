# PR #101: Older aircraft passes counted beside the estimate

**Status:** merged 2026-12-04 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/101)

## In one sentence

For each landfill and year from 2016 to mid-2022, before the methane estimate's window, the
project now counts the days a Carbon Mapper aircraft flew over it and the days it found a methane
plume there, and keeps both counts out of the estimate.

## Why it was needed

The estimate starts in August 2022. Carbon Mapper's public lists go back further: aircraft
campaigns flew over parts of the Bay Area in 2016, 2017, 2018, 2020, 2021 and 2022. Those flights
show which landfills were looked at before the estimate's window and whether a plume was seen,
including the flights that saw nothing. They cannot go into the estimate yet, because each older
aircraft would first need its own published detection limit.

## What it adds

- **A new pull.** `mw ingest carbonmapper-history` downloads the older scenes and plumes into
  their own folders, which no step of the methane estimate reads. It stops at 31 July 2022, the
  day before the estimate's window opens, so no plume is counted twice.
- **Two counts per landfill and year.** Days on which a scene covered at least 80% of the
  landfill's outline, and days with at least one plume on the landfill or within 500 m of it.
  These are the rules the estimate itself uses: a plume that Carbon Mapper tagged with another
  kind of source, or that lies as close to a neighbouring source, is not counted.
- **A zero only where someone looked.** A year with a flight shows both counts. A year with no
  flight has no entry and reads as not searched.
- **A table on each landfill's page,** in the section now called "Plumes searched for near this
  landfill", with a plain sentence: aircraft flew over on a few days in a few years, and these
  passes are not part of the estimate above.
- **A proof that the estimate cannot see them.** A test builds the estimate's inputs before and
  after an older pull and checks they are identical, byte for byte.
- **A decision record (0035),** including what it would take to bring these passes into the
  estimate later.

## What we learned

- **Two aircraft flew these years,** which Carbon Mapper names AVIRIS-NG and the Global Airborne
  Observatory. Its lists hold 289 scenes and 471 plumes in the project's area, from September
  2016 to May 2022, with no flights in 2019.
- **22 of the 52 landfills were flown over at least once,** on 1 to 10 days each. 12 had a day
  with a plume. 7 plumes on or beside a landfill were left unassigned because they were tagged
  with another source or lay as close to one.
- **A plume count would mislead.** One flight line often lists several plumes on one landfill,
  and overlapping lines can see the same plume again, so the page counts days instead.
- **Aircraft strips are narrow.** On 25 of the 77 days with a plume, no single scene covered
  80% of the landfill. Those days count as plume days but not as days flown over.

## Still to do

- **Nothing public changes.** Nobody has asked Carbon Mapper whether its display terms cover
  these older campaigns, and most of their plumes name NASA-JPL as the provider. Until the owner
  hears back, the counts are in review copies only.
- **The pull is run by hand** and is not part of the twice-weekly run. The counts need a recount
  (`--offline`) when a landfill's outline changes.
- **Bringing these passes into the estimate** needs a checked detection limit for each aircraft
  at the height it flew, and a way for the estimate to allow for change between 2016 and today.
