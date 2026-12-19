# Bay Area Landfill Methane Watch: technical note

**Draft, provisional figures, fit of December 9, 2026.**
Official model run `fit-20261209T063654Z` (five landfills). Screening model run
`fit-20261209T063713Z` (52 landfills). Public site: <https://bay-area-methane-watch.pages.dev>.

**Read this first.**

- **Every figure is provisional.** The model needs to know how small a plume each instrument
  can see. Those detection limits are assumed from published studies of other places. They
  have not been confirmed for these landfills. Every estimate depends on them.
- **This is a retrospective tracker.** It looks back at what satellites and aircraft saw.
  Sources publish about 30 days after an observation. It is not live monitoring.
- **Every result is a screening indication for investigation.** Nothing here is a compliance
  finding or a health claim.
- **The estimate is not a landfill's total methane.** It is methane above a detection floor,
  in daytime and clear sky.

## 1. Summary

- **What was done.** Every usable look at a landfill by an aircraft or satellite was counted,
  whether or not it showed a plume. A statistical model turned those looks into an estimate of
  how often each landfill emitted above the floor, how much, and a 90% range.
- **What came out for the five studied landfills.** Two have an estimate: Newby Island and
  Potrero Hills. Three have none: Acme Fill, Shoreline and Sonoma Central. No plume was
  detected at those three in 18, 9 and 9 usable passes.
- **How the estimates compare with operators' reports to EPA.** Four site-years could be
  compared. In all four the reported figure is outside the model's 90% range: above it at
  Potrero Hills, below it at Newby Island. Each gap has a written explanation. A gap is a
  question, not proof that either figure is wrong.
- **What the checks say.** The model's ranges held the truth about 90% of the time on
  simulated data. The hold-out check passed, but it is weak evidence with so few passes. The
  order of the landfills held when the assumed inputs were changed. Both fits can be rebuilt
  exactly.
- **What cannot be said yet.** The before-and-after test for repairs has not been run on real
  records. Its false-call check cannot yet be judged, and its statistical power is low.

## 2. The three questions

1. **Persistence.** How often does each landfill emit methane that these instruments can see,
   and how much, with a 90% range?
2. **Repairs.** Was a documented repair followed by a measured drop, against control sites?
   The operator makes a repair and the regulator drives it. The project only ever claims that
   a measured drop followed a repair date, with its interval.
3. **Operators' reports.** How do the estimates sit beside the methane each operator reports
   to EPA?

**Scope.** 52 landfills are screened: 33 in the nine Bay Area counties and 19 in the North
Valley (Merced, Sacramento, San Joaquin, Stanislaus and Yolo counties). Five are studied in
depth: Newby Island, Acme Fill, Sonoma Central, Shoreline and Potrero Hills. The public site
shows those five only. The other 47 stay on the review copy until a review window has passed.

## 3. Data sources and their limits

| Source | What it gives | Main limits |
|---|---|---|
| Carbon Mapper: Tanager-1 satellite | Scene outlines, and plumes with rates | Display-only (below). Assumed detection limit from conference slides, not peer reviewed |
| Carbon Mapper: aircraft (Global Airborne Observatory, AVIRIS-3) | Scene outlines, and plumes with rates | Display-only. Few flights: 18 usable passes at the five landfills, 14 of them at Newby Island |
| NASA EMIT (version 002) | Scene outlines from NASA's catalogue. Plumes with rates as republished by Carbon Mapper | Sees only large plumes. NASA's own plume outlines carry no rate in the open catalogue, so they are listed and not modelled |
| Sentinel-2 | Scenes and a clear-sky share over each landfill | Not in any fit: the project's own plume search has not run. Sees only very large plumes |
| US EPA Greenhouse Gas Reporting Program, subpart HH | Methane each operator reports, per year | Published as tonnes of CO2 equivalent. Mostly calculated from waste in place and gas collected, not measured |
| CalRecycle | The list of landfills and most outlines | Outlines are from permit maps as of September 2021. Shoreline's outline is provisional |
| Air district and operator records | Dated repairs, inspections and notices | None entered yet. The registry holds no dated record |

- **Carbon Mapper data is display-only.** The project owner reported Carbon Mapper's verbal
  confirmation on November 8, 2026: figures built from its data may be shown, but the data,
  downloads, data tables and individual values may not be republished. The written terms are
  to be confirmed. This note therefore gives model estimates and counts of passes. It gives
  no plume's rate, date or place.
