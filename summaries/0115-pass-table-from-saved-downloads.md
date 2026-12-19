# PR #115: The pass table can be made again from saved downloads, with no network

**Status:** merged 2026-12-18 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/115)

## In one sentence

A new command builds the pass table from the downloads already on disk while refusing every
network connection, and on the real downloads it gives back, byte for byte, the table in use.

## Why it was needed

- **The plan's first test of "done"** is that the published numbers can be made again from the
  saved downloads. PR 113 checked the second half of that path, from the pass table to a model
  run's figures. The first half, from the downloads to the pass table, was not checked.
- **It could not be checked.** The pass table lists every time a satellite or aircraft looked
  at a landfill. For two of its three sources (NASA EMIT and Sentinel-2), the only code that
  built their part downloaded a fresh scene list first. Sentinel-2's cloud figures went back
  to the catalogue for any pass not yet saved.
- **`make all` only worked on a machine that had already been online.** On a clean copy it
  had nothing to build from.

## What it adds

- **`mw rebuild`.** It builds the site table, each source's scene table, the Sentinel-2 cloud
  figures, the pass table and the detections from the saved downloads. It is the building half
  of the regular refresh, which now uses the same steps after its downloads.
- **A guard that forbids the network.** While the rebuild runs, any attempt to look up an
  address, open a connection or read a remote image fails, and the error names the step that
  tried. Nothing falls back to an older table or a default figure.
- **A check of every download read** against the fingerprint recorded when it was saved.
- **A plain "missing".** If a source's downloads are not on disk, the command says which and
  how to fetch them, does not write a pass table, and exits with code 2.
- **A cut-off date.** `--through` reads only downloads started by a given time, which gives
  the table as it stood then.
- **One more thing saved.** When the catalogue has no cloud-classified scene for a Sentinel-2
  pass, that answer is now kept with the download, so the pass can be rebuilt later.
- **`make all` now runs the rebuild, then the repeat check of PR 113.**
- **Decision record 0046,** which also says what this does not cover.

## What we learned

- **The table in use can be made again exactly.** From the downloads up to 17 December, with
  no interim tables to start from, the rebuild gave 3,677 passes (2,230 usable) and 135
  detections: the same two files, byte for byte, as the ones in use. Nine of the ten other
  tables built on the way are equal in every row and column.
- **The tenth differs only in bookkeeping.** The table of Sentinel-2 cloud figures gives every
  one of its 2,049 passes the same figure from the same saved window. Two columns that the
  pass table does not read differ: one records how the window was come by ("downloaded" for
  one pass in the table in use, "saved" in the rebuilt one), the other holds a file path that
  starts with each copy's own folder.
- **Both named model runs then repeat exactly** on the rebuilt tables: the official fit (5
  landfills, 95 usable passes) and the screening fit (52 landfills, 909 usable passes).
- **Every saved file is intact:** all 384 scene-list files and the 2,049 saved Sentinel-2
  cloud windows match their fingerprints.
- **The newest Carbon Mapper download stops the build.** It lists three scenes under a
  platform code the build does not know, `tan-2`. An unknown code is meant to stop the build
  (PR 110), and the scheduled refresh of 17 December stopped at the same place. So `make all`
  without a cut-off date stops there too, and says so.
- **It is quick:** about 12 seconds for the rebuild.

## Still to do

- **Decide how to read `tan-2`.** It may be Tanager under a new code, a second instrument
  with its own detection limit, or something to leave out. That is the owner's call. Reading
  it adds passes, so the two named model runs would then need to be fitted again.
- **Other tables.** The context figures from EPA, CalRecycle, CARB and the rest are not
  rebuilt and compared by this command, nor is a published copy rebuilt from the model runs.
- **The downloads are not in the repository** (Carbon Mapper's terms), so a clean copy still
  needs them and the named model runs copied in.
- **Another computer,** as in PR 113.
