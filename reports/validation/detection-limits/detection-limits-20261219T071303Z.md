# Detection limits beside Carbon Mapper's own (detection-limits-20261219T071303Z, model run fit-20261209T063654Z)

No pass mark, and nothing is changed by this report. The detection curves in `config/instruments.yaml` are assumed from published studies and stay unconfirmed. Carbon Mapper's scene records carry their own figure for each scene (`cm:pod`: the emission rates, in kg/h, detected 10%, 50% and 90% of the time). This report sets the two side by side over the usable passes of the pass table (PLAN 6.5, decision record 0047). Unconfirmed detection curves: PROVISIONAL.

**Carbon Mapper's median 50% rate, as a multiple of the assumed q50: aircraft x1.49, emit x2.08, tanager1 x4.07.** A multiple above 1 means Carbon Mapper rates its scenes as less sensitive than the project assumed.

## Per instrument

| instrument   | usable passes   | with a Carbon Mapper figure   | scenes behind them   | assumed q50, kg/h   | Carbon Mapper 50% rate, median   | 5th to 95th percentile   | median / assumed   | passes above the assumed q50   | passes below   | assumed 90% rate   | Carbon Mapper 90% rate, median   | assumed width w   | Carbon Mapper width, median   |
|:-------------|:----------------|:------------------------------|:---------------------|:--------------------|:---------------------------------|:-------------------------|:-------------------|:-------------------------------|:---------------|:-------------------|:---------------------------------|:------------------|:------------------------------|
| aircraft     | 135             | 40                            | 22                   | 28.6                | 42.7                             | 14.6 to 144              | x1.49              | 70%                            | 30%            | 45.0               | 68.6                             | 0.35              | 0.40                          |
| emit         | 583             | 411                           | 71                   | 603                 | 1,256                            | 980 to 1,752             | x2.08              | 100%                           | 0%             | 1,060              | 1,898                            | 0.44              | 0.35                          |
| sentinel2    | 1321            | 0                             | 0                    | 7,070               | none                             | none                     | none               | none                           | none           | 10,546             | none                             | 0.31              | none                          |
| tanager1     | 191             | 191                           | 52                   | 114                 | 464                              | 120 to 2,290             | x4.07              | 99%                            | 1%             | 200                | 819                              | 0.44              | 0.47                          |

286 cached Carbon Mapper scenes carry the figure; 3 more under the platform code `tan-2`, which the project has not assigned to an instrument, are left out. A pass is one landfill on one day for one instrument, so a scene that covers several landfills counts once for each. An instrument's figures are given only when at least 10 of its passes from at least 5 scenes carry one. A pass built from several scenes takes the scene with the lowest 50% rate. Aircraft and Tanager passes are matched to scenes by scene id; EMIT passes come from NASA's scene list and are matched by the second of acquisition. The assumed 90% rate is q50 x exp(1.2816 x w).

By imaging mode, where the scene record names one (figures are given only for a mode with at least 10 passes from at least 5 scenes):

| instrument   | imaging mode         | passes   | scenes   | 50% rate, median   | 5th percentile   | 95th percentile   |
|:-------------|:---------------------|:---------|:---------|:-------------------|:-----------------|:------------------|
| tanager1     | high_sensitivity     | 2        | 1        | not shown          | not shown        | not shown         |
| tanager1     | maximum_sensitivity  | 81       | 29       | 222                | 116              | 496               |
| tanager1     | medium_sensitivity   | 2        | 1        | not shown          | not shown        | not shown         |
| tanager1     | standard_sensitivity | 106      | 21       | 724                | 168              | 2,583             |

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

The passes are those the official fit, fit-20261209T063654Z, was fitted to: 95 usable passes at 5 landfills, of which 67 carry a Carbon Mapper figure. They are refitted with the fit's own sampler settings, once as configured (the baseline) and once with each set of curves below. The model takes one curve per instrument, so Carbon Mapper's per-scene figures are turned into one curve in three ways, each from the usable passes in the table above:

- `cm-median`: q50 set to the median of Carbon Mapper's 50% rates; width as configured.
- `cm-median-width`: q50 and width both set to the medians of Carbon Mapper's.
- `cm-average`: the curve through the average of Carbon Mapper's per-pass curves.

In `cm-average` each pass has the model's curve shape through its own 50% rate, with the width that spans its 10% and 90% rates; the curve used is the one through the 10%, 50% and 90% points of their average, which is wider when passes differ. An instrument with fewer than 20 passes carrying a figure keeps its configured curve (here: none). The aircraft figure comes from AVIRIS-3 scenes only and is applied to every aircraft pass.

