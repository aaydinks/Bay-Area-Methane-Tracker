"""EPA GHGRP subpart HH detail: the figures behind each landfill's reported methane (ADR 0031).

A landfill that reports to EPA's Greenhouse Gas Reporting Program under 40 CFR part 98 subpart
HH files, besides its one total, the steps of EPA's calculation. Envirofacts publishes them in
four tables, queried by facility id (checked live on 2026-12-04; adding a year to the query path
fails, so each facility's every year is downloaded):

- ``HH_SUBPART_LEVEL_INFORMATION``: the subpart HH total per gas, in metric tons of the gas.
- ``HH_LANDFILL_INFO``: the landfill's own facts and the modelled methane generation.
- ``HH_GAS_COLLECTION_SYSTEM_DETLS``: the gas collected, the collection efficiency used and the
  results of EPA's equations HH-5 to HH-8.
- ``HH_HIST_WASTE_QTY_METHOD``: how waste from before reporting began was estimated.

Envirofacts' own metadata pages list each table's columns but describe none of them (checked
2026-12-04). What each column holds was read from the rule, 40 CFR 98.343 and 98.346 (eCFR
editions of 2017-01-01, the earliest the eCFR serves, 2023-06-01 and 2026-12-03), and checked
by arithmetic on the pilot landfills' rows (ADR 0031).

Every figure is the operator's own calculation with EPA's method. Nothing here is measured by
EPA or by this project, and nothing is converted: each figure keeps EPA's unit.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pandas as pd

from methanewatch import schemas
from methanewatch.ingest.ghgrp import BASE, _get
from methanewatch.provenance import PullManifest

SOURCE = "ghgrp-detail"  # the key of this source in config/data_terms.yaml

TOTALS = "HH_SUBPART_LEVEL_INFORMATION"
LANDFILL = "HH_LANDFILL_INFO"
COLLECTION = "HH_GAS_COLLECTION_SYSTEM_DETLS"
HISTORY = "HH_HIST_WASTE_QTY_METHOD"
TABLES = (TOTALS, LANDFILL, COLLECTION, HISTORY)
# the interim file each table is written to, under data/interim/ghgrp_detail/
INTERIM = {
    TOTALS: "totals",
    LANDFILL: "landfill",
    COLLECTION: "gas_collection",
    HISTORY: "waste_history",
}
METHANE = "METHANE"  # TOTALS also holds a few rows for other gases, which are not used

T_CH4 = "t CH4"
FRACTION = "fraction"
# metric id -> (table, column, unit), in the order of config/metrics.yaml. The paragraph of
# 40 CFR 98.346 that has the operator report each figure is given beside it.
MEASURES: dict[str, tuple[str, str, str]] = {
    # (i) or (j)(13): the subpart HH total, EPA's own figure in metric tons of methane
    "epa_hh_ch4_total": (TOTALS, "ghg_quantity", T_CH4),
    # (g): modelled generation, equation HH-1
    "epa_hh_ch4_generated": (LANDFILL, "annual_modeled_ch4_generation", T_CH4),
    # (j)(6)(v)(B): methane recovered by the gas collection system, equation HH-4
    "epa_hh_ch4_collected": (COLLECTION, "annual_qty_recoverd_ch4_eq_hh4", T_CH4),
    # (j)(7)(ii): the collection efficiency the operator estimated, from Table HH-3
    "epa_hh_collection_efficiency": (COLLECTION, "est_gas_collection_efficiency", FRACTION),
    # (j)(11): emissions from modelled generation and the gas collected, equation HH-6
    "epa_hh_ch4_emitted_hh6": (COLLECTION, "equation_hh6_result", T_CH4),
    # (j)(12): emissions from the gas collected and the collection efficiency, equation HH-8
    "epa_hh_ch4_emitted_hh8": (COLLECTION, "equation_hh8_result", T_CH4),
}


def table_url(table: str, facility_id: str) -> str:
    """The Envirofacts address of one facility's rows in one table."""
    return f"{BASE}/{table}/facility_id/=/{facility_id}"


