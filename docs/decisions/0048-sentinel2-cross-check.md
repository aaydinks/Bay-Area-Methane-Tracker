# 0048: Gate 2, the Sentinel-2 cross-check: what counts as recovered, and the fallback

- **Status:** accepted
- **Date:** 2026-12-18

## Context

Gate 2 asks the Sentinel-2 retrieval to reproduce one plume that Carbon Mapper also shows,
from a scene within a day, with a rate whose interval overlaps Carbon Mapper's. The plan
gives a fallback: if no local plume is large enough on a matching day, reproduce a published
plume to show the retrieval works, and record that no local match exists.

The gate was not built. What existed, and what was missing:

| Piece | State before this record |
|---|---|
| Scene list | Built, for the five studied landfills only |
| Pixels | Built: small windows of L1C scenes from Google's public copy, no login (0012) |
| Two-pass signal, masks, plume grouping | Built, tested on simulated images only |
| Signal to methane | **Missing.** No table (see below) |
| Rate from a plume | Built, for a map already in ppb |
| Wind | HRRR, which covers the United States only |
| A search over Carbon Mapper's plumes | **Missing** |
| A rule for "Sentinel-2 shows the plume" | **Missing** |

**Decision record 0004 was never written.** It was reserved for reading the open pipeline the
project plan names. This record does that job.

### The open pipeline, as read

`github.com/mdolmen/methane-detection`, read at commit `d62b3e3` on 2026-12-18. Its README and
`pyproject.toml` say MIT; the repository has no licence file.

- **Inputs.** L2A surface reflectance from Earth Search's cloud-optimised files, bands 11 and
  12 and the scene classification. This project keeps L1C top-of-atmosphere reflectance, which
  is what the paper uses.
- **Reference scene.** A named no-plume pass of the same satellite. For its example it uses a
  day the paper names.
- **Unit conversion.** No table. It takes one point the paper publishes and draws a straight
  line through it (next section).
- **Its example.** The Hassi Messaoud source in the paper, 3 December 2019 against 4 October
  2019. It is graded on place only: a plume within 1 km of the published point, and none when
  the two days are swapped. It computes no rate.

Nothing was copied. The conversion is a few lines of arithmetic, written again from the
paper's own figures, with the pipeline credited where it is used.

### What the paper publishes

Varon et al. 2021 (Atmos. Meas. Tech. 14:2771, doi:10.5194/amt-14-2771-2021), read on the
journal's page on 2026-12-18:

- **No table and no code.** The signal is turned into a methane column by fitting a radiative
  transfer model; the code is "available upon request".
- **One point of that model.** With the Sun 40° from overhead and the satellite overhead, a
  doubled methane column (0.65 mol/m² more) gives a single-pass signal of −0.029 for
  Sentinel-2A and −0.022 for Sentinel-2B. Nothing is given for Sentinel-2C, launched later.
- **The wind calibration** `U_eff = 0.33 × U10 + 0.45` m/s, made for a plume mask of columns
  above the 95th percentile of a 4 km scene, smoothed with a 3 × 3 median filter.
- **A dated plume with a rate.** Sentinel-2A, 20 November 2019, Hassi Messaoud oil field,
  Algeria (31.6585° N, 5.9053° E): 8.5 ± 5.7 t/hr, with a two-pass single-pixel precision of
  0.13 mol/m². It names no-plume days for Sentinel-2A: 4 October 2019, before the emissions
  began, and 18 September 2020, after they ceased.

## Options considered

1. **Stop at "no table": the gate exits 2 and names the missing input.** Honest, but it
   leaves the published point unused, and the plan's fallback cannot be tried at all.
2. **Build the radiative transfer here** from the public line lists. Rejected: it would be new
   science with nothing to check it against, in a project that publishes no method of its own.
3. **A straight line through the published point,** marked unconfirmed, with the bias stated.
   Chosen. It is the open pipeline's own choice, it can be checked against the paper's dated
   plume, and it makes no number up.
