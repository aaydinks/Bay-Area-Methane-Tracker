# Bay Area Landfill Methane Watch

A retrospective tracker that ranks Bay Area (and surrounding) landfills by how persistently they emit methane, and
tests whether recorded repairs are followed by a measurable drop, using only public satellite and
aircraft data. It solves three central issues that aren't currently addressed:
**Persistence.** Previous and current efforts fail to register persistent detections within 
landfills and casually forget how often one emits. This dashboard takes note of past issues
and saves them for later.
**Repair verification.** A before/after test for repairs against control sites, anchored to 
  documented repair dates and calibrated with placebo dates. No fingers are pointed, but a
  supposed repair that did not reduce the rate and size of methane emissions is dubious.
**Reality check.** Site-by-site comparison with operator-reported emissions (EPA GHGRP).

Results are screening indications for investigation, and data arrives with about a 10-30 day lag, 
so this is not real-time monitoring; it's more so retrospective reasoning.

**Scope (from November 2026).** Two regions: the nine Bay Area counties and the North Valley
(San Joaquin, Stanislaus, Merced, Sacramento and Yolo counties). Beside the methane estimate, each
landfill gains what its operator reports to EPA (including CO2 from burning landfill gas), site
operations data, regulatory records, and context about its surroundings. CO2 is shown as reported,
never estimated. New sites appear on the review copy before the public site. See section 16 of
[`docs/PLAN.md`](docs/PLAN.md).

## Setup

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 itself.

```bash
make setup            # uv sync --all-extras + pre-commit hooks
cp .env.example .env  # add API credentials
uv run mw --help
make check            # lint, tests, config check
```

Credentials:
- **Carbon Mapper:** `CARBON_MAPPER_API_KEY` in `.env`.
- **NASA Earthdata:** `~/.netrc`, used by `earthaccess` for EMIT.
- **Copernicus Data Space:** `.env`, for Sentinel-2.
- **ERA5:** `~/.cdsapirc`, if ERA5 is the chosen wind product.

## Layout

```
config/             project, instrument, model and impact settings (with citations)
data/registry/      hand-curated sites, repairs and ID crosswalk (tracked)
data/{raw,interim,processed}/   pulls and derived tables (not tracked)
src/methanewatch/   the package; `mw` CLI in cli.py
tests/              fast tests run in CI
notebooks/          00_end_to_end.ipynb reruns the pipeline; scratch/ for exploration
reports/validation/ gate and validation reports
docs/               plan, decision records, technical note, briefing
```

## Pipeline

