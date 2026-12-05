# 0037: EPA's Air Quality Index for each landfill's county is shown as context, with no band names

- **Status:** accepted
- **Date:** 2026-12-04

## Context

The project owner asked for "AQI data". The project already shows context about a landfill's
surroundings under ADR 0020: the state's CalEnviroScreen scores (0026) and the nearest air
monitors (0027). The Air Quality Index is EPA's daily number for the air of an area. It was the
last source in the December build order (`docs/PLAN.md` section 17.1).

What was checked live on 2026-12-04:

- **The file.** EPA's AirData page of pre-generated files, the same page as ADR 0027, lists
  `annual_aqi_by_county_<year>.zip`, one row per county and year for the whole country (985 rows
  for 2025). No account is needed. The page dated every county file 2026-06-25, and each
  county file from 2016 to 2026 was served with the same last-modified time (2026-07-13). A 2026 file is listed too; EPA says a year's figures
  are preliminary until May 1 of the following year, so it is not read.
- **Its columns**, matched by name to EPA's description of its AirData index report (the
  report's headers differ slightly from the file's: "AQI Max" is `Max AQI`, "# Days O3" is
  `Days Ozone`). EPA's description of the download files (`FileFormats.html`) has no section
  for these files.

  | Column | EPA's description |
  |---|---|
  | `State`, `County`, `Year` | The county by name (no FIPS code) and the year |
  | `Days with AQI` | Days in the year with an index value: days on which measurements from any monitoring site in the county were reported to EPA |
  | `Good Days` and five more `... Days` columns | Days in each of EPA's six named bands of the index. **Not read** (see below) |
  | `Max AQI` | The highest daily index value in the year |
  | `90th Percentile AQI` | 90% of daily values were at or below it |
  | `Median AQI` | Half of daily values were at or below it |
  | `Days CO`, `Days NO2`, `Days Ozone`, `Days PM2.5`, `Days PM10` | Each day the index is the highest of the values worked out for each pollutant measured; these count the days each pollutant was that one. EPA says a blank means the pollutant was not measured, but the files hold no blank: a pollutant that never set the index reads 0 either way. EPA took SO2 out of this report on 2021-12-08, so there is no SO2 column |

- **EPA's own caution:** the index takes in all available pollutant measurements, but many
  areas have monitors for some pollutants and not others.
- **Which counties have rows** in the five years the monitor step reads (2021 to 2025):

  | County | Years with a row | Year shown |
  |---|---|---|
  | Marin, Solano, Sonoma | 2021 to 2025 | 2025 |
  | Merced, Sacramento, San Joaquin, Stanislaus, Yolo | 2021 to 2025 | 2025 |
  | Alameda, Contra Costa, San Francisco, San Mateo, Santa Clara | 2021 to 2024 | 2024 |
  | Napa | 2021 only (140 days with a value) | 2021 |

  Napa has rows from 2016 to 2021 and none after. The finding of 2026-12-01 that Napa is
  missing "in every year looked at" holds for 2022 to 2025 only.
- **Some newest rows rest on fewer pollutants.** Sonoma County's 2025 row is set by PM10 on all
  365 days, with no ozone or fine-particle day; Solano's 2025 row by ozone on 355 of 356 days;
  Marin's 2025 row has 95 days, all fine particles. The five Bay Area counties shown at 2024
  list 12 to 48 days set by ozone that year, against 90 to 295 in each of 2021 to 2023. The
  files do not say why. A
  county that measured fewer pollutants can show a lower index for that reason alone.
- **Terms:** the same as ADR 0027. EPA's website terms, read again 2026-12-04: its documents
  "may be freely distributed and used for non-commercial, scientific and educational purposes".
- **The by-metro-area file** (`annual_aqi_by_cbsa_<year>.zip`) was not used: it pools counties,
  which hides that most Bay Area counties have no 2025 row. **AirNow**, EPA's live index
  service, needs a signed form and serves preliminary data.

## Options considered

1. **Leave the index out.** The owner asked for it.
2. **Publish EPA's row as it stands**, band counts included. Rejected: EPA names its bands with
   words about what a level means for people. Publishing them would put health wording on a
   landfill's page, which this project never does (ADR 0020, `config/wording.json`).
