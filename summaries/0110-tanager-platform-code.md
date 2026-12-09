# PR #110: Tanager passes that went missing after Carbon Mapper renamed a code

**Status:** merged 2026-12-08 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/110)

## In one sentence

The scheduled run of December 7 silently lost 41 Tanager-1 satellite passes because Carbon
Mapper had renamed a code in its records; the passes are read again, and an unknown code now
stops the run instead of dropping data.

## Why it was needed

- **Carbon Mapper changed its scene records on December 2, 2026.** In 68 Tanager-1 scenes the
  platform code went from `tan` to `tan-1`. Nothing else about the scenes changed.
- **The pipeline knew only `tan`.** A scene with a code it did not know was left out without a
  message. Every Tanager-1 pass from June 28 to the end of September 2026 dropped out of the
  pass table: 41 passes at 23 landfills, 12 of them with a detected plume.
- **Nothing public was affected.** The scheduled run noticed that the official fit no longer
  matched the pass table, kept its copy as a draft and left the review site alone. The public
  site was built before the change.

## What it adds

- **Both codes are read as Tanager-1.**
- **An unknown platform code now stops the build** and names the code. Dropping scenes quietly
  removes real passes and moves every estimate that used them.

## What we learned

- With the fix, the December 7 download gives the same 70 Tanager-1 scenes as the November 30
  download.
- Earlier Tanager-1 passes had survived only because older copies of those scenes, in Carbon
  Mapper's earlier collections, still carried the old code.
- The same records now carry Carbon Mapper's own detection-limit figures per scene. They are
  not used here; they are worth reading when the detection limits are confirmed.

## Still to do

- Rebuild the pass table from the saved December 7 download (no new download is needed) and
  let the next scheduled run confirm it.
- Compare Carbon Mapper's per-scene detection limits with the project's assumed Tanager-1
  limit.
