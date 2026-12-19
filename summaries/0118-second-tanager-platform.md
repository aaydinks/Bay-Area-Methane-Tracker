# PR #118: Scenes from a second Tanager satellite are read as Tanager passes

**Status:** merged 2026-12-19 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/118)

## In one sentence

Carbon Mapper began listing scenes under a new platform code, `tan-2`, which stopped the
scheduled run; the owner chose to read them as Tanager passes, and the pass table builds again.

## Why it was needed

- **A new code stopped the build.** Since PR 110 the build stops on a platform code it does
  not know, so that passes are never dropped without a word. The download of December 18, 2026
  listed three scenes under `tan-2`.
- **The scheduled run of December 17 ended there.** No new review copy has been made since.
- **Someone had to decide what the code means.** The choices were Tanager under a new code, a
  separate instrument with its own detection limit, or scenes to leave out.

## What it adds

- **One line:** `tan-2` is read as the Tanager instrument. The scene records name the same
  instrument as every other Tanager scene.
- **The stop stays.** Any other unknown code still stops the build.
- **Decision record 0049,** with what the records say and what is not known.

## What we learned

- **The pass table grows a little.** Rebuilt from the saved downloads: 3,695 passes (was
  3,677), 2,244 usable (was 2,230), 137 with a detected plume (was 135).
- **The new passes are spread out.** 18 passes at 15 landfills, on two days in October 2026.
  Five of them are at the five studied landfills.
- **No pass was removed.**

## Still to do

- **Remake and name the two fits.** They were made before these passes existed, so the repeat
  check fails for them until new fits are made, checked and named.
- **Ask Carbon Mapper what `tan-2` is.** Whether the second platform's detection limit equals
  the first's is unverified. If it differs, it becomes its own instrument.
