# 0060: The older aircraft passes get a fit of their own period, kept in review copies

- **Status:** accepted (amends [0035](0035-older-aircraft-passes.md), decisions 1 and 3 and the
  section on what it would take)
- **Date:** 2026-12-30

## Context

Carbon Mapper's API serves aircraft campaigns flown before the project's window opens on
2022-08-01. Decision 0035 counts them for each landfill and year and keeps them out of the
model. It named what was missing: a sourced detection curve for each instrument, and either a
model term for the period or a separate fit. The owner has now asked for these passes to be
used, so that each landfill has a history.

The parts of the three papers 0035 named that bear on detection were read on 2026-12-30:

- Conrad et al. 2023, RSE 288:113499, the open-access copy on EarthArXiv: Sect. 2.1.3, 2.4, 3.1
  and 4, and Table 2. Its supplement was not read.
- Ayasse et al. 2023, AMT 16:6065: Sect. 2.1, 3.4 and 4.
- Duren et al. 2019, Nature 575:180: the text around Fig. 2, and Sect. S2.3 to S2.6 and S3.1 of its
  Supplementary Information.

## What the papers support

The scenes list a pixel size but no flying height. Both sensors see about 1 m of ground for each
1000 m of height (Conrad Sect. 2.1.3: 3 m at 3000 m, 8 m at 8000 m; Ayasse Sect. 2.1: 3 m at
about 3 km), so the height is read from the pixel. This is an inference, not a listed value.

| Instrument here | Passes | Pixels flown | What was tested |
|---|---|---|---|
| AVIRIS-NG, 2017, 2018, 2020 | 55 | 1.9 to 3.3 m | 143 releases at 430 to 3800 m (Conrad Sect. 2.4). Curve as a function of rate, wind and height (Table 2): 21 kg/hr at 50% and 33 at 90%, at 3000 m and 3 m/s |
| AVIRIS-NG, spring 2022 | 20 | 4.8 to 5.3 m | Nothing at this height. The authors extrapolate their own function to 8000 m (53 and 84 kg/hr) and say so (Sect. 4) |
| Global Airborne Observatory, 2020 and 2021 | 42 | 4.5 m (33 passes), 3.5 m (9) | 90% at 45 kg/hr with 3 m pixels, mean wind 2.5 m/s (Ayasse Sect. 3.4). One point only, and no height dependence |

Duren et al. give 2 to 10 kg/hr as a "typical detection limit" at 3 km (Fig. 2). That is the
smallest plume seen, not a rate at a stated probability, so it is not used. Their survey flew
mostly at 3 km with 3 m pixels, which is where Conrad's function was tested.

## Decision

1. **A separate fit of a separate period.** `mw model fit --period earlier` runs the existing
   model on the older passes alone: the same priors, floor, region term, sampler settings,
   diagnostics and insufficient-data rule. The two periods share no pass, plume or instrument,
   so neither can move the other. The run manifest names the period.
2. **Three instrument keys** in `config/instruments.yaml`, marked `period: earlier`. A fit of
   one period refuses the other's keys. All three curves are `confirmed: false`:

   | Key | q50 (kg/hr) | w | How it was derived |
   |---|---|---|---|
   | `aviris_ng` | 21 | 0.353 | Conrad's 50% and 90% points at 3000 m and 3 m/s; w = ln(33/21) / 1.2816 |
   | `aviris_ng_high` | 34 | 0.358 | Conrad's function at 5100 m and 3 m/s: 34.3 and 54.2 kg/hr. Extrapolated |
   | `gao_early` | 42 | 0.353 | Ayasse's 45 kg/hr scaled to 4.5 m pixels with the height exponent in Conrad's function, 45 x (4.5/3)^(1.91/1.99) = 66 at 90%; width from AVIRIS-NG. Hybrid and extrapolated |

   AVIRIS-NG scenes with pixels over 3.8 m, the highest flight tested, take the second key. Partial
   detections are excluded, as in decision 0015. Release probability is 1.0 by assumption.
   The fallback measurement error is the current aircraft value (0.53); no pass needs it,
   because every older rate is listed with its own error.
3. **Passes and detections by the current rules**, in
   `data/interim/carbonmapper_history/overpasses.parquet` and `detections.parquet`, written by
   `mw ingest carbonmapper-history`. The coverage step's own functions build them. The current
   tables' schemas refuse the new keys.
