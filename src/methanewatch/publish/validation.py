"""Read the method checks in ``reports/validation`` into rows for the website.

The reports are Markdown written by ``mw validate``; the numbers are read from their text and
their embedded run manifest, never typed in by hand.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

GATE_BY_FOLDER = {"synthetic": "gate3", "holdout": "holdout"}
# Reports that never become a row on the website: UNEP's terms are not confirmed (ADR 0059)
NOT_PUBLISHED = {"unep-plumes"}


def _manifest(text: str) -> dict:
    m = re.search(r"```json\n(\{.*?\n\})\n```", text, re.S)
    return json.loads(m.group(1)) if m else {}


def _title_run_id(text: str) -> str | None:
    m = re.search(r"\(([\w-]+)\)\s*$", text.splitlines()[0])
    return m.group(1) if m else None


def _result(text: str) -> str:
    m = re.search(r"\*\*Result: (PASS|FAIL)\*\*", text)
    return m.group(1).lower() if m else "dry-run"


def _coverage(text: str) -> dict:
    out = {}
    for name, key in (("f", "coverage_f"), ("qbar", "coverage_qbar"), ("E_t_yr", "coverage_e")):
        m = re.search(
            rf"^\| {re.escape(name)} \| ([0-9.]+) \| ([0-9.]+) to ([0-9.]+) \|", text, re.M
        )
        if m:
            out[key] = float(m.group(1))
            out[f"{key}_wilson"] = [float(m.group(2)), float(m.group(3))]
    m = re.search(r"Fits failing diagnostics[^:]*: ([0-9.]+)%", text)
    if m:
        out["diag_fail_frac"] = float(m.group(1)) / 100
    m = re.search(r"(\d+) replicates x (\d+) sites", text)
    if m:
        out["replicates"], out["sites"] = int(m.group(1)), int(m.group(2))
    covs = re.search(r"Site covariates: ([^(\n]+?)\s*(\(|\.?$)", text, re.M)
    if covs and covs.group(1).strip(" .") != "none":
        out["covariates"] = [c.strip() for c in covs.group(1).strip(" .").split(",")]
    return out


def _holdout(text: str) -> dict:
    out = {}
    m = re.search(r"\*\*([0-9.]+)%\*\* of (\d+) site-folds \(target at least (\d+)%\)", text)
    if m:
        out["share_inside"] = float(m.group(1)) / 100
        out["folds"] = int(m.group(2))
        out["target"] = float(m.group(3)) / 100
    return out


# Display names, as on the website (web/src/config.ts)
_INSTRUMENT_LABEL = {
    "sentinel2": "Sentinel-2",
    "emit": "NASA EMIT",
    "tanager1": "Tanager-1",
    "aircraft": "aircraft",
}


# Plain names for site covariates (methanewatch.features)
_COVARIATE_LABEL = {
    "north_valley": "region",
    "closed": "open or closed",
    "ghgrp_reporter": "reports to EPA",
    "log_area": "area",
    "log_dist_neighbor": "distance to the nearest neighbour",
}


def _covariates_note(manifest: dict) -> str:
    """A check that refitted a run with that run's site covariates (ADR 0042) says so."""
    names = [_COVARIATE_LABEL.get(n, n) for n in manifest.get("covariates") or []]
    return f" Refitted with the run's site covariates ({', '.join(names)})." if names else ""


def _real_holdout_note(manifest: dict) -> str:
    """A hold-out run on real detections, and the instruments it left out (ADR 0016)."""

    def names(keys) -> str:
        return ", ".join(_INSTRUMENT_LABEL.get(k, k) for k in sorted(keys))

    note = "Hold-out prediction on real detections."
    if manifest.get("model_run"):
        note += f" It refits the passes of model run {manifest['model_run']}."
    note += _covariates_note(manifest)
    by_region = manifest.get("by_region") or {}
    if by_region:
        parts = [
            f"{region} {r['share_inside']:.0%} of {r['n_site_folds']}"
            + (" site-folds" if i == 0 else "")
            for i, (region, r) in enumerate(by_region.items())
        ]
        note += f" By region: {', '.join(parts)}."
    left = manifest.get("instruments_left_out") or {}
    if left:
        note += f" Left out because no plume search has run on their passes: {names(left)}."
    kept = manifest.get("included_unsearched") or []
    if kept:
        note += f" Kept on purpose although no plume search has run on them: {names(kept)}."
    return note


