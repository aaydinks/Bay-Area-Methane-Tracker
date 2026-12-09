# PR #107: How much the estimates depend on two assumed inputs

**Status:** merged 2026-12-08 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/107)

## In one sentence

The official fit has been refitted with its two assumed inputs changed, and the order of the
five landfills held every time, with no landfill's middle estimate moving by as much as a factor
of two.

## Why it was needed

- **Two inputs of the model are assumptions.** They come from published figures, not from this
  project's data, and both are still marked unconfirmed:
  - each instrument's detection limit: the leak rate it sees half the time. This decides how
    much a pass that saw nothing counts;
  - the share of real plumes that are released after manual review. The model assumes all of
    them.
- **The plan asked for a check of both,** and it had not been built. A reader of the website
  had no way to tell how much the figures lean on these assumptions.

## What it adds

- **A new check, `mw validate sensitivity`.** It takes the exact passes the official fit used
  and refits them five times, changing one input at a time:
  - as configured (the baseline);
  - every detection limit halved, then doubled;
  - 85%, then 70%, of real plumes released.
- **It reports how far the answers move.** For each scenario: whether the landfills stay in the
  same order by annual total, and the smallest and largest change in the middle estimates.
- **No pass mark.** The plan asks for a report. A mark chosen the minute before the result is
  known would not be a real test. The methods page shows the row as "report only".
- **Overall figures only in the public report.** No landfill is named. The row per landfill is
  written to a folder that is not committed, as for the other checks on real passes.

## What we learned

The run used 95 usable passes at the five studied landfills. All five fits passed the sampler
checks, and the baseline gave the official fit's figures back exactly.

- **The order of the landfills did not change** in any of the four scenarios.
- **No middle estimate of annual methane moved by more than a factor of 1.81.** That was with
  the detection limits doubled. Every changed estimate stayed inside the 90% range the website
  shows.
- **The annual total is steadier than its two parts.** With the detection limits halved or
  doubled, the emitting share moved by up to about three times and the mean rate by up to about
  two times, in opposite directions. A landfill's emitting share and mean rate should be read
  with more caution than its annual total.
- **If fewer plumes are released, the estimates rise.** At 70% released, the middle estimates of
  annual methane were 14% to 56% higher.

| Scenario | Order unchanged | Annual total, change in the middle estimate |
|---|---|---|
| Detection limits halved | yes | 0.75 to 1.00 times |
| Detection limits doubled | yes | 1.02 to 1.81 times |
| 85% of real plumes released | yes | 1.06 to 1.19 times |
| 70% of real plumes released | yes | 1.14 to 1.56 times |

## Still to do

- The result appears on the website with the next copy that is built and published.
- The scenarios change every instrument together. A detection limit that is wrong for one
  instrument only is not tested.
- The check cannot yet refit the 52-landfill screening fit, which carries a region term.
- The detection limits themselves still need confirming from their sources.