- **Time span.** Pulls start on August 1, 2022. The official fit uses usable passes from
  August 2022 to September 2026.
- **Sources lag.** A plume appears about 30 days after it was observed.

## 4. From images to model inputs

**A pass** is one landfill seen by one instrument on one day. Several scenes on the same day
count once, so repeat looks are not treated as separate evidence.

**A usable pass** meets two rules:

- at least 80% of the landfill's outline is inside the scene;
- at least 70% of the covered area is free of cloud.

A pass that is not usable is set aside. A usable pass with no plume is kept. It is evidence
too, and the model needs it.

**Plumes never create passes.** The list of passes comes from the scene catalogues. A plume is
then matched to a pass. This keeps the count of looks independent of what was found.

**Attribution.**

- **Assigned to a landfill:** a plume whose origin is inside the outline or within 500 m.
- **Marked ambiguous, never assigned:** a plume within reach of two candidates, a plume with
  a known neighbouring source closer, or a plume that Carbon Mapper tags with a sector other
  than solid waste.
- **Several plumes in one scene** are summed. Aircraft fly several lines over a landfill in
  one day and see the same sources each time, so one day's lines are averaged.

**An instrument enters a fit only once a plume search has run on its passes.** A pass nobody
searched is not a pass that saw nothing. This rule keeps Sentinel-2 out: 1,316 usable
Sentinel-2 passes at the five landfills are left out of the official fit.

**Usable passes in the official fit, by instrument** (`fit-20261209T063654Z`):

| Landfill | Aircraft | NASA EMIT | Tanager-1 | Total |
|---|---|---|---|---|
| Newby Island | 14 | 5 | 9 | 28 |
| Potrero Hills | 3 | 14 | 14 | 31 |
| Acme Fill | 0 | 10 | 8 | 18 |
| Shoreline | 0 | 4 | 5 | 9 |
| Sonoma Central | 1 | 8 | 0 | 9 |
| All five | 18 | 41 | 36 | 95 |

The aircraft is the only instrument assumed to see plumes much below 100 kg/hr. Acme Fill and
Shoreline have no aircraft pass and Sonoma Central has one.

## 5. The model in words

The model is described in section 6 of the plan and in decision records 0005 and 0015.

**Two things are estimated for each landfill.**

- **The emitting share, f.** The share of observed times the landfill emitted at or above the
  floor.
- **The rate while emitting.** Rates are assumed to follow a lognormal curve between the floor
  and 20,000 kg/hr. Its mean is the mean rate, Q̄.

**Each instrument has a detection curve.** It gives the chance of seeing a plume of rate q:

`POD(q) = Φ((ln q − ln q50) / w)`

Here `q50` is the rate seen half the time, `w` is the width of the curve, and Φ is the
standard normal curve. Both numbers are assumed (section 13).

**The chance that a usable pass shows a plume** combines the two:

`p = f × release × ∫ POD(q) h(q) dq`

Here `h` is the landfill's rate curve and `release` is the share of real plumes that are
published after review, assumed to be 1. The integral is taken on a grid of 96 rates.

- **A pass with no plume** adds `log(1 − p)`. A clean pass by a sensitive instrument counts
  for more than a clean pass by a blunt one.
- **A pass with a plume** also uses the reported rate and its own stated error.

**The annual figure** is:

`E = f × Q̄ × 8760 / 1000` tonnes a year.

**Landfills are pooled.** Each landfill's emitting share and typical rate are drawn around a
shared centre. A landfill with few passes borrows from the others. The screening fit adds a
region term, so the North Valley may differ from the Bay Area.

**Priors** (decision record 0005, recorded as proposed):

| Quantity | Prior |
|---|---|
| Centre of the emitting share (logit) | Normal(−1, 1.5) |
| Spread of the emitting share across landfills | HalfNormal(1) |
| Centre of the log rate | Normal(ln 300 kg/hr, 1) |
| Spread of the log rate across landfills | HalfNormal(0.75) |
| Spread of rates while emitting | LogNormal(ln 0.8, 0.4) |

**Sampler.** Four chains of 1,000 draws after 1,000 tuning steps. A fit that pools regions
draws 3,000 per chain. A fit is reported only if r-hat is at most 1.01, the bulk effective
sample is at least 400 and there are no divergences. The official fit: r-hat 1.005, smallest
effective sample 709, no divergences. The screening fit: 1.006, 713, none. These are rounded
from the run records.

## 6. What the estimate measures

