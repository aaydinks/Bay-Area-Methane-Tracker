# 0063: NASA's AVIRIS-3 images count as passes only if the project's own plume search passes a test

- **Status:** accepted. The test ran on 2027-01-02 (UTC) and the search failed it, so the 34
  landfill-days stay out (see "The test").
- **Date:** 2026-12-30

## Context

NASA's ORNL DAAC publishes methane images from AVIRIS-3, an airborne camera (collection
`AV3_L2B_GHG_2358`, [doi:10.3334/ORNLDAAC/2358](https://doi.org/10.3334/ORNLDAAC/2358)). Each
image is a piece of a flight line. Carbon Mapper has searched some of these flights for plumes
and publishes the results, which the project already uses. The others have no plume list. A pass
counts only if a plume search ran on it (0016), so today they count for nothing.

NASA's catalogue and the project's pass table, compared on 2026-12-30:

| Landfill-days where one flight line covers at least 80% of the outline | Days | Flight lines |
|---|---|---|
| Carbon Mapper searched the same flight line | 40 | 85 |
| No Carbon Mapper pass that day | 34 | 40 |
| Left out: Carbon Mapper's own image covers under 80% | 3 | 4 |

- **The same flights can be matched exactly.** Carbon Mapper names a scene by its flight line
  (`av320240924t192412`), as NASA does.
- **Pieces of a line are joined first.** Asking that a single file cover 80% gives 38 and 30
  days instead. The extra days are landfills cut by the edge between two files of one flight
  line; the aircraft saw them whole.
- **The 34 days** are at 15 landfills: Rio Vista 4; Altamont, EchoWater, French Camp, Newby
  Island, Potrero Hills, Vasco Road, Zanker Material and Zanker Road 3 each; Forward, Harney
  Lane, Hay Road, Shoreline, Sunnyvale and Yolo Central 1 each.

### What the product holds

From the [user's guide](https://data.ornldaac.earthdata.nasa.gov/public/aviris/AV3_L2B_GHG/comp/AV3_L2B_GHG.pdf)
(revision 2024-10-08, read 2026-12-30):

- **Enhancement and uncertainty** are in ppm m: methane along the light's path, above the
  background. The uncertainty covers measurement noise only.
- **Sensitivity** has no unit. It "accounts for potential bias" from the ground and the air. It
  is saved with each window and not applied, because the guide does not say how to apply it.
- **Empty pixels** are -9999. An uncertainty or sensitivity of -1 marks a gas flare or its
  surroundings. Both are masked.
- **False signals.** The guide says the images hold "false positives induced by various surface
  or atmospheric characteristics" and that care is needed to exclude them.
- The guide mentions reviewed plume outlines, but the collection's files hold none.

## Options considered

1. **Count the 34 days as "saw nothing".** Rejected: nobody has looked (0016).
2. **Look at each image by eye.** Rejected: it cannot be repeated or tested.
3. **Search them with the project's own code, once that search has passed a test** on flight
   lines Carbon Mapper searched too, with the rule fixed first. Chosen.

## Decision

### The search

1. **Noise.** A pixel's noise is the larger of the product's uncertainty and the window's own
   spread. The background is the window's median.
2. **Candidate.** Joined pixels above 2 noise units, holding at least 5 joined pixels above 3.
   Its outline is widened by 1 pixel. The 2, the 5 and the 1 are Carbon Mapper's published
   settings for outlining AVIRIS-3 plumes. They outline a plume a person has already placed;
   they do not decide whether one is there.
3. **Whose plume.** A candidate starts at its most upwind strong pixel, using HRRR wind. It
   counts for a landfill only if that point is on the outline or within 500 m and not as close
   to another source: the rule for every other plume. This matters at the two Zanker sites, 375 m
   from each other and 1.3 and 2.2 km from Newby Island.
4. **Found.** The score is the strong pixels' summed excess over the noise of that sum. A
   candidate is a found plume when its score is
   - above 99% of the scores at control places, and
   - above anything at the same landfill on the map turned upside down.
5. **Control places.** The landfill's outline, moved to the nearest spot on the same flight line
   that is at least 3 km from every landfill and 2 km from every plume Carbon Mapper has
   published. There are 70 control images, of 19 distinct places near 11 landfills. One whose
   uncertainty is over twice the landfill's (water, shade) is dropped. So the bar comes from
   places where no plume is known, not from the answers. With this few places, 99% means close
   to the highest score seen at any of them; it is not a measured false-alarm rate of 1 in 100.

### The rate

`Q = IME / L × U10`, with L the outline's longest straight extent and HRRR's 10 m wind. This is
the method in Carbon Mapper's
[L3/L4 algorithm document](https://assets.carbonmapper.org/documents/L3_L4%20Algorithm%20Theoretical%20Basis%20Document_021726.pdf)
(version 3.0.1, Sect. 3, 4 and 7.1), which reports a slope of 1.09 for AVIRIS-3 against metered
releases that were not blind. The wind calibration in `config/quantify.yaml` was made for
Sentinel-2 and is not used. The outline here uses one threshold for the window; Carbon Mapper
combines 72. The rate stays unconfirmed.

### The test and its rule

Only the 40 landfill-days Carbon Mapper also searched, and only plumes it lists from the very
same flight line. The pass table's own yes or no is not used: it drops plumes with no published
rate, and on 2024-04-08 it mixes in another aircraft.

A day counts as "none listed" only when no source lists a plume at or beside the landfill that
day. A day is left out as unclear when its only listed plume could belong to a neighbour, comes
from another flight or satellite, or is on an image that could not be tested. One is left out for
this already: Vasco Road on 2024-04-08, where another aircraft's flight has a plume.

That leaves 22 days with a listed plume (18 of them with a rate) and 17 with none. The 17 are at
seven landfills, and 11 of them at the two Zanker sites, so the result says little about false
finds elsewhere.

| The search must | Rule | With all days tested |
|---|---|---|
| find a plume on days with a listed one | at least 80% | at least 18 of 22 |
| rarely find one on days with none listed | at most 10% | at most 1 of 17 |
| agree on the rate, where both have one | 90% intervals overlap on at least 80% of days | at most 18 days |
| show no large bias in the rate | median ratio between 0.67 and 1.5 | same days |

- **All four must hold.** The false-find line is the strict one: a false find enters a fit as a
  detection, while a missed plume can be allowed for by the detection curve. The 10% is Gate 5's.
- **Not judged** with fewer than 15 days of either kind, or fewer than 40 control places. That
  is not a pass. Neither is having both rates on fewer than 10 days.
- **Rates are compared** on images where every plume beside the landfill is clearly its own and
  has a published rate, so both sums are of the same plumes.
- **What so few days can show.** Even no false find in 17 days leaves a rate of up to about 16%
  possible (one-sided 95%). The report prints the interval beside each share.
- **Carbon Mapper is not the truth.** It removes doubtful plumes, so some "false" finds may be
  real. They still count against the search.

### After the test

- **If it passes,** the 34 days may be searched, each only if its pixel size and software
  version were among those tested. They would enter as a plume source and an instrument of
  their own. They are not the `aircraft` instrument: that curve is for the Global Airborne
  Observatory at about 3 km, and these flight lines are about 3 to 8 km wide, which for this
  camera's 39.5 degree view means heights of roughly 4 to 11 km. A detection limit still has to be
  sourced.
- **Cloud.** The product has no cloud mask and NASA lists no cloud share. That has to be settled
  before any of the 34 days counts as clear.
- **If it fails or cannot be judged,** the 34 days stay out.
- **The thresholds are not changed after the test has run** without a new record.

## What is done

- `mw ingest aviris3` saves NASA's list (no login) and writes `data/interim/aviris3/`: image
  outlines, and each flight line over a landfill with its role and control place. On 2026-12-30:
  1,984 images, 237 flight lines.
- `mw ingest aviris3-windows` saves the wind for the 125 flight lines, then reads a window of each
  image: the outline plus 1.5 km. It uses range reads, never whole files.
- `mw validate aviris3` runs the test on saved windows.
- **The rule and every threshold were fixed before anyone here saw an image.** The archive
  refused the project's expired Earthdata token on 2026-12-30, so the code was first tested on
  small made-up images only. With a new token, `mw ingest aviris3-windows --probe` read a corner
  of one image over 5 km from every landfill, to check units and layout without looking at the
  places the test uses. Then all 195 windows were read, with no failure.

## The test

`mw validate aviris3` ran on 2027-01-02 (UTC), on 84 of 85 images (one had too much of the landfill
masked) and 40 landfill-days, one of them left out as unclear. Report:
`reports/trials/aviris3/aviris3-20270102T080105Z.md`.

| Question | Result | Rule | |
|---|---|---|---|
| Days with a listed plume where the search finds one | 9 of 22 (41%) | at least 80% | fails |
| Days with none listed where the search finds one | 1 of 17 (6%) | at most 10% | meets |
| Days with both rates whose 90% intervals overlap | 4 of 7 | at least 80%, on 10 or more days | fails |
| Median of this search's rate over the published one | 0.34 | 0.667 to 1.5 | fails |

- **The search fails, so NASA's unsearched images do not count as passes.** The 34 landfill-days
  stay out of the pass table and the fits.
- **It sees the large plumes and misses the small ones.** It finds the listed plume on most days at
  Newby Island and Keller Canyon, and on no day at Vasco Road, Yolo Central, Kiefer or Highway 59.
  On the days it misses, the image scores are mostly above those at places with no listed plume
  but below the pass mark, so the signal is there and the search is not sensitive enough.
- **It rarely finds a plume where none is listed:** one day of 17.
- **Its rates run low,** about a third of the published ones.
- **The thresholds stay as they are.** Changing them now would be fitting the search to the answer.
  A better search would need a new record, its rule fixed in advance, and flights this test has
  not used.

## Consequences

- No pass, detection or estimate changes. The website's list of data credits shows every source
  in `config/data_terms.yaml`, so this one joins it at the next publication, marked unconfirmed.
  Nothing else on the site changes. Nothing is written to the footprint or plume
  tables, and the instrument list is unchanged.
- The report goes to `reports/trials/aviris3/` and holds overall counts only (0017). Rows per
  image stay in `data/processed/validation/aviris3/`, which is not committed.
- **Terms.** NASA's data use policy page could not be opened from here, and the licence link on
  the collection's own record is dead. The source is listed as unconfirmed until the owner reads
  the policy.
