# PR #112: A landfill with no detected plume gets no estimate

**Status:** merged 2026-12-13 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/112)

## In one sentence

A landfill where no pass ever showed a plume is now marked "insufficient data" by a plain rule
of its own, so its status no longer turns on sampling noise.

## Why it was needed

- **One landfill changed status with no change in the data.** Acme Fill has 18 usable passes
  and no detected plume. A fit in November marked it "insufficient data"; a refit of the same
  passes in December gave it an estimate.
- **The cause was a threshold on a noisy quantity.** The rule marks a landfill insufficient
  when its 90% range is wider than 100 times. Acme Fill's range was 117 times wide in one fit
  and 99 times in the other.
- **A figure for such a landfill is not a measurement of it.** With no detection, the fit's
  answer comes from the other landfills and from the assumed detection limits.

## What it adds

- **A fourth part of the rule:** a landfill needs at least one usable pass with a detected
  plume before it gets a number. The other three parts are unchanged (fewer than 8 usable
  passes, a range wider than 100 times, a fit that failed its checks).
- **The rule is applied when a copy of the data is published,** as well as when a fit is made.
  The fits already named keep their files; the website shows each landfill under today's rule.
  Applied this way the rule can only remove a number, never add one.
- **A plainer reason on the page:** "No plume was detected in 18 usable passes, so no estimate
  is given."
- **Decision record 0044,** with the options that were set aside: a margin on the threshold,
  more draws, a refit, and showing an upper limit.

## What we learned

- **The old rule already drew this line almost everywhere.** In the 52-landfill fit all 36
  landfills with no detection were already insufficient, with ranges more than 400 times wide.
  Every landfill with a detection has a range under 30 times.
- **Only one status changes.** Applied to the two named fits, the rule changes Acme Fill and
  nothing else. No figure changes.
- **The sensitivity check is steadier.** A trial rerun on the official fit under the new rule
  had no landfill crossing the rule in any of its three counted runs. Under the old rule one
  crossed in each. The trial's report is not committed, because it was run on uncommitted code.

## Still to do

- **Publish it.** The website changes when the next copy of the data is built. Promoting a copy
  to the public site is the owner's call.
- **Say something useful about many clean passes.** Eighteen passes with no plume do bound a
  landfill's emissions from above. An upper limit can be shown once the detection limits are
  sourced; today they are assumed.