- **It is methane above the floor.** The floor is 18 kg/hr. Thin seepage from a large surface
  stays below what these instruments detect and is not counted.
- **It is daytime, clear-sky methane.** Satellites and aircraft see only then. The model
  scales what those passes saw to a whole year.
- **It is one average over the whole period.** For the official fit that is August 2022 to
  September 2026. It is not a figure for any single year.
- **It is not the landfill's total.** A total would also need the methane below the floor, at
  night and under cloud.
- **It can include neighbours inside or beside the outline.** A plume counted for a landfill
  may come from other operations there.

## 7. When no estimate is given

A landfill shows "insufficient data" instead of a number when any of these holds:

- **Fewer than 8 usable passes.**
- **No usable pass with a detected plume** (decision record 0044). With no detection the
  model's answer comes from the other landfills and from the assumed detection limits. It is
  not a measurement of that landfill.
- **A 90% range wider than two orders of magnitude** (a hundredfold).
- **A fit that failed its sampler checks.**

The rule is applied when a fit is made and again when a copy of the data is published. Applied
to a stored fit it only ever removes a number.

**Why the second part was added.** Acme Fill has 18 usable passes and no detection. Two fits
of the same passes put its range just above and just below the hundredfold line, so its status
changed with no change in the data. The plain rule ends that.

**What a clean record does and does not say.** Many clean passes do bound a landfill's
emissions from above. That upper limit depends on the assumed detection limits, so it is not
shown until they are sourced.

## 8. Results

### 8.1 The five studied landfills

Official fit `fit-20261209T063654Z`, as shown on the public site (copy
`pub-20261213T195112Z`). Annual totals and rates are rounded to whole units and shares to one
decimal place, as on the site. All figures are provisional.

| Landfill | Usable passes | Passes with a plume | Annual methane above the floor, t/yr (90% range) | Emitting share (90% range) | Mean rate while emitting, kg/hr (90% range) |
|---|---|---|---|---|---|
| Newby Island | 28 | 24 | 14,496 (11,373 to 18,116) | 84.3% (70.2 to 94.0) | 1,975 (1,655 to 2,395) |
| Potrero Hills | 31 | 7 | 1,431 (764 to 2,363) | 35.2% (18.9 to 55.8) | 467 (328 to 667) |
| Acme Fill | 18 | 0 | Insufficient data: no plume detected | none given | none given |
| Shoreline | 9 | 0 | Insufficient data: no plume detected | none given | none given |
| Sonoma Central | 9 | 0 | Insufficient data: no plume detected | none given | none given |

- **Read the annual total before its two parts.** In the sensitivity runs the emitting share
  and the mean rate moved more than their product did, in opposite directions.
- **No detection is not no methane.** It means no plume above each instrument's limit was
  seen on the usable passes.
- **A landfill observed more often shows more detections.** Counts of passes with a plume are
  not comparable between landfills without the count of usable passes beside them.

### 8.2 The 52 screened landfills

Screening fit `fit-20261209T063713Z`: 909 usable passes, 135 with a detected plume. Only
overall figures are given here, because the screened landfills are outside what the public
site may show.

- **15 of 52 landfills have an estimate.** Two come from the official fit. Thirteen come from
  the screening fit: 6 in the Bay Area and 7 in the North Valley.
- **37 have none.** At 36 no plume was detected. One has detections but fewer than 8 usable
  passes.
- **The two fits agree on the two studied landfills with estimates.** The screening fit's
  annual total is 8% higher for Newby Island and 2% lower for Potrero Hills. Their published
  figures are the official fit's.

## 9. Comparison with operators' EPA reports

Operators report landfill methane to EPA under subpart HH. EPA publishes it as tonnes of CO2
equivalent. It is converted back to tonnes of methane here with a factor of 25, which is not
yet confirmed against EPA's documentation.

Only two landfills have both an estimate and reported figures for years the passes cover.
Shoreline's reports end in 2018. No EPA record was found for Acme Fill. Sonoma Central has
reports and no estimate.

| Landfill | Year | Reported, t CO2e (EPA) | Reported, t methane (factor 25, unconfirmed) | Model's 90% range, t/yr | Where the model's range sits |
|---|---|---|---|---|---|
| Newby Island | 2022 | 127,559 | 5,102 | 11,373 to 18,116 | above the reported figure |
| Newby Island | 2023 | 198,863 | 7,955 | 11,373 to 18,116 | above the reported figure |
| Potrero Hills | 2022 | 71,018 | 2,841 | 764 to 2,363 | below the reported figure |
| Potrero Hills | 2023 | 105,517 | 4,221 | 764 to 2,363 | below the reported figure |

