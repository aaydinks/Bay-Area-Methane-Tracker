# Detection limits beside Carbon Mapper's own (detection-limits-20270102T083824Z, model run fit-20270102T081656Z)

No pass mark, and nothing is changed by this report. The detection curves in `config/instruments.yaml` are assumed from published studies and stay unconfirmed. Carbon Mapper's scene records carry their own figure for each scene (`cm:pod`: the emission rates, in kg/h, detected 10%, 50% and 90% of the time). This report sets the two side by side over the usable passes of the pass table (PLAN 6.5, decision record 0047). Unconfirmed detection curves: PROVISIONAL.

**Carbon Mapper's median 50% rate, as a multiple of the assumed q50: aircraft x1.49, emit x2.25, tanager1 x4.29.** A multiple above 1 means Carbon Mapper rates its scenes as less sensitive than the project assumed.

## Per instrument

| instrument   | usable passes   | with a Carbon Mapper figure   | scenes behind them   | assumed q50, kg/h   | Carbon Mapper 50% rate, median   | 5th to 95th percentile   | median / assumed   | passes above the assumed q50   | passes below   | assumed 90% rate   | Carbon Mapper 90% rate, median   | assumed width w   | Carbon Mapper width, median   |
|:-------------|:----------------|:------------------------------|:---------------------|:--------------------|:---------------------------------|:-------------------------|:-------------------|:-------------------------------|:---------------|:-------------------|:---------------------------------|:------------------|:------------------------------|
| aircraft     | 148             | 40                            | 22                   | 28.6                | 42.7                             | 14.6 to 144              | x1.49              | 70%                            | 30%            | 45.0               | 68.6                             | 0.35              | 0.40                          |
| emit         | 983             | 589                           | 89                   | 603                 | 1,356                            | 980 to 2,311             | x2.25              | 100%                           | 0%             | 1,060              | 2,049                            | 0.44              | 0.35                          |
| sentinel2    | 1334            | 0                             | 0                    | 7,070               | none                             | none                     | none               | none                           | none           | 10,546             | none                             | 0.31              | none                          |
| tanager1     | 222             | 222                           | 59                   | 114                 | 489                              | 121 to 1,478             | x4.29              | 99%                            | 1%             | 200                | 863                              | 0.44              | 0.47                          |

295 cached Carbon Mapper scenes carry the figure. A pass is one landfill on one day for one instrument, so a scene that covers several landfills counts once for each. An instrument's figures are given only when at least 10 of its passes from at least 5 scenes carry one. A pass built from several scenes takes the scene with the lowest 50% rate. Aircraft and Tanager passes are matched to scenes by scene id; EMIT passes come from NASA's scene list and are matched by the second of acquisition. The assumed 90% rate is q50 x exp(1.2816 x w).

By imaging mode, where the scene record names one (figures are given only for a mode with at least 10 passes from at least 5 scenes):

| instrument   | imaging mode         | passes   | scenes   | 50% rate, median   | 5th percentile   | 95th percentile   |
|:-------------|:---------------------|:---------|:---------|:-------------------|:-----------------|:------------------|
| tanager1     | high_sensitivity     | 2        | 1        | not shown          | not shown        | not shown         |
| tanager1     | maximum_sensitivity  | 92       | 31       | 230                | 118              | 788               |
| tanager1     | medium_sensitivity   | 2        | 1        | not shown          | not shown        | not shown         |
| tanager1     | standard_sensitivity | 126      | 26       | 667                | 183              | 2,583             |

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

The passes are those the named fit, fit-20270102T081656Z, was fitted to: 1353 usable passes at 52 landfills, of which 851 carry a Carbon Mapper figure. They are refitted with the fit's own sampler settings and site covariates (north_valley), once as configured (the baseline) and once with each set of curves below. The model takes one curve per instrument, so Carbon Mapper's per-scene figures are turned into one curve in three ways, each from the usable passes in the table above:

- `cm-median`: q50 set to the median of Carbon Mapper's 50% rates; width as configured.
- `cm-median-width`: q50 and width both set to the medians of Carbon Mapper's.
- `cm-average`: the curve through the average of Carbon Mapper's per-pass curves.

In `cm-average` each pass has the model's curve shape through its own 50% rate, with the width that spans its 10% and 90% rates; the curve used is the one through the 10%, 50% and 90% points of their average, which is wider when passes differ. An instrument with fewer than 20 passes carrying a figure keeps its configured curve (here: none). The aircraft figure comes from AVIRIS-3 scenes only and is applied to every aircraft pass.

| instrument   | as configured    | cm-median         | cm-median-width   | cm-average        |
|:-------------|:-----------------|:------------------|:------------------|:------------------|
| aircraft     | q50 28.6, w 0.35 | q50 42.7, w 0.35  | q50 42.7, w 0.40  | q50 41.9, w 0.90  |
| emit         | q50 603, w 0.44  | q50 1,356, w 0.44 | q50 1,356, w 0.35 | q50 1,433, w 0.46 |
| tanager1     | q50 114, w 0.44  | q50 489, w 0.44   | q50 489, w 0.47   | q50 447, w 0.93   |