def _operator(manifest: dict) -> tuple[dict, str]:
    """Counts and a plain note for one comparison with operator-reported methane."""
    res = manifest.get("operator") or {}
    metrics = {
        "years_compared": res.get("n_compared"),
        "outside_range": res.get("n_gaps"),
        "unexplained": len(res.get("undocumented") or []),
    }
    note = "Comparison with the methane operators reported to EPA"
    if manifest.get("model_run"):
        note += f", for model run {manifest['model_run']}"
    note += (
        ". A year outside the model's 90% range is a question to explain, not proof that "
        "either figure is wrong; the check asks that each has a written explanation."
    )
    if metrics["unexplained"]:
        note += f" {metrics['unexplained']} not yet explained."
    return metrics, note


def _sensitivity(manifest: dict) -> tuple[dict, str]:
    """Overall figures and a plain note for the sensitivity runs of one model run (ADR 0041)."""
    res = manifest.get("sensitivity") or {}
    largest = res.get("largest_change")
    usable = [x for x in res.get("scenarios") or [] if x.get("diag_ok")]
    metrics = {
        "scenarios": res.get("n_usable"),
        "same_order": res.get("order_held"),
        "largest_change_factor": None if largest is None else round(largest, 2),
    }
    if usable:
        metrics["lowest_rank_correlation"] = round(min(x["rank_correlation"] for x in usable), 2)
    if res.get("largest_change_detected") is not None:
        metrics["largest_change_factor_with_detection"] = round(res["largest_change_detected"], 2)
    note = "Report only, no pass mark. The passes"
    if manifest.get("model_run"):
        note += f" of model run {manifest['model_run']}"
    note += (
        " are refitted with each detection limit halved and doubled, then with 85% and 70% of "
        "real plumes released. It counts the scenarios in which the order of the landfills by "
        "annual total stays the same, and gives the largest factor by which any landfill's "
        "middle estimate moves."
    )
    if res.get("largest_change_detected") is not None:
        note += (
            " The second factor is for landfills where at least one pass detected a plume; "
            "the others rest on what the passes could have seen and move most."
        )
    note += _covariates_note(manifest)
    failed = (res.get("n_scenarios") or 0) - (res.get("n_usable") or 0)
    if failed:
        note += f" {failed} scenario(s) failed the sampler checks and are not counted."
    if manifest.get("provisional"):
        note += " Provisional: detection curves not yet confirmed."
    return metrics, note


def _detection_limits(manifest: dict) -> tuple[dict, str]:
    """Overall figures and a plain note for the assumed detection limits set beside Carbon
    Mapper's own per-scene figures (ADR 0047). Per-instrument multiples and overall results
    only, as in the report."""
    comparison = manifest.get("comparison") or {}
    res = manifest.get("sensitivity") or {}
    metrics: dict = {
        "carbon_mapper_median_over_assumed": {
            _INSTRUMENT_LABEL.get(r["instrument"], r["instrument"]): round(r["ratio_of_medians"], 2)
            for r in comparison.get("instruments") or []
            if r.get("ratio_of_medians") is not None
        }
    }
    note = (
        "Report only, no pass mark, and nothing is changed by it. The detection limits the "
        "model assumes are set beside the figure Carbon Mapper publishes for each of its own "
        "scenes: the emission rate detected half the time. The first figures give Carbon "
        "Mapper's median over the usable passes as a multiple of the assumed limit; above 1 "
        "means Carbon Mapper rates its scenes as less sensitive than assumed."
    )
    if res:
        usable = [x for x in res.get("scenarios") or [] if x.get("diag_ok")]
        largest = res.get("largest_change")
        metrics |= {
            "refits": res.get("n_usable"),
            "same_order": res.get("order_held"),
            "largest_change_factor": None if largest is None else round(largest, 2),
            "to_or_from_insufficient_data": res.get("status_changes"),
        }
        if usable:
            metrics["lowest_rank_correlation"] = round(
                min(x["rank_correlation"] for x in usable), 2
            )
        if res.get("largest_change_detected") is not None:
            metrics["largest_change_factor_with_detection"] = round(
                res["largest_change_detected"], 2
            )
        note += " The passes"
        if manifest.get("model_run"):
            note += f" of model run {manifest['model_run']}"
        note += (
            " are then refitted with curves taken from Carbon Mapper's figures in three ways. "
            "It counts the refits in which the order of the landfills by annual total stays "
            "the same, and gives the largest factor by which any landfill's middle estimate "
            "moves and the most landfills that move between an estimate and insufficient data."
        )
        note += _covariates_note(manifest)
        failed = (res.get("n_scenarios") or 0) - (res.get("n_usable") or 0)
        if failed:
            note += f" {failed} refit(s) failed the sampler checks and are not counted."
    note += " The assumed limits stay in use and stay unconfirmed."
    if manifest.get("provisional"):
        note += " Provisional: detection curves not yet confirmed."
    return metrics, note


