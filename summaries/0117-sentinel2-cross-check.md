# PR #117: Does Sentinel-2 see the plumes Carbon Mapper sees?

**Status:** merged 2026-12-18 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/117)

## In one sentence

The project's second gate now runs: it checked every Carbon Mapper plume at a landfill
against the free Sentinel-2 images, found none that Sentinel-2 reproduces, and then showed the
method does work on a much larger published plume elsewhere.

## Why it was needed

- **Gate 2 was the one gate with nothing built.** It asks the Sentinel-2 method to reproduce
  one plume that Carbon Mapper also shows, with a rate in the same range.
- **The method had only ever run on made-up images.** It also stopped half way: it measured
  how much a plume dims one band of light, but nothing turned that into an amount of methane.
- **The plan expected this might fail locally.** Sentinel-2 only sees very large plumes. The
  plan's fallback is to reproduce a published plume instead, and to record that no local match
  exists.

## What it adds

- **`mw validate gate2`.** For each Carbon Mapper plume at a landfill it asks five questions
  and counts how many plumes are left after each:
  1. Is there a Sentinel-2 image within a day?
  2. Is it clear over the landfill?
  3. Is the plume at least 2 tonnes an hour, the plan's figure for what Sentinel-2 can see?
  4. Does the plume stand out in the image?
  5. Does Sentinel-2's own rate agree with Carbon Mapper's?
- **A fair test of "stands out".** The ground at a landfill changes between images, and that
  can look like a plume. So each plume is compared with control images where no plume is
  expected, and counts only if it beats them.
- **Signal to methane, from one published figure.** The method's paper gives no table, only
  one worked figure for each of the two older satellites. The project draws a straight line
  through it and marks every resulting rate provisional. The newest satellite, Sentinel-2C,
  has no published figure, so its images get no rate.
- **The fallback.** The plume from the method's own paper: an oil field in Algeria on
  20 November 2019, published at 8.5 ± 5.7 tonnes an hour.
- **A report with overall counts only,** and decision record 0048.

## What we learned

- **No local plume was reproduced.**
  - 648 Carbon Mapper plumes at 16 landfills were checked.
  - 339 had a Sentinel-2 image within a day, and 312 could be tested.
  - 14 were at least 2 tonnes an hour with a clear image. None came back with a rate that
    agrees.
- **This is a finding, not a fault.** It fits what the plan expected: landfill plumes here are
  too small for Sentinel-2. The detection limit already in the settings predicted the same:
  about none of them.
- **The simple plume finder is no use alone at a landfill.** It fired on 277 of 312 images
  with a plume and on 827 of 932 control images. Two plumes did beat their controls, but
  Sentinel-2's rate for them was at least 30 times Carbon Mapper's, which is what a change in
  the ground looks like.
- **The method works on a large plume.** It found the Algerian plume clearly, about 16 times
  stronger than anything in the control images, and put it at 10.1 tonnes an hour (90% range
  6.8 to 20.8), which overlaps the published figure.
- **Sentinel-2 stays a check on very large events,** as the plan said. It never supports a
  statement about a landfill without a Carbon Mapper or EMIT plume.

## Still to do

- **Ask the paper's authors for their conversion table or code.** It is offered on request,
  and only the owner can ask. It would replace the straight line and remove "provisional".
- **A figure for Sentinel-2C,** which none of the published work gives yet.
- **Confirm the settings** this check relies on: the two published figures, the wind
  calibration and the 2 tonnes an hour limit are all still marked unconfirmed.
- **One image could not be read** from the public copy, so one plume was left untested.
- **Run it again as new plumes arrive.** A plume large enough for Sentinel-2 may yet appear.
