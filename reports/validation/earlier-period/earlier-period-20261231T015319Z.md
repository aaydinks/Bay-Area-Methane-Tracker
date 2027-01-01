# The earlier period's fit (earlier-period-20261231T015319Z, model run fit-20261231T015119Z)

No pass mark. This report says what the fit of Carbon Mapper's aircraft passes from before August 2022 rests on (decision record 0060). It is a separate fit of a separate period and changes nothing in the current estimates.

**4 of 22 landfills end with an estimate; 18 are marked insufficient data.** The fit holds 117 usable passes from 2017-06-17 to 2022-05-14, 49 of them with a plume that has a rate.

- Passes for each landfill: 1 to 10, middle value 5.5.
- Calendar months those passes fall in: 1 to 8 for each landfill, 11 in all, over a span of 4.9 years.
- Why landfills have no estimate (one landfill can count under several): too few passes, 16; no pass with a plume, 10; range too wide, 0.
- Sampler checks: ok (largest r-hat 1.0010, smallest effective sample 6107, 0 divergences).

| instrument     | half of plumes seen at, kg/hr (unconfirmed)   | landfills   | passes   | passes with a rated plume   |
|:---------------|:----------------------------------------------|:------------|:---------|:----------------------------|
| aviris_ng      | 21                                            | 19          | 55       | 28                          |
| aviris_ng_high | 34                                            | 10          | 20       | 5                           |
| gao_early      | 42                                            | 14          | 42       | 16                          |

## Passes whose plumes have no rate

On 3 passes at 2 landfills Carbon Mapper lists a plume but gives none of them a rate. Such a pass counts as a detection of unknown size, by the rule the current period uses (decision record 0064).

A refit without those passes (sampler checks ok) moved 0 landfills to or from insufficient data. Among the landfills with an estimate, the median annual total became x0.97 to x1.00 of the fit's.

## How to read it

The model takes one emitting share and one typical rate for each landfill over the whole span, and treats each pass as a separate look. The flights came in a few campaign weeks, some of them planned return visits, with sensors, heights and processing that changed between years. The ranges do not cover that. The detection curves are taken from published tests, two of them stretched beyond the heights tested, and none is confirmed. An estimate of this period and the current one are not comparable digit for digit.

The figures for each landfill are not part of this report. They are written to `data/processed/validation/earlier-period/earlier-period-20261231T015319Z.csv`, which is not committed.

## Run manifest

```json
{
  "run_id": "earlier-period-20261231T015319Z",
  "created_at": "2026-12-31T01:53:19.616569+00:00",
  "git_sha": "05a6c4ac8d7af30fc77f412c954d479d43c01a36",
  "git_dirty": false,
  "config_sha256": {
    "data_terms.yaml": "a80ffda4964dd87b65616d099ecff2023eec7aa6394b25ffc964419cf08bd72c",
    "impact.yaml": "04043a72046ae032c34f072d49d808d2b5c5b8961dcc20c1df23c843420def29",
    "instruments.yaml": "69489f61b39d74986a4076169ae3e57b38cbf03007a6a99acda6330698c78894",
    "metrics.yaml": "9303b6db4418d7421f682a5ca8d8c6ccdf2562d7eef96591a442cc9770953a1e",
    "model.yaml": "bc16f4fb51ee3d3b3b7f5c346a657603949ccfaabb7f3b5cb6c3344137ac55ca",
    "project.yaml": "08857525d8d0b1db7716c7c50021204cb54c76262164edfc1f680b0a49d8ecfe",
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
  "model_run": "fit-20261231T015119Z",
  "period": "earlier",
  "provisional": true,
  "n_passes": 117,
  "n_sites": 22,
  "n_estimates": 4,
  "passes_per_site": [
    1,
    10
  ],
  "why_insufficient": {
    "too few passes": 16,
    "no pass with a plume": 10,
    "range too wide": 0
  },
  "n_unrated_passes": 3,
  "without_unrated": {
    "diag_ok": true,
    "status_changes": 0,
    "ratio_min": 0.965143263157451,
    "ratio_max": 0.9987684862030539
  }
}
```
