# Bay Area Landfill Methane Watch

A retrospective tracker that ranks Bay Area (and surrounding) landfills by how persistently they emit methane, and
tests whether recorded repairs are followed by a measurable drop, using only public satellite and
aircraft data. The site is at [bay-area-methane-watch.pages.dev](https://bay-area-methane-watch.pages.dev), and
every figure on it is provisional.

It solves three central issues that aren't currently addressed:

- **Persistence.** Previous and current efforts fail to register persistent detections within
  landfills and casually forget how often one emits. This dashboard takes note of past issues
  and saves them for later.
- **Repair verification.** A before/after test for repairs against control sites, anchored to
  documented repair dates and calibrated with placebo dates. No fingers are pointed, but a
  supposed repair that did not reduce the rate and size of methane emissions is dubious.
- **Reality check.** Site-by-site comparison with operator-reported emissions (EPA GHGRP).

Results are screening indications for investigation, and data arrives with about a 10-30 day lag,
so this is not real-time monitoring; it's more so retrospective reasoning.

## What it covers

Two regions since November 2026: the nine Bay Area counties and the North Valley (San Joaquin,
Stanislaus, Merced, Sacramento and Yolo counties). Beside the methane estimate, each landfill page
shows what its operator reports to EPA (including CO2 from burning landfill gas), site operations
data, regulatory records, and context about its surroundings. CO2 is shown as reported, never
estimated. New sites appear on the review copy before the public site. Section 16 of
[`docs/PLAN.md`](docs/PLAN.md) has the details.

## What it can't tell you

- Why a landfill was emitting. A drop after a repair date followed the repair; nothing here shows
  the repair caused it.
- A landfill's total emissions. Annual figures count only methane above a detection floor, in
  daytime and clear skies.
- Anything small on Sentinel-2, which sees only plumes of about 2 tonnes per hour or more.
- Whether a rule was broken. That is the regulator's call.

## Setup

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 itself.

```bash
make setup            # uv sync --all-extras + pre-commit hooks
cp .env.example .env  # add API credentials
uv run mw --help
make check            # lint, tests, config check
```

Where each credential goes:

| Source | Where |
|---|---|
| Carbon Mapper | `CARBON_MAPPER_API_KEY` in `.env` |
| NASA Earthdata (EMIT) | `~/.netrc`, read by `earthaccess` |
| Copernicus Data Space (Sentinel-2) | `.env` |
| ERA5 | `~/.cdsapirc`, only if ERA5 is the chosen wind product |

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
summaries/          one plain-language note per pull request
web/                the website (see web/README.md)
```

## Running it

Everything goes through the `mw` command. In order:

1. `mw sites build` builds the landfill registry.
2. `mw ingest <source>` downloads one source. `mw ingest --help` lists them.
3. `mw coverage build` makes the pass table: every time an instrument looked at a landfill, plume
   or not.
4. `mw model fit` fits the persistence model.
5. `mw repair run` runs the before/after test on dated records.
6. `mw validate <check>` runs one check of the method. `mw validate --help` lists them.
7. `mw report build --run-id <fit>` builds the report pages, and every page has to pass the wording
   check.

Unbuilt steps exit with code 2 and say which week of the plan they belong to.

`make all` makes the published estimates again from downloads already on disk, with the network
forbidden. [`docs/operations.md`](docs/operations.md) has the full command list with each step's
gate, the rebuild in detail, and the scheduled run that refreshes the review site twice a week.

## Data use

This project is non-commercial. Carbon Mapper data are free for non-commercial use only, and
raw pulls are not redistributed in this repository. See [DATA_TERMS.md](DATA_TERMS.md) for terms.

## License

Code: MIT (see [LICENSE](LICENSE)). Data remain under their providers' terms.
