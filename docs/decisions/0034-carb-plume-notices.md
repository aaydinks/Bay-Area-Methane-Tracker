# 0034: CARB's satellite plume notices are read from its dashboard file and proposed as dated records

- **Status:** accepted
- **Date:** 2026-12-04

## Context

The state air board (CARB) runs the California Satellite Methane Project (CalSMP). When a
satellite sees a large methane plume at a facility, CARB tells the operator, and the operator
reports back what it found. CARB publishes the result on a public dashboard. `checks.csv`
already has the type `carb-plume-notice` (0010). This is row 4 of `docs/PLAN.md` section 17.1.

Checked live on 2026-12-04:

- **Where the file is.** The dashboard
  (`https://ww2.arb.ca.gov/our-work/programs/california-satellite-methane-project/calsmp-dashboard`)
  is a Tableau Public workbook. The workbook file
  (`https://public.tableau.com/workbooks/CalSMPDashboard.twb`, a zip of about 6 MB) names one CSV
  file on CARB's own site, `.../sites/default/files/classic/CalSMP/calsmp_dashboard_<date>_<time>.csv`.
  On that day it was `calsmp_dashboard_2026-11-30_142752.csv`, 238 rows, 140 kB, no login. The
  name changes with each update, so it is read from the workbook on every pull.
- **CARB's data dictionary** (`.../classic/CalSMP/calsmp_dashboard_data_dictionary.xlsx`; the
  workbook names the file, and its folder was confirmed by a live call) describes the 19 columns:

  | Column | CARB's description (read 2026-12-04) | Read here? |
  |---|---|---|
  | Plume Timestamp | "Timestamp (Local Pacific Time) of methane plume capture by the satellite data provider." | yes, and turned into UTC |
  | Emission Event ID | "Unique identification number for emission event." | yes |
  | Event Status | see below | yes |
  | Notes | "Additional context or explanation about the status of the emission event." | yes |
  | Emission Rate, Emission Rate Uncertainty, Wind Speed, Wind Direction | each "reported by the satellite data provider" | **no** |
  | Location, Operator | the facility's name and operator, "if available" | yes |
  | Sector, Facility Type | "A classification of methane sources"; "Subtype of methane source within a sector" | yes |
  | Source ID, Source Longitude, Source Latitude | the source CARB placed the plume at | yes |
  | Plume ID, Plume Name, Plume Link, Plume TIFF | the provider's plume name, a link to its portal, an image | **no** |

- **The two statuses.** Every row is "Operator Notified - Open" or "Operator Notified -
  Resolved". The dictionary defines them: Resolved is "Operator notified, issue addressed (no
  exceedance and/or concentration above regulatory threshold, repaired, temporary activity or
  allowable emissions resolved)"; Open is "Operator notified, issue still unresolved (pending,
  overdue, deferred, or plume persists)".
- **The notes** are CARB's set phrases, 24 different ones in the file. The 10 found at the
  project's landfills:

  | CARB's note (each starts "CARB notified operator.") | Groups given here |
  |---|---|
  | (nothing more) | no answer listed |
  | "Operator monitored and repaired." | repair |
  | "Operator monitored and repaired. Operator reported that they were aware of the exceedance prior to notification." | repair |
  | "Operator monitored and repairs were in progress. Operator reported that they were aware of the exceedance prior to notification." | repair |
  | "Operator reported that they were aware of the exceedance prior to notification and repairs were in progress, not monitored." | repair |
  | "Operator monitored and reported that no exceedance was found." | no exceedance |
  | "Operator inspected and no exceedance was found." | no exceedance |
  | "Operator monitored and reported that no exceedance was found but repairs were implemented in response to the notification." | no exceedance, repair |
  | "Operator reported suspected cause due to temporary activity on the date of the plume observation, not monitored." | temporary activity |
  | "Operator monitored and reported that no exceedance was found. Operator reported suspected cause due to temporary activity on the date of the plume observation." | no exceedance, temporary activity |

  The other 14 (mostly at oil and gas sites) are grouped in `src/methanewatch/ingest/calsmp.py`.
  The groups are the ones CARB's own definition of a resolved event names. The grouping of each
  phrase is this project's reading.
