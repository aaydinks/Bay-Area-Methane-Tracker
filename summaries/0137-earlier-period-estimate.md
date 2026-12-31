# PR #137: An estimate for 2017 to 2022 from older aircraft flights

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/137)

## In one sentence

Aircraft flew over 22 of the landfills between 2017 and 2022, before the project's own window
begins, and those flights now give a separate, earlier estimate where there are enough of them.

## Why it was needed

- **No history.** The project's estimates start in August 2022. The owner wants to see how each
  landfill looked before that.
- **The flights were only counted.** An earlier step counted the days flown over and the days with
  a plume, but could not turn them into an estimate: nobody had worked out what each aircraft
  sensor could and could not see.

## What it adds

- **A separate estimate for the earlier period.** It uses the same method as the current one, on
  other flights and other sensors. Nothing is shared, so the current estimates do not move.
- **Detection limits for the older sensors,** taken from published tests in which a known amount of
  gas was released. Two of the three are stretched to heights that were not tested. None is
  confirmed.
- **A section on each landfill's page, in review copies only.** It gives the range, or the reason
  there is none, and says the two periods are not comparable digit for digit.
- **A report** on how much the earlier estimate rests on, and decision record 0060.

## What we learned

- **Most landfills were not flown over often enough.** There are 117 usable passes, from 1 to 10 for
  each landfill. Only 4 of the 22 get an estimate. The other 18 are marked insufficient data.
- **The ranges are narrower than they should be.** The flights came in a few campaign weeks, and the
  method assumes one steady pattern over five years.
- **The detection limits matter less than expected.** Halving or doubling them all moves a yearly
  total by at most a factor of 1.14.
- **A weakness in the current estimates came to light.** Some plumes are listed without an amount
  of gas. When every plume on a pass is like that, the pass counts as having seen nothing. That
  is true of 3 of the older passes, but of 29 of the 176 current passes with a plume, and it pulls
  the current figures down. This change does not touch it.

## Still to do

- **Ask Carbon Mapper** whether figures from these older flights may be shown. Until then they stay
  out of the public site.
- **Have a person check the three detection limits** against the papers.
- **Decide how the current estimates should treat plumes with no listed amount.**