Reported figures are rounded to whole tonnes, as on the public site. The model's range is the
same in both years because it is one average over the whole period.

**The check passes as a documentation check.** Every gap has a written explanation. That does
not mean the figures agree. The explanations on record:

- **Different times.** The model's figure is one average over August 2022 to September 2026.
  At Newby Island few passes fell in 2022 or 2023 and most fell in 2024.
- **Different things counted.** The model counts only methane above 18 kg/hr seen in daytime
  and clear sky. The reported figure is a calculated total for the whole landfill.
- **Neighbours.** A plume counted for Newby Island may come from other operations inside or
  just beside its outline.
- **Blunt instruments.** About half of the usable passes at Potrero Hills were by NASA EMIT,
  which sees only large plumes.
- **Method.** The reported figure is the operator's calculation with EPA's method. It is not
  a measurement.
- **Provisional inputs.** The model's detection limits are not confirmed.

## 10. Checks and their results

| Check | What it asks | Result |
|---|---|---|
| Simulated coverage (Gate 3) | Do 90% ranges hold the simulated truth 85 to 95% of the time? | Pass |
| Simulated coverage at 52 landfills | The same, in the shape of the screening fit | Pass on the second run |
| Hold-out (Gate 4) | Does a fit on 80% of the passes predict the detections in the rest? | Pass, weak evidence |
| Operators' reports (Gate 4) | Is every gap explained in writing? | Pass as documentation; 4 of 4 site-years outside the range |
| Sensitivity | How far do estimates move when an assumed input changes? | No pass mark; order of the five landfills unchanged |
| Repeat check | Does a refit give every stored figure back exactly? | Pass for both fits |
| False-call test (Gate 5) | How often does the repair test call a change that did not happen? | Not judged: too few passes |
| Power of the repair test | How large a drop can the test catch? | Low, on simulated data |

**Simulated coverage.**

- **Ten simulated landfills, 200 worlds** (`synthetic-20261003T223204Z`). The 90% ranges held
  the truth in 91.0% of cases for the emitting share, 90.0% for the mean rate and 89.5% for
  the annual total. 7.0% of fits failed their sampler checks, against a limit of 10%.
- **52 simulated landfills, 200 worlds** (decision record 0023). The first run failed: its
  coverage was on target, but 18.0% of fits ended outside the sampler checks. With three
  times the draws, 0.5% did, and coverage was 90.2%, 90.7% and 90.2%. The run length was
  changed after seeing the failure, and both runs are on record.
- **What it shows.** The method behaves when the world is the one the model assumes. The test
  uses made-up detection settings. It does not show that real landfills follow the model.

**Hold-out.**

- **Official fit** (`holdout-20261210T022729Z`). The held-out detections fell inside the 90%
  predictive range in 100.0% of 25 site-folds. The target is 80%.
- **Screening fit** (`holdout-20261210T023111Z`). 99.6% of 255 site-folds: 99.4% of 160 in
  the Bay Area and 100.0% of 95 in the North Valley.
- **Why the pass is weak.** In 15 of the 25 site-folds of the official fit the model expected
  under half a detection, and none was seen. A range that starts at zero contains zero. In the
  screening fit, where the model expected under half a detection it expected 16.1 in total
  and 6 were seen, so it leans high at quiet landfills. The check shows the ranges are not too
  narrow. It does not show they are tight.

**Sensitivity** (`sensitivity-20261210T022757Z`, official fit). Every instrument's detection
limit was halved and doubled, and the share of real plumes released was set to 85% and 70%.

- **Order.** The order of the five landfills by annual total stayed the same in all three
  counted scenarios. The scenario with 85% released failed its sampler checks. It is listed
  and not counted.
- **Size.** No landfill's median annual total moved by more than a factor of 1.70. Among
  landfills with a detection the largest factor was 1.49.
- **Direction.** Doubling the detection limits raised the annual totals by a factor of 1.02
  to 1.70. With 70% of real plumes released they rose by a factor of 1.13 to 1.53.
- **Screening fit** (`sensitivity-20261210T023259Z`). Rank correlation with the baseline was
  at least 0.96. The largest change was a factor of 2.52, and 2.03 where a plume was
  detected. The scenario with the limits doubled failed its sampler checks.
