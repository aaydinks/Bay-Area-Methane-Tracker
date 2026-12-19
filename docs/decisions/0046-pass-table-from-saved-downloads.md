# 0046: The pass table is rebuilt from saved downloads with the network forbidden

- **Status:** accepted
- **Date:** 2026-12-18

## Context

The plan's definition of done starts with: `make all` reproduces every published number from
cached raw data on a clean checkout. Decision record 0045 covered the second half of that
path, from the pass table to a fit's figures. It left the first half open: nothing rebuilt the
pass table from the saved downloads without going back to the sources.

What stood in the way, source by source:

| Source | What a pass is built from | Could it be rebuilt from disk? |
|---|---|---|
| NASA EMIT | scene lists under `data/raw/emit` | No. The only code that built its table downloaded a new scene list first. |
| Sentinel-2 scenes | scene searches under `data/raw/sentinel2` | No, for the same reason. |
| Sentinel-2 clear share | Sen2Cor windows under `data/raw/s2scl` and `data/raw/s2windows` | Partly. Saved windows were reused, but any pass without one was asked of the catalogue again. A pass the catalogue had no Sen2Cor scene for was never saved, so it was asked again on every run. |
| Carbon Mapper (aircraft, Tanager) | pulls under `data/raw/carbonmapper` | Yes. A build-from-disk step already existed as the fall-back for a failed download. |
| Site table | `data/registry` | Yes. |

`make all` itself ran `mw sites build` and `mw coverage build`. The second reads the interim
scene tables, which on a clean checkout do not exist, so it could only pass on a machine that
had already been refreshed from the network.

## Decision

1. **One command, `mw rebuild`,** builds the site table, each source's scene table, Sen2Cor's
   clear shares, the pass table, the detections and the site traits, from `data/registry` and
   the finished downloads under `data/raw`. It is the build half of `mw refresh` with the
   download half removed. `mw refresh` now calls the same build steps after its downloads, so
   the two cannot drift apart.
2. **The network is forbidden while it runs, not merely unused.** Every step runs under a
   guard. An address lookup, a connection, or a remote raster path raises an error that names
   the step. Nothing falls back to an earlier table or a default figure.
3. **A source that cannot be rebuilt stops the pass table.** If a source's downloads are not
   on disk, the step says which and names the command that fetches them, the pass table is
   not written, and the command exits 2. A step that fails for another reason, or that tries
   to connect, exits 1. Every source is tried either way, so one run lists every problem.
4. **Every download read is checked against its manifest first.** A file that is missing, not
   listed, or whose hash differs stops the step.
5. **Only finished downloads are read**: a folder with no manifest is ignored, for every
   source. (EMIT and Sentinel-2 used to read any folder that held the expected file.)
6. **Sentinel-2 passes take their saved window or stop.** With no network:
   - a pass with a saved window takes it, by the same rules as before (newest first, and only
     a window cut around the landfill's present centre);
   - a pass the catalogue had no Sen2Cor scene for keeps the tile figure, marked as such, as
     it did when the table was first built. For that to be knowable from disk, the answer is
     now saved: the first time a pass gets it, the download lists it in `no_l2a.json`;
   - any other pass with no usable saved window stops the step, which counts them.
7. **`--through` rebuilds the table as it stood at an earlier time.** Only downloads started
   at or before that time are read. Saved Sen2Cor windows are filed by landfill and scene,
   not by time, so they are used whenever they exist.
8. **Nothing is written under `data/raw`.** Each run writes a manifest to
   `data/interim/rebuild/`.
9. **`make all` runs `mw rebuild` and then `mw validate reproduce`.** `make all
   THROUGH=2026-12-17` passes the cut-off on.

## What was found on the real downloads

Run on 2026-12-18 in a checkout with no interim tables, against the 121 scene-list downloads
on disk (62 EMIT, 29 Sentinel-2, 30 Carbon Mapper) and the 2,049 saved Sen2Cor windows the
passes use:

- **Every file matched its manifest**: all 384 scene-list files and the 2,049 windows read.
- **With every download: the Carbon Mapper step fails, by design.** The newest download
  (started 2026-12-18 01:43 UTC) lists three scenes under a platform code the build does not
  know, `tan-2`. An unknown code stops the build so that passes are never dropped without a
  word (PR 110). The scheduled refresh of 2026-12-17 stopped at the same place, so the pass
  table in use was built from the downloads before that one.
- **With `--through 2026-12-17`: the rebuilt tables equal the ones in use.** The pass table
  (3,677 passes, 2,230 usable) and the detections (135) are the same files byte for byte. The
  three scene tables, Carbon Mapper's plumes, the attributed and the unmatched plumes, the
  EMIT plume outlines, the site table and the site traits are equal in every row and column.
- **The table of Sen2Cor shares differs only in its two bookkeeping columns.** All 2,049
  passes take the same saved window and get the same share. The column that says how the
  window was come by reads "read from the catalogue" for one pass in the table in use (the
  refresh that built it had just downloaded that window) and "saved" in the rebuilt one. The
  column with the window's file path carries each checkout's own folder; past that folder
  the paths are the same. Neither column is read by the pass table.
- **For the two named fits** (aircraft, EMIT and Tanager passes): the official fit's five
  landfills have 188 passes, 95 usable, and the screening fit's 52 landfills 1,628 passes, 909
  usable, identical in the rebuilt table and the one in use. The repeat check then passed for
  both fits on the rebuilt tables.
- **No pass needed a recorded "no Sen2Cor scene" answer**: all 2,049 Sentinel-2 passes have a
  saved window.

## What this does not cover

- **The `tan-2` scenes.** Whether they are Tanager passes under a new code, a second
  instrument with its own detection limit, or something to leave out is the owner's call.
  Until it is made, `make all` without `THROUGH` stops at the Carbon Mapper step.
- **Tables outside the pass table.** The context measures (EPA, CalRecycle, CARB and the
  others) each have their own build-from-disk step, but `mw rebuild` does not run them and
  they are not compared here.
- **Fit to published copy**, and **another computer**: as in 0045.
- **The downloads themselves.** They are not in the repository (Carbon Mapper's terms), so a
  clean checkout still needs `data/raw` and the named fits under `data/processed` (`runs` and
  `site_estimates`).
- **Code and registry as they were.** `--through` selects downloads by time. The code, the
  settings and the landfill outlines are those of the checkout.
- **Native network code other than GDAL's raster reader.** The guard covers Python sockets and
  `rasterio.open`. A library that opened connections through its own compiled code by another
  door would not be caught; none of the rebuild's steps uses one.

## Consequences

- **A refresh that half-fails can be told apart from the table it left.** The rebuild either
  gives the table for a stated set of downloads or says why not.
- **A new platform code, a changed file or a missing download stops `make all`** before the
  repeat check. A pass table already on disk is left as it was, and the run's manifest says
  it was not rebuilt.
- **A Sen2Cor window left behind by an interrupted download has no manifest.** A refresh
  reuses it; the rebuild refuses it and names the file.
- **A download with only a `no_l2a.json` is now possible**: a refresh that reads no new window
  but gets a first "no Sen2Cor scene" answer writes one.
- **The rebuild takes about 12 seconds** on today's downloads; the two refits after it about
  half a minute each.
