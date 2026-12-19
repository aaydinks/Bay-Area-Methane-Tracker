# PR #116: The assumed detection limits beside Carbon Mapper's own

**Status:** merged 2026-12-18 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/116)

## In one sentence

Carbon Mapper now publishes, for each of its scenes, how large a plume must be to be seen; set
beside the limits this project assumed, its figures are 1.5 to 4 times higher, and using them
would raise the published estimates by less than a factor of two without changing anything
official.

## Why it was needed

- **Every published figure is stamped provisional** mainly because of one assumption: how small
  a plume each instrument can see. The project took those limits from published studies of
  other places. None was measured on the scenes used here.
- **Carbon Mapper started publishing its own figure** with each scene: the emission rates
  detected 10%, 50% and 90% of the time in that scene.
- **Nobody had compared the two,** so nobody knew whether the assumption was off by a little or
  by a lot, or what that would do to the estimates.

## What it adds

- **`mw validate detection-limits`.** From the saved downloads, with no network, it:
  - matches Carbon Mapper's figure to each usable pass over a landfill;
  - reports, per instrument, the assumed limit beside the spread of Carbon Mapper's;
  - fits each of the two model runs behind the website again under Carbon Mapper's figures,
    three ways, and reports how far the estimates and their order move.
- **Two reports,** one per model run, listed on the website's methods page as "report only".
  They hold figures per instrument and overall results. Carbon Mapper's value for any one
  scene stays out of the repository.
- **Decision record 0047,** which says what Carbon Mapper's figure means, how far the
  comparison can be trusted, and which choices are left to the owner.
- **Nothing official changes.** The assumed limits stay in use and stay unconfirmed.

## What we learned

- **Carbon Mapper rates its scenes as less sensitive than assumed.** The rate detected half
  the time, assumed against Carbon Mapper's median:
  - aircraft: 28.6 against 42.7 kg/h (1.49 times), on 40 of 135 usable passes;
  - EMIT: 603 against 1,256 kg/h (2.08 times), on 411 of 583;
  - Tanager: 114 against 464 kg/h (4.07 times), on all 191.
- **Tanager depends on how the image was taken:** 222 kg/h in its most sensitive mode, 724 in
  its standard mode.
- **The two figures are the same kind of thing,** a point on a detection curve in kg/h, but not
  made the same way. The assumed limit is one value per instrument at about 3 m/s wind. Carbon
  Mapper's is worked out for each scene from that scene's noise and a wind speed.
- **Under Carbon Mapper's figures every estimate goes up.** A less sensitive instrument misses
  more, so the same detections imply more emitting.
  - Landfills with a published estimate: up by a factor of 1.01 to 1.88.
  - Their order: unchanged in the five-landfill run; a few neighbours swap in the 52-landfill
    run.
  - No landfill gains or loses an estimate.
- **Two of the three refits of the 52-landfill run failed their sampler checks** and are not
  counted, as happened when its limits were doubled in an earlier check.

## Still to do

- **The owner's choice:** keep the assumed limits, adopt Carbon Mapper's with a citation, or
  change the model to use a limit per pass. Until then the figures stay provisional.
- **Ask Carbon Mapper** where its wind speed comes from, which measurements its curve was
  fitted to, and whether its written terms allow its figures to be used as model inputs.
- **A second Tanager satellite:** three of its scenes carry a platform code the project has
  not yet assigned to an instrument. They are counted and left out until the owner decides.
- **Gaps in coverage:** about 29% of the passes in each model run have no Carbon Mapper figure
  (older aircraft flights and later EMIT scenes), and there is none for Sentinel-2.