- **Limits of the check.** The scenarios change every instrument together. A curve that is
  wrong for one instrument only is not tested. The report was made before the no-detection
  rule of section 7.

**Repeat check** (`reproduce-20261213T194320Z` and `reproduce-20261213T194337Z`). Each fit's
passes are still in the pass table, and a refit gave every stored figure back equal to the
last digit: 60 of 60 figures for the official fit and 624 of 624 for the screening fit. The
check starts from the pass table. It does not yet rebuild that table from the stored downloads,
and it was run on one machine.

**False-call test** (`placebo-20261210T022931Z`). Each of the five landfills was given a fake
date on the first of each month. Nothing is known to have happened then, so any "drop" or
"rise" called there is a false call.

- **Counts.** 125 fake dates were tried and 20 had enough passes. 8 of those fits failed
  their sampler checks and 12 were judged, at 2 of the 5 landfills. None was called.
- **Why it is not judged.** Fake dates a month apart reuse almost the same passes. Only 2 of
  the judged dates have windows that do not overlap. 35 are needed before even a run with no
  false calls could show the rate is under the 10% mark.
- **What follows.** The plan says no repair result is published before this check passes.

**Power of the repair test** (`repair-synthetic-20261003T234738Z`, simulated data).

- **False calls on simulated data.** 2.0% over 40 simulated worlds (95% interval 0.7% to
  5.6%).
- **Smallest detectable drop.** None of the tested drops reached 80% power. At a typical
  simulated landfill a 75% drop was called in 43% of fits, a 50% drop in 14%, and a 25% drop
  in none. Even a 90% drop was called in 21% of fits.
- **What follows.** Most real results should be expected to read "inconclusive". An
  inconclusive result does not show that nothing changed.

**Checks with no result to report.** Gate 1 (the table of plumes and passes) has no committed
report, because its table holds counts that stay out of the repository; its result is to be
confirmed. Gate 2 (Sentinel-2 reproducing a plume Carbon Mapper also saw) has not been passed.

## 11. The repair test: where it stands

- **It has not been run on real records.** The registry holds no dated repair, inspection or
  notice. Records were requested from the air district and operators, and none has been
  entered.
- **How it will work.** Each dated record splits a landfill's passes into 12 months before
  and 12 months after, with a 14-day gap. Each window needs at least 5 usable passes. Control
  landfills seen by the same instruments absorb changes common to all, such as a new
  satellite.
- **How a result is called.** "Drop" when the probability of a decrease is at least 97.5%.
  "Rise" when it is at most 2.5%. "Inconclusive" otherwise. Every result carries its 90%
  interval and the smallest drop the test could have caught.
- **What a result will claim.** Only that a measured drop followed a repair date, with its
  interval. A change that followed a date is not shown to have been caused by it.
- **What stands in the way.** The studied landfills have about one usable pass a quarter
  each. More passes are needed: the Sentinel-2 plume search, scene lists that include passes
  with no plume, or more years.

## 12. Limitations

- **Assumed detection limits.** Every estimate rests on them. They come from tests over
  bright desert and open range. Bay Area landfills are darker and more varied, so all four
  curves are probably optimistic.
- **No wind term.** The curves are for a wind of about 3 m/s. On windier passes they overstate
  detection, which pushes the emitting share low.
- **Daytime and clear sky only.** The estimate says nothing about night or cloud.
- **Few passes.** The five landfills have 95 usable passes over about four years. Ranges are
  wide, and three landfills have no estimate.
- **Uneven instruments.** Landfills seen by aircraft are judged by a far more sensitive
  instrument than those seen only by EMIT and Tanager-1.
- **Published plumes pass a review.** Some real plumes are never released. The model assumes
  all are. The sensitivity runs suggest estimates would be higher if fewer were.
- **Passes may not all have been searched.** EMIT passes come from NASA's scene list, and EMIT
  plumes with rates come from Carbon Mapper. Whether Carbon Mapper processed every EMIT scene
  has not been checked.
- **Landfills look like two groups.** In the first screening fit some showed plumes on many
  passes and many showed none. The model describes them with one spread across landfills,
  which fits that poorly.
- **Neighbouring sources.** Newby Island has a compost facility, an energy facility and a
  wastewater plant nearby. The sector rule removes plumes tagged to another sector, not
  untagged ones.
- **Outlines.** Four studied landfills use outlines from permit maps as of September 2021.
  Shoreline's is provisional.
- **Operators' figures are calculated.** The comparison sets two different quantities side by
  side.

