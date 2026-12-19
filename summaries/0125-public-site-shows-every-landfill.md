# PR #125: Show every landfill on the public site

**Status:** merged 2026-12-19 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/125)

## In one sentence

The public website may now show all 52 landfills in the Bay Area and the North Valley, not only
the five studied in depth.

## Why it was needed

Since November the public site has shown five landfills, while the review copy showed 52. The
other 47 were waiting for a review window with operators and air districts. The owner decided on
December 19, 2026 to show them all now. The review copy has been open to anyone with its link
since December 3, so the wider map was already readable.

## What it adds

- The list of what the public site may show now names both regions (Bay Area, North Valley) and
  both groups of landfills (the five studied in depth, and the 47 screened with the same public
  data).
- A decision record (0055) saying who decided, when, and what stays the same.
- Nothing about the safeguards changes. Every row is still marked as public or not, the database
  still enforces the mark, and the site's own check still reads the list again before a build
  goes out. Sources whose terms are not confirmed stay on the review copy.

## What we learned

- The figures for the 47 screened landfills come from the screening fit, which is marked
  provisional. 15 of the 52 landfills have an estimate; the other 37 read "insufficient data".
- The map's county lines cover the nine Bay Area counties only. The outline file has no North
  Valley county yet.

## Still to do

- Build a new copy with the wider list and make it public; a copy built earlier keeps the old
  marks.
- Add the five North Valley county outlines so the map can draw them.
- The review window with operators and air districts has not happened. Comments go out as an
  update when they come.
