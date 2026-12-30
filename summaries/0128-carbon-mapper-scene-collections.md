# PR #128: Carbon Mapper scenes the download was not reading

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/128)

## In one sentence

The Carbon Mapper download searched a fixed list of scene collections written in October, so
scenes that Carbon Mapper filed in newer collections never became passes; the download now asks
Carbon Mapper which collections exist each time it runs.

## Why it was needed

- **Carbon Mapper files its scenes by processing version.** Each version has its own collection,
  and new versions keep arriving. The download held a list of eight collections, checked by
  hand on October 27, 2026.
- **Three collections with scenes over the project's landfills were not on that list:** two new
  versions that started after the list was written, and one older collection of aircraft
  flights from spring 2024.
- **A pass that is not read is not just missing.** The project counts a plume only on a pass it
  knows about, so a plume found on one of these scenes was dropped as well.
- This was found while looking for more passes per landfill, by comparing Carbon Mapper's own
  lists with the project's pass table.

## What it adds

- **The list of methane scene collections is read from Carbon Mapper at each download,** and
  every one is searched. The downloads for CO2 plumes and for the older aircraft flights
  already worked this way.
- **Each download records which collections it searched.**
- A scene that sits in several collections still counts once.
- The local scene file built for the `datasets/` folder now holds scenes from every collection,
  not from one version only.

## What we learned

- A trial download on December 30, 2026 found 21 collections, against 8 on the old list, and
  84 scenes in the project's box that no earlier download holds: 78 aircraft scenes from April
  to June 2024 and 6 Tanager scenes from October 25 to November 25, 2026.
- A first count, before the pass table is rebuilt: about 30 new landfill-days with the landfill
  fully in view (13 by aircraft in April 2024, 17 by Tanager in November 2026), and plumes
  already assigned to a landfill on 12 of them.
- Most of the new scenes do not cover a landfill, so the gain is modest. It goes to landfills
  that are already well covered: Altamont, Vasco Road, Newby Island, Yolo County Central and
  the two Zanker sites.

## Still to do

- Run the download and rebuild the pass table, then give the exact count of new passes.
- The two named fits will no longer match the pass table. They need remaking and naming before
  any published figure changes.
- Add a check that reports plumes assigned to a landfill on a day with no pass. It would have
  shown this gap the day it opened.