**The order of the landfills by annual total stayed the same in 0 of 1 refits; the rank correlation with the baseline was at least 0.98.** The largest change in any landfill's median annual total was a factor of 3.26; among landfills with at least one detection it was 2.29. At most 0 landfill(s) moved between an estimate and insufficient data in any one refit. Every landfill's median annual total went up in every refit counted.

| curves          | sampler checks   | rank correlation   | same order   | same top landfill   | medians inside the baseline range   | estimate to or from insufficient data   | annual total, change   | largest change, with a detection   | largest change, no detection   | landfills with an estimate   | their rank correlation   | their order the same   | their annual total, change   |
|:----------------|:-----------------|:-------------------|:-------------|:--------------------|:------------------------------------|:----------------------------------------|:-----------------------|:-----------------------------------|:-------------------------------|:-----------------------------|:-------------------------|:-----------------------|:-----------------------------|
| cm-median       | failed           | 0.95               | no           | yes                 | 45 of 52                            | 16                                      | x1.13 to x10.76        | x2.42                              | x10.76                         | 16                           | 0.96                     | no                     | x1.13 to x2.42               |
| cm-median-width | failed           | 0.96               | no           | yes                 | 44 of 52                            | 16                                      | x1.12 to x6.53         | x2.40                              | x6.53                          | 16                           | 0.95                     | no                     | x1.12 to x2.40               |
| cm-average      | ok               | 0.98               | no           | yes                 | 45 of 52                            | 0                                       | x1.16 to x3.26         | x2.29                              | x3.26                          | 16                           | 0.96                     | no                     | x1.16 to x2.29               |

A change is the refit's median divided by the baseline's, as the smallest and largest value over the landfills. The rank correlation is Spearman's, on the median annual totals. The two largest-change columns give the largest factor, up or down: over the landfills where at least one pass detected a plume, and over those where none did. The last columns repeat the comparison over the landfills that carry an estimate in the baseline: a landfill marked insufficient data has no published figure (decision record 0044). A refit that failed the sampler checks is listed but not counted.

Baseline fit: sampler checks ok. Its median annual totals are within 0.0% of the stored estimates of fit-20270102T081656Z.

The figures for each pass and each landfill are not part of this report. They are written to `data/processed/validation/detection-limits/`, which is not committed.

## Run manifest

