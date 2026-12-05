# PR #102: EPA's Air Quality Index for each landfill's county, as context

**Status:** merged 2026-12-04 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/102)

## In one sentence

Each landfill's page can now show EPA's yearly Air Quality Index figures for the whole county the
landfill sits in, as context about the area, without EPA's named bands and without saying what
any level means for people.

## Why it was needed

The project owner asked for "AQI data". The Air Quality Index is EPA's daily number for the air
of an area, from 0 upward, where a higher number means more pollution in the air that day. EPA
publishes a yearly summary for every county. It was the last source in the December build order.

## What it adds

- **A new pull** that downloads EPA's county file for 2021 to 2025, the same years as the air
  monitor figures, and keeps California's rows.
- **Eleven figures per landfill,** under the section about the area around the landfill: the
  county, the year of its figures, the days with an index value, the median, 90th percentile and
  highest daily index, and how many days each pollutant (ozone, fine particles, nitrogen dioxide,
  coarser particles, carbon monoxide) set the index.
- **Each county at its own newest year.** EPA's files have no recent row for some counties, so
  the year is shown as a figure of its own and can differ between counties.
- **No band names and no health wording.** EPA's file also counts days in six bands that EPA
  names with words about people's health. Those counts are never read, and a test checks that
  no published text for this source carries such words.
- **A county with no row** shows its name and "not listed", with a sentence saying EPA's file has
  no row for it. A missing year is never shown as zero.
- **A decision record (0037).**

## What we learned

- **Every one of the 52 landfills has figures.** In the Bay Area, 21 show 2024, 9 show 2025 and
  3 show 2021. All 19 North Valley landfills show 2025.
- **Most Bay Area counties have no 2025 row.** Alameda, Contra Costa, San Francisco, San Mateo
  and Santa Clara stop at 2024. Napa County has no row after 2021, not none at all as first
  thought.
- **Some figures rest on one pollutant.** Sonoma County's 2025 index was set by coarser particles
  on every day, Solano's by ozone, and Marin's 2025 row covers only 95 days. A county that
  measured fewer pollutants can show a lower index for that reason alone, and the page says so.
- **For the Bay Area this source is weak.** Beside the nearest air monitors, which name the
  monitor and its distance, the county index adds little. It is kept because it was asked for,
  and the day counts beside it show what each figure rests on.

## Still to do

- **Nothing public changes yet.** The figures appear once a new copy is built and made public.
- **The pull is run by hand** after EPA's June and December refreshes.
- **A different rule for the year** is open to the owner: for example, use a county's newest
  year in which both ozone and fine particles set the index on at least one day. It would move
  Marin, Solano and Sonoma to 2024.
- **Why the Bay Area's recent rows are missing or thin** is not known; EPA's files do not say.
