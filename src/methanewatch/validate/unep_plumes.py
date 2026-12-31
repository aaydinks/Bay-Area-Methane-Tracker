"""UNEP's plume list against the project's own passes and plumes (decision record 0059).

How often does UNEP list a plume at a landfill on a day the project recorded none? For every day
UNEP lists a plume at a landfill, from one satellite, the check asks:

1. What does the project hold for that satellite, landfill and day (``OUTCOMES``)? A pass
   recorded with a plume, a pass recorded with none (a possible missed detection), a pass set
   aside as unusable, a scene held back because no plume search covers it (ADR 0057), or
   nothing.
2. Who else lists a plume there that day: Carbon Mapper, or NASA's reviewed EMIT outlines?

It also counts the other way: of the project's own EMIT detections, how many UNEP lists.

None of these is a miss rate. UNEP's list holds detections only, so a day it leaves out may have
been searched and found empty, or never looked at. Nothing here changes a pass, a detection or a
fit, and there is no pass mark.

The report holds overall counts only: Carbon Mapper's data is display-only (ADR 0017) and UNEP's
terms are not confirmed. The rows per landfill and day go to
``data/interim/unep_plumes/cross_check.csv``, which git ignores. The website leaves the report
out (``publish/validation.py``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from methanewatch.config import ProjectConfig, load_instruments
from methanewatch.ingest import unep_plumes as unep
from methanewatch.model import searched
from methanewatch.provenance import new_id, run_manifest

NAME = "unep-plumes"
ROWS_FILE = "cross_check.csv"
# UNEP's satellites that are instruments of the project. EnMAP, PRISMA and Landsat are not.
INSTRUMENT = {"EMIT": "emit", "Sentinel-2": "sentinel2", "Tanager": "tanager1"}
NASA = "NASA JPL EMIT"  # how UNEP credits a plume NASA's own team detected
# The last day of Carbon Mapper's list of EMIT scenes in the project's downloads (ADR 0057,
# checked 2026-12-30). After it, "no Carbon Mapper plume" on an EMIT day says little.
CARBON_MAPPER_EMIT_THROUGH = date(2025, 8, 22)
Z90 = 1.2816  # a probit curve's 90% point is q50 x exp(Z90 x w)

RECORDED = "pass recorded with a plume"
NO_PLUME = "pass recorded with no plume"
UNUSABLE = "pass set aside as not usable"
HELD_BACK = "scene held back, not a pass"
NO_PASS = "no scene of the landfill in the project's lists"
NOT_SEARCHED = "the project has not searched this satellite's scenes"
NO_INSTRUMENT = "satellite not in the project"
OUTCOMES = (RECORDED, NO_PLUME, UNUSABLE, HELD_BACK, NO_PASS, NOT_SEARCHED, NO_INSTRUMENT)


def _day(times: pd.Series) -> pd.Series:
    return pd.to_datetime(times, utc=True).dt.floor("D")


def searched_instruments(interim: Path) -> set[str]:
    """Instruments whose plume search has run, by the rule a fit uses (ADR 0016)."""
    tables = searched.plume_tables(interim)
    return {
        name
        for name, inst in load_instruments().instruments.items()
        if any(source in tables for source in inst.plume_sources)
    }


@dataclass(frozen=True)
class Tables:
    """What the project holds, as ``mw coverage build`` and ``mw ingest emit`` left it."""

    sites: gpd.GeoDataFrame
    overpasses: pd.DataFrame
    detections: pd.DataFrame
    plumes: pd.DataFrame  # attributed
    nasa_outlines: gpd.GeoDataFrame
    held_back: gpd.GeoDataFrame
    searched: set[str]


def _on_a_held_back_scene(scenes: set[str], held: gpd.GeoDataFrame, outline) -> bool:
    same = held[[bool(s & scenes) for s in held["stamp"]]]
    return bool(same.intersects(outline).any())


def cross_check(days: pd.DataFrame, t: Tables, *, buffer_m: float, metric_crs: str) -> pd.DataFrame:
    """``unep_plumes.plume_days`` with what the project and others hold for each."""
    outlines = t.sites.set_index("site_id").to_crs(metric_crs).geometry
    near = outlines.buffer(buffer_m)
    ov = t.overpasses.assign(day=_day(t.overpasses["acquired_utc"]))
    det = t.detections.set_index("overpass_id")["detected"].astype(bool)
    cm = t.plumes[
        (t.plumes["source"] == "carbonmapper")
        & t.plumes["attribution"].isin([*unep.ASSIGNED, "ambiguous"])
    ]
    cm = cm.assign(day=_day(cm["acquired_utc"]))
    nasa = t.nasa_outlines.to_crs(metric_crs)
    nasa = nasa.assign(day=_day(nasa["acquired_utc"]))
    held = t.held_back.to_crs(metric_crs)
    held = held.assign(stamp=held["scene_id"].map(unep.stamps))

    rows = []
    for d in days.itertuples():
        inst = INSTRUMENT.get(d.platform)
        here = ov[(ov["site_id"] == d.site_id) & (ov["day"] == d.day)]
        mine = here[here["instrument"] == inst]
        same_scene = None
        if inst is None:
            outcome = NO_INSTRUMENT
        elif inst not in t.searched:
            outcome = NOT_SEARCHED
        elif len(mine):
            p = mine.iloc[0]  # one pass per landfill, instrument and day
            known = set().union(*map(unep.stamps, p["scene_ids"]))
            same_scene = bool(known & set(d.scenes))
            if not p["usable"]:
                outcome = UNUSABLE
            else:
                outcome = RECORDED if det[p["overpass_id"]] else NO_PLUME
        elif inst == "emit" and _on_a_held_back_scene(set(d.scenes), held, outlines[d.site_id]):
            outcome, same_scene = HELD_BACK, True
        else:
            outcome = NO_PASS
        # Passes of the project's other searched instruments that day which recorded no plume
        other = here[
            here["usable"] & (here["instrument"] != inst) & here["instrument"].isin(t.searched)
        ]
        other_none = sorted(other.loc[~other["overpass_id"].map(det).astype(bool), "instrument"])
        cm_here = cm[(cm["site_id"] == d.site_id) & (cm["day"] == d.day)]
        cm_mine = cm_here[cm_here["instrument"] == inst]
        outline = nasa[(nasa["day"] == d.day) & nasa.intersects(near[d.site_id])]
        rows.append(
            {
                "site_id": d.site_id,
                "day": d.day.date(),
                "unep_satellite": d.platform,
                "detected_by": d.detected_by,
                "unep_rate_kg_hr": d.rate_kg_hr,
                "outcome": outcome,
                "pass_instrument": inst if len(mine) or outcome == HELD_BACK else None,
                "same_scene": same_scene,
                "other_passes_with_no_plume": "; ".join(other_none),
                "carbon_mapper": bool(len(cm_here)),
                # a plume on this very instrument's pass that Carbon Mapper lists with no rate
                "carbon_mapper_no_rate": bool(len(cm_mine) and cm_mine["q_kg_hr"].isna().all()),
                "nasa_outline": bool(len(outline)),
            }
        )
    columns = [
        "site_id", "day", "unep_satellite", "detected_by", "unep_rate_kg_hr", "outcome",
        "pass_instrument", "same_scene", "other_passes_with_no_plume", "carbon_mapper",
        "carbon_mapper_no_rate", "nasa_outline",
    ]  # fmt: skip
    return pd.DataFrame(rows, columns=columns)


def _split(rows: pd.DataFrame) -> dict[str, int]:
    """How many of ``rows`` another list also holds: Carbon Mapper first, then NASA alone."""
    cm = rows["carbon_mapper"].astype(bool)
    nasa = rows["nasa_outline"].astype(bool)
    return {
        "days": len(rows),
        "carbon_mapper": int(cm.sum()),
        "nasa_only": int((~cm & nasa).sum()),
        "neither": int((~cm & ~nasa).sum()),
    }


def summarise(rows: pd.DataFrame, t: Tables) -> dict:
    """The report's overall counts."""
    emit = rows[rows["unep_satellite"] == "EMIT"]
    missed = rows[rows["outcome"] == NO_PLUME]
    late = pd.to_datetime(missed["day"]).dt.date > CARBON_MAPPER_EMIT_THROUGH
    pod = load_instruments().instruments["emit"].pod
    q90 = pod.q50_kg_hr * float(np.exp(Z90 * pod.w)) if pod.is_set else None
    emit_missed = missed[missed["pass_instrument"] == "emit"]

    det = t.detections[t.detections["instrument"] == "emit"]
    det = det.assign(day=_day(det["acquired_utc"]).dt.date)
    listed = set(zip(emit["site_id"], emit["day"], strict=True))
    in_unep = [(s, d) in listed for s, d in zip(det["site_id"], det["day"], strict=True)]
    found = det["detected"].astype(bool)
    det_late = det["day"] > CARBON_MAPPER_EMIT_THROUGH
    return {
        "landfills": int(rows["site_id"].nunique()),
        "all": _split(rows),
        "by_satellite": {k: _split(g) for k, g in rows.groupby("unep_satellite")},
        "outcomes": {
            sat: {o: int((g["outcome"] == o).sum()) for o in OUTCOMES if (g["outcome"] == o).any()}
            for sat, g in rows.groupby("unep_satellite")
        },
        "passes_matched_on_the_same_scene": int(rows["same_scene"].fillna(False).sum()),
        "passes_matched_on_the_day_only": int((rows["same_scene"] == False).sum()),  # noqa: E712
        "possible_missed": {
            **_split(missed),
            "landfills": int(missed["site_id"].nunique()),
            "by_pass_instrument": missed["pass_instrument"].value_counts().to_dict(),
            "carbon_mapper_with_no_rate": int(missed["carbon_mapper_no_rate"].sum()),
            "credited_to_nasa_by_unep": int((missed["detected_by"] == NASA).sum()),
            "through_carbon_mappers_emit_list": _split(missed[~late]),
            "after_it": _split(missed[late]),
            "at_or_above_the_assumed_90_percent_rate": (
                None if q90 is None else int((emit_missed["unep_rate_kg_hr"] >= q90).sum())
            ),
            "assumed_90_percent_rate_kg_hr": None if q90 is None else round(q90),
            "assumed_curve_confirmed": bool(pod.confirmed),
        },
        "other_instruments_passes_with_no_plume_that_day": int(
            (rows["other_passes_with_no_plume"] != "").sum()
        ),
        "held_back": _split(rows[rows["outcome"] == HELD_BACK]),
        "project_emit": {
            "usable_passes": len(det),
            "recorded_no_plume": int((~found).sum()),
            "recorded_no_plume_after_carbon_mappers_list": int((~found & det_late).sum()),
            "recorded_a_plume": int(found.sum()),
            "of_these_in_unep": int((found & pd.Series(in_unep, index=det.index)).sum()),
        },
    }