```json
{
  "run_id": "detection-limits-20270102T083824Z",
  "created_at": "2027-01-02T08:41:16.716233+00:00",
  "git_sha": "d0c24c99d01f241f669e9959e8a2ff001380d6eb",
  "git_dirty": false,
  "config_sha256": {
    "aviris3.yaml": "6d451e62fad0756b86439fe379dd809519bf8677ebe3e5490847da2e10009fcc",
    "data_terms.yaml": "f2bfe6ee67b9074b805fcc24d89ddac616d000ec3f13bb38eda815bb25b50072",
    "impact.yaml": "04043a72046ae032c34f072d49d808d2b5c5b8961dcc20c1df23c843420def29",
    "instruments.yaml": "69489f61b39d74986a4076169ae3e57b38cbf03007a6a99acda6330698c78894",
    "metrics.yaml": "a75271423d000af7861a110c2fa0841587642bf5204df99e9f5520c68c2e62e0",
    "model.yaml": "bc16f4fb51ee3d3b3b7f5c346a657603949ccfaabb7f3b5cb6c3344137ac55ca",
    "project.yaml": "1ad8a3caca2640ee1d6a40d752a74cc396fc514dcd0b258e93defa6b43665330",
    "quantify.yaml": "b0db0f49668b7bc6d1637ae5096524d1152b0c244190e66b8478ae1d98923217",
    "sentinel2.yaml": "947a54111257819494f5a1011484c0ee023cd3a290d2e4389152e62ef048a6b9",
    "synthetic.yaml": "d108ca66897b1e3798821c65512e9951b17615af0cfe740f0d0dc8b210f87131"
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
    "n_scenes_with_figure": 295,
    "scenes_left_out_unmapped_platform": {},
    "instruments": [
      {
        "instrument": "aircraft",
        "n_usable": 148,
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
        "n_usable": 983,
        "n_with_limit": 589,
        "n_scenes": 89,
        "assumed_q50": 603.0,
        "assumed_w": 0.44,
        "cm_q50_median": 1355.9460788020406,
        "cm_q50_p05": 979.8399168570568,
        "cm_q50_p95": 2310.840725582795,
        "ratio_of_medians": 2.2486667973499843,
        "share_above": 1.0,
        "share_below": 0.0,
        "assumed_q90": 1059.7622670312708,
        "cm_q90_median": 2048.842270026643,
        "cm_w_median": 0.34539287214560954
      },
      {
        "instrument": "sentinel2",
        "n_usable": 1334,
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
        "n_usable": 222,
        "n_with_limit": 222,
        "n_scenes": 59,
        "assumed_q50": 114.0,
        "assumed_w": 0.44,
        "cm_q50_median": 489.3161505407352,
        "cm_q50_p05": 120.78437750263474,
        "cm_q50_p95": 1478.0033338856263,
        "ratio_of_medians": 4.292246934567853,
        "share_above": 0.990990990990991,
        "share_below": 0.009009009009009009,
        "assumed_q90": 200.35306540889695,
        "cm_q90_median": 863.004087524633,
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
        "passes": 92,
        "scenes": 31,
        "median": 229.5241442781,
        "p05": 118.4451438591,
        "p95": 787.8629567422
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
        "passes": 126,
        "scenes": 26,
        "median": 666.8416860039,
        "p05": 182.5850691681,
        "p95": 2582.7473245207
      }
    ],
    "min_passes": 20,
    "min_shown": {
      "passes": 10,
      "scenes": 5
    }
  },
  "model_run": "fit-20270102T081656Z",
  "role": "named",
  "instruments": [
    "aircraft",
    "emit",
    "tanager1"
  ],
  "n_passes": 1353,
  "n_sites": 52,
  "n_passes_with_limit": 851,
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
        "q50_kg_hr": 1355.9460788020406,
        "w": 0.44
      },
      "tanager1": {
        "q50_kg_hr": 489.3161505407352,
        "w": 0.44
      }
    },
    "cm-median-width": {
      "aircraft": {
        "q50_kg_hr": 42.73447880757783,
        "w": 0.3955016826123298
      },
      "emit": {
        "q50_kg_hr": 1355.9460788020406,
        "w": 0.34539287214560954
      },
      "tanager1": {
        "q50_kg_hr": 489.3161505407352,
        "w": 0.4747849663284532
      }
    },
    "cm-average": {
      "aircraft": {
        "q50_kg_hr": 41.85022838792164,
        "w": 0.8979612426729437
      },
      "emit": {
        "q50_kg_hr": 1432.8133222190784,
        "w": 0.45982559984902355
      },
      "tanager1": {
        "q50_kg_hr": 446.89079636880575,
        "w": 0.9312240202806771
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
    "largest_change": 3.256054156697952,
    "largest_change_detected": 2.2930580692958915,
    "largest_change_undetected": 3.256054156697952,
    "lowest_rank_correlation": 0.9799368223341586,
    "status_changes": 0,
    "scenarios": [
      {
        "scenario": "cm-median",
        "diag_ok": false,
        "n_sites": 52,
        "rank_correlation": 0.9538120037565099,
        "same_order": false,
        "same_top": true,
        "inside_baseline_range": 45,
        "status_changes": 16,
        "ratio_min": {
          "E_t_yr": 1.127039611145227,
          "f": 1.0272245338477042,
          "qbar_kg_hr": 0.1925706468915843
        },
        "ratio_max": {
          "E_t_yr": 10.757333759186617,
          "f": 43.32836226251561,
          "qbar_kg_hr": 1.5928260107925043
        },
        "largest_change_detected": 2.4183210058647204,
        "largest_change_undetected": 10.757333759186617
      },
      {
        "scenario": "cm-median-width",
        "diag_ok": false,
        "n_sites": 52,
        "rank_correlation": 0.9587637667548876,
        "same_order": false,
        "same_top": true,
        "inside_baseline_range": 44,
        "status_changes": 16,
        "ratio_min": {
          "E_t_yr": 1.118584252812327,
          "f": 1.035197157225257,
          "qbar_kg_hr": 0.42630126419673425
        },
        "ratio_max": {
          "E_t_yr": 6.533560522526606,
          "f": 23.300055982365073,
          "qbar_kg_hr": 1.735547187247437
        },
        "largest_change_detected": 2.3964157636569907,
        "largest_change_undetected": 6.533560522526606
      },
      {
        "scenario": "cm-average",
        "diag_ok": true,
        "n_sites": 52,
        "rank_correlation": 0.9799368223341586,
        "same_order": false,
        "same_top": true,
        "inside_baseline_range": 45,
        "status_changes": 0,
        "ratio_min": {
          "E_t_yr": 1.157277176340094,
          "f": 0.8968825162011528,
          "qbar_kg_hr": 0.9623956493155166
        },
        "ratio_max": {
          "E_t_yr": 3.256054156697952,
          "f": 2.986314178129597,
          "qbar_kg_hr": 1.723554981278287
        },
        "largest_change_detected": 2.2930580692958915,
        "largest_change_undetected": 3.256054156697952
      }
    ]
  },
  "among_estimated": {
    "cm-median": {
      "n_sites": 16,
      "rank_correlation": 0.9558823529411766,
      "same_order": false,
      "ratio_min": 1.127039611145227,
      "ratio_max": 2.4183210058647204
    },
    "cm-median-width": {
      "n_sites": 16,
      "rank_correlation": 0.9470588235294116,
      "same_order": false,
      "ratio_min": 1.118584252812327,
      "ratio_max": 2.3964157636569907
    },
    "cm-average": {
      "n_sites": 16,
      "rank_correlation": 0.9558823529411766,
      "same_order": false,
      "ratio_min": 1.157277176340094,
      "ratio_max": 2.2930580692958915
    }
  }
}
```
