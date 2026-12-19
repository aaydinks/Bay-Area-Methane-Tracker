# 0049: Scenes from Carbon Mapper's second Tanager platform count as Tanager passes

- **Status:** accepted
- **Date:** 2026-12-18

## Context

Carbon Mapper's scene list gives each scene a platform code. The pass table turns that code
into an instrument, and an unknown code stops the build, so that passes are never dropped
without a word (PR 110).

The download of 2026-12-18 listed three scenes under a code the build did not know, `tan-2`:

- **What the records say.** Platform `tan-2`, instrument `tan` (the same instrument code as
  every other Tanager scene), 30 m pixels, and the same processing version as the other new
  scenes. They carry Carbon Mapper's own detection figures like the other Tanager scenes.
- **What it stopped.** The scheduled run of 2026-12-17 ended at the Carbon Mapper step, and
  `make all` ran only with a cut-off date (decision 0046).
- **What is not known.** Carbon Mapper has not been asked what `tan-2` stands for. The reading
  here, a second satellite carrying the same instrument, rests on the records alone. Whether
  its detection limit equals the first satellite's is unverified: check.

Three readings were possible: Tanager under a new code, a separate instrument with its own
detection limit, or scenes to leave out.

## Decision

1. **`tan-2` maps to the Tanager instrument.** The owner chose this on 2026-12-18. Its
   passes join the other Tanager passes and use the same assumed detection limit, which is
   itself unconfirmed (decision 0047).
2. **Unknown codes still stop the build.** Only this one code is added.
3. **The named fits are remade.** A fit stores the passes it was made from, and the repeat
   check (decision 0045) fails once the pass table holds passes the fit never saw. New fits
   are made from the new table, checked, and named in a separate change.

## What it changes

Rebuilt from the saved downloads on 2026-12-19, with no cut-off:

| | Before | After |
|---|---|---|
| Passes | 3,677 | 3,695 |
| Usable passes | 2,230 | 2,244 |
| Passes with a detected plume | 135 | 137 |

- **18 new passes, 14 usable, at 15 landfills,** all on two days in October 2026. Five of the
  passes (4 usable) are at the five studied landfills.
- **Two new detections,** one at a studied landfill and one at a screened landfill.
- **No pass was removed.**

## What this does not settle

- **The detection limit of the second platform.** If Carbon Mapper says it differs, `tan-2`
  becomes its own instrument with its own curve and the fits are remade again.
- **Which detection limits to use at all.** That stays the owner's choice (decision 0047).
