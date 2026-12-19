# Detection limits beside Carbon Mapper's own (detection-limits-20261219T083611Z, model run fit-20261219T082728Z)

No pass mark, and nothing is changed by this report. The detection curves in `config/instruments.yaml` are assumed from published studies and stay unconfirmed. Carbon Mapper's scene records carry their own figure for each scene (`cm:pod`: the emission rates, in kg/h, detected 10%, 50% and 90% of the time). This report sets the two side by side over the usable passes of the pass table (PLAN 6.5, decision record 0047). Unconfirmed detection curves: PROVISIONAL.

**Carbon Mapper's median 50% rate, as a multiple of the assumed q50: aircraft x1.49, emit x2.08, tanager1 x3.86.** A multiple above 1 means Carbon Mapper rates its scenes as less sensitive than the project assumed.

## Per instrument

| instrument   | usable passes   | with a Carbon Mapper figure   | scenes behind them   | assumed q50, kg/h   | Carbon Mapper 50% rate, median   | 5th to 95th percentile   | median / assumed   | passes above the assumed q50   | passes below   | assumed 90% rate   | Carbon Mapper 90% rate, median   | assumed width w   | Carbon Mapper width, median   |
|:-------------|:----------------|:------------------------------|:---------------------|:--------------------|:---------------------------------|:-------------------------|:-------------------|:-------------------------------|:---------------|:-------------------|:---------------------------------|:------------------|:------------------------------|
| aircraft     | 135             | 40                            | 22                   | 28.6                | 42.7                             | 14.6 to 144              | x1.49              | 70%                            | 30%            | 45.0               | 68.6                             | 0.35              | 0.40                          |
| emit         | 583             | 411                           | 71                   | 603                 | 1,256                            | 980 to 1,752             | x2.08              | 100%                           | 0%             | 1,060              | 1,898                            | 0.44              | 0.35                          |
| sentinel2    | 1321            | 0                             | 0                    | 7,070               | none                             | none                     | none               | none                           | none           | 10,546             | none                             | 0.31              | none                          |
| tanager1     | 205             | 205                           | 54                   | 114                 | 440                              | 121 to 1,894             | x3.86              | 99%                            | 1%             | 200                | 776                              | 0.44              | 0.47                          |

289 cached Carbon Mapper scenes carry the figure. A pass is one landfill on one day for one instrument, so a scene that covers several landfills counts once for each. An instrument's figures are given only when at least 10 of its passes from at least 5 scenes carry one. A pass built from several scenes takes the scene with the lowest 50% rate. Aircraft and Tanager passes are matched to scenes by scene id; EMIT passes come from NASA's scene list and are matched by the second of acquisition. The assumed 90% rate is q50 x exp(1.2816 x w).

By imaging mode, where the scene record names one (figures are given only for a mode with at least 10 passes from at least 5 scenes):

| instrument   | imaging mode         | passes   | scenes   | 50% rate, median   | 5th percentile   | 95th percentile   |
|:-------------|:---------------------|:---------|:---------|:-------------------|:-----------------|:------------------|
| tanager1     | high_sensitivity     | 2        | 1        | not shown          | not shown        | not shown         |
| tanager1     | maximum_sensitivity  | 81       | 29       | 222                | 116              | 496               |
| tanager1     | medium_sensitivity   | 2        | 1        | not shown          | not shown        | not shown         |
| tanager1     | standard_sensitivity | 120      | 23       | 667                | 168              | 2,583             |

## Are the two figures the same kind of thing?

Mostly yes, with differences that matter.