def pull(facility_ids: list[str], raw_root: Path, client: httpx.Client | None = None) -> Path:
    """Download every row of the four tables for each facility into a raw pull directory,
    one file per table and facility, with a manifest."""
    manifest = PullManifest.start(
        SOURCE, BASE, {"tables": list(TABLES), "facility_ids": facility_ids}
    )
    pull_dir = raw_root / SOURCE / manifest.pull_id
    files, n = [], 0
    with client or httpx.Client() as c:
        for table in TABLES:
            (pull_dir / table).mkdir(parents=True, exist_ok=True)
            for fid in facility_ids:
                rows = _get(c, f"{table}/facility_id/=/{fid}")
                path = pull_dir / table / f"{fid}.json"
                path.write_text(json.dumps(rows, indent=1))
                files.append(path)
                n += len(rows)
    manifest.finish(pull_dir, files, n_records=n)
    return pull_dir


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    pulls = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def read_crosswalk(path: Path) -> pd.DataFrame:
    """Sites matched by hand to a GHGRP facility (``operator_crosswalk.csv``)."""
    xw = pd.read_csv(path, dtype=str)
    return xw.dropna(subset=["ghgrp_facility_id"])[["site_id", "ghgrp_facility_id"]]


def tables(pull_dir: Path, crosswalk: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The four tables of a pull, each with the ``site_id`` its facility is matched to.

    Every column EPA publishes is kept, as EPA wrote it (text), beside typed keys.
    """
    out = {}
    for table in TABLES:
        rows = [
            r for p in sorted((pull_dir / table).glob("*.json")) for r in json.loads(p.read_text())
        ]
        df = pd.DataFrame(rows)
        if df.empty:
            df = pd.DataFrame(columns=["facility_id", "reporting_year"])
        df["facility_id"] = df["facility_id"].astype(str)
        df["reporting_year"] = df["reporting_year"].astype(int)
        df = df.merge(crosswalk, left_on="facility_id", right_on="ghgrp_facility_id")
        df = df.drop(columns="ghgrp_facility_id")
        df["url"] = [table_url(table, f) for f in df["facility_id"]]
        keys = ["site_id", "facility_id", "reporting_year", "url"]
        rest = [c for c in df.columns if c not in keys]
        df = df[keys + rest].sort_values(["site_id", "reporting_year"]).reset_index(drop=True)
        out[table] = schemas.ghgrp_detail_table.validate(df)
    return out


def measures(got: dict[str, pd.DataFrame], *, pull_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``site_metrics`` rows: one per landfill, measure and year, in EPA's unit.

    A blank figure gives no row, so the page reads "not reported", never zero. A figure EPA
    gives as 0 stays 0. A figure that is not a number, or a year a table lists more than once
    for one facility, gives no row either; both are returned with the reason, so nothing is
    left out without being counted.
    """
    rows, left_out = [], []
    for metric_id, (table, column, unit) in MEASURES.items():
        df = got[table]
        if column not in df.columns:
            continue  # EPA had no row in this table for any matched landfill
        if table == TOTALS:
            df = df[df["ghg_name"] == METHANE]
        twice = df.duplicated(["facility_id", "reporting_year"], keep=False)
        text = df[column].astype("string").str.strip()
        blank = text.isna() | (text == "")
        number = pd.to_numeric(text, errors="coerce")
        bad = ~blank & number.isna()
        for reason, mask in (
            ("the year is listed more than once", twice & ~blank),
            ("not a number", bad & ~twice),
        ):
            if mask.any():
                left_out.append({"metric_id": metric_id, "reason": reason, "rows": int(mask.sum())})
        keep = ~blank & ~bad & ~twice
        rows.append(
            pd.DataFrame(
                {
                    "site_id": df.loc[keep, "site_id"],
                    "metric_id": metric_id,
                    "period": df.loc[keep, "reporting_year"].astype(str),
                    "source": SOURCE,
                    "value": number[keep].astype(float),
                    "value_text": None,
                    "unit": unit,
                    "kind": "reported",
                    # EPA's published figure for a facility matched by hand in the crosswalk
                    "confirmed": True,
                    "source_id": df.loc[keep, "facility_id"],
                    "url": df.loc[keep, "url"],
                    "pull_id": pull_id,
                }
            )
        )
    columns = [*schemas.site_metrics.columns, "pull_id"]
    out = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=columns)
    out = out[columns].sort_values(["site_id", "metric_id", "period"]).reset_index(drop=True)
    gone = pd.DataFrame(left_out, columns=["metric_id", "reason", "rows"])
    return schemas.site_metrics.validate(out), gone