def _reproduce(manifest: dict) -> tuple[dict, str]:
    """Overall figures and a plain note for the repeat check of one model run (ADR 0045)."""
    res = manifest.get("reproduce") or {}
    metrics = {
        "landfills": res.get("n_sites"),
        "figures_compared": res.get("n_figures"),
        "figures_that_differ": res.get("n_different"),
    }
    note = "The passes"
    if manifest.get("model_run"):
        note += f" of model run {manifest['model_run']}"
    note += (
        " were fitted again with the same settings, and every stored figure was compared with "
        "the refit's. A figure counts as the same only if it is equal to the last digit. The "
        "check also confirms the fit's passes are still the ones in the pass table."
    )
    if res.get("passes_same") is False:
        note += " The fit's passes have changed since it was made."
    if res.get("versions_changed"):
        note += " Library versions differ from the ones the fit recorded."
    if manifest.get("provisional"):
        note += " Provisional: detection curves not yet confirmed."
    return metrics, note


def _gate2(manifest: dict) -> tuple[dict, str]:
    """Overall counts and a plain note for Gate 2, the Sentinel-2 cross-check (ADR 0048)."""
    g = manifest.get("gate2") or {}
    keys = {
        "plumes": "plumes",
        "with_scene": "scene_within_a_day",
        "with_clear_scene": "clear_scene",
        "above_limit_with_clear_scene": "large_enough_with_a_clear_scene",
        "tested": "tested",
        "recovered": "recovered",
        "above_limit_intervals_overlap": "rates_that_agree",
    }
    metrics = {label: g.get(key) for key, label in keys.items()}
    note = (
        "Gate 2: does Sentinel-2 show a plume that Carbon Mapper also shows, with a rate whose "
        "range overlaps Carbon Mapper's? Counts are of Carbon Mapper plumes at all landfills."
    )
    status = g.get("status")
    example = g.get("example") or {}
    if status == "fallback":
        note += (
            " No local plume was reproduced. Under the plan's fallback, the method reproduced "
            "a published plume elsewhere with a rate inside the published range."
        )
    elif status == "fail":
        note += " No local plume was reproduced"
        note += (
            f", and the plan's fallback was not met: {example['reason']}."
            if example.get("reason")
            else "."
        )
    if manifest.get("provisional"):
        note += " Provisional: the signal-to-methane conversion and the wind calibration are "
        note += "not yet confirmed."
    return metrics, note


def _placebo(text: str) -> dict:
    out = {}
    m = re.search(r"False-positive rate \(drop or rise\): \*\*([0-9.]+)\*\*", text)
    if m:
        out["false_positive_rate"] = float(m.group(1))
    m = re.search(r"95% Wilson interval: ([0-9.]+) to ([0-9.]+)", text)
    if m:
        out["wilson"] = [float(m.group(1)), float(m.group(2))]
    m = re.search(r"(\d+) usable fits, (\d+) insufficient", text)
    if m:
        out["fits"], out["insufficient"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"in (\d+) independent simulated worlds", text)
    if m:
        out["worlds"] = int(m.group(1))
    m = re.search(r"Gate 5 threshold: ([0-9.]+)", text)
    if m:
        out["threshold"] = float(m.group(1))
    m = re.search(r"drop if P\(decrease\) >= ([0-9.]+)", text)
    if m:
        out["call_probability"] = float(m.group(1))
    return out


