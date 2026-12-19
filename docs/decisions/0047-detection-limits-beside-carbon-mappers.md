# 0047: The assumed detection limits are set beside Carbon Mapper's own, and stay unconfirmed

- **Status:** accepted
- **Date:** 2026-12-18

## Context

The model needs, for each instrument, the chance of detecting a plume of a given size: a curve
with a middle point `q50` (the rate detected half the time) and a width `w`. The values in
`config/instruments.yaml` were worked out from published studies (0015). None was measured on
this project's scenes, so each is marked `confirmed: false`, and that is the main reason every
published figure is stamped provisional.

Carbon Mapper's scene records now carry a detection figure of their own for each scene. Nobody
had compared the two.

## What Carbon Mapper publishes

Read from the cached pulls (newest: `carbonmapper-20261218T014302Z`) and from Carbon Mapper's
API specification (`api.carbonmapper.org/api/v1/openapi.json`, read 2026-12-18).

- **The field is `cm:pod`,** a property of a scene record in the STAC search. It holds the
  emission rates, in kg/h, that go with stated probabilities of detection; the specification's
  own example is "a 90% probability of detection at an emission rate of 300 kg/h". Every
  record that has it gives three rates: at 10%, 50% and 90%.
- **Two fields go with it.** `cm:pod_model` gives the curve used to work the rates out, as a
  formula in the emission rate (kg/h), the pixel size (m), the wind speed (m/s) and the
  background noise (mmol/m2). `cm:background_noise_sliding_std` is that noise for the scene.
- **Only the newest processing version has it.** All 289 scene records in the collection
  `l2b-ch4-mfa-v3e` carry it; none of the 530 records in the seven older collections does.
  By Carbon Mapper's own instrument code: EMIT 154 scenes, Tanager 73, the AVIRIS-3 aircraft
  62. Scenes from the older aircraft instrument (GAO) have none, and Sentinel-2 is not a
  Carbon Mapper instrument.
- **Three of the Tanager scenes carry a new platform code, `tan-2`.** The pass list does not
  know that code, and which instrument it belongs to is the owner's decision. The check
  counts those scenes, names the code and leaves them out, so its figures rest on 286 scenes.
- **It is a per-scene figure.** Solving the published formula for wind, with each scene's own
  noise and pixel size, gives one wind speed per scene that returns all three published rates
  to rounding error. That confirms the units and the reading of the formula. The wind differs
  from scene to scene: middle value 3.8 m/s for Tanager (5th to 95th percentile 1.7 to 8.1),
  2.9 for EMIT (1.2 to 6.2) and 3.6 for AVIRIS-3 (1.2 to 6.3). This was a one-off calculation
  over all 289 records, with the formulas typed in by hand; the check below does not repeat
  it.
- **Not stated, so still to check with Carbon Mapper:** where the wind speed comes from, which
  measurements the curve was fitted to, and whether "detection" means found by the retrieval
  or published after review.

## Decision

1. **One command, `mw validate detection-limits`,** makes the comparison from what is on disk:
   the cached Carbon Mapper pulls and the pass table. It needs no network.
2. **The comparison is over usable passes.** A scene's instrument is the one its platform code
   stands for in the pass list's own table; a scene under any other code is left out. Each
   usable pass in the pass table is matched to its scene's figure: by scene id for aircraft and Tanager, and by the second of acquisition
   for EMIT, whose passes come from NASA's scene list. A pass built from several scenes takes
   the scene with the lowest 50% rate. Per instrument the report gives the count, the median,
   the 5th to 95th percentile, the share of passes above and below the assumed `q50`, and
   Carbon Mapper's median as a multiple of the assumed `q50`.
3. **Then a named fit is refitted under Carbon Mapper's figures,** with its own passes, sampler
   settings and covariates, as in the sensitivity runs (0041, 0042). The model takes one curve
   per instrument, so the per-scene figures become one curve in three ways:
   - `cm-median`: `q50` is the median of Carbon Mapper's 50% rates; `w` stays as configured;
   - `cm-median-width`: `w` too is Carbon Mapper's, the width that spans its 10% and 90% rates;
   - `cm-average`: the curve through the 10%, 50% and 90% points of the average of the
     per-pass curves. It is wider when passes differ, which is the nearest one curve can come
     to "each pass has its own limit".
   An instrument with fewer than 20 passes carrying a figure keeps its configured curve.
4. **No pass mark, and nothing changes.** The command does not edit `config/instruments.yaml`,
   any `confirmed` flag or the named model runs. The website lists it as "report only".
5. **Carbon Mapper's values stay display-only (0017).** A report holds per-instrument figures
   and overall results. A group's figures are given only when it has at least 10 passes from
   at least 5 scenes, so no figure is one scene's own value. The rows per pass and per
   landfill go to `data/processed/validation/detection-limits/`, which is not committed.