- **No date but the plume's.** The dictionary's second sheet lists, for CARB's own database, a
  notification time, a reply time, an inspection time and a mitigation time. **None of them is
  in the public file.** It has no date of the notice, of the operator's answer, or of a repair.
- **The rates are Carbon Mapper's.** CARB's programme page says Carbon Mapper is its data
  provider, and the dictionary says the rate, its uncertainty and the wind come from "the
  satellite data provider".
- **Terms.** CARB's "Privacy & Conditions of Use" page
  (`https://ww2.arb.ca.gov/privacy-conditions-use`) asks: "we ask you not to lift information from
  this site for placement on another website. If you do lift information, do not attribute that
  lifted information to CARB." It also says: "In order to use any information on this website
  not owned or created by the CARB, you must seek permission directly from the owning (or
  holding) sources." No page gives terms for the dashboard's file itself.

## Decision

1. **One hand-run pull, `mw ingest plume-notices`.**
   - It saves the workbook and the CSV it names, with a manifest that records the CSV's
     address. The workbook must name exactly one CSV, or the pull stops.
   - `--offline` rebuilds from the newest pull.
   - It writes `data/interim/calsmp/events.parquet`: every event in the file, placed against the
     registry outlines. The rate, its uncertainty, the wind, the plume name and the links are
     never read; the table's schema refuses any other column.
   - A new column, a new status or a note in words not seen before stops the read. A person
     then adds the new phrase to the list with its groups. Nothing is grouped by a guess.
2. **Matching is by place, with the project's own rule for plumes** (`attribution.py`): an
   event whose source lies inside a landfill's outline or within 500 m of it is the landfill's.
   One that lies as close to another landfill or a known neighbouring source, or whose sector is
   not waste, is ambiguous and never assigned. The registry has no neighbouring sources on file
   yet, so today an event can be ambiguous only by lying beside two landfills or by its sector.
   No crosswalk is needed: the file gives coordinates. The match is marked confirmed. CARB's
   facility name for each matched landfill is printed by the command, to read by eye.
3. **The landfill's page: five yearly counts**, written to
   `data/interim/site_metrics/carb-calsmp.parquet` as `reported` measures:
   - plume events CARB lists as notified at the landfill;
   - of these, those whose note says the operator reported a repair, done or under way;
   - those whose note says the operator found no exceedance (or a reading below the limit);
   - those whose note says the operator put the plume down to a temporary activity;
   - those whose note says only that CARB told the operator: no answer listed yet.

   A plume can be in more than one of the middle three. CARB's fourth group, allowable
   emissions, has no plume at any registry landfill and is not shown. The status (Open or
   Resolved) is kept in the interim table and the proposals, not on the page.
4. **A 0 is a true zero, and only in a whole year.**
   - A year counts once it ended at least 31 days before the pull: CARB publishes a plume 30
     days after it was seen. The first year is the year of the file's first plume. The
     programme began in 2025, so no earlier year has a row.
   - Only landfills with at least one event anywhere in the file get rows. A landfill CARB lists
     nothing for may never have been looked at, so it gets no row rather than a 0.
   - On this pull only 2025 is counted. 2026 joins from a pull made on or after 2027-01-31.
5. **How the page words it.** The section has its own text, not the general one for agency
   lists. It says the counts come from CARB's public dashboard, that what the operator reported
   is the operator's own statement to the state and not a finding by CARB or by this project,
   that a 0 does not mean there was no plume (the satellites look only at chosen areas, on some
   days, and see only large plumes), and that landfills are not compared. No rate, plume name or
   link to the provider's portal is shown; the section links to CARB's dashboard.
6. **Proposals: `mw repair propose` also writes `data/interim/calsmp/proposed_checks.csv`.**
   - It keeps 0030's columns, order and guard.
   - Each event at a registry landfill becomes a `carb-plume-notice` proposal, regulator
     `CARB`. Events at one landfill seen at most 14 days apart are one proposal, as in 0030 and
     0032: two plumes in one pass are one record for the test.
   - **The date is the day the satellite saw the plume.** The notice followed on a day the file
     does not give, so `date_confidence` is `week`, which widens the test's gap by seven days on
     each side. The description says so.
   - `source_url` is CARB's dashboard; `source_doc` names the emission event numbers. The
     dashboard's Data Table page lists them: its table sheet in the saved workbook has the
     Emission Event ID among its rows (checked 2026-12-04). No rate, plume name or provider link
     is in any column.
   - **The file has no date on which the operator reports a fix, so nothing is proposed as an
     `operator-repair`.** A note that says "repaired" dates nothing.