- **Same:** both are points on a detection-probability curve, in kg of methane per hour. Carbon Mapper's API specification defines `cm:pod` as the emission rates that go with given probabilities of detection, in kg/h; its value at 0.5 is the rate detected half the time, which is what the model calls q50. It is not a stated minimum.
- **Conditions:** each assumed curve is one curve for the instrument, taken from a published study elsewhere at a wind of about 3 m/s. Carbon Mapper's figure is worked out for each scene from that scene's background noise, a wind speed and, for Tanager, the pixel size, so it moves from scene to scene. The scene record does not say which wind was used: check with Carbon Mapper.
- **Shape:** the model's curve is a probit in the logarithm of the rate. Carbon Mapper's is a different curve, a little lopsided. The widths above are the probit widths that span its 10% and 90% rates.
- **Where it comes from:** the scene records do not say which measurements Carbon Mapper's curve was fitted to, or whether it stands for a plume being found by the retrieval or for a plume being published after review: check with Carbon Mapper.
- **Scope:** the figure is for the scene as a whole, not for the surface of a landfill.
- **Coverage:** only scene records of the newest processing version carry the figure, so many passes have none (the table gives the counts). Sentinel-2 is not a Carbon Mapper instrument and has no figure.

So the comparison is fair as a size check, and the per-scene spread is real information the model does not use: it has one curve per instrument and no wind term (PLAN 6.2).

## What the estimates do under Carbon Mapper's figures

The passes are those the screening fit, fit-20261219T082728Z, was fitted to: 923 usable passes at 52 landfills, of which 656 carry a Carbon Mapper figure. They are refitted with the fit's own sampler settings and site covariates (north_valley), once as configured (the baseline) and once with each set of curves below. The model takes one curve per instrument, so Carbon Mapper's per-scene figures are turned into one curve in three ways, each from the usable passes in the table above:

- `cm-median`: q50 set to the median of Carbon Mapper's 50% rates; width as configured.
- `cm-median-width`: q50 and width both set to the medians of Carbon Mapper's.
- `cm-average`: the curve through the average of Carbon Mapper's per-pass curves.

In `cm-average` each pass has the model's curve shape through its own 50% rate, with the width that spans its 10% and 90% rates; the curve used is the one through the 10%, 50% and 90% points of their average, which is wider when passes differ. An instrument with fewer than 20 passes carrying a figure keeps its configured curve (here: none). The aircraft figure comes from AVIRIS-3 scenes only and is applied to every aircraft pass.

| instrument   | as configured    | cm-median         | cm-median-width   | cm-average        |
|:-------------|:-----------------|:------------------|:------------------|:------------------|
| aircraft     | q50 28.6, w 0.35 | q50 42.7, w 0.35  | q50 42.7, w 0.40  | q50 41.9, w 0.90  |
| emit         | q50 603, w 0.44  | q50 1,256, w 0.44 | q50 1,256, w 0.35 | q50 1,272, w 0.39 |
| tanager1     | q50 114, w 0.44  | q50 440, w 0.44   | q50 440, w 0.47   | q50 418, w 0.94   |

**The order of the landfills by annual total stayed the same in 0 of 1 refits; the rank correlation with the baseline was at least 0.98.** The largest change in any landfill's median annual total was a factor of 3.03; among landfills with at least one detection it was 1.91. At most 0 landfill(s) moved between an estimate and insufficient data in any one refit. Every landfill's median annual total went up in every refit counted.

| curves          | sampler checks   | rank correlation   | same order   | same top landfill   | medians inside the baseline range   | estimate to or from insufficient data   | annual total, change   | largest change, with a detection   | largest change, no detection   | landfills with an estimate   | their rank correlation   | their order the same   | their annual total, change   |
|:----------------|:-----------------|:-------------------|:-------------|:--------------------|:------------------------------------|:----------------------------------------|:-----------------------|:-----------------------------------|:-------------------------------|:-----------------------------|:-------------------------|:-----------------------|:-----------------------------|
| cm-median       | failed           | 0.96               | no           | yes                 | 49 of 52                            | 15                                      | x1.01 to x4.67         | x1.89                              | x4.67                          | 15                           | 0.96                     | no                     | x1.01 to x1.89               |
| cm-median-width | failed           | 0.97               | no           | yes                 | 49 of 52                            | 15                                      | x1.01 to x4.49         | x1.93                              | x4.49                          | 15                           | 0.96                     | no                     | x1.01 to x1.93               |
| cm-average      | ok               | 0.98               | no           | yes                 | 49 of 52                            | 0                                       | x1.03 to x3.03         | x1.91                              | x3.03                          | 15                           | 0.96                     | no                     | x1.03 to x1.91               |