| Phase | Command | Gate |
|---|---|---|
| Site registry | `mw sites build` | — |
| Ingest | `mw ingest carbonmapper / carbonmapper-co2 / carbonmapper-history / emit / ghgrp / ghgrp-detail / lmop / calenviroscreen / aqs / aqi / webfire / notices / pollutants / nei / climate-trace / plume-notices / whole-site-flights / published-flights / unep-plumes` | — |
| Map layer about the air (context) | `mw context pm25-layer` (writes `web/public/context/`, committed) | — |
| County and air district lines on the map | `mw publish boundaries` (dry run; `--apply` writes the database's `boundaries` table) | public scope and confirmed terms only |
| Overpasses | `mw coverage build`; `mw rebuild` builds the same table from the downloads saved under `data/raw` with the network forbidden (`--through YYYY-MM-DD` reads only downloads started by then; ADR 0046). Both list plumes on a landfill that no pass counts, and warn when a scene list may be missing (`data/interim/plumes_without_pass.parquet`, docs/PLAN.md §18.5) | `mw validate gate1` |
| Cloud over each landfill on EMIT passes | `mw ingest emit-clear` (needs `EARTHDATA_TOKEN`; `--trial` shows the effect at the pilots without it; ADR 0062) | — |
| Sentinel-2 | `mw s2 search …`, `mw s2 site-clear` | `mw validate gate2` |
| Persistence model | `mw model fit`; `mw model fit --period earlier` fits the older aircraft passes apart (ADR 0060), and `mw model earlier-rows` writes its review-only rows | `mw validate synthetic` (85–95% coverage), `mw validate holdout` (checks the official fit; `--run-id` for another), `mw validate operator --run-id <fit>`, `mw validate sensitivity` (refits with the detection limits halved and doubled and with fewer plumes released; no pass mark), `mw validate reproduce` (fits each named run again and requires its stored figures back exactly; `make all` runs `mw rebuild` and then this), `mw validate detection-limits` (sets the assumed detection limits beside Carbon Mapper's own per-scene figures and refits under them; no pass mark, changes nothing), `mw validate earlier-period` (what the fit of the older aircraft passes rests on; no pass mark) |
| Dashboard preview | `mw model demo`, then `mw report build --run-id demo-…` | — (SYNTHETIC, labelled) |
| Repair verification | `mw repair propose` (proposals to check by hand), `mw repair count …` | `mw validate placebo` (Gate 5 on the real passes: false calls at fake dates ≤ 10%, judged only with enough passes; ADR 0039), `mw validate repair-synthetic` (dry run) |
| Report | `mw report build --run-id …` | every page passes the wording check |

Unbuilt steps exit with code 2 and say which week of the plan they belong to.

### Rebuild from saved downloads

`make all` makes the published estimates again from what is on disk, with no downloads:

1. `mw rebuild` builds the site table, the scene tables of NASA EMIT, Sentinel-2 and Carbon Mapper, Sen2Cor's
   clear shares, the pass table and the detections from `data/registry` and the finished downloads under
   `data/raw`. The network is forbidden while it runs: a step that tries to connect fails and is named. Each
   download is checked against the hashes in its manifest. If a source's downloads are not on disk, the pass
   table is not written and the command exits 2 with what is missing; any other failure exits 1.
2. `mw validate reproduce` then fits each named model run again and requires its stored figures back exactly.

`make all THROUGH=2026-12-17` reads only the downloads started by the end of that UTC day, which gives the pass
table as it stood then. It needs `data/raw` and the named fits under `data/processed` (`runs` and `site_estimates`), which are not in the
repository. Decision records 0045 and 0046 say what the two steps do and do not cover.

### Scheduled run

`mw scheduled-run` chains one refresh, the EMIT, Sentinel-2 and Carbon Mapper folders in `datasets/`, a
snapshot of that refresh, its load into the website's database (`SUPABASE_DB_URL` in `.env`) and the switch to
review visibility, then calls `CF_DEPLOY_HOOK_REVIEW` if it is set. It never makes anything public. Nothing
after a failed step runs; a refresh with a failed source stops the run before anything is published. That
includes Sen2Cor's scene classification for new Sentinel-2 passes (ADR 0014): a pass it could not read keeps the
tile cloud figure, and the run stops. It exits 0
when every step ran and 2 when it stopped, and writes the step, the reason and each step's timing to
`data/processed/scheduled/<run_id>.json`. `--no-push` builds the snapshot only. Changes to `datasets/` are left
for review and commit.

The run never fits the model. Its snapshot carries the estimates of the official fit, the checked run named in
`publish.official_model_run` in `config/project.yaml` (now `fit-20261231T015026Z`), but only while that fit's
detections (`data/processed/runs/<run>-detections.parquet`) still equal the refreshed ones for the sites and
instruments it used. Instruments the fit left out, such as Sentinel-2 until its plume search runs, and sites it
does not cover, such as one added to the registry later, are counted in the manifest and not compared. A site
the official fit does not cover has no estimate, unless a second fit is named in `publish.screening_model_run`:
its estimates fill in those sites only, always marked provisional, and a screening fit that no longer matches
its own detections is left out without stopping the run. When the official fit's detections differ, for
example after a new EMIT pass, or when no usable fit is named, the snapshot has no estimates. It is still loaded as a draft, so the database stays active, but it is
not marked review: the review site shows the newest review copy, and it keeps the one with estimates. The run
stops at `review`, says which passes changed, and shows the notification. To bring the review copy up to date,
run `mw model fit`, check the fit, name it in `publish.official_model_run` on `main`, and run the job again.
The run also stops at `review`, leaving a draft, when a plume on a landfill has no scene on file that day, which
means a scene list may be missing. The refresh step's warning says which instrument and how many, and
`data/interim/plumes_without_pass.parquet` names them. If nothing turns out to be missing and the official fit
still matches, mark the draft by hand with `mw publish set-visibility <id> review`. If the fit no longer matches
either, settle the scene list first, then fit again: a draft without estimates is not to be marked review.
Once the registry holds sites of more than one tier, `mw model fit` and `mw repair run` stop until told which
sites to use (`--tier pilot`, or `--site` per site), and the run manifest records the choice. `mw repair run
--fit <run>` draws its control sites from the sites of that fit. Sentinel-2 passes are built only for the tiers
in `coverage.sentinel2_site_tiers` (`pilot`).

On the owner's Mac a launchd job runs it on Mondays and Thursdays at 08:00 (a Mac that is asleep runs it on
waking), so the free database plan never sees seven quiet days. A run that stops before the push still ends
with a read-only `select 1`, so a source outage does not let the project pause; the log line starting
`database:` and `database_touch` in the manifest say whether it got through ("database paused or unreachable"
when not). The job uses the checkout it was written from and runs only while that checkout is on `main`;
otherwise it stops and says so. A stopped run shows a macOS notification; output goes to `~/Library/Logs/methanewatch-scheduled-run.log`. To install, from the checkout:

```bash
git switch main && git pull --ff-only && uv sync --all-extras
uv run mw scheduled-plist --out ~/Library/LaunchAgents/local.methanewatch.scheduled-run.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.methanewatch.scheduled-run.plist
```

`launchctl kickstart gui/$(id -u)/local.methanewatch.scheduled-run` runs it at once;
`launchctl bootout gui/$(id -u)/local.methanewatch.scheduled-run` removes it. Write the job again after moving
the checkout.

## Data use

This project is **non-commercial**. Carbon Mapper data are free for non-commercial use only, and
raw pulls are not redistributed in this repository. See [DATA_TERMS.md](DATA_TERMS.md) for terms.

## License

Code: MIT (see [LICENSE](LICENSE)). Data remain under their providers' terms.
