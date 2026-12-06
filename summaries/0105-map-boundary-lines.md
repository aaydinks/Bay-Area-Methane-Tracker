# PR #105: County and air district lines for the map

**Status:** merged 2026-12-05 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/105)

## In one sentence

A new command loads county lines, and later the air district line, into the database the map
reads, but only for the region the public site may show and only from sources whose terms are
confirmed.

## Why it was needed

The map has had a switch for "County and air district lines" since November, but no lines were
ever loaded, so it drew nothing. The outlines were already in the repository. The database table
they go into is read in full by the public site: it has no way to keep a line on the review copy
only. So the loader itself has to decide what may be shown.

## What it adds

- `mw publish boundaries` lists the lines it would load, with their size, and writes nothing.
  With `--apply` it replaces all the lines in one step. Running it twice gives the same result,
  and it touches nothing else in the database.
- It takes only the regions the public site may show (today the Bay Area) and only sources whose
  terms are confirmed. Today that means the nine Bay Area county lines from the US Census Bureau,
  86 KB for the map to download.
- The Bay Area air district line (California Air Resources Board, drawn as of March 2004) waits.
  The layer's own description lists no limits on use, but CARB's website asks people not to copy
  its information onto other sites, and does not say whether that covers this map service. It
  goes on the map once CARB confirms.
- The district outline is very detailed. It is simplified for the map only, so it moves at most
  92 m and keeps about a third of its points. The full-detail file the project uses to place landfills in
  districts is unchanged.
- The map's switch and key name only the lines actually loaded ("County lines" today). A note
  says the lines are for reference only and names their sources. Once district lines are loaded,
  it gives their date, March 2004, and says to check them against the current district.

## What we learned

The Census Bureau states its files have no copyright and may be reproduced freely, with credit.
Simplifying the district line the same way as the counties (100 m) would have moved it by up to
332 m, too far when one screened landfill is 0.4 km from it. Half that setting keeps it under
100 m.

## Still to do

- Run `mw publish boundaries --apply` against the website's database, then rebuild the site.
- Ask CARB whether its district outline may be shown. If yes, mark it confirmed in
  `config/data_terms.yaml` and run the command again.
- North Valley lines wait until the public site covers the North Valley.