A change is the refit's median divided by the baseline's, as the smallest and largest value over the landfills. The rank correlation is Spearman's, on the median annual totals. The two largest-change columns give the largest factor, up or down: over the landfills where at least one pass detected a plume, and over those where none did. The last columns repeat the comparison over the landfills that carry an estimate in the baseline: a landfill marked insufficient data has no published figure (decision record 0044). A refit that failed the sampler checks is listed but not counted.

Baseline fit: sampler checks ok. Its median annual totals are within 0.0% of the stored estimates of fit-20261219T082728Z.

The figures for each pass and each landfill are not part of this report. They are written to `data/processed/validation/detection-limits/`, which is not committed.

## Run manifest

```json
{
  "run_id": "detection-limits-20261219T083611Z",
  "created_at": "2026-12-19T08:37:33.561739+00:00",
  "git_sha": "62736c44a3b0d3df29bbda10c19bce13417522cc",
  "git_dirty": false,
  "config_sha256": {
    "data_terms.yaml": "cc38ec93c0bac030269ae12a3924507252587a8b9663a5faaef216bb9015fbff",
    "impact.yaml": "04043a72046ae032c34f072d49d808d2b5c5b8961dcc20c1df23c843420def29",
    "instruments.yaml": "15eb2d691f47f724ce330c497a7be10ea45a218e1fc2ca47d90413ae86bd6bb2",
    "metrics.yaml": "322763d54243581e6b5f195389cfc9312b1e127c9680ecbb08cb69c986dd1e81",
    "model.yaml": "09d68155b9bb6e30307beef1f7f6f81017914717032b163de2b095020907fd32",
    "project.yaml": "5f18cb04f9b62c6a7853b59108678f43ec1f1b0aee04fb0b740939bfa4fc4c9a",
    "quantify.yaml": "b0db0f49668b7bc6d1637ae5096524d1152b0c244190e66b8478ae1d98923217",
    "sentinel2.yaml": "947a54111257819494f5a1011484c0ee023cd3a290d2e4389152e62ef048a6b9",
    "synthetic.yaml": "69785b159e118ff9e7b6128d161851119b966ff20b9d4becf0bf6b72a156a926"
  },
  "versions": {
    "pymc": "6.3.2",
    "pytensor": "3.3.3",
    "numpy": "2.5.3",
    "nutpie": "0.16.11",
    "numba": "0.67.0"
  },
  "numba_fastmath": false,
  "kind": "real",
  "provisional": true,
  "comparison": {
    "n_scenes_with_figure": 289,
    "scenes_left_out_unmapped_platform": {},
    "instruments": [
      {
        "instrument": "aircraft",
        "n_usable": 135,
        "n_with_limit": 40,
        "n_scenes": 22,
        "assumed_q50": 28.6,
        "assumed_w": 0.353,
        "cm_q50_median": 42.73447880757783,
        "cm_q50_p05": 14.594692320034088,
        "cm_q50_p95": 144.13320248005581,
        "ratio_of_medians": 1.4942125457195046,
        "share_above": 0.7,
        "share_below": 0.3,
        "assumed_q90": 44.96095383101525,
        "cm_q90_median": 68.55703642064498,
        "cm_w_median": 0.3955016826123298
      },
      {
        "instrument": "emit",
        "n_usable": 583,
        "n_with_limit": 411,
        "n_scenes": 71,
        "assumed_q50": 603.0,
        "assumed_w": 0.44,
        "cm_q50_median": 1255.9208780662898,
        "cm_q50_p05": 979.8399168570568,
        "cm_q50_p95": 1751.5277588269118,
        "ratio_of_medians": 2.0827875258147426,
        "share_above": 1.0,
        "share_below": 0.0,
        "assumed_q90": 1059.7622670312708,
        "cm_q90_median": 1897.7036203862642,
        "cm_w_median": 0.34539287214560954
      },
      {
        "instrument": "sentinel2",
        "n_usable": 1321,
        "n_with_limit": 0,
        "n_scenes": 0,
        "assumed_q50": 7070.0,
        "assumed_w": 0.312,
        "cm_q50_median": null,
        "cm_q50_p05": null,
        "cm_q50_p95": null,
        "ratio_of_medians": null,
        "share_above": null,
        "share_below": null,
        "assumed_q90": 10545.556310113443,
        "cm_q90_median": null,
        "cm_w_median": null
      },
      {
        "instrument": "tanager1",
        "n_usable": 205,
        "n_with_limit": 205,
        "n_scenes": 54,
        "assumed_q50": 114.0,
        "assumed_w": 0.44,
        "cm_q50_median": 439.810557713892,
        "cm_q50_p05": 120.78437750263474,
        "cm_q50_p95": 1894.1112530645487,
        "ratio_of_medians": 3.857987348367474,
        "share_above": 0.9902439024390244,
        "share_below": 0.00975609756097561,
        "assumed_q90": 200.35306540889695,
        "cm_q90_median": 775.6913574672196,
        "cm_w_median": 0.4747849663284532
      }
    ],
    "by_mode": [
      {
        "instrument": "tanager1",
        "mode": "high_sensitivity",
        "passes": 2,
        "scenes": 1,
        "median": null,
        "p05": null,
        "p95": null
      },
      {
        "instrument": "tanager1",
        "mode": "maximum_sensitivity",
        "passes": 81,
        "scenes": 29,
        "median": 221.8382840063,
        "p05": 115.586080517,
        "p95": 496.0042051535
      },
      {
        "instrument": "tanager1",
        "mode": "medium_sensitivity",
        "passes": 2,
        "scenes": 1,
        "median": null,
        "p05": null,
        "p95": null
      },
      {
        "instrument": "tanager1",
        "mode": "standard_sensitivity",
        "passes": 120,
        "scenes": 23,
        "median": 666.8416860039,
        "p05": 168.1996964911,
        "p95": 2582.7473245207
      }
    ],
    "min_passes": 20,
    "min_shown": {
      "passes": 10,
      "scenes": 5
    }
  },
  "model_run": "fit-20261219T082728Z",
  "role": "screening",
  "instruments": [
    "aircraft",
    "emit",
    "tanager1"
  ],
  "n_passes": 923,
  "n_sites": 52,
  "n_passes_with_limit": 656,
  "covariates": [
    "north_valley"
  ],
  "configured": {
    "aircraft": {
      "q50_kg_hr": 28.6,
      "w": 0.353
    },
    "emit": {
      "q50_kg_hr": 603.0,
      "w": 0.44
    },
    "tanager1": {
      "q50_kg_hr": 114.0,
      "w": 0.44
    }
  },
  "mapped": {
    "cm-median": {
      "aircraft": {
        "q50_kg_hr": 42.73447880757783,
        "w": 0.353
      },
      "emit": {
        "q50_kg_hr": 1255.9208780662898,
        "w": 0.44
      },
      "tanager1": {
        "q50_kg_hr": 439.810557713892,
        "w": 0.44
      }
    },
    "cm-median-width": {
      "aircraft": {
        "q50_kg_hr": 42.73447880757783,
        "w": 0.3955016826123298
      },
      "emit": {
        "q50_kg_hr": 1255.9208780662898,
        "w": 0.34539287214560954
      },
      "tanager1": {
        "q50_kg_hr": 439.810557713892,
        "w": 0.4747849663284532
      }
    },
    "cm-average": {
      "aircraft": {
        "q50_kg_hr": 41.85022838792164,
        "w": 0.8979612426729437
      },
      "emit": {
        "q50_kg_hr": 1271.9721039505607,
        "w": 0.3935163280781142
      },
      "tanager1": {
        "q50_kg_hr": 418.29317002638913,
        "w": 0.9415047606708679
      }
    }
  },
  "kept_configured": [],
  "baseline_refit_gap": 0.0,
  "sensitivity": {
    "baseline_ok": true,
    "n_sites": 52,
    "n_scenarios": 3,
    "n_usable": 1,
    "order_held": 0,
    "largest_change": 3.027322535189446,
    "largest_change_detected": 1.9080339343353923,
    "largest_change_undetected": 3.027322535189446,
    "lowest_rank_correlation": 0.9811320754716981,
    "status_changes": 0,
    "scenarios": [
      {
        "scenario": "cm-median",
        "diag_ok": false,
        "n_sites": 52,
        "rank_correlation": 0.9632032784086058,
        "same_order": false,
        "same_top": true,
        "inside_baseline_range": 49,
        "status_changes": 15,
        "ratio_min": {
          "E_t_yr": 1.0092215172309693,
          "f": 1.0429289269449589,
          "qbar_kg_hr": 0.5514035841071516
        },
        "ratio_max": {
          "E_t_yr": 4.668737137946923,
          "f": 11.80848575903117,
          "qbar_kg_hr": 1.2562027787290315
        },
        "largest_change_detected": 1.8943306413475833,
        "largest_change_undetected": 4.668737137946923
      },
      {
        "scenario": "cm-median-width",
        "diag_ok": false,
        "n_sites": 52,
        "rank_correlation": 0.9654230342354648,
        "same_order": false,
        "same_top": true,
        "inside_baseline_range": 49,
        "status_changes": 15,
        "ratio_min": {
          "E_t_yr": 1.0138188888888968,
          "f": 1.0500062556245846,
          "qbar_kg_hr": 0.8452523700609736
        },
        "ratio_max": {
          "E_t_yr": 4.4868374259621575,
          "f": 6.944567327502154,
          "qbar_kg_hr": 1.312442654492488
        },
        "largest_change_detected": 1.9298139408376909,
        "largest_change_undetected": 4.4868374259621575
      },
      {
        "scenario": "cm-average",
        "diag_ok": true,
        "n_sites": 52,
        "rank_correlation": 0.9811320754716981,
        "same_order": false,
        "same_top": true,
        "inside_baseline_range": 49,
        "status_changes": 0,
        "ratio_min": {
          "E_t_yr": 1.0349596775459344,
          "f": 1.0653348391659476,
          "qbar_kg_hr": 0.845642783896308
        },
        "ratio_max": {
          "E_t_yr": 3.027322535189446,
          "f": 2.887669288045349,
          "qbar_kg_hr": 1.5482294559216911
        },
        "largest_change_detected": 1.9080339343353923,
        "largest_change_undetected": 3.027322535189446
      }
    ]
  },
  "among_estimated": {
    "cm-median": {
      "n_sites": 15,
      "rank_correlation": 0.9571428571428571,
      "same_order": false,
      "ratio_min": 1.0092215172309693,
      "ratio_max": 1.8943306413475833
    },
    "cm-median-width": {
      "n_sites": 15,
      "rank_correlation": 0.9571428571428571,
      "same_order": false,
      "ratio_min": 1.0138188888888968,
      "ratio_max": 1.9298139408376909
    },
    "cm-average": {
      "n_sites": 15,
      "rank_correlation": 0.9571428571428571,
      "same_order": false,
      "ratio_min": 1.0349596775459344,
      "ratio_max": 1.9080339343353923
    }
  }
}
```
