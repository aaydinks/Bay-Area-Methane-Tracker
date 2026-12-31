# The earlier period's fit (earlier-period-20261231T004950Z, model run fit-20261231T004814Z)

No pass mark. This report says what the fit of Carbon Mapper's aircraft passes from before August 2022 rests on (decision record 0060). It is a separate fit of a separate period and changes nothing in the current estimates.

**4 of 22 landfills end with an estimate; 18 are marked insufficient data.** The fit holds 117 usable passes from 2017-06-17 to 2022-05-14, 49 of them with a plume that has a rate.

- Passes for each landfill: 1 to 10, middle value 5.5.
- Calendar months those passes fall in: 1 to 8 for each landfill, 11 in all, over a span of 4.9 years.
- Why landfills have no estimate (one landfill can count under several): too few passes, 16; no pass with a plume, 10; range too wide, 0.
- Sampler checks: ok (largest r-hat 1.0009, smallest effective sample 6696, 0 divergences).

| instrument     | half of plumes seen at, kg/hr (unconfirmed)   | landfills   | passes   | passes with a rated plume   |
|:---------------|:----------------------------------------------|:------------|:---------|:----------------------------|
| aviris_ng      | 21                                            | 19          | 55       | 28                          |
| aviris_ng_high | 34                                            | 10          | 20       | 5                           |
| gao_early      | 42                                            | 14          | 42       | 16                          |

## Passes whose plumes have no rate

On 3 passes at 2 landfills Carbon Mapper lists a plume but gives none of them a rate. The model needs a rate, so such a pass counts as one that saw nothing, by the rule the current period uses. That pulls the emitting share down.

A refit without those passes (sampler checks ok) moved 0 landfills to or from insufficient data. Among the landfills with an estimate, the median annual total became x1.01 to x1.12 of the fit's.

## How to read it

The model takes one emitting share and one typical rate for each landfill over the whole span, and treats each pass as a separate look. The flights came in a few campaign weeks, some of them planned return visits, with sensors, heights and processing that changed between years. The ranges do not cover that. The detection curves are taken from published tests, two of them stretched beyond the heights tested, and none is confirmed. An estimate of this period and the current one are not comparable digit for digit.

The figures for each landfill are not part of this report. They are written to `data/processed/validation/earlier-period/earlier-period-20261231T004950Z.csv`, which is not committed.

## Run manifest

```json
{
  "run_id": "earlier-period-20261231T004950Z",
  "created_at": "2026-12-31T00:49:50.720121+00:00",
  "git_sha": "b750f1f3a0a7883a936db6bd53cccc01e09b6c7f",
  "git_dirty": false,
  "config_sha256": {
    "data_terms.yaml": "4bacd5e852f42be5640d52fe9cabbaeddb1311a125bdcb16032e3ccb1b73ed6b",
    "impact.yaml": "04043a72046ae032c34f072d49d808d2b5c5b8961dcc20c1df23c843420def29",
    "instruments.yaml": "bebbc93367fd5bb4da27ca3d7f15be6e97cdc2f97eb37be931c28bdb80156b4a",
    "metrics.yaml": "9496692380051817ad2cb7a9d1befc9950f7dd75fadebfe618f08a8c3520f122",
    "model.yaml": "928b1bed24e2eae48880fc1ad14a66ab26a5b626a1662cce5e9ae2fe9cc7e18d",
    "project.yaml": "766f46a9db7ed9a02428916ff31be87d23ada11b2f24bf8daa375190cb2888f6",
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
  "model_run": "fit-20261231T004814Z",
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
    "ratio_min": 1.006342132722836,
    "ratio_max": 1.1209599909785024
  }
}
```