4. **Count a plume as recovered whenever the plume grouping fires at its origin.** Rejected
   after looking at control maps: over landfills the grouping fires on most maps, plume or
   not (see the first run).

## Decision

1. **The unit is one Carbon Mapper plume** attributed to a landfill (inside its outline or its
   buffer), at every landfill in the registry. Each is taken through five questions, and the
   report counts how many remain after each.
2. **A scene within a day.** A Sentinel-2 L1C scene counts when its UTC date is at most one
   day from the plume's and the scene holds the landfill's whole 6 km window. Scenes come from
   Earth Search, searched at each landfill's centre.
3. **Clear enough.** Sen2Cor's clear share over the landfill is at least 0.7, the rule the pass
   table already uses (0014). Where several scenes qualify, the one closest in time is used.
4. **Large enough.** Carbon Mapper's rate is at or above 2,000 kg/hr, the plan's working figure
   for what Sentinel-2 can see. It is a screen, kept unconfirmed in `config/sentinel2.yaml`,
   not a detection curve.
5. **A no-plume reference.** The newest earlier scene of the same satellite on the same orbit
   track, at most 120 days older, with tile cloud of at most 20%, a clear share of at least
   0.95 over the landfill, and no known plume at the landfill within 3 days. A second such
   scene, when there is one, gives a pair of no-plume days.
6. **Recovered means standing out from the controls.**
   - The plume grouping already in `sentinel2/detect.py` is run on the two-pass map. The score
     at a plume is the summed signal, in units of the map's own spread, of the strongest group
     touching the plume's origin (within 500 m, the attribution buffer).
   - Each tested plume has controls scored the same way at the same origin: its own map with
     the sign turned, and the pair of no-plume days both ways up.
   - A plume is recovered only if its score is above 95% of all control scores in the run
     and above every one of its own controls. The first bar alone lets through about one map
     in twenty with no plume, so a recovery alone settles nothing; the report prints that
     figure beside the count.
   - A plume whose origin is outside the crop, or where more than half the pixels within
     500 m are masked, is not tested and is counted as such.
7. **Rates, for recovered plumes only.**
   - **Column:** the straight line through the published point, each pass converted with its
     own satellite and light path, then the reference subtracted, as the paper orders it.
     Scenes of Sentinel-2C get no column and no rate.
   - **Plume mask:** the paper's, because its wind calibration was made for that mask.
   - **Wind:** HRRR at the landfill for the hour of the pass.
   - **Agreement:** Sentinel-2's 90% interval overlaps Carbon Mapper's rate plus or minus
     1.645 times its published error.
8. **The verdict.**
   - **PASS:** at least one plume at or above the limit is recovered and its intervals
     overlap. A recovered plume below the limit cannot pass the gate, because chance alone
     recovers some.
   - **FALLBACK:** no such plume, and the published example is reproduced (next point).
   - **FAIL:** neither.
   - `mw validate gate2` exits 0 on PASS or FALLBACK, 1 on FAIL, and 2 when an input is
     missing (no plume table, no scene list when run with `--offline`).
9. **The fallback example is the paper's dated plume,** not the open pipeline's 3 December
   scene, because only the 20 November plume has a published rate to compare with.
   - Target and references are the days the paper names; the product names were found for
     those days in Earth Search and are fixed in `config/sentinel2.yaml`.
   - Wind is GEOS-FP, the paper's own product, read from NASA's public server
     (`wind/geosfp.py`).
   - Reproduced means: the plume scores above every control against both no-plume days, and
     the rate's 90% interval overlaps the published 8.5 ± 5.7 t/hr.
10. **What is committed.** The report under `reports/validation/gate2/` holds overall counts
    only. The row per plume stays in `data/processed/validation/gate2/`, which is not
    committed (0017). Downloads go to a new raw source, `data/raw/s2gate2/`, with a manifest.