6. **The config values stay unconfirmed until the owner chooses limits with a citation.** This
   record gives the evidence for that choice; it does not make it.

## Result (2026-12-18)

Carbon Mapper rates its scenes as less sensitive than the project assumed, for all three
instruments.

| Instrument | Usable passes | With a figure | Assumed `q50`, kg/h | Carbon Mapper's median | 5th to 95th percentile | Multiple | Passes above the assumed `q50` |
|---|---|---|---|---|---|---|---|
| Aircraft | 135 | 40 | 28.6 | 42.7 | 14.6 to 144 | 1.49 | 70% |
| EMIT | 583 | 411 | 603 | 1,256 | 980 to 1,752 | 2.08 | 100% |
| Tanager | 191 | 191 | 114 | 464 | 120 to 2,290 | 4.07 | 99% |
| Sentinel-2 | 1,321 | 0 | 7,070 | none | none | none | none |

- **Tanager depends on the imaging mode.** The median is 222 kg/h over 81 passes in maximum
  sensitivity mode and 724 kg/h over 106 passes in standard mode. The assumed 114 kg/h came
  from a figure for standard mode.
- **Wind does not explain the gap.** The winds behind Carbon Mapper's figures have middle
  values of 2.9 to 3.8 m/s, near the 3 m/s the assumed curves are for.

Refitting the two named fits (reports `detection-limits-20261219T071303Z` and
`detection-limits-20261219T071318Z`):

| | Official fit (5 landfills, 95 passes) | Screening fit (52 landfills, 909 passes) |
|---|---|---|
| Passes carrying a figure | 67 | 642 |
| Refits that passed the sampler checks | 3 of 3 | 1 of 3 (`cm-average`) |
| Direction | every median annual total up | every median annual total up |
| Largest change, any landfill | factor 3.34 | factor 2.96 |
| Largest change, landfills with a detection | factor 1.88 | factor 1.88 |
| Rank correlation with the baseline, lowest | 0.90 | 0.98 |
| Landfills moving to or from insufficient data | 0 | 0 |
| Landfills that carry an estimate | 2 | 15 |
| Their change | factor 1.01 to 1.88 | factor 1.04 to 1.88 |
| Their rank correlation | 1.00 | 0.99 |

- **Estimates rise, by less than a factor of two where there is a published figure.** A less
  sensitive instrument misses more, so the same detections imply more emitting. The landfills
  that moved most have no detection and so no published estimate (0044).
- **The order barely moves.** Among the landfills with an estimate the official fit's order is
  unchanged; in the screening fit some neighbours swap.
- **Two screening refits failed the sampler checks,** as the "limits doubled" run did in 0042,
  and are not counted. Their figures are listed in the report.

## How far the comparison can be trusted

- **Same kind of figure.** Both are points on a detection-probability curve in kg/h, and
  Carbon Mapper's 50% rate is what the model calls `q50`. It is not a stated minimum.
- **Different conditions.** The assumed curve is one curve per instrument, from studies
  elsewhere at about 3 m/s. Carbon Mapper's is worked out per scene.
- **Different shape.** The model uses a probit curve in the logarithm of the rate. Carbon
  Mapper's records name a Burr link, a little lopsided. Widths here are the probit widths
  that span its 10% and 90% rates.
- **Scene-wide.** The figure is for a whole scene, not for the surface of a landfill.
- **Partial coverage.** About 29% of each fit's passes carry no figure. The aircraft figure comes from AVIRIS-3 scenes only and was applied to every
  aircraft pass, including the older instrument's.
- **One curve per instrument.** The model cannot yet use a limit per pass. `cm-average` is an
  approximation of that, not the thing itself.

## Choices left to the owner

- **Keep the published-study values** and cite this comparison as the reason figures stay
  provisional.
- **Adopt Carbon Mapper's figures** for its three instruments, citing the API specification
  and the pull date. Estimates with a published figure would rise by up to a factor of about
  1.9. Carbon Mapper's written terms should be checked first for this use.
- **Give the model a limit per pass.** This uses the per-scene figures as they are meant, and
  needs a model change and a new coverage check (Gate 3) before any fit is named.

## Consequences

- **The size of the open assumption is now known:** a factor of 1.5 to 4 in `q50`, which moves
  published estimates by less than a factor of two and leaves their order nearly as it was.
- **The check can be rerun** whenever Carbon Mapper adds scenes or changes its curve. It costs
  four fits per named fit, under a minute in all today.
- **The methods page gains a row per report,** marked superseded once another fit supplies the
  figures, like every other check of a fit.
