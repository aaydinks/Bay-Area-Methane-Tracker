"""The published table of landfill plume flights beside this project's figures (ADR 0066).

Cusworth et al. 2024 and this project read the same aircraft flights: the paper from its own
processing, the project from Carbon Mapper's list (``carbonmapper-history``, ADR 0035). So the
comparison is not of two measurements. It asks three things:

1. **Days.** Do the two count the same days flown and the same days with a plume?
2. **Rates.** Where both list one plume, or one day, do they give it the same rate?
3. **Estimate.** Is the paper's average inside the 90% range of the earlier-period fit
   (``publish.earlier_model_run``, ADR 0060)? The matching figure of the fit is its share of time
   emitting times its typical rate, in kg/hr. Landfills marked insufficient data are left out.

There is no pass mark. The table's licence is not settled and Carbon Mapper's figures are
display-only (ADR 0017), so the report goes to ``data/interim/published_flights/``, which git
ignores, and never under ``reports/``.
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd

from methanewatch.config import ProjectConfig, load_model
from methanewatch.ingest import carbonmapper_history as hist
from methanewatch.ingest import published_flights as pf
from methanewatch.model import periods
from methanewatch.model.sufficiency import under_current_rule
from methanewatch.publish.snapshot import _read_json

REPORT_FILE = "comparison.md"
ROWS_FILE = "comparison.csv"
HOURS_PER_YEAR = 8760
SAME_POINT_M = 30.0  # one name can stand for two plumes in two processing versions
SAME_RATE = 0.02


def _day(times: pd.Series) -> pd.Series:
    return pd.to_datetime(times, utc=True).dt.strftime("%Y-%m-%d")


def compare_days(
    landfills: pd.DataFrame, days: pd.DataFrame, passes: pd.DataFrame, plumes: pd.DataFrame
) -> pd.DataFrame:
    """One row per landfill of the table: its days beside the project's.

    The project counts a day flown in two ways: a scene touched the landfill's outline, and one
    scene covered enough of it to count as a pass.
    """
    passes = passes.assign(day=_day(passes["acquired_utc"]))
    found = plumes[plumes["attribution"].isin(["inside", "buffer"])]
    found = found.assign(day=_day(found["acquired_utc"]))

    def days_of(df: pd.DataFrame, site_id: str) -> set[str]:
        return set(df.loc[df["site_id"] == site_id, "day"])

    rows = []
    for r in landfills.sort_values("site_id").itertuples():
        theirs, ours = days_of(days, r.site_id), days_of(found, r.site_id)
        rows.append(
            {
                "site_id": r.site_id,
                "days_flown": r.days_flown,
                "project_days_any_scene": len(days_of(passes, r.site_id)),
                "project_days_counted": len(days_of(passes[passes["usable"]], r.site_id)),
                "days_with_plume": r.days_with_plume,
                "project_days_with_plume": len(ours),
                "plume_days_in_both": len(theirs & ours),
                "plume_days_only_in_table": "; ".join(sorted(theirs - ours)),
                "plume_days_only_in_project": "; ".join(sorted(ours - theirs)),
                "table_rate_kg_hr": r.rate_kg_hr,
                "table_uncertainty_kg_hr": r.uncertainty_kg_hr,
            }
        )
    return pd.DataFrame(rows)


def compare_plumes(
    table: pd.DataFrame, plumes: pd.DataFrame, rates: pd.DataFrame, metric_crs: str
) -> pd.DataFrame:
    """Plumes both list under one name and at one point, with the project's rate over the
    table's. ``data_version`` is Carbon Mapper's processing version."""
    both = table.merge(
        plumes[["plume_id", "origin_lon", "origin_lat", "data_version"]],
        on="plume_id",
        suffixes=("", "_project"),
    ).merge(rates[["plume_id", "q_kg_hr"]], on="plume_id")

    def points(suffix: str) -> gpd.GeoSeries:
        lon, lat = both[f"origin_lon{suffix}"], both[f"origin_lat{suffix}"]
        return gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs="EPSG:4326").to_crs(metric_crs)

    both["apart_m"] = points("").distance(points("_project")).to_numpy()
    both["ratio"] = both["q_kg_hr"] / both["rate_kg_hr"]
    both["same_point"] = both["apart_m"] <= SAME_POINT_M
    return both


def compare_daily(days: pd.DataFrame, detections: pd.DataFrame) -> pd.Series:
    """The project's total for a pass over the table's figure for that landfill and day."""
    ours = detections.assign(day=_day(detections["acquired_utc"])).dropna(subset="q_obs_kg_hr")
    both = days.dropna(subset="rate_kg_hr").merge(ours, on=["site_id", "day"])
    return both["q_obs_kg_hr"] / both["rate_kg_hr"]


def compare_fit(landfills: pd.DataFrame, estimates: pd.DataFrame) -> pd.DataFrame:
    """The table's average beside the fit's, for landfills with an estimate."""
    est = estimates[estimates["status"] != "insufficient_data"]
    both = landfills.dropna(subset="rate_kg_hr").merge(est, on="site_id").sort_values("site_id")
    out = pd.DataFrame(
        {
            "site_id": both["site_id"],
            "table_share": both["days_with_plume"] / both["days_flown"],
            **{f"fit_share_{q}": both[f"f_{q}"] for q in ("med", "lo", "hi")},
            "table_rate_kg_hr": both["rate_kg_hr"],
            **{
                f"fit_rate_{q}": both[f"E_t_yr_{q}"] * 1000 / HOURS_PER_YEAR
                for q in ("med", "lo", "hi")
            },
        }
    ).reset_index(drop=True)
    for what in ("share", "rate"):
        table = out["table_share" if what == "share" else "table_rate_kg_hr"]
        out[f"{what}_place"] = np.select(
            [table < out[f"fit_{what}_lo"], table > out[f"fit_{what}_hi"]],
            ["below the range", "above the range"],
            "inside the range",
        )
    return out


def _rates(q: pd.Series) -> str:
    return (
        f"{len(q)} compared, {int((abs(q - 1) <= SAME_RATE).sum())} the same to within "
        f"{SAME_RATE:.0%}, middle ratio {q.median():.2f}"
    )


def report_text(
    days: pd.DataFrame, plumes: pd.DataFrame, daily: pd.Series, fit: pd.DataFrame, run_id: str
) -> str:
    total = days.sum(numeric_only=True)
    columns = {
        "site_id": "Landfill",
        "days_flown": "Days flown, table",
        "project_days_any_scene": "Project, any scene",
        "project_days_counted": "Project, counted as a pass",
        "days_with_plume": "Plume days, table",
        "project_days_with_plume": "Plume days, project",
        "plume_days_in_both": "In both",
    }
    rated = plumes[plumes["same_point"]].dropna(subset="ratio")
    only = [
        f"{r.site_id}: {where} {value}"
        for r in days.itertuples()
        for where, value in (
            ("only in the table", r.plume_days_only_in_table),
            ("only in the project's list", r.plume_days_only_in_project),
        )
        if value
    ]
    lines = [
        "# The published plume-flight table beside this project's figures",
        "",
        "Working file, not for the repository: the table's licence is not settled (decision "
        "record 0066). No pass mark.",
        "",
        "Both read the same flights, so agreement on days is expected and is not a second "
        "measurement. Rates are of plumes, not of the whole landfill.",
        "",
        "## Days",
        "",
        days[list(columns)].rename(columns=columns).to_markdown(index=False),
        "",
        f"In all: {total['days_flown']:.0f} days flown in the table, "
        f"{total['project_days_any_scene']:.0f} with any scene here and "
        f"{total['project_days_counted']:.0f} counted as a pass. "
        f"{total['plume_days_in_both']:.0f} of the table's {total['days_with_plume']:.0f} plume "
        f"days are also the project's, which holds {total['project_days_with_plume']:.0f}.",
        *(["", *[f"- {line}" for line in only]] if only else []),
        "",
        "## Rates (the project's over the table's)",
        "",
        *[
            f"- One plume, Carbon Mapper's version {version}: {_rates(rows['ratio'])}."
            for version, rows in rated.groupby("data_version")
        ],
        f"- One landfill and day, the project's pass total: {_rates(daily)}."
        if len(daily)
        else "- No day has a rate in both.",
        "",
        f"## The earlier-period fit ({run_id})",
        "",
    ]
    if fit.empty:
        lines.append("No landfill of the table has an estimate in this fit.")
    for r in fit.itertuples():
        lines.append(
            f"- **{r.site_id}:** average {r.table_rate_kg_hr:,.0f} kg/hr in the table; "
            f"{r.fit_rate_med:,.0f} ({r.fit_rate_lo:,.0f} to {r.fit_rate_hi:,.0f}) in the fit: "
            f"{r.rate_place}. Share of days with a plume {r.table_share:.0%}; share of time "
            f"emitting {r.fit_share_med:.0%} ({r.fit_share_lo:.0%} to {r.fit_share_hi:.0%}): "
            f"{r.share_place}."
        )
    lines += [
        "",
        "The fit's figure is its share of time emitting times its typical rate. The fit corrects "
        "for plumes too small to see and draws landfills towards each other; the table does "
        "neither.",
    ]
    return "\n".join(lines) + "\n"


def run(project: ProjectConfig) -> str:
    """Write the comparison and its rows; returns the text to print."""
    interim = project.resolve(project.paths.interim)
    processed = project.resolve(project.paths.processed)
    folder, older = interim / pf.INTERIM, interim / hist.INTERIM
    if not (folder / "landfills.parquet").exists():
        raise FileNotFoundError("no published table yet; run `mw ingest published-flights`")
    if not (older / "overpasses.parquet").exists():
        raise FileNotFoundError(
            "no table of older passes; run `mw ingest carbonmapper-history --offline`"
        )
    run_id = project.publish.earlier_model_run
    if not run_id:
        raise FileNotFoundError("no fit is named (publish.earlier_model_run)")
    manifest = processed / "runs" / f"{run_id}.json"
    if not manifest.exists():
        raise FileNotFoundError(f"missing {manifest}; no such model run here")
    if periods.of_run(_read_json(manifest)) != periods.EARLIER:
        raise ValueError(f"{run_id} is not a fit of the earlier period")
    landfills = pd.read_parquet(folder / "landfills.parquet")
    table_days = pd.read_parquet(folder / "days.parquet")
    plumes = pd.read_parquet(older / "plumes.parquet")
    pulls = hist.finished_pulls(project.resolve(project.paths.raw))
    rates = hist.plume_rates(hist.merged_plumes(pulls))
    estimates = pd.read_parquet(processed / "site_estimates" / f"{run_id}.parquet")

    days = compare_days(
        landfills, table_days, pd.read_parquet(older / "overpasses.parquet"), plumes
    )
    fit = compare_fit(landfills, under_current_rule(estimates, load_model().insufficient_data))
    text = report_text(
        days,
        compare_plumes(
            pd.read_parquet(folder / "plumes.parquet"), plumes, rates, project.crs_metric
        ),
        compare_daily(table_days, pd.read_parquet(older / "detections.parquet")),
        fit,
        run_id,
    )
    days.merge(fit.drop(columns="table_rate_kg_hr"), on="site_id", how="left").to_csv(
        folder / ROWS_FILE, index=False
    )
    (folder / REPORT_FILE).write_text(text)
    return f"{text}\nwrote {folder / REPORT_FILE} and {ROWS_FILE}"