def _power(text: str) -> dict:
    rows = re.findall(r"^\|\s+([0-9.]+) \|\s+[0-9.]+ \|\s+([0-9.]+) \|", text, re.M)
    out: dict = {"p_drop_by_factor": {f: float(p) for f, p in rows}, "target": 0.8}
    m = re.search(r"\*\*Minimum detectable effect \(80% power\):\*\* (.+)", text)
    if m:
        out["summary"] = m.group(1).strip()
    return out


def _triple(x: dict | None) -> list[float | None] | None:
    """{"value": v, "interval": [lo, hi]} as [v, lo, hi]."""
    if not x:
        return None
    lo, hi = x.get("interval") or [None, None]
    return [x.get("value"), lo, hi]


def _claim_metrics(block: dict, keys: tuple[str, ...], diff_keys: tuple[str, ...]) -> dict:
    out = {k: v for k, v in block.items() if k.startswith("n_")}
    out["rates"] = {m: {k: _triple(v.get(k)) for k in keys} for m, v in block["rates"].items()}
    out["comparisons"] = {
        m: {**{k: _triple(v.get(k)) for k in diff_keys}, "passed": v["passed"]}
        for m, v in block.get("comparisons", {}).items()
    }
    return out


BAY_AREA_COLUMNS = (
    "true_clear",
    "clear_model",
    "clear_sen2cor",
    "clear_s2cloudless",
    "clear_threshold",
    "tile_cloud_cover",
)


def _cloud_model_rows(md: Path, run_id: str, created: str | None) -> list[dict]:
    """Two rows from the Sentinel-2 cloud model's held-out test (ADR 0013), one per claim.

    The numbers come from the results file beside the report, never from its prose.
    """
    r = json.loads(md.with_suffix(".json").read_text())
    if r.get("rehearsal"):
        return []
    c1, c2 = r["claim1"], r["claim2"]
    m1 = _claim_metrics(
        c1["all_heldout"],
        ("false_usable", "false_unusable"),
        ("false_usable_diff", "false_unusable_diff"),
    )
    m1["west_coast"] = _claim_metrics(
        c1["west_coast"],
        ("false_usable", "false_unusable"),
        ("false_usable_diff", "false_unusable_diff"),
    )
    m1["band_means"] = r.get("band_means")
    # The held-out patches in the Bay Area: too few to test, listed one by one
    m1["bay_area"] = [
        {
            "site": p["roi_id"],
            "date": re.search(r"__(\d{8})T", p["sample_id"]).group(1),
            **{k: p.get(k) for k in BAY_AREA_COLUMNS},
        }
        for p in r.get("bay_area_patches", [])
    ]
    ref = c1["official_test_with_reference"]
    m1["reference"] = {
        "n_patches": ref["n_patches"],
        "rates": {
            m: {k: _triple(v.get(k)) for k in ("false_usable", "false_unusable")}
            for m, v in ref["rates"].items()
            if m in ("model", "unetmobv2_v2")
        },
    }
    m2 = _claim_metrics(
        c2["all_heldout"],
        ("cloud_caused_per_target", "detection_share"),
        ("cloud_caused_diff", "detection_share_diff"),
    )
    m2["amplitude"] = r["amplitude"]["amplitude"]
    ref2 = c2["official_test_with_reference"]
    m2["reference"] = {
        m: {k: _triple(v.get(k)) for k in ("cloud_caused_per_target", "detection_share")}
        for m, v in ref2["rates"].items()
        if m in ("model", "unetmobv2_v2")
    }
    common = {"run_id": run_id, "superseded": False, "created_at": created}
    return [
        {
            **common,
            "report_id": f"{run_id}-claim1",
            "gate": "s2_cloud_usable",
            "result": "pass" if c1["all_heldout"].get("passed") else "fail",
            "metrics": m1,
            "note": "Sentinel-2 cloud model, held-out test (ADR 0013): cloudy windows wrongly"
            " counted as usable.",
        },
        {
            **common,
            "report_id": f"{run_id}-claim2",
            "gate": "s2_cloud_detections",
            "result": "pass" if c2["all_heldout"].get("passed") else "fail",
            "metrics": m2,
            "note": "Sentinel-2 cloud model, held-out test (ADR 0013): false detections caused"
            " by clouds.",
        },
    ]