7. **Terms: not confirmed, so review copies only.**
   - `carb-calsmp` is in `config/data_terms.yaml` with `confirmed: false` and
     `display_publishable: false`. Its counts reach review copies only.
   - Why not display-only like Carbon Mapper: CARB asks that its information not be placed on
     another website, and that material it does not own be cleared with its owner. The events
     are Carbon Mapper's detections. Counts per landfill and year carry no Carbon Mapper value,
     but whether CARB and Carbon Mapper accept them on a page has not been asked. When in doubt,
     the stricter choice.
   - To ask: CARB (CalSMP@arb.ca.gov), whether counts made from the file may be shown with a
     link to the dashboard. The fixtures and tests use made-up rows only.
   - **A pasted proposal is not held back by these terms.** The checks page publishes every
     row of `checks.csv`, whatever its source, and a `carb-plume-notice` row carries a date, a
     landfill and CARB's event number. Until CARB confirms, or the owner decides otherwise,
     these proposals should not be entered in `checks.csv`. No code enforces this.

## What the first run gave (pull of 2026-12-05 UTC, CARB's file of 2026-11-30)

| | |
|---|---|
| Events in the file | 238 (184 at landfills, 54 at oil and gas sites), plumes seen 2025-05-08 to 2026-10-20 |
| At registry landfills | 77 events at 11 landfills (68 inside an outline, 9 within the buffer) |
| Ambiguous | 0; no event lies outside a buffer but within 5 km |
| By year | 32 seen in 2025, 45 in 2026 |
| What the notes say, of the 77 | repair 26; no exceedance 14; temporary activity 7; no answer listed 34 |
| CARB's status, of the 77 | Resolved 33, Open 44 |
| In the project's own Carbon Mapper plume table | all 77 have a plume at the same landfill on the same day (UTC) |
| Page rows | 55: 11 landfills, 5 counts, 2025 only |
| Proposals | 48 from the 77 events, at 11 landfills; 21 have a full year after them by today |

Among the pilots, Newby Island and Potrero Hills have events and proposals; Acme Fill, Sonoma
Central and Shoreline have none. Figures per landfill are not given here while CARB's terms are
unconfirmed.

How the number of proposals moves with the grouping: 51 with none, 49 at 7 days, 48 at 14, 45
at 21, 41 at 30.

## Options turned down

- **Matching by name with a crosswalk.** The file gives coordinates, and the project already
  has a rule for placing plumes. CARB's names for the 11 landfills were read against the
  registry's and all agree.
- **A row of zeros for every registry landfill.** It would read as "CARB looked and saw
  nothing" at landfills the satellites may never have scanned.
- **A count for 2026 so far.** Shown next to a whole year, a part year reads as a drop, as in
  0032. It joins when the year is whole and posted.
- **CARB's status as the page's columns.** The statuses are CARB's judgement of the issue and
  move from Open to Resolved over time; the kinds of answer say more about what the operator
  reported. The status stays in the proposals' evidence.
- **Display-only, like Carbon Mapper.** See point 7.

## Consequences

- No new dependency and no database migration.
- The pull is quick (about 6 MB). Rerun it monthly: CARB updates the file, and answers are added
  to open events, so counts can change between pulls. The newest pull stands.
- A notice follows a large plume. In the before/after test, the year before such a record holds
  a high reading by the way it was chosen, so a drop afterwards may partly be a return to the
  usual level. The person entering these records, and anyone reading the result, should keep
  that in mind.
- Still to check:
  - whether CARB allows counts made from the file to be shown (until then, review copies only);
  - whether CARB would publish the notice and reply dates its dictionary lists, which would
    date these records better;
  - the written terms of the dashboard file itself.
