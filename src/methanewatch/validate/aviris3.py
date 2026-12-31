"""Does the project's own plume search work on NASA's AVIRIS-3 images? (decision record 0063)

NASA publishes AVIRIS-3 methane images of the landfills with no list of plumes. Carbon Mapper
searched some of the same flight lines and published what it found. On those flight lines, and
only those, this check asks:

1. Where Carbon Mapper lists a plume at the landfill that day, does the search find one?
2. Where it lists none, how often does the search find one all the same?
3. Where both have a rate, do the two 90% intervals overlap, and is either one biased?

The pass rule is in ``config/aviris3.yaml`` and was written before any image was read. What
counts as found is set by control places on the same flight lines, never by Carbon Mapper's
list. The landfill-days nobody has searched are not read here.

The report holds overall counts only and goes to ``reports/trials``, because everything under
``reports/validation`` is published. Rows per image stay in the git-ignored
``data/processed/validation/aviris3`` (Carbon Mapper data is display-only, record 0017).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.stats import binomtest
from shapely.affinity import translate
from shapely.geometry import Point

from methanewatch import provenance
from methanewatch.aviris3 import Av3Window, Candidate, candidates, load_window, rate
from methanewatch.config import Av3Test, Aviris3Config, ProjectConfig, load_aviris3
from methanewatch.ingest import aviris3 as av3
from methanewatch.validate.gate2 import carbon_mapper_interval, intervals_overlap

TESTED = "tested"
NO_WINDOW = "image not read"
NO_WIND = "no wind"
MASKED = "too much of the landfill masked"

LISTED, NONE, UNCLEAR = "listed", "none", "unclear"
PASS, FAIL, NOT_JUDGED = "pass", "fail", "not judged"


# --- what Carbon Mapper lists ---------------------------------------------------------------


def listed_plumes(plumes: pd.DataFrame) -> pd.DataFrame:
    """Carbon Mapper's plumes per (site_id, line), from that very flight line.

    ``label`` is ``listed`` when one is attributed to the landfill, with or without a rate, and
    ``unclear`` when the only ones beside it are ambiguous. The day's detection flag is not
    used: it drops plumes without a rate and mixes in other aircraft of the same day. ``cm_q``
    is the summed rate, missing when any plume has none or when another beside it is ambiguous,
    because the two sums would then not be of the same plumes.
    """
    p = plumes[(plumes["source"] == "carbonmapper") & plumes["site_id"].notna()]
    p = p[p["attribution"].isin(["inside", "buffer", "ambiguous"])]
    p = p.assign(
        line=p["plume_id"].str.rsplit("-", n=1).str[0].str.lower(),
        counts=p["attribution"] != "ambiguous",
    )
    rows = []
    for (site, line), d in p.groupby(["site_id", "line"]):
        own = d[d["counts"]]
        rated = len(own) == len(d) and own["q_kg_hr"].notna().all()
        sigma = own["q_sigma_kg_hr"]
        rows.append(
            {
                "site_id": site,
                "line": line,
                "label": LISTED if len(own) else UNCLEAR,
                "cm_q": own["q_kg_hr"].sum() if rated else np.nan,
                "cm_sigma": np.sqrt((sigma**2).sum()) if rated and sigma.notna().all() else np.nan,
            }
        )
    return pd.DataFrame(rows, columns=["site_id", "line", "label", "cm_q", "cm_sigma"])


def plume_days(plumes: pd.DataFrame) -> set[tuple[str, str]]:
    """(site_id, day) with any published plume at the landfill or beside it, whatever saw it."""
    p = plumes[plumes["attribution"].isin(["inside", "buffer", "ambiguous"])]
    p = p[p["site_id"].notna()]
    return set(zip(p["site_id"], p["acquired_utc"].dt.strftime("%Y-%m-%d"), strict=True))


# --- one image ------------------------------------------------------------------------------


@dataclass(frozen=True)
class ImageResult:
    status: str
    owned: tuple[Candidate, ...] = ()
    ambiguous: int = 0
    score: float = 0.0  # best candidate that starts at the landfill
    flipped: float = 0.0  # the same on the map turned upside down


def _best(found: list[Candidate]) -> float:
    return max((c.score for c in found), default=0.0)


def test_image(
    w: Av3Window,
    outline,
    wind_uv: tuple[float, float],
    label_of,
    cfg: Aviris3Config,
    min_valid: float,
) -> ImageResult:
    """Search one landfill image. ``label_of(x, y)`` says whose plume an origin is.

    A plume belongs to the landfill only when it starts there, by the rule every other plume
    is attributed with. One that drifts over from a neighbour does not.
    """
    if valid_share(w, outline) < min_valid:
        return ImageResult(MASKED)
    up = [(c, label_of(c.origin_x, c.origin_y)) for c in candidates(w, wind_uv, cfg.search)]
    down = [
        c
        for c in candidates(w, wind_uv, cfg.search, sign=-1)
        if label_of(c.origin_x, c.origin_y) in ("inside", "buffer")
    ]
    owned = [c for c, lab in up if lab in ("inside", "buffer")]
    return ImageResult(
        TESTED,
        owned=tuple(owned),
        ambiguous=sum(lab == "ambiguous" for _, lab in up),
        score=_best(owned),
        flipped=_best(down),
    )


test_image.__test__ = False  # not a pytest case


def valid_share(w: Av3Window, outline) -> float:
    inside = w.inside(outline)
    return float(w.valid[inside].mean()) if inside.any() else 0.0


def control_score(
    w: Av3Window,
    outline,
    wind_uv: tuple[float, float],
    landfill_uncertainty: float,
    cfg: Aviris3Config,
    *,
    buffer_m: float,
    min_valid: float,
) -> float:
    """Best candidate starting at a control place; NaN when the place is not a fair control."""
    if valid_share(w, outline) < min_valid:
        return np.nan
    here = float(np.nanmedian(w.uncertainty[w.inside(outline)]))
    if here > cfg.controls.max_uncertainty_ratio * landfill_uncertainty:
        return np.nan
    area = outline.buffer(buffer_m)
    return _best(
        [
            c
            for c in candidates(w, wind_uv, cfg.search)
            if area.covers(Point(c.origin_x, c.origin_y))
        ]
    )


# --- the verdict ----------------------------------------------------------------------------


@dataclass
class Verdict:
    status: str
    counts: dict = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


def day_label(images: pd.DataFrame, known_plume: bool) -> str:
    """What Carbon Mapper lists for one landfill-day, from all of its images.

    ``none`` needs every source to list nothing that day. A plume listed only on an image that
    could not be tested, only from another flight or satellite, or only as ambiguous makes the
    day ``unclear``: a find there would be neither right nor wrong.
    """
    if ((images["status"] == TESTED) & (images["label"] == LISTED)).any():
        return LISTED
    return UNCLEAR if known_plume or (images["label"] != NONE).any() else NONE


def by_day(images: pd.DataFrame, known: set[tuple[str, str]]) -> pd.DataFrame:
    """One row per landfill-day with a tested image. ``known`` is ``plume_days``.

    Found on any image of the day counts for the day. Rates are the mean over the images
    where both have one, as the pass table averages the flight lines of a day.
    """
    rows = []
    for (site, day), every in images.groupby(["site_id", "day"]):
        d = every[every["status"] == TESTED]
        if d.empty:
            continue
        label = day_label(every, (site, day) in known)
        both = d[d["found"] & d["cm_q"].notna() & d["q"].notna()]
        n = len(both)
        row = {"site_id": site, "day": day, "label": label, "found": bool(d["found"].any()),
               "images": len(d), "q": np.nan, "cm_q": np.nan, "overlap": None}  # fmt: skip
        if n:
            q, lo, hi = (float(both[c].mean()) for c in ("q", "q_lo", "q_hi"))
            cm = float(both["cm_q"].mean())
            var = (both["cm_sigma"] ** 2).sum(min_count=n) / n**2
            cm_lo, cm_hi = carbon_mapper_interval(cm, float(np.sqrt(var)))
            row |= {"q": q, "cm_q": cm, "overlap": intervals_overlap(lo, hi, cm_lo, cm_hi)}
        rows.append(row)
    columns = ["site_id", "day", "label", "found", "images", "q", "cm_q", "overlap"]
    return pd.DataFrame(rows, columns=columns)


def judge(days: pd.DataFrame, n_controls: int, cfg: Aviris3Config) -> Verdict:
    """Apply the rule of decision record 0063 to the landfill-days."""
    t: Av3Test = cfg.test
    listed, none = days[days["label"] == LISTED], days[days["label"] == NONE]
    rated = days[(days["label"] == LISTED) & days["found"] & days["overlap"].notna()]
    ratio = float((rated["q"] / rated["cm_q"]).median()) if len(rated) else np.nan
    c = {
        "days_listed": len(listed),
        "days_listed_found": int(listed["found"].sum()),
        "days_none": len(none),
        "days_none_found": int(none["found"].sum()),
        "days_unclear": int((days["label"] == UNCLEAR).sum()),
        "days_rate": len(rated),
        "days_rate_overlap": int(rated["overlap"].astype(bool).sum()),
        "median_ratio": ratio,
        "controls": n_controls,
    }
    short = [
        f"{name}: {have}, at least {need} needed"
        for name, have, need in [
            ("control places", n_controls, cfg.controls.min_controls),
            ("landfill-days with a listed plume", c["days_listed"], t.min_days_listed),
            ("landfill-days with none listed", c["days_none"], t.min_days_none),
        ]
        if have < need
    ]
    if short:
        return Verdict(NOT_JUDGED, c, short)
    reasons = []
    if c["days_listed_found"] / c["days_listed"] < t.min_found_share:
        reasons.append("it misses too many of the listed plumes")
    if c["days_none_found"] / c["days_none"] > t.max_false_share:
        reasons.append("it finds plumes too often where none is listed")
    if c["days_rate"] < t.min_days_rate:
        reasons.append(f"only {c['days_rate']} days have both rates; {t.min_days_rate} are needed")
    else:
        if c["days_rate_overlap"] / c["days_rate"] < t.min_agree_share:
            reasons.append("too few of the rate intervals overlap")
        lo, hi = t.median_ratio_range
        if not lo <= ratio <= hi:
            reasons.append("its rates are biased against the published ones")
    return Verdict(FAIL if reasons else PASS, c, reasons)


# --- the run --------------------------------------------------------------------------------


def run(project: ProjectConfig, out_root: Path) -> Verdict:
    """Run the test on the saved windows and write its report. Reads no network."""
    cfg = load_aviris3()
    raw, interim = project.resolve(project.paths.raw), project.resolve(project.paths.interim)
    lines = av3.read_lines(project)
    lines = lines[lines["role"] == av3.TEST].reset_index(drop=True)
    winds = av3.winds(raw)
    paths, controls = {}, {}
    for r in lines.itertuples():
        key = (r.site_id, r.line)
        paths[key] = av3.saved_window(raw, av3.landfill_file(*key))
        if np.isfinite(r.control_dx_m):
            rel = av3.control_file(*key, r.control_dx_m, r.control_dy_m)
            controls[key] = av3.saved_window(raw, rel)
    if not any(paths.values()):
        raise FileNotFoundError(
            "no AVIRIS-3 image has been read yet; run `mw ingest aviris3-windows` (it needs an "
            "Earthdata token)"
        )
    provenance.verify_files([p for p in (*paths.values(), *controls.values()) if p])

    from methanewatch.attribution import classify

    crs = project.crs_metric
    sites = gpd.read_parquet(interim / "sites.parquet").to_crs(crs)
    outlines = dict(zip(sites["site_id"], sites.geometry, strict=True))
    nb_path = interim / "neighbors.parquet"
    nb = gpd.read_parquet(nb_path).to_crs(crs) if nb_path.exists() else sites.iloc[0:0]
    neighbors = dict(zip(nb["name" if "name" in nb else "site_id"], nb.geometry, strict=True))
    buffer_m, min_valid = project.attribution.buffer_m, project.coverage.min_coverage_frac

    rows, images, control_scores = [], {}, []
    for r in lines.itertuples():
        key = (r.site_id, r.line)
        row = {"site_id": r.site_id, "day": r.day, "line": r.line, "software": r.software}
        path = paths[key]
        if path is None or key not in winds:
            rows.append(row | {"status": NO_WINDOW if path is None else NO_WIND})
            continue

        def label_of(x: float, y: float, site: str = r.site_id) -> str:
            a = classify(
                Point(x, y), outlines, neighbors, buffer_m=buffer_m,
                search_radius_m=project.attribution.search_radius_km * 1000,
            )  # fmt: skip
            return a.label if a.site_id == site else "none"

        w = load_window(path)
        res = test_image(w, outlines[r.site_id], winds[key], label_of, cfg, min_valid)
        images[key] = (w, res)
        row |= {"status": res.status, "score": res.score, "flipped": res.flipped,
                "ambiguous": res.ambiguous, "pixel_m": w.pixel_m}  # fmt: skip
        control = controls.get(key)
        if control is not None and res.status == TESTED:
            row["control"] = control_score(
                load_window(control),
                translate(outlines[r.site_id], r.control_dx_m, r.control_dy_m),
                winds[key],
                float(np.nanmedian(w.uncertainty[w.inside(outlines[r.site_id])])),
                cfg,
                buffer_m=buffer_m,
                min_valid=min_valid,
            )
            control_scores.append(row["control"])
        rows.append(row)

    scores = np.array([s for s in control_scores if np.isfinite(s)])
    bar = float(np.quantile(scores, cfg.controls.quantile)) if len(scores) else np.inf
    for row in rows:
        w, res = images.get((row["site_id"], row["line"]), (None, None))
        row |= {"found": False, "q": np.nan, "q_lo": np.nan, "q_hi": np.nan}
        if res is None or res.status != TESTED:
            continue
        found = [c for c in res.owned if c.score > max(bar, res.flipped)]
        row["found"] = bool(found)
        u10 = float(np.hypot(*winds[(row["site_id"], row["line"])]))
        q = rate(w, found, u10)
        if q is not None:
            row |= {"q": q.median_kg_hr, "q_lo": q.lo_kg_hr, "q_hi": q.hi_kg_hr}
    plumes = pd.read_parquet(interim / "plumes_attributed.parquet")
    table = pd.DataFrame(rows).merge(listed_plumes(plumes), on=["site_id", "line"], how="left")
    table["label"] = table["label"].fillna(NONE)
    days = by_day(table, plume_days(plumes))
    verdict = judge(days, len(scores), cfg)
    tested = table[table["status"] == TESTED]
    verdict.counts |= {
        "images": len(table),
        "images_tested": len(tested),
        "not_tested": table.loc[table["status"] != TESTED, "status"].value_counts().to_dict(),
        "controls_dropped": len(control_scores) - len(scores),
        "bar": bar,
        "landfills_none": int(days.loc[days["label"] == NONE, "site_id"].nunique()),
        "pixel_range_m": (float(tested["pixel_m"].min()), float(tested["pixel_m"].max()))
        if len(tested)
        else (np.nan, np.nan),
        "software": sorted(tested["software"].dropna().unique()),
    }
    run_id = provenance.new_id("aviris3")
    private = project.resolve(project.paths.processed) / "validation" / "aviris3" / run_id
    private.mkdir(parents=True, exist_ok=True)
    table.to_parquet(private / "images.parquet")
    days.astype({"overlap": object}).to_csv(private / "days.csv", index=False)
    path = write_report(verdict, out_root, run_id, cfg)
    print(f"{verdict.status.upper()}; wrote {path}; rows per image in {private}")
    return verdict


# --- report ---------------------------------------------------------------------------------


def _share(k: int, n: int) -> str:
    if n == 0:
        return "none to count"
    ci = binomtest(k, n).proportion_ci(0.90, method="exact")
    return f"{k} of {n} ({k / n:.0%}; 90% interval {ci.low:.0%} to {ci.high:.0%})"


def write_report(v: Verdict, out_root: Path, run_id: str, cfg: Aviris3Config) -> Path:
    c, t = v.counts, cfg.test
    headline = {
        PASS: "The search meets the rule on the flight lines Carbon Mapper also searched.",
        FAIL: "The search does not meet the rule: " + "; ".join(v.reasons) + ".",
        NOT_JUDGED: "There is too little to judge: " + "; ".join(v.reasons) + ".",
    }[v.status]
    ratio = "none" if np.isnan(c["median_ratio"]) else f"{c['median_ratio']:.2f}"
    lo, hi = t.median_ratio_range
    rows = [
        ("days with a listed plume where the search finds one",
         _share(c["days_listed_found"], c["days_listed"]), f"at least {t.min_found_share:.0%}"),
        ("days with none listed where the search finds one",
         _share(c["days_none_found"], c["days_none"]), f"at most {t.max_false_share:.0%}"),
        ("days with both rates where the 90% intervals overlap",
         _share(c["days_rate_overlap"], c["days_rate"]), f"at least {t.min_agree_share:.0%}"),
        ("median of this search's rate over the published one", ratio, f"{lo:g} to {hi:g}"),
    ]  # fmt: skip
    left = "; ".join(f"{k}: {n}" for k, n in c["not_tested"].items()) or "none"
    px = c["pixel_range_m"]
    lines = [
        f"# The plume search on NASA's AVIRIS-3 images ({run_id})",
        "",
        f"**Result: {v.status.upper()}**. {headline}",
        "",
        "The rule was fixed before any image was read (decision record 0063). The test uses only "
        "flight lines that Carbon Mapper searched too. A landfill-day is one landfill on one day.",
        "",
        pd.DataFrame(rows, columns=["question", "result", "rule"]).to_markdown(index=False),
        "",
        "## What was tested",
        "",
        f"- **Images:** {c['images_tested']} of {c['images']} tested. Not tested: {left}.",
        f"- **Pixel size:** {px[0]:.1f} to {px[1]:.1f} m. "
        f"**Software versions:** {', '.join(c['software']) or 'none'}.",
        f"- **Days left out as unclear:** {c['days_unclear']}, where a plume is listed that day "
        "but not clearly at the landfill in an image tested here.",
        f"- **Control places:** {c['controls']} used, {c['controls_dropped']} dropped as not "
        f"comparable. A candidate had to score above {c['bar']:.1f}, and above anything on its "
        "own map turned upside down.",
        f"- **The days with none listed** come from {c['landfills_none']} landfills.",
        "",
        "Carbon Mapper listing no plume does not prove there was none. Rates are provisional: "
        "the method is a published one, not confirmed here.",
        "",
    ]
    out = out_root / "aviris3" / f"{run_id}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines))
    return out