def _cloud_recent_rows(md: Path, run_id: str, created: str | None) -> list[dict]:
    """One row from the ADR 0014 check of the cloud model on 2025 pilot passes.

    Nothing is published until the blind eye check is scored and a verdict exists. Per-site
    usable-pass counts are published only when the check holds (ADR 0013, ADR 0014).
    """
    r = json.loads(md.with_suffix(".json").read_text())
    if "verdict" not in r:
        return []
    crit = {
        k: {f: v for f, v in c.items() if f not in ("thumbnails", "land_band_means")}
        for k, c in r["criteria"].items()
    }
    metrics = {
        "windows": r["windows"],
        "reference": r["reference"],
        "criteria": crit,
        "verdict": r["verdict"],
    }
    if r["verdict"]["holds"]:
        metrics["per_site_2025"] = r["per_site"]
    return [
        {
            "run_id": run_id,
            "report_id": run_id,
            "gate": "s2_cloud_recent",
            "result": "pass" if r["verdict"]["holds"] else "fail",
            "metrics": metrics,
            "superseded": False,
            "note": "Sentinel-2 cloud model on 2025 pilot passes (ADR 0014): a transfer check"
            " against Sen2Cor and a blind look by eye, not a second held-out test.",
            "created_at": created,
        }
    ]


GATE5_METRICS = (
    "n_sites",
    "n_tried",
    "n_qualified",
    "n_failed_diagnostics",
    "n_judged",
    "n_called",
    "n_independent",
    "min_independent_units",
    "max_false_call_share",
    "call_probability",
)


def _gate5_row(run_id: str, manifest: dict, created: str | None) -> dict:
    """Gate 5 on the real pass schedules (ADR 0039), from the report's run manifest.

    Only overall figures, as in the report. The database's result column takes pass, fail or
    dry-run; "too few passes to judge" is shown as dry-run, with a note that says so.
    """
    g = manifest["gate5"]
    metrics = {k: g[k] for k in GATE5_METRICS}
    metrics["false_call_share"] = g["share_called"]
    metrics["wilson"] = [round(g["wilson_lo"], 3), round(g["wilson_hi"], 3)]
    metrics["instruments"] = [_INSTRUMENT_LABEL.get(k, k) for k in manifest.get("instruments", [])]
    status = "dry-run" if not g["judged"] else "pass" if g["passed"] else "fail"
    note = "Gate 5 on the real pass schedules: fake check dates at the landfills of " + (
        f"model run {manifest['sites_from_fit']}."
        if manifest.get("sites_from_fit")
        else "the chosen sites."
    )
    if not g["judged"]:
        note = (
            "Not judged: too few passes. "
            f"{g['n_independent']} judged fake dates with windows that do not overlap, "
            f"{g['min_independent_units']} needed. " + note
        )
    if manifest.get("provisional"):
        note += " Provisional: detection curves not yet confirmed."
    return {
        "report_id": run_id,
        "gate": "placebo",
        "run_id": run_id,
        "result": status,
        "metrics": metrics,
        "superseded": False,
        "note": note,
        "created_at": created,
    }


def _checked_run(manifest: dict) -> str | None:
    """The model run a check on real passes was run on, when its manifest names one."""
    return manifest.get("model_run") or manifest.get("sites_from_fit")


