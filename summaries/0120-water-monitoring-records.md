# PR #120: Each landfill's water-monitoring records, counted

**Status:** merged 2026-12-19 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/120)

## In one sentence

A landfill's page now lists the groundwater and leachate monitoring records it files with the
State Water Board, as plain counts, with no test result and no comparison with any limit.

## Why it was needed

- **Everything so far was about air.** The owner asked for more records per landfill.
- **Landfills also watch their water.** They test the groundwater around them and the leachate,
  the liquid that drains through the waste, and report to their regional water board. The State
  Water Board lists these records in a public system called GeoTracker.

## What it adds

- **A new download step.** GeoTracker's own pages turn away automated downloads, and this
  project does not get around that. The board also publishes copies on the state's open data
  portal, and the step reads those: the list of landfill records, and the state groundwater
  database's lists of wells and of PFAS tests. It asks only for the landfills it needs and never
  asks for a test result.
- **A hand-kept match list.** Each of the 52 landfills is matched to a record. A match counts
  only when the record's street number and street are those the state's landfill agency,
  CalRecycle, gives. Matches made by name alone wait for a person to check them and show
  nothing.
- **Six figures per matched landfill:** the record itself, the board's case status (such as
  "Open - Operating"), the number of wells and sampling points listed, and for PFAS, the newest
  year with a test, the samples that year and the substances tested. PFAS are a large family of
  man-made chemicals, and the only test results in the open copies.
- **A section on the landfill page** headed "Water-monitoring records filed with the State
  Water Board (GeoTracker)". A gap reads "none listed", never zero.
- **Decision record 0052,** which says why no concentration, limit or trend is shown: setting a
  result beside a limit would be a statement about compliance or health.

## What we learned

- **All 52 landfills have a candidate record.** 24 match by address (14 Bay Area, 10 North
  Valley), including four of the five landfills studied in depth; 28 wait for a hand check,
  Shoreline among them.
- **Of the 24, 21 have wells listed and 17 have PFAS tests**, the newest from 2019 or 2020 at
  every one of them.
- **The download is small:** about 2 MB in 14 seconds.
- **The terms allow it, on a reading.** The Water Board's conditions of use call the
  information on its site public domain, and the data portal lists the files with "no
  restrictions on public use", so the counts are marked open. The same conditions ask users of
  others' information to ask its owner, and the results come from operators' laboratories.
  This is a judgement the owner can reverse with one setting.

## Still to do

- **Check the 28 name-only matches** by hand; the match list says what to compare for each.
- **Results for other substances** are in GeoTracker itself, whose download page cannot be
  read by a script. Whether the board would allow scripted downloads is not known.
- **Run the step in the main checkout** and publish a new copy for the figures to appear.
