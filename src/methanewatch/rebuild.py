"""Rebuild the pass table from the downloads already on disk, with the network forbidden.

``mw refresh`` downloads each source again and then builds the interim tables. This module
does the second half only (decision record 0046): it reads ``data/registry`` and the finished
pulls under ``data/raw`` and writes the same tables to ``data/interim``. It is what
``make all`` runs before the repeat check of the named fits, so a published figure can be
traced from the saved downloads to the pass table to the fit.

Steps, in order:

- ``sites``: the site table and the neighbouring sources, from the registry.
- ``emit``, ``sentinel2``, ``carbonmapper``: each source's scene footprints (and Carbon
  Mapper's plumes) from every finished pull of that source. Each pull's files are checked
  against the hashes in its manifest first.
- ``s2_site_clear``: Sen2Cor's clear share for each Sentinel-2 pass, from the saved windows.
- ``emit_site_clear``: the clear share over each landfill for each EMIT pass, from the saved
  windows (ADR 0062). With no finished pull of windows, EMIT passes keep their scene figure.
- ``coverage``: the pass table, the attributed plumes and the detections.
- ``features``: the site traits the repeat check needs to rebuild a fit's covariates.

Rules:

- **No network.** Every step runs under ``offline.no_network``. A step that tries to connect
  fails, and its name is reported. Nothing is taken from an earlier table instead.
- **Nothing is written under ``data/raw``.**
- **A source whose downloads are not on disk is reported as missing**, with what is missing
  and the command that would fetch it. The pass table is then not built at all: a table
  without that source's passes would look complete and not be.
- **Every source is tried** even after one fails, so one run lists every problem.
- ``through`` rebuilds the table as it stood at an earlier time: only pulls started at or
  before it are read. Saved Sen2Cor windows are filed by landfill and scene, not by time, so
  they are used whenever they exist. Saved EMIT windows are used only from pulls that old.

Each run writes a manifest to ``data/interim/rebuild/``.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from datetime import datetime
from typing import Any

from methanewatch import features, offline
from methanewatch.config import ProjectConfig
from methanewatch.coverage import build as coverage
from methanewatch.ingest import pipeline
from methanewatch.provenance import PullChanged, new_id, run_manifest, utcnow

# How a step can end. MISSING: its saved downloads are not on disk. NETWORK: it tried to
# connect. FAILED: anything else (a changed file, a code the build does not know, a bug).
OK, MISSING, NETWORK, FAILED, NOT_RUN = "ok", "missing", "network", "failed", "not-run"
SOURCES = ("emit", "sentinel2", "carbonmapper")


def _sites(project: ProjectConfig) -> dict[str, Any]:
    from methanewatch.sites import registry

    sites = registry.build_project_registry(project)
    if sites.empty:
        raise FileNotFoundError("no site boundary polygons in data/registry/sites.geojson")
    return {"sites": len(sites)}


def _s2_site_clear(project: ProjectConfig) -> dict[str, Any]:
    from methanewatch.sentinel2 import siteclear  # reads rasters; keep it out of the import

    return siteclear.pull(project, offline=True)


def _emit_site_clear(project: ProjectConfig, **pulls: Any) -> dict[str, Any]:
    from methanewatch.ingest import emit_clear  # reads rasters; keep it out of the import

    return emit_clear.build(project, **pulls)


def _features(project: ProjectConfig) -> dict[str, Any]:
    return {"sites": len(features.write_site_features(project))}


def _outcome(exc: Exception) -> str:
    if isinstance(exc, offline.NetworkForbidden):
        return NETWORK
    if isinstance(exc, PullChanged):
        return FAILED
    return MISSING if isinstance(exc, FileNotFoundError) else FAILED


def exit_code(manifest: dict[str, Any]) -> int:
    """0 when every step ran; 2 when the only problem is downloads that are not on disk; 1
    for anything else, including a step that tried to use the network."""
    outcomes = {s["outcome"] for s in manifest["steps"].values()} - {OK, NOT_RUN}
    if not outcomes:
        return 0
    return 2 if outcomes == {MISSING} else 1


def run(project: ProjectConfig, *, through: datetime | None = None) -> dict[str, Any]:
    """Build every interim table of the pass table from disk. ``manifest["ok"]`` is False if
    any step did not run to the end; the pass table is written only when all before it did."""
    started = utcnow()
    interim = project.resolve(project.paths.interim)
    out = interim / "rebuild"
    out.mkdir(parents=True, exist_ok=True)
    rebuild_id, n = new_id("rebuild", started), 1
    while (out / f"{rebuild_id}.json").exists():  # ids are per second; never overwrite one
        n += 1
        rebuild_id = f"{new_id('rebuild', started)}-{n}"
    steps: dict[str, dict[str, Any]] = {}

    with offline.no_network() as guard:

        def step(name: str, needs: tuple[str, ...], fn: Callable[..., dict], **kwargs: Any) -> None:
            blocked = [s for s in needs if steps[s]["outcome"] != OK]
            if blocked:
                steps[name] = {"outcome": NOT_RUN, "error": f"needs {', '.join(blocked)}"}
                return
            guard.step = name
            try:
                steps[name] = {"outcome": OK, **fn(project, **kwargs)}
            except Exception as exc:  # report every step; the exit code tells them apart
                steps[name] = {"outcome": _outcome(exc), "error": f"{type(exc).__name__}: {exc}"}

        pulls = {"through": through, "verify": True}
        step("sites", (), _sites)
        step("emit", (), pipeline.write_emit, **pulls)
        step("sentinel2", (), pipeline.write_sentinel2, **pulls)
        step("carbonmapper", (), pipeline.write_carbonmapper, **pulls)
        step("s2_site_clear", ("sites", "sentinel2"), _s2_site_clear)
        step("emit_site_clear", ("sites", "emit"), _emit_site_clear, **pulls)
        shares = ("s2_site_clear", "emit_site_clear")
        step("coverage", ("sites", *SOURCES, *shares), coverage.build)
        step("features", ("sites",), _features)

    manifest = run_manifest(
        rebuild_id,
        extra={
            "kind": "rebuild",
            "started_at": started.isoformat(),
            "through": through.isoformat() if through else None,
            "network": "forbidden",
            "steps": steps,
            "ok": all(s["outcome"] == OK for s in steps.values()),
        },
    )
    path = out / f"{rebuild_id}.json"
    path.write_text(json.dumps(manifest, indent=2, default=str))
    shutil.copyfile(path, out / "latest.json")
    return manifest