11. **Nothing is confirmed by this record.** The conversion and the limit are `confirmed:
    false`; `ppb_lookup_table` stays unset; the wind calibration in `config/quantify.yaml` is
    untouched. Every rate from this check is provisional.

## First run (2026-12-19 UTC)

Report `reports/validation/gate2/gate2-20261219T072043Z.md`. **Result: FALLBACK.**

| Step | Plumes |
|---|---|
| Carbon Mapper plumes attributed to a landfill (16 landfills) | 648 |
| with a Sentinel-2 scene within a day (132 of them the same day) | 339 |
| with a scene that is clear over the landfill | 317 |
| tested | 312 |
| at or above 2,000 kg/hr | 16 |
| of those, with a clear scene within a day, and tested | 14 |
| recovered by the plume test | 2 |
| of those, at or above the limit | 1 |
| rate intervals that overlap Carbon Mapper's | 0 |

- **No local plume was reproduced.** Fourteen plumes were large enough and had a clear scene
  within a day. One of them, and one plume with no published rate, cleared the plume test.
  Neither is methane as far as the rates can tell: where both rates exist, the bottom of
  Sentinel-2's interval is at least 30 times the top of Carbon Mapper's, which is what a change
  in the ground between two passes looks like.
- **The plume grouping alone cannot tell a plume from the ground at a landfill.** It fired at
  the plume's origin on 277 of 312 plume-day maps, and on 827 of 932 control maps. The
  likely reason, not measured here, is that working faces, cover soil and nearby fields
  change between passes by more than a plume of a few tonnes an hour darkens band 12.
- **This agrees with the detection curve already in the config.** That curve (unconfirmed)
  expects 0.27 of the tested plumes with a rate to be seen, that is, none.
- **The published plume was reproduced.** Against both no-plume days the plume scored about
  1,530, with 94 the largest score on any control. The rate came out at 10.1 t/hr (90%
  interval 6.8 to 20.8) and 12.1 t/hr (8.2 to 25.0) for the two references, against the
  published 8.5 ± 5.7 t/hr. The single-pixel precision was 0.18 mol/m², against the published
  0.13. The wind at the pass was 0.89 m/s.
- **Not read:** one plume's scene is missing from Google's copy; four plumes sit where more
  than half the nearby pixels are masked; 22 had only cloudy scenes; 309 had no scene within
  a day.
- **Seventeen tested plumes were on Sentinel-2C scenes,** which can be searched but not given a
  rate.

**The rule changed once, after a first trial run.** The first trial used only the bar set by
all controls together. Five plumes cleared it, fewer than the fifteen or so that chance would
let through, and three of the five scored below one of their own controls. Decision 6 now
also requires a plume to beat its own controls, which is the rule the published example was
already held to. The verdict was the same under both rules: no rate agreed. That trial's
report is not kept.

## What is still missing, and from whom

- **The paper's radiative transfer table or code,** from its authors (it is offered on
  request). With it the straight line can be replaced and the size of its bias stated. Only
  the owner can ask.
- **A signal-to-column figure for Sentinel-2C.** None is published. Until one is, scenes from
  2025 onward that Sentinel-2C took can be searched for a plume but not given a rate.
- **A detection curve for Sentinel-2 over landfill surfaces.** The limit here is the plan's
  working figure; the curve in `config/instruments.yaml` is for desert and mixed ground.
- **The owner's confirmation** of the two published figures and the wind calibration, which
  were read on the journal page but stay `confirmed: false` until the owner flips them.

## Consequences

- Gate 2 has a report, and the plan's definition of done can cite it.
- The Sentinel-2 retrieval has now run on real scenes, once on a published plume and once
  across the registry.
- A Sentinel-2 detection still never stands alone: it supports a statement about a landfill
  only together with a Carbon Mapper or EMIT plume (PLAN phase 3).
- The website's methods page lists the Gate 2 report once a publication includes it. A met
  fallback is stored as `dry-run`, since the database's result column takes pass, fail or
  dry-run, and the page shows it as "fallback (see note)".
