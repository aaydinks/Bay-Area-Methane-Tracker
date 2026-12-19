# PR #126: Add the North Valley county lines to the map

**Status:** merged 2026-12-19 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/126)

## In one sentence

The map's county lines now cover all fourteen counties of the two regions, not only the nine in
the Bay Area.

## Why it was needed

The public map shows every landfill in both regions since PR 125, but its county lines stopped at
the edge of the Bay Area. The file of county outlines held nine counties, and the step that loads
lines for the map refuses to load part of a region.

## What it adds

- Five more county outlines: Merced, Sacramento, San Joaquin, Stanislaus and Yolo. They come from
  the same US Census Bureau file as the first nine (2025 cartographic boundaries), simplified the
  same way, with all fourteen simplified together so that neighbouring counties still share one
  edge.
- No new download was needed. The saved Census file is the one the first nine were built from,
  checked by its sha256 hash.
- Tests that the fourteen outlines do not overlap, that the loader takes both regions, and that
  a county missing from the file still stops the load.

## What we learned

- Eight of the nine Bay Area outlines came out exactly as before. Alameda's changed by at most
  75 m, along the edge it shares with San Joaquin County.
- Each simplified outline is within 115 m of the Census Bureau's full outline, as before.
- The fourteen lines come to 145 KB in the map's file (the nine were 86 KB).

## Still to do

- Load the lines into the database and rebuild the site; until then the map shows the nine.
- The air district lines stay off the map until CARB's terms are confirmed.
