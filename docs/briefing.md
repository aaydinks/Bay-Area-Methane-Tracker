# Bay Area Landfill Methane Watch: briefing for regulators

**Draft, provisional figures, fit of December 9, 2026.**
Model run `fit-20261209T063654Z`. The full account is in
[`technical-note.md`](technical-note.md). Public site: <https://bay-area-methane-watch.pages.dev>.

## The short answer

- **Plumes were detected at two of five landfills.** Between August 2022 and September 2026,
  aircraft and satellites saw a methane plume at Newby Island on 24 of 28 usable passes, and
  at Potrero Hills on 7 of 31.
- **Three landfills have no estimate.** At Acme Fill, Shoreline and Sonoma Central no plume
  was detected in 18, 9 and 9 usable passes. That is too little to give a number. It does not
  show there is no methane.
- **Every figure is provisional.** The estimates depend on how small a plume each instrument
  can see. Those detection limits are assumed from studies of other places, not yet sourced
  for these landfills.
- **These are screening indications for investigation.** They are not compliance findings,
  not live monitoring and not health claims.

## What the tracker is

An open, retrospective tracker built from public satellite and aircraft data. It counts every
usable look at a landfill, including looks that showed nothing. A model then estimates how
often each landfill emitted, how much, and a 90% range. It screens 52 landfills in the Bay
Area and the North Valley and studies five in depth. Sources publish about 30 days after an
observation.

## What it found

| Landfill | Usable passes | Passes with a plume | Methane above the floor, tonnes a year (90% range) |
|---|---|---|---|
| Newby Island | 28 | 24 | 14,496 (11,373 to 18,116) |
| Potrero Hills | 31 | 7 | 1,431 (764 to 2,363) |
| Acme Fill | 18 | 0 | Insufficient data |
| Shoreline | 9 | 0 | Insufficient data |
| Sonoma Central | 9 | 0 | Insufficient data |

Model run `fit-20261209T063654Z`, as shown on the public site.

- **What the number is.** Methane above a floor of 18 kg/hr, seen in daytime and clear sky,
  averaged over the whole period. It is not a landfill's total.
- **Beside operators' reports to EPA.** For 2022 and 2023, Newby Island's range sits above
  the reported 5,102 and 7,955 tonnes. Potrero Hills' range sits below the reported 2,841 and
  4,221 tonnes. The two figures count different things over different times, and the reported
  one is calculated, not measured. A gap is a question, not proof that either figure is wrong.

## How sure it is

- **The ranges behave on simulated data.** They held the true value about 90% of the time.
- **The order held when assumptions changed.** With every detection limit halved or doubled,
  the five landfills kept their order. No annual figure moved by more than a factor of 1.70.
- **The model predicted passes it had not seen.** This check passed, but with so few passes
  it is weak evidence.
- **The figures can be rebuilt exactly.**
- **The main doubt is the detection limits.** If the instruments see less than assumed, the
  estimates would be higher.

## What it cannot say

- **A landfill's total methane.** Thin seepage below the floor, and anything at night or under
  cloud, is not counted.
- **Whose methane it is.** A plume counted for Newby Island may come from other operations
  inside or just beside its outline.
- **Whether a drop followed a repair.** The before-and-after test has not been run on real records,
  because no dated record is in hand. Its false-call check cannot be judged yet: 2 separate
  test dates against the 35 needed. Its power is low: on simulated data a 75% drop was called
  in only 43% of runs, and no tested drop reached 80%. Expect most results to read
  "inconclusive", which does not mean nothing changed.
- **Whether any rule was met.** The tracker measures no limit in any rule.
- **Cause.** The operator makes a repair and the regulator drives it. The tracker would only
  say that a measured drop followed a repair date, with its interval.

## What a regulator could do with it

Where to look, not what to conclude.

- **Look first at Newby Island.** A plume showed on most usable passes. A look on the ground
  could show which operation it comes from: a compost facility, an energy facility and a
  wastewater plant are nearby.
- **Then Potrero Hills.** A plume showed on 7 of 31 usable passes.
- **Do not read "no plume detected" as "no methane".** The aircraft is the most sensitive
  instrument. It had no usable pass over Acme Fill or Shoreline and one over Sonoma
  Central. Surface monitoring answers the question better there.
- **Set the months beside your own records.** The public site shows, month by month, when
  each instrument had a clear look and when it saw a plume. Compare them with surface
  monitoring and repair logs.
- **Share dated records.** Dated repairs and inspections are what the before-and-after test
  needs. With them, each result would name the smallest drop it could have caught.
- **Correct the tracker.** Outlines, neighbouring sources, operator names and detection
  assumptions are all open to correction. Newby Island's current operator is not yet
  confirmed.

## Still to be confirmed

The detection limit of each instrument. The 18 kg/hr floor. The factor of 25 used to turn
EPA's published figures into tonnes of methane. Carbon Mapper's written terms: its data is
shown with permission and cannot be downloaded.