def _mark_earlier_fits(rows: list[dict], checked: dict[str, str], current: set[str]) -> None:
    """Mark the checks of a model run that no longer supplies the figures as superseded."""
    for row in rows:
        run = checked.get(row["report_id"])
        if run and run not in current:
            row["superseded"] = True
            row["note"] = f"{row['note']} This is a check of an earlier fit, {run}."


def validation_rows(reports_root: Path, current_runs: Iterable[str] = ()) -> list[dict]:
    """One row per method check (two for a repair dry run: placebo and power; two for the
    Sentinel-2 cloud model: one per pre-registered claim).

    ``current_runs`` are the model runs whose figures the publication carries. A check of any
    other model run is marked superseded and says which fit it checked; with none given,
    nothing is marked.
    """
    rows = _rows(reports_root)
    current = {r for r in current_runs if r}
    if current:
        checked = {}
        for md in sorted((reports_root / "validation").glob("*/*.md")):
            text = md.read_text()
            run = _checked_run(_manifest(text))
            if run:
                checked[_title_run_id(text) or md.stem] = run
        _mark_earlier_fits(rows, checked, current)
    return rows


def _rows(reports_root: Path) -> list[dict]:
    rows = []
    for md in sorted((reports_root / "validation").glob("*/*.md")):
        text = md.read_text()
        folder = md.parent.name
        if folder in NOT_PUBLISHED:
            continue
        run_id = _title_run_id(text) or md.stem
        manifest = _manifest(text)
        if manifest.get("period", "current") != "current":
            # The method checks reach the public site, and nothing drawn from the earlier
            # aircraft passes may until their terms are settled (ADR 0060)
            continue
        created = manifest.get("created_at")
        if folder == "s2-cloud-model":
            rows.extend(_cloud_model_rows(md, run_id, created))
            continue
        if folder == "s2-cloud-recent":
            rows.extend(_cloud_recent_rows(md, run_id, created))
            continue
        if folder == "placebo":
            rows.append(_gate5_row(run_id, manifest, created))
            continue
        if folder == "repair-synthetic":
            superseded = "Call rule:" not in text
            note = "Dry run on simulated data, not Gate 5."
            if superseded:
                note = "Earlier call rule (90% interval excludes 0); superseded by ADR 0006."
            rows.append(
                {
                    "report_id": f"{run_id}-placebo",
                    "gate": "placebo",
                    "run_id": run_id,
                    "result": "dry-run",
                    "metrics": _placebo(text),
                    "superseded": superseded,
                    "note": note,
                    "created_at": created,
                }
            )
            power = _power(text)
            if power["p_drop_by_factor"]:
                rows.append(
                    {
                        "report_id": f"{run_id}-power",
                        "gate": "power",
                        "run_id": run_id,
                        "result": "dry-run",
                        "metrics": power,
                        "superseded": superseded,
                        "note": power.get("summary", note),
                        "created_at": created,
                    }
                )
            continue
        gate = GATE_BY_FOLDER.get(folder, folder)
        metrics = (
            _coverage(text) if gate == "gate3" else _holdout(text) if gate == "holdout" else {}
        )
        if gate == "gate3":
            note = "Gate 3: 90% ranges contain the simulated truth 85 to 95% of the time."
            if metrics.get("covariates"):
                note = "Gate 3 with site covariates (ADR 0008)."
        elif gate == "holdout":
            note = (
                _real_holdout_note(manifest)
                if manifest.get("kind") == "real"
                else "Dry run on simulated data, not Gate 4."
            )
        elif gate == "operator":
            metrics, note = _operator(manifest)
        elif gate == "sensitivity":
            metrics, note = _sensitivity(manifest)
        elif gate == "reproduce":
            metrics, note = _reproduce(manifest)
        elif gate == "gate2":
            metrics, note = _gate2(manifest)
        elif gate == "detection-limits":
            metrics, note = _detection_limits(manifest)
        else:
            note = text.splitlines()[0].lstrip("# ").strip()
        rows.append(
            {
                "report_id": run_id,
                "gate": gate,
                "run_id": run_id,
                "result": _result(text),
                "metrics": metrics,
                "superseded": False,
                "note": note,
                "created_at": created,
            }
        )
    return rows
