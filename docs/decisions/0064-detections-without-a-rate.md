# 0064: A plume with no published rate is a detection

- **Status:** accepted (settles what [0060](0060-earlier-period-fit.md) and
  [0061](0061-nasa-emit-plumes.md) left open; amends 0060, decision 5)
- **Date:** 2026-12-30

## Context

Carbon Mapper publishes some plumes with no emission rate: 233 of the 714 in the project's table.
The step that joins plumes to passes dropped them. A usable pass whose only plumes had no rate was
therefore stored as `detected = False`, and the model read it as "looked and saw nothing".

Counted from the pass table on 2026-12-30:

- 176 usable passes have a plume assigned to the landfill.
- On 95 of them every plume has a rate, and on 52 some do. These 147 were stored as detections.
- On the other **29, no plume has a rate, and all 29 were stored as "no plume"**: 12 of 66 Tanager
  passes with a plume, 10 of 86 aircraft passes and 7 of 24 EMIT passes. They are at ten landfills.

The model should have had 176 detections, not 147. Each of the 29 was not merely missing: it was
entered as its opposite, which pulls the emitting share of that landfill down.

## Options considered

1. **Leave the 29 passes out of the fit.** It removes the wrong statement but also throws away a
   known plume. It biases the emitting share low, because passes are then dropped only when they
   saw something.
2. **Give them a typical rate.** It invents a number, and the model would trust it.
3. **Count them as detections of unknown size** (chosen). The model already holds the chance of
   detecting any plume at all, so nothing new has to be assumed about how big these were.

## Decision

### In the pass table

- A usable pass with at least one assigned plume is `detected`, whether or not a rate is published.
- With no rate on any plume, `q_obs_kg_hr` and `q_sigma_log` are missing. The missing rate is the
  mark for "detected, rate not published". `n_plumes` and `n_scenes` count the plumes seen.
- **A pass with both kinds is unchanged.** Its rate is still the sum of the rated plumes in each
  scene, averaged over the scenes of that day that have a rated plume. Plumes with no rate add
  nothing to it, and a scene with only such plumes is left out of the average. So on these 52
  passes the rate can be lower than what the landfill gave off. That was so before, and no rate is
  made up for them here.
- A new column, `n_unrated`, counts the plumes with no rate on every pass, so the 52 can be
  found.
- The table of unmatched plumes now holds only plumes with no usable pass, rated or not. It went
  from 234 rows to 17, because it used to list every plume with no rate.
- The table's check now refuses a rate on a pass that saw nothing, and an error with no rate.

### In the model

For a pass over landfill `s` by instrument `j`, with `x` the log rate, `h_s` its density while
emitting, `POD_j` the detection curve, `f_s` the emitting share and `r_j` the release probability,
a detection reported as `q_obs` with log error `tau` adds

    log f_s + log r_j + log sum_k w_k h_s(x_k) POD_j(q_k) LogNormal(q_obs | x_k, tau)

When the rate is not known, the right term is this one summed over every rate that could have been
reported. Only the last factor depends on `q_obs`, and it is a density, so it integrates to 1:

    integral over q_obs of LogNormal(q_obs | x_k, tau) = 1    for every k and any tau

What is left is

    log f_s + log r_j + log sum_k w_k h_s(x_k) POD_j(q_k)  =  log p_sj

This is the chance of a detection that a pass with no plume already uses as `log(1 - p_sj)`, so a
pass's outcomes still add up to 1. The error `tau` drops out and none is needed.

In the code the measurement row of such a detection is zero (the log of 1) and the sum is the one
already there. Priors, grid, covariates, sampler and checks are untouched. A fit with no such
detection has the same arrays and the same sums in the same order (0043): both named fits came back
bit for bit on the new code, 60 and 624 figures compared (0045).

**Tests** compare the term with a separate integration in the rate itself, integrate the rated term
over `q_obs`, and check that "detected" and "not detected" add up to 1.

### The assumption

The term is exact only if a missing rate says nothing about the plume's size. Carbon Mapper does
not say, in the records the project downloads, why a rate is missing. In its list of 714 plumes the
two kinds look much alike. The middle plume with no rate is drawn as large as the middle one with a
rate for Tanager, EMIT and one of the two aircraft instruments (within 5%), and about 20% smaller
for the other, AVIRIS-3. The wind was the same. How many lack a rate does vary by instrument and
year. That is very weak support:
among plumes that do have a rate, drawn size hardly follows the rate. If small plumes lose their rate more often, typical rates
are too high, as they already were when these plumes were dropped.

### A landfill whose only plumes have no rate