## 13. What is still unconfirmed

**Detection curves.** All four are marked unconfirmed in `config/instruments.yaml`. None is
fitted to this project's data.

| Instrument | Rate seen half the time, kg/hr | Width | Basis |
|---|---|---|---|
| Aircraft | 28.6 | 0.353 | 90% point of 45 kg/hr from 2021 controlled releases; width borrowed from another aircraft instrument |
| Tanager-1 | 114 | 0.44 | 90% point of 200 kg/hr from conference slides; width borrowed from EMIT |
| NASA EMIT | 603 | 0.44 | Two published points, 90% at 1,060 kg/hr and 2% at 244 kg/hr |
| Sentinel-2 | 7,070 | 0.312 | Simulated plumes on one mixed-vegetation scene; not used in any fit |

- **The emission floor: 18 kg/hr.** It is the 10% point of the aircraft curve, so it moves if
  that curve does. Unconfirmed.
- **The release share: 1.** An assumption for every instrument.
- **Measurement error.** Each detection carries its own stated error. The fallback values per
  instrument are unconfirmed. No detection needed one when decision record 0015 was written.
- **Conversion factors.** All unconfirmed: the factor of 25 used to turn EPA's CO2 equivalent
  back into methane, a 20-year warming factor of 84, a 100-year factor of 25, and a value of
  $80 per tonne of CO2 equivalent. No figure in this note uses the last three.
- **Carbon Mapper's written terms.** The display-only rule rests on a verbal confirmation.
- **Priors.** Recorded as proposed, to be revisited after an outside statistical review. That
  review: to be confirmed.
- **Newby Island's current operator.** Sources differ. To be confirmed. This note names no
  operator.
- **Which air district each landfill falls under.** Read from outlines dated March 2004 and
  not yet checked with any district.
- **Power on the real pass schedules.** The power figures in section 10 are from simulated
  data. The same check on the real passes: to be confirmed.
- **Gate 1's result.** To be confirmed (section 10).

## 14. Rebuilding the figures

- **Each fit stores what it was made from:** its passes, sampler settings, covariates and
  library versions.
- **`mw validate reproduce`** fits each named run again and requires every figure back
  exactly. `make all` ends with it.
- **Not yet covered:** rebuilding the pass table from the stored downloads with no network,
  and a second machine.

## 15. Sources for the figures

| Figures | Source |
|---|---|
| Results table, pass counts by instrument, sampler diagnostics (sections 4, 5, 8.1) | Official model run `fit-20261209T063654Z`, its stored passes and run record; cross-checked against the public site's landfill pages, copy `pub-20261213T195112Z` |
| Screening totals, counts of landfills with and without an estimate, and the two fits side by side (section 8.2) | Screening model run `fit-20261209T063713Z` and the official run, read under the current insufficient-data rule; decision record 0044 |
| Reported methane and its CO2 equivalent (section 9) | US EPA Greenhouse Gas Reporting Program via Envirofacts, as shown on the public site's landfill pages; `reports/validation/operator/operator-20261210T022732Z.md` gives the same figures to three digits, the direction of each gap and the explanations |
| Simulated coverage | `reports/validation/synthetic/synthetic-20261003T223204Z.md`; decision record 0023 for the 52-landfill runs |
| Hold-out | `reports/validation/holdout/holdout-20261210T022729Z.md` and `holdout-20261210T023111Z.md` |
| Sensitivity | `reports/validation/sensitivity/sensitivity-20261210T022757Z.md` and `sensitivity-20261210T023259Z.md` |
| Repeat check | `reports/validation/reproduce/reproduce-20261213T194320Z.md` and `reproduce-20261213T194337Z.md` |
| False-call test | `reports/validation/placebo/placebo-20261210T022931Z.md` |
| Power and simulated false calls | `reports/validation/repair-synthetic/repair-synthetic-20261003T234738Z.md` |
| Usable-pass rule, attribution, repair windows and call rule | `config/project.yaml`; plan sections 4, 5 and 7; decision records 0006, 0016 and 0022 |
| Model, priors, floor, sampler and insufficient-data rule | Plan section 6; `config/model.yaml`; decision records 0005, 0044 |
| Detection curves and their doubts | `config/instruments.yaml`; decision record 0015 |
| Conversion factors | `config/impact.yaml` |
| Data terms | `DATA_TERMS.md`; decision record 0017 |
| Sites, regions and public scope | Plan section 16; `config/project.yaml`; `config/public_scope.json` |