4. **Rates are kept, for the fit only.** This changes decision 0035, which kept no rate past the
   raw pull. `detections.parquet` holds a total for each pass. The plume table and the yearly
   counts still hold none. No rate is published, and the terms are unchanged.
5. **A plume with no listed rate is treated as the current pipeline treats it:** it is left out,
   so a pass whose only plumes have none counts as a pass that saw nothing. The table counts
   such plumes, and the report shows what a refit without those passes changes.
6. **Plumes are summed as listed.** In 22 of the 138 cases where a flight line has plumes on a
   landfill, the list mixes two processing versions. Most of these are different plumes, but
   some are probably one plume listed twice: three pairs across versions start within 10 m of
   each other, and pairs across versions are close together (under 150 m) more often than pairs
   within one, 19% against 12%.
   The lists do not say which are repeats, so no plume is dropped. The bound: keeping one
   version only would lower the average pass total by 5%, and dropping plumes within 150 m of a
   larger one by 6%. For one pass the first would halve it.
7. **Review copies only.** `mw model earlier-rows` writes the estimates of
   `publish.earlier_model_run` as `site_metrics` rows of source `carbonmapper-history`, whose
   terms are unconfirmed, so every row is restricted. The kind is `observed`, the nearest of the
   three the database allows. The page shows them under their own heading, below the yearly
   counts, saying it is a different period and not comparable digit for digit.
   - `mw publish build` refuses an earlier fit as a landfill's estimate.
   - A report on an earlier fit is never listed among the website's method checks.
   - `mw model earlier-rows` stops when the older passes have changed since the fit.
8. **Checks:** the repeat check and the sensitivity runs take the run as they take any other.
   `mw validate earlier-period` reports what the fit rests on. The hold-out, operator and
   detection-limit checks refuse it, because they read the current period's tables.

## What the first fit shows

`fit-20261231T004814Z`, 117 passes at 22 landfills, 2017-06-17 to 2022-05-14:

- **4 of 22 landfills get an estimate.** The other 18 are insufficient data: 16 have fewer than 8
  passes, and two have enough passes but no plume. The rule was not loosened.
- **Passes for each landfill run from 1 to 10,** in 11 calendar months over five years. No 2016
  scene covers a landfill well enough to count.
- **Sampler checks passed** (largest r-hat 1.0009, smallest effective sample 6,696, no
  divergences), and the repeat check gave all 264 figures back exactly.
- **Three passes at two landfills** have a plume but no rate. Without them, the medians of the four estimates rise by 1% to 12%.
- **Sensitivity:** halving or doubling every detection limit moves a median annual total by at
  most a factor of 1.14. If only 70% of real plumes were listed, it would move by up to a factor of 1.71.
- **The current fits did not move:** the repeat check on both named fits gave every figure back
  exactly from this branch.

## Weaknesses

- **Few passes, close together.** The model treats each pass as a separate look. These came in a
  few campaign weeks, some as planned return visits, so the ranges are too narrow.
- **One share and one rate for five years.** A landfill that changed between 2017 and 2022 is
  averaged.
- **Two of the three curves are extrapolated.** The releases were in Wyoming and Texas, over
  ground unlike a Bay Area landfill. Most October 2017 lines have 2 m pixels and saw smaller
  plumes than their curve says.
- **"Searched" is an assumption.** The scene list does not say that each scene was searched for
  plumes.
- **Processing changed.** Plumes and rates come from two processing versions and two
  providers. Whether their rates agree has not been checked.

## Options turned down

- **Add the passes to the current fit with a term for the period.** It would move the current
  estimates, and with a few older passes at each landfill the term would be poorly known.
- **Reuse the `aircraft` key.** It stands for later flights at another height and processing.
- **Leave out the extrapolated instruments.** Defensible, but the authors publish the same
  extrapolation themselves, and doubling every limit barely moves the result.
- **A new kind or table in the database.** It would need a migration for figures that no public
  page may show.

## Consequences

- A review copy shows 4 landfills a range for the earlier period, and the other 18 the reason
  they have none.
- The older passes must be fitted again when the registry's outlines or the older lists change.
- Whether any of this may be shown in public waits on Carbon Mapper's answer (0035, decision 7).
  The question must now cover estimates as well as counts.
- **Also found** (settled since by 0064, for both periods)**:** the current fits treat unrated plumes the same way, and there it matters more. On
  29 of the 176 usable current passes with an assigned plume, no plume has a rate, so all 29
  count as passes that saw nothing. This record changes nothing there. It needs its own
  decision.