| instrument   | as configured    | cm-median         | cm-median-width   | cm-average        |
|:-------------|:-----------------|:------------------|:------------------|:------------------|
| aircraft     | q50 28.6, w 0.35 | q50 42.7, w 0.35  | q50 42.7, w 0.40  | q50 41.9, w 0.90  |
| emit         | q50 603, w 0.44  | q50 1,256, w 0.44 | q50 1,256, w 0.35 | q50 1,272, w 0.39 |
| tanager1     | q50 114, w 0.44  | q50 464, w 0.44   | q50 464, w 0.47   | q50 421, w 0.97   |

**The order of the landfills by annual total stayed the same in 1 of 3 refits; the rank correlation with the baseline was at least 0.90.** The largest change in any landfill's median annual total was a factor of 3.34; among landfills with at least one detection it was 1.88. At most 0 landfill(s) moved between an estimate and insufficient data in any one refit. Every landfill's median annual total went up in every refit counted.

| curves          | sampler checks   | rank correlation   | same order   | same top landfill   | medians inside the baseline range   | estimate to or from insufficient data   | annual total, change   | largest change, with a detection   | largest change, no detection   | landfills with an estimate   | their rank correlation   | their order the same   | their annual total, change   |
|:----------------|:-----------------|:-------------------|:-------------|:--------------------|:------------------------------------|:----------------------------------------|:-----------------------|:-----------------------------------|:-------------------------------|:-----------------------------|:-------------------------|:-----------------------|:-----------------------------|
| cm-median       | ok               | 0.90               | no           | yes                 | 4 of 5                              | 0                                       | x1.02 to x3.34         | x1.85                              | x3.34                          | 2                            | 1.00                     | yes                    | x1.02 to x1.85               |
| cm-median-width | ok               | 0.90               | no           | yes                 | 4 of 5                              | 0                                       | x1.01 to x3.23         | x1.88                              | x3.23                          | 2                            | 1.00                     | yes                    | x1.01 to x1.88               |
| cm-average      | ok               | 1.00               | yes          | yes                 | 4 of 5                              | 0                                       | x1.04 to x2.45         | x1.80                              | x2.45                          | 2                            | 1.00                     | yes                    | x1.04 to x1.80               |

A change is the refit's median divided by the baseline's, as the smallest and largest value over the landfills. The rank correlation is Spearman's, on the median annual totals. The two largest-change columns give the largest factor, up or down: over the landfills where at least one pass detected a plume, and over those where none did. The last columns repeat the comparison over the landfills that carry an estimate in the baseline: a landfill marked insufficient data has no published figure (decision record 0044). A refit that failed the sampler checks is listed but not counted.

Baseline fit: sampler checks ok. Its median annual totals are within 0.0% of the stored estimates of fit-20261209T063654Z.

The figures for each pass and each landfill are not part of this report. They are written to `data/processed/validation/detection-limits/`, which is not committed.

## Run manifest