def _row(label: str, s: dict) -> str:
    return f"| {label} | {s['days']} | {s['carbon_mapper']} | {s['nasa_only']} | {s['neither']} |"


def report_text(report_id: str, pull: dict, s: dict) -> str:
    m, h, p, a = s["possible_missed"], s["held_back"], s["project_emit"], s["all"]
    through = CARBON_MAPPER_EMIT_THROUGH.isoformat()
    head = "| Landfill-days | Total | Carbon Mapper also lists a plume | NASA's outlines only | Neither |"  # noqa: E501
    rule = "|:--|--:|--:|--:|--:|"
    lines = [
        f"# UNEP's plume list beside the project's passes ({report_id})",
        "",
        "No pass mark, and nothing is changed by this report. UNEP's International Methane "
        "Emissions Observatory lists methane plumes seen in satellite scenes. This report asks "
        "how often it lists one at a landfill on a day the project recorded none (decision "
        "record 0059). A landfill-day is one landfill on one UTC day from one satellite. "
        "Overall counts only: the rows per landfill and day stay in the working files.",
        "",
        f"**On {m['days']} of the project's {p['recorded_no_plume']} usable EMIT passes recorded "
        f"with no plume, UNEP lists one.** Of these {m['days']}, Carbon Mapper lists a plume on "
        f"{m['carbon_mapper']}, NASA's reviewed outlines alone on {m['nasa_only']}, and neither "
        f"on {m['neither']}. They fall at {m['landfills']} landfills.",
        "",
        "This is not a miss rate. UNEP's list holds detections only and does not say which "
        "scenes it searched, and its plumes can be wrong too.",
        "",
        "## What was compared",
        "",
        f"UNEP lists a plume at {s['landfills']} of the project's landfills, on {a['days']} "
        "landfill-days.",
        "",
        head,
        rule,
        _row("All", a),
        *[_row(k, v) for k, v in s["by_satellite"].items()],
        "",
        "## What the project holds for the same satellite, landfill and day",
        "",
        "| Satellite | The project's record | Landfill-days |",
        "|:--|:--|--:|",
        *[f"| {sat} | {o} | {n} |" for sat, c in s["outcomes"].items() for o, n in c.items()],
        "",
        f"{s['passes_matched_on_the_same_scene']} matches rest on the same scene start time and "
        f"{s['passes_matched_on_the_day_only']} on the day alone. On "
        f"{s['other_instruments_passes_with_no_plume_that_day']} of these days another searched "
        "instrument passed over and recorded no plume. Sentinel-2 passes are never counted as "
        "passes with no plume here, since no plume search has run on them (decision record 0016).",
        "",
        "## (a) Possible missed detections",
        "",
        head,
        rule,
        _row("Passes recorded with no plume where UNEP lists one", m),
        _row(f"of these, up to {through}", m["through_carbon_mappers_emit_list"]),
        _row(f"of these, after {through}", m["after_it"]),
        "",
        f"- Carbon Mapper's list of EMIT scenes ends on {through}. The project has "
        f"{p['recorded_no_plume_after_carbon_mappers_list']} usable EMIT passes recorded with no "
        "plume after it. They rest on NASA's outlines, which the model does not read (decision "
        "record 0057).",
        f"- UNEP credits {m['credited_to_nasa_by_unep']} of the {m['days']} to NASA's EMIT team, "
        "so that is NASA's sighting and not a separate one.",
    ]
    if m["carbon_mapper_with_no_rate"]:
        lines.append(
            f"- On {m['carbon_mapper_with_no_rate']} of the {m['days']} Carbon Mapper itself lists "
            "a plume but gives no rate. The pass table was built before decision record 0064, "
            "which counts such a pass as a detection: run `mw coverage build`."
        )
    if m["at_or_above_the_assumed_90_percent_rate"] is not None:
        lines.append(
            f"- On {m['at_or_above_the_assumed_90_percent_rate']} of the {m['days']} UNEP's own "
            "rate is at or above the rate the project assumes EMIT detects 90% of the time "
            f"({m['assumed_90_percent_rate_kg_hr']:,} kg/h, "
            f"{'confirmed' if m['assumed_curve_confirmed'] else 'an unconfirmed figure'})."
        )
    lines += [
        "",
        "## (b) Scenes held back because no plume search covers them",
        "",
        head,
        rule,
        _row("UNEP plume days on held-back EMIT scenes", h),
        "",
        "These scenes stay held back. A list of plumes does not say which of the other held-back "
        "scenes were searched and found empty.",
        "",
        "## (c) Agreement",
        "",
        f"- Of UNEP's {a['days']} landfill-days, {a['carbon_mapper'] + a['nasa_only']} have a "
        f"plume the project already had on file: {a['carbon_mapper']} from Carbon Mapper and "
        f"{a['nasa_only']} from NASA's outlines alone. {a['neither']} have neither.",
        f"- The other way round, the project recorded a plume on {p['recorded_a_plume']} usable "
        f"EMIT passes, and UNEP lists one on {p['of_these_in_unep']} of them. So UNEP's list is "
        "not complete either.",
        "",
        "## Source",
        "",
        f"UNEP International Methane Emissions Observatory, Eye on Methane, detected plumes, file "
        f"dated {pull.get('last_modified') or 'unknown'} (pull {pull['pull_id']}). Licence in the "
        f"file: {pull.get('licence_in_zip') or 'unknown'}. Counts made by this project.",
    ]
    return "\n".join(lines) + "\n"


