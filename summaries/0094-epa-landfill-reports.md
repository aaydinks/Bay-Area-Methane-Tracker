# PR #94: Dated leak records, from the reports landfills already file with EPA

**Status:** merged 2026-12-01 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/94)

## In one sentence

The project can now download and read the report each large landfill files with the US
Environmental Protection Agency (EPA) every six months, which lists, with dates, the surface
methane readings it found over the legal limit and the gas wells it added.

## Why it was needed

One of the project's three questions is whether a documented repair at a landfill was followed
by a measurable drop in methane. That needs dated records: a leak found on one day, re-checked
on another, a new gas well switched on. The plan was to get them through public records
requests to the air district and by asking operators. Six weeks on, neither had answered, and
the project's list of dated records was empty.

It turned out that much of the same information is already public. A federal rule requires
large landfills to walk their surface with a methane detector every three months. Any reading
of 500 parts per million or more must be logged, the spot fixed, and the spot checked again
within ten days. Twice a year the landfill reports all of this to EPA on a standard
spreadsheet, and EPA posts every report on a website called WebFIRE, with no login.

## What it adds

- **A new pull, `mw ingest webfire`.** It runs EPA's search for California landfill reports,
  saves the list, and downloads the reports of the landfills this project tracks. Reports
  already downloaded are not fetched again.
- **A list that ties EPA's names to the project's landfills.** EPA files reports under its
  own registry names, so `data/registry/webfire_crosswalk.csv` records which name belongs to
  which landfill. Three matches are confirmed by address; twelve wait for a hand check.
- **Three tables** built from the standard spreadsheet:
  - the period each report covers;
  - every reading or wellhead measurement the operator lists as over a limit, with its date
    and, for surface readings, where it was and how high;
  - every gas well or extension the operator lists as added, with its date.
- **Nothing is changed on the way in.** A date that looks wrong, or a map position missing
  its minus sign, is kept as the operator wrote it. Later steps decide what to leave out.
- **A decision record (ADR 0028)** and a new section 17 of the plan listing the other public
  sources that can stand in for the unanswered requests.

## What we learned

- **Fifteen of the project's 52 landfills file these reports**, 56 reports in all. They
  include Newby Island, Potrero Hills and Sonoma Central. Acme Fill files none, and
  Shoreline's are filed under the amphitheatre built on top of it, so they are set aside
  until someone checks whether they describe the landfill.
- **The records start in 2024.** EPA began posting these reports in January 2025, and the
  earliest ones cover the second half of 2024.
- **The first pull holds 3,445 surface readings over the limit**, 2,419 wellhead
  measurements over a limit, and 469 wells or extensions added.
- **"Found on" is known far more often than "fixed on".** Only about a quarter of the
  surface readings come with an end date. Six landfills never give one. So the repair test
  will lean mostly on survey dates and on the dates new wells were added.
- **Operators fill in the form unevenly.** Some give a position and a concentration for every
  reading, some for none. A count from one landfill cannot fairly be set beside a count from
  another, and the project will not rank landfills by it.
- **A reading over the limit is not, by itself, a breach.** The rule says so, as long as the
  landfill fixes and re-checks the spot. These are the operator's own records of what its
  monitoring found.
- EPA's server is slow: the first pull took about an hour for 592 MB.

## Still to do

- Show these counts on each landfill's page, in the locked review copy first, with wording
  that says whose statement they are.
- Turn the dated surveys and well additions into proposed entries for the repair test, each
  checked against its report by a person before it counts.
- Hand-check the twelve name-and-city matches, and decide about the Shoreline Amphitheatre
  reports.
- Confirm EPA's terms for reusing documents that operators filed, before any figure is shown.
- Read the operators' own PDF reports for the re-check dates the spreadsheet leaves out.
- Rerun the pull every month or two: each landfill files on its own six-month schedule.