3. **One year for every county.** Rejected for the reason of ADR 0027: 2025 would drop five
   Bay Area counties, and 2021 would throw away four years elsewhere.
4. **Each county at its newest year with a row, without the bands** (chosen).
5. **Each county at its newest year in which both ozone and fine particles set the index on
   at least one day.** It would move Marin, Solano and Sonoma to 2024 and leave the rest as
   they are. Not chosen: it is a rule EPA does not use. The owner may prefer it; it is a small
   change to one function.

## Decision

1. **One hand-run pull, `mw ingest aqi`,** for the same years as `mw ingest aqs`: the newest
   year EPA holds in full and the four before it (2021 to 2025 today). Each file's layout is
   checked before anything is written to `data/raw/epa-aqi/`; a missing column, another year, a
   figure that is not a whole number or a county listed twice stops the pull. `--offline`
   rebuilds from the files on disk.
2. **Only California's rows, and only the columns named above, are read.** The six band
   columns are never read into any table, so nothing downstream can show them.
3. **The county comes from the registry** (`sites.csv`), matched to EPA's county name without
   regard to case or spacing, with its FIPS code from `config/project.yaml`. Nothing is
   geocoded and the outline plays no part, so the rows are never marked unchecked for a
   provisional outline.
4. **Each county is shown at its own newest year with a row,** and the year is a measure of its
   own. A county with no row in any year read shows its name and "not listed" for every other
   measure, with a sentence saying EPA's file has no row for it. A missing year is never a zero.
5. **Eleven measures per landfill,** as EPA's row gives them: the county, the year, days with an
   index value, the median, 90th percentile and highest daily index, and the days each of
   ozone, fine particles, nitrogen dioxide, coarser particles and carbon monoxide set the
   index. Zeros are written as EPA gives them, with a caveat that a zero can also mean the
   pollutant was not measured.
6. **Wording.** The index is described as EPA's daily number from 0 upward, where a higher
   number means more pollution in the air that day. No page says what any level means for
   people, names a band, or quotes a band's limits. The county caveat says the figures describe
   the whole county's air from every source and are not a figure for the landfill. The median
   caveat says a county that measured fewer pollutants can show a lower number for that reason
   alone. A test checks every published text for this source against EPA's band words and
   words such as safe, healthy or clean.
7. **Shown as context, under 0020,** in the section "The area around this landfill", under the
   fixed sentence that its figures are not attributed to the landfill. Nothing is ranked,
   coloured, drawn as a trend, joined to methane figures or compared between landfills.
8. **The source is open.** It is entered as confirmed, so a public copy shows the figures for
   the landfills the public site may show.

## What the first pull holds

Pull `epa-aqi-20261205T021921Z`: 256 California rows over five years, 61 of them for the
project's 14 counties. Every one of the 52 landfills has figures; none reads "not listed".

| | Landfills |
|---|---|
| Bay Area, figures from 2025 | 9 (Marin, Solano and Sonoma counties) |
| Bay Area, figures from 2024 | 21 |
| Bay Area, figures from 2021 | 3 (Napa County) |
| North Valley, figures from 2025 | 19 |

Of the five studied landfills, Newby Island, Shoreline and Acme Fill show 2024; Sonoma Central
and Potrero Hills show 2025, from the two rows that rest on one pollutant.

## Consequences

- No new dependency and no database migration: the measures table and the catalogue of 0019
  take context rows already.
- The pull is not part of the twice-weekly run. EPA refreshes the files in June and December;
  rerun it after each. A registry change needs only `--offline`.
- The website's list of sources gains this source and its credit line as soon as a copy is
  loaded.
- **The figures are weak for the Bay Area.** Most Bay Area landfills show 2024, three show 2021,
  and the two studied landfills with 2025 figures show rows set by a single pollutant. Beside
  the nearest-monitor figures of 0027, which name the monitor and its distance, the county
  index adds little. It is kept because the owner asked for it and because, with the day counts
  beside it, a reader can see what each figure rests on.
- Still to check: why most Bay Area counties have no 2025 row and few ozone days in 2024. The
  files do not say.