`min_detections: 1` (0044) counts them. The rule asks whether a plume was seen, and one was; the
page would otherwise say "no plume was detected", which is false. Such a landfill's share of time
is measured, but its typical rate leans on the other landfills. In the simulated test below, 46
landfills had only detections with no rate, and the 90% range for the annual total held the truth at
43 of them. **No real landfill is in this position today**: all ten also have a plume with a rate.
If one appears, its page should say that no rate was measured there.

## Who reads these detections

| Reader | What happens now |
|---|---|
| Model fit, repeat check, sensitivity runs, detection-limit refits | One shared function builds the model's input, so all take the new term |
| Hold-out | Predicts how many passes detect a plume and compares with the count, so the count is now the right one |
| Repair test and Gate 5 | Windows count passes, so none qualifies or drops out; the fits take the new term |
| Smallest detectable drop | Its simulated passes all have a rate, so it is slightly optimistic |
| Operator comparison | Reads the estimates only |
| Fit of the older aircraft passes (0060) | Follows the current period's rules, so it takes this one: three passes at two landfills become detections |
| NASA's EMIT plumes (0061) | One with no rate marks its pass once NASA's plume table exists. Until then neither the model nor the published pass count uses NASA's plumes |
| Comparison with UNEP's list (0059) | Four of the 18 EMIT passes "with no plume" where UNEP lists one were such passes; the next run of it should not list them |
| Matched pairs | A reference plume with no rate fits no rate bin and would have vanished; it has its own row |
| Local dashboard | The timeline has a separate strip for plumes with no rate |
| Published passes | `detected` is true with no rate; no change to the database. EMIT passes are counted from open sources alone, so Carbon Mapper's EMIT plumes still do not mark them; the 22 Tanager and aircraft passes will show in the monthly counts |
| Scheduled runs | A changed pass counts as drift, so the fits named before this change are not carried until they are remade |

## What was checked

**On simulated data (Gate 3).** 200 simulated worlds of ten landfills, fitted twice: once with
every rate, once with 16.7% of the detections stripped of theirs by chance. Same worlds, same
passes, same seeds. The target is 85 to 95%.

| The 90% range holds the truth for | All rates | 1 in 6 missing |
|---|---|---|
| Emitting share | 90.8% | 91.0% |
| Typical rate | 90.2% | 90.7% |
| Annual total | 89.4% | 89.8% |

Both pass. The ranges are about 1% wider for the annual total and 2% for the typical rate. **Fits
that fail their sampler checks rose from 6.5% to 9.5%, against a limit of 10%**: 19 fits of 200
instead of 13. Only four worlds fail both ways, and 15 against 9 on the rest is within chance
(p = 0.31), but fits with a divergence rose from one to eight. These runs use shorter chains and a
looser step setting than a real fit. It is close enough to the limit to watch, and nothing was
tuned to move it. The version of this test at the real number of landfills
(0023) was not run again.

**On the real passes.** Exactly the 29 passes changed from no plume to plume. No other pass changed,
and no rate did. Two trial fits, made from a clean checkout and not named, against the two named on
2026-12-30:

- **Both pass their sampler checks.** Largest r-hat 1.0099 for the five studied landfills, just
  under the limit of 1.01, and 1.0033 for all 52; no divergences.
- **Every landfill that gained a detection goes up,** because it was seen emitting more often. The
  typical rates move by at most 7%, except at Highway 59 (up 21%).
- **In the 52-landfill fit** nine of the ten rise by 8% to 75% in annual total. Highway 59 goes from
  about 280 to 1,360 t/yr, on four detections instead of one. Potrero Hills moves most after it, up
  75%.
- **In the five-landfill fit** Newby Island rises 12%, from about 14,040 to 15,710 t/yr, and Potrero
  Hills 70%, from about 1,310 to 2,230 t/yr, just past the top of its old range.
- **Other landfills move too,** since the fit pools them: up 4% to 13% where a plume had been
  detected. Those with no plume get no estimate either way.
- **No landfill's status changes.**

**On the older aircraft passes.** A trial fit passes its sampler checks (largest r-hat 1.0010, no
divergences). Three passes become detections, and the same 4 of 22 landfills get an estimate. The
middle values rise by 1% to 16%.

## Consequences

- The three named fits (official, screening and older passes) describe passes that were entered the
  wrong way round. They have to be remade, checked and named before a new copy can carry estimates.
- **Any plume source that gives no rate now counts.** NASA's EMIT plumes (0061) often have none. A
  source must therefore be sure of a plume and of its landfill before it writes to the plume table.
- An unread rate and a rate that does not exist look the same to the model.
- The 52 passes with both kinds of plume still understate their rate. Settling that needs its own
  decision.
