# PR #139: A plume with no published rate now counts as a plume

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/139)

## In one sentence

On 29 passes a plume had been seen but entered as "nothing seen", because no amount of gas was
published for it; this corrects them, and the estimates at ten landfills go up.

## Why it was needed

- **Carbon Mapper lists about a third of its plumes without an emission rate.** The project's
  tables dropped those plumes.
- **When a pass had only such plumes, it was entered the wrong way round:** as a pass that looked
  and saw nothing. That was so for 29 of the 176 usable passes with a plume.
- **It pulled the figures down.** A landfill seen emitting was recorded as quiet that day.

## What it adds

- **Those passes are now detections of unknown size.** They say that the landfill was emitting that
  day. They say nothing about how much, and no amount is made up for them.
- **The older aircraft passes and NASA's plumes follow the same rule.**
- **A harder test of the method.** The test on simulated data now hides the rate of one plume in
  six, the real share.
- **Decision record 0064,** with the reasoning and what it assumes.

## What we learned

- **Exactly those 29 passes changed:** 12 by the Tanager satellite, 10 by aircraft and 7 by EMIT.
- **The method still holds.** On simulated landfills with one rate in six hidden, the 90% ranges held
  the truth 91.0% of the time for the share of time emitting, 90.7% for the typical rate and 89.8%
  for the annual total. With every rate they did so 90.8%, 90.2% and 89.4% of the time. The target
  is 85 to 95%.
- **One warning sign:** fits that failed their own quality checks rose from 6.5% to 9.5% in that
  test. The limit is 10%.
- **What moved, in trial fits:** every landfill that gained a detection went up.
  - Nine of the ten rose by 8% to 75% in annual total. Potrero Hills rose most of these, by 75%.
  - Highway 59 went from about 280 to 1,360 t/yr. It now has four detections instead of one.
  - Newby Island rose 12%.
  - Six landfills with a plume but no new detection rose 4% to 13%, because the method learns from
    all landfills together.
  - No landfill gained or lost an estimate.

## Still to do

- **Make the three named fits again,** check them and name them. Until then new copies of the site
  carry no estimates. The website keeps its current copy.
- **Find out why some rates are missing.** The method assumes that it has nothing to do with a
  plume's size. If small plumes lose their rate more often, the typical rates are too high.
- **Passes with both kinds of plume** (52 of them) still count only the plumes with a rate, so their
  total can be too low. That needs its own decision.