def load(project: ProjectConfig) -> tuple[pd.DataFrame, Tables]:
    interim = project.resolve(project.paths.interim)
    unep_path = interim / unep.INTERIM / "plumes.parquet"
    if not unep_path.exists():
        raise FileNotFoundError("no UNEP plume table yet; run `mw ingest unep-plumes`")
    needed = ["overpasses", "detections", "plumes_attributed", "emit_plume_outlines"]
    needed += ["emit_scenes_not_searched"]
    missing = [n for n in needed if not (interim / f"{n}.parquet").exists()]
    if missing:
        raise FileNotFoundError(
            f"run `mw ingest emit` and `mw coverage build` first; missing {missing}"
        )
    tables = Tables(
        sites=gpd.read_parquet(interim / "sites.parquet"),
        overpasses=pd.read_parquet(interim / "overpasses.parquet"),
        detections=pd.read_parquet(interim / "detections.parquet"),
        plumes=pd.read_parquet(interim / "plumes_attributed.parquet"),
        nasa_outlines=gpd.read_parquet(interim / "emit_plume_outlines.parquet"),
        held_back=gpd.read_parquet(interim / "emit_scenes_not_searched.parquet"),
        searched=searched_instruments(interim),
    )
    return unep.plume_days(unep.assigned(pd.read_parquet(unep_path))), tables


def run(project: ProjectConfig, out_root: Path) -> Path:
    """Write the rows and the report; returns the report's path."""
    pulls = unep.finished_pulls(project.resolve(project.paths.raw))
    if not pulls:
        raise FileNotFoundError("no pull of UNEP's plume list yet; run `mw ingest unep-plumes`")
    days, tables = load(project)
    rows = cross_check(
        days, tables, buffer_m=project.attribution.buffer_m, metric_crs=project.crs_metric
    )
    rows.to_csv(project.resolve(project.paths.interim) / unep.INTERIM / ROWS_FILE, index=False)
    params = json.loads((pulls[-1] / "manifest.json").read_text())["params"]
    pull = {"pull_id": pulls[-1].name, **params}
    summary = summarise(rows, tables)
    report_id = new_id(NAME)
    text = report_text(report_id, pull, summary)
    extra = {"kind": "real", "unep_pull": pull, "summary": summary}
    manifest = json.dumps(run_manifest(report_id, extra=extra), indent=2, default=str)
    out = out_root / NAME
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{report_id}.md"
    path.write_text(f"{text}\n## Run manifest\n\n```json\n{manifest}\n```\n")
    return path