```json
{
  "run_id": "detection-limits-20261219T071303Z",
  "created_at": "2026-12-19T07:13:18.595801+00:00",
  "git_sha": "2b47baddf868bdc226338283fbf9d95f77a8d3b8",
  "git_dirty": false,
  "config_sha256": {
    "data_terms.yaml": "cc38ec93c0bac030269ae12a3924507252587a8b9663a5faaef216bb9015fbff",
    "impact.yaml": "04043a72046ae032c34f072d49d808d2b5c5b8961dcc20c1df23c843420def29",
    "instruments.yaml": "15eb2d691f47f724ce330c497a7be10ea45a218e1fc2ca47d90413ae86bd6bb2",
    "metrics.yaml": "322763d54243581e6b5f195389cfc9312b1e127c9680ecbb08cb69c986dd1e81",
    "model.yaml": "09d68155b9bb6e30307beef1f7f6f81017914717032b163de2b095020907fd32",
    "project.yaml": "a6ca205cb923d2f6a48f31cb6faffa7b0ca30c1f053cd2ed51ffba2e99e2e2b7",
    "quantify.yaml": "b0db0f49668b7bc6d1637ae5096524d1152b0c244190e66b8478ae1d98923217",
    "sentinel2.yaml": "a56d97cb7468c5ca73336ad31e40494f540e12aaeb14c9e05212097955ed3307",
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
    "n_scenes_with_figure": 286,
    "scenes_left_out_unmapped_platform": {
      "tan-2": 3
    },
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
        "n_usable": 191,
        "n_with_limit": 191,
        "n_scenes": 52,
        "assumed_q50": 114.0,
        "assumed_w": 0.44,
        "cm_q50_median": 464.1811157869703,
        "cm_q50_p05": 120.23368587256041,
        "cm_q50_p95": 2290.442778689974,
        "ratio_of_medians": 4.071764173569915,
        "share_above": 0.9895287958115183,
        "share_below": 0.010471204188481676,
        "assumed_q90": 200.35306540889695,
        "cm_q90_median": 818.6735709279465,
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
        "passes": 106,
        "scenes": 21,
        "median": 723.6982218065,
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
  "model_run": "fit-20261209T063654Z",
  "role": "official",
  "instruments": [
    "aircraft",
    "emit",
    "tanager1"
  ],
  "n_passes": 95,
  "n_sites": 5,
  "n_passes_with_limit": 67,
  "covariates": [],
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
        "q50_kg_hr": 464.1811157869703,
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
        "q50_kg_hr": 464.1811157869703,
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
        "q50_kg_hr": 420.53997679089196,
        "w": 0.9673416456870494
      }
    }
  },
  "kept_configured": [],
  "baseline_refit_gap": 0.0,
  "sensitivity": {
    "baseline_ok": true,
    "n_sites": 5,
    "n_scenarios": 3,
    "n_usable": 3,
    "order_held": 1,
    "largest_change": 3.3404157525570906,
    "largest_change_detected": 1.8768467258921893,
    "largest_change_undetected": 3.3404157525570906,
    "lowest_rank_correlation": 0.8999999999999998,
    "status_changes": 0,
    "scenarios": [
      {
        "scenario": "cm-median",
        "diag_ok": true,
        "n_sites": 5,
        "rank_correlation": 0.8999999999999998,
        "same_order": false,
        "same_top": true,
        "inside_baseline_range": 4,
        "status_changes": 0,
        "ratio_min": {
          "E_t_yr": 1.0184180693376255,
          "f": 1.0378179714066609,
          "qbar_kg_hr": 0.6946532507470482
        },
        "ratio_max": {
          "E_t_yr": 3.3404157525570906,
          "f": 6.445422754639028,
          "qbar_kg_hr": 1.0292377824082393
        },
        "largest_change_detected": 1.8469089598157333,
        "largest_change_undetected": 3.3404157525570906
      },
      {
        "scenario": "cm-median-width",
        "diag_ok": true,
        "n_sites": 5,
        "rank_correlation": 0.8999999999999998,
        "same_order": false,
        "same_top": true,
        "inside_baseline_range": 4,
        "status_changes": 0,
        "ratio_min": {
          "E_t_yr": 1.0138899882536438,
          "f": 1.0362501948341383,
          "qbar_kg_hr": 0.6733142731953164
        },
        "ratio_max": {
          "E_t_yr": 3.2283782985192118,
          "f": 6.557187487543109,
          "qbar_kg_hr": 1.0321640650049817
        },
        "largest_change_detected": 1.8768467258921893,
        "largest_change_undetected": 3.2283782985192118
      },
      {
        "scenario": "cm-average",
        "diag_ok": true,
        "n_sites": 5,
        "rank_correlation": 0.9999999999999999,
        "same_order": true,
        "same_top": true,
        "inside_baseline_range": 4,
        "status_changes": 0,
        "ratio_min": {
          "E_t_yr": 1.0397292706392023,
          "f": 1.0590401818139095,
          "qbar_kg_hr": 0.722991955919491
        },
        "ratio_max": {
          "E_t_yr": 2.4543803848987844,
          "f": 4.3938212394925396,
          "qbar_kg_hr": 1.0181999116654699
        },
        "largest_change_detected": 1.801907609850419,
        "largest_change_undetected": 2.4543803848987844
      }
    ]
  },
  "among_estimated": {
    "cm-median": {
      "n_sites": 2,
      "rank_correlation": 0.9999999999999999,
      "same_order": true,
      "ratio_min": 1.0184180693376255,
      "ratio_max": 1.8469089598157333
    },
    "cm-median-width": {
      "n_sites": 2,
      "rank_correlation": 0.9999999999999999,
      "same_order": true,
      "ratio_min": 1.0138899882536438,
      "ratio_max": 1.8768467258921893
    },
    "cm-average": {
      "n_sites": 2,
      "rank_correlation": 0.9999999999999999,
      "same_order": true,
      "ratio_min": 1.0397292706392023,
      "ratio_max": 1.801907609850419
    }
  }
}
```
