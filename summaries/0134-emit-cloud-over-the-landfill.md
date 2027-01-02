# PR #134: EMIT passes are judged by the cloud over the landfill

**Status:** merged 2027-01-02 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/134)

## In one sentence

The project now tells whether the sky over a landfill itself was clear when NASA's EMIT instrument passed,
instead of relying on one cloud figure for a scene about 72 km across, which adds 400 usable passes.

## Why it was needed

- **Good passes were being set aside.** EMIT is an instrument on the International Space Station. A pass
  counts only if the view was at least 70% clear. Of 688 EMIT passes set aside, 646 failed only on the cloud
  figure for the whole scene.
- **That figure says little about one landfill.** One scene listed as 98% cloud is mostly open ocean, with the
  landfill beside it in clear view.
- **Real plumes were left out.** Eight plumes measured at landfills were ignored because their pass was "not
  clear".

## What it adds

- **A cloud check per landfill.** NASA's methane file is blank wherever NASA saw cloud or water. The new step
  measures how much of each landfill's outline has data.
- **Care with water.** Some outlines are rough circles that take in part of the Bay. Water is left out, so it is
  not mistaken for cloud.
- **A limit for very cloudy scenes.** If a scene is listed above 85% cloud, its passes do not count, however
  clear the landfill was. Nobody may have searched such a scene for plumes, so it cannot be read as "looked
  and saw nothing". 85% is the cloudiest scene in which a plume at a landfill has been published. The owner
  chose this.
- **Saved files,** so the pass table can be rebuilt later without the internet.
- **Decision record 0062,** with the evidence and the choices turned down.

## What we learned

- **Usable EMIT passes go from 583 to 983,** over all 52 landfills. 419 are gained and 19 are lost. The lost
  ones were in scenes listed as clear, with cloud over the landfill itself.
- **46 more were clear but are kept out** by the limit for very cloudy scenes.
- **The rule agrees with known plumes.** All 34 passes with a listed plume are clear by the new rule. Ten of
  them did not count before: five at Newby Island, two at Altamont, one each at Forward, Hay Road and Potrero
  Hills.
- **More passes are not the same as more certainty.** EMIT sees only very large plumes, so a pass with no plume
  narrows the ranges a little for large emitters and says little about small ones.
- **Five outlines take in water** and are only partly judged: American Canyon, Burlingame, Sunnyvale, Third
  Avenue and West Contra Costa.

## Still to do

- **Fit and check both models again,** since they no longer match the pass table.
- **Replace the five outlines that take in water** with traced ones.
- **A database change for the website,** so a published pass can say which cloud figure was used.
