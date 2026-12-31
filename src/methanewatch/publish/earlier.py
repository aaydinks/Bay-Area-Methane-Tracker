"""The earlier period's estimates as rows for a landfill's page (ADR 0060).

The earlier fit is of another period, with other instruments, so its figures never enter
``site_estimates``: a landfill has one estimate there, the current one. They become rows of
``site_metrics`` instead, under the older passes' own source. That source's terms are not
confirmed, so every row is restricted and reaches review copies only.

``value`` is the median and ``value_text`` the 90% range. A landfill the insufficient-data rule
leaves without a number has one row that says why, and its pass counts.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from methanewatch import schemas
from methanewatch.config import ModelConfig, ProjectConfig, load_model
from methanewatch.ingest.carbonmapper_history import SOURCE
from methanewatch.model import periods
from methanewatch.publish.snapshot import _estimate_rows, _read_json
from methanewatch.scheduled import describe_drift, detections_drift

FILE = "carbonmapper-history-estimate.parquet"
TOTAL = "cm_earlier_total"
SHARE = "cm_earlier_share"
RATE = "cm_earlier_rate"
PASSES = "cm_earlier_passes"
SEEN = "cm_earlier_passes_with_plume"
UNITS = {TOTAL: "t/yr", SHARE: "%", RATE: "kg/hr", PASSES: "count", SEEN: "count"}
# measure -> (column stem of the estimates, factor to its unit)
FIGURES = {TOTAL: ("e_t_yr", 1.0), SHARE: ("f", 100.0), RATE: ("qbar_kg_hr", 1.0)}


class EarlierRunError(ValueError):
    """The named run cannot supply the earlier period's rows."""


def rows(est: pd.DataFrame, run_id: str) -> pd.DataFrame:
    """``site_metrics`` rows for estimates with the published column names."""
    out = []
    for r in est.to_dict("records"):
        figures: dict[str, tuple[float | None, str | None]] = {}
        if r["status"] == "insufficient_data":
            figures[TOTAL] = (None, f"insufficient data: {r['insufficient_reason']}")
        else:
            for metric_id, (stem, factor) in FIGURES.items():
                med, lo, hi = (float(r[f"{stem}_{q}"]) * factor for q in ("med", "lo", "hi"))
                figures[metric_id] = (med, f"{lo:,.0f} to {hi:,.0f}")
        figures[PASSES] = (float(r["n_usable_overpasses"]), None)
        figures[SEEN] = (float(r["n_detections"]), None)
        out += [
            {
                "site_id": r["site_id"],
                "metric_id": metric_id,
                "period": r["period"],
                "source": SOURCE,
                "value": value,
                "value_text": text,
                "unit": UNITS[metric_id],
                "kind": "observed",
                "confirmed": False,  # no detection curve behind it is confirmed
                "source_id": run_id,
                "url": None,
                "pull_id": None,
            }
            for metric_id, (value, text) in figures.items()
        ]
    return schemas.site_metrics.validate(pd.DataFrame(out))


def write(
    project: ProjectConfig, run_id: str | None = None, *, model: ModelConfig | None = None
) -> dict:
    """Write the rows of one run, by default ``publish.earlier_model_run``.

    Stops unless the run is a real fit of the earlier period and its passes are still the ones
    in that period's pass table.
    """
    run_id = run_id or project.publish.earlier_model_run
    if not run_id:
        raise EarlierRunError("no fit is named (publish.earlier_model_run in config/project.yaml)")
    processed = project.resolve(project.paths.processed)
    interim = project.resolve(project.paths.interim)
    manifest_path = processed / "runs" / f"{run_id}.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"missing {manifest_path}; no such model run here")
    manifest = _read_json(manifest_path)
    period = periods.of_run(manifest)
    if period != periods.EARLIER or manifest.get("kind") != "real":
        raise EarlierRunError(f"{run_id} is not a real fit of the earlier period")
    now = period.detections(interim)
    if not now.exists():
        raise FileNotFoundError(f"missing {now}; run `{period.build_step}` first")
    drift = detections_drift(
        pd.read_parquet(processed / "runs" / f"{run_id}-detections.parquet"),
        pd.read_parquet(now),
        manifest["instruments"],
    )
    if drift:
        raise EarlierRunError(
            f"the earlier passes have changed since {run_id}: {describe_drift(drift)}; fit again"
        )
    est = _estimate_rows(processed, run_id, model or load_model())
    table = rows(est, run_id)
    folder = interim / "site_metrics"
    folder.mkdir(parents=True, exist_ok=True)
    path: Path = folder / FILE
    table.to_parquet(path)
    return {
        "run": run_id,
        "period": str(est["period"].iloc[0]),
        "sites": len(est),
        "with_an_estimate": int((est["status"] != "insufficient_data").sum()),
        "rows": len(table),
        "wrote": str(path),
    }
