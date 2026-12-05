"""Proposed dated records from CARB's satellite plume notices (ADR 0034, following ADR 0030).

Every row of ``data/registry/checks.csv`` is entered by hand from a source document (ADR 0010).
This step reads the table ``mw ingest plume-notices`` writes and proposes ``carb-plume-notice``
rows for a person to check. It writes ``data/interim/calsmp/proposed_checks.csv`` and never
writes the registry.

- Only events placed at a registry landfill (inside its outline or within the buffer) are
  proposed. An ambiguous event is never assigned.
- Events at one landfill seen at most ``GAP_DAYS`` apart are one proposal, as in ADR 0030: two
  plumes from one pass, or a plume seen again a few days later, are one record for the test.
- **The date is the day the satellite saw the plume** (Pacific time, as CARB's file gives it).
  CARB's public file gives no date for the notice, for the operator's answer or for a repair;
  the notice followed the plume. So ``date_confidence`` is ``week``, which widens the test's gap
  on both sides by seven days. No ``operator-repair`` row is proposed: the file has no date for
  one.
- Nothing from the satellite data provider is carried: no rate, no plume name, no link to its
  portal. The record cites CARB's dashboard and its emission event numbers.

The columns of ``checks.csv`` come first, in its order, then evidence columns that are never
pasted. The last, ``hand_check``, marks the file as proposals: the checks schema refuses it.
"""

from __future__ import annotations

import json

import pandas as pd

from methanewatch import schemas
from methanewatch.config import ProjectConfig
from methanewatch.ingest import calsmp
from methanewatch.repair.propose import CHECK_COLUMNS, GAP_DAYS, after_window_end

OUT_FILE = "proposed_checks.csv"
CHECK_TYPE = "carb-plume-notice"
REGULATOR = "CARB"
EVIDENCE_COLUMNS = [
    "records",
    "first_date",
    "last_date",
    "record_ids",
    "statuses",
    "answers",
    "carb_location",
    "placed",
    "match_confirmed",
    "after_window_ends",
    schemas.PROPOSAL_MARK,
]

DESCRIPTION = (
    "A methane plume seen by satellite at the landfill, which the state air board's satellite "
    "methane programme told the operator about, as listed on its public dashboard. The date is "
    "the day the plume was seen; the notice followed, on a day the dashboard does not give. "
    "What the operator reported back is its own statement."
)
DESCRIPTION_MANY = (
    "Methane plumes seen by satellite at the landfill within a few days of each other, which "
    "the state air board's satellite methane programme told the operator about, as listed on "
    "its public dashboard. The dates are the days the plumes were seen; the notices followed, "
    "on days the dashboard does not give. What the operator reported back is its own statement."
)
# The project's own short names for the kinds of answer (ADR 0034), for the evidence column
ANSWER_NAMES = {
    calsmp.NO_ANSWER: "no answer listed",
    calsmp.REPAIR: "repair reported, done or under way",
    calsmp.NO_EXCEEDANCE: "no exceedance found",
    calsmp.TEMPORARY: "temporary activity reported",
    calsmp.ALLOWABLE: "permitted emissions reported",
}
CHECK = (
    "Open CARB's dashboard (source_url), go to its Data Table page and find each emission event "
    "in record_ids. Check the day the plume was seen and that the source is this landfill. "
    "Compare the dates with the dashboard, then paste the first 14 columns."
)

# Why an event gives no proposal
R_NOT_PLACED = "not placed at a registry landfill"
R_AMBIGUOUS = "ambiguous: beside another landfill or source, or not of the waste sector"
R_AFTER_PULL = "dated after the source was read"
R_TOO_EARLY = "its after window ends before the satellite record starts"


def _day(value: pd.Timestamp) -> str:
    return f"{value:%Y-%m-%d}"


def propose(
    events: pd.DataFrame, pulls: dict, project: ProjectConfig
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Proposals from the events placed at registry landfills, sorted by landfill and date, and
    a tally of the events left out by reason."""
    pulled = pd.Timestamp(pulls["pulled"])
    start = pd.Timestamp(project.ingest.start)
    day = events["observed_local"].dt.normalize()
    reason = pd.Series("", index=events.index)
    reason[events["attribution"] == "ambiguous"] = R_AMBIGUOUS
    reason[(reason == "") & ~events["attribution"].isin(calsmp.ATTRIBUTED)] = R_NOT_PLACED
    reason[(reason == "") & (day > pulled)] = R_AFTER_PULL
    too_early = day.map(lambda d: after_window_end(d, project.repair) < start)
    reason[(reason == "") & too_early] = R_TOO_EARLY
    kept = events[reason == ""].assign(day=day[reason == ""])
    proposals = []
    if not kept.empty:
        kept = kept.sort_values(["site_id", "day", "event_id"])
        gap = kept["day"].diff().dt.days > GAP_DAYS
        new_site = kept["site_id"] != kept["site_id"].shift()
        kept = kept.assign(group=(gap | new_site).cumsum())
        for _, g in kept.groupby("group"):
            first, last = g["day"].min(), g["day"].max()
            ids = [str(i) for i in g["event_id"]]
            answers = [ANSWER_NAMES[group] for group in calsmp.GROUPS if g[group].any()]
            statuses = g["status"].str.removeprefix("Operator Notified - ").value_counts()
            proposals.append(
                {
                    "check_id": f"carb-calsmp-{ids[0]}",
                    "site_id": g["site_id"].iloc[0],
                    "check_type": CHECK_TYPE,
                    "regulator": REGULATOR,
                    "repair_kind": None,
                    "date_start": _day(first),
                    "date_end": _day(last),
                    "date_confidence": "week",
                    "description": DESCRIPTION if len(g) == 1 else DESCRIPTION_MANY,
                    "source_doc": "CARB satellite methane dashboard, emission "
                    + ("event " if len(ids) == 1 else "events ")
                    + ", ".join(ids),
                    "source_doc_title": None,
                    "source_url": calsmp.DASHBOARD,
                    "source_page": "Data Table page; find each emission event number",
                    "entered_on": None,
                    "records": len(g),
                    "first_date": _day(first),
                    "last_date": _day(last),
                    "record_ids": "; ".join(ids),
                    "statuses": "; ".join(f"{s}: {n}" for s, n in sorted(statuses.items())),
                    "answers": "; ".join(answers),
                    "carb_location": "; ".join(sorted(set(g["location"].dropna()))),
                    "placed": "; ".join(sorted(set(g["attribution"]))),
                    "match_confirmed": True,
                    "after_window_ends": _day(after_window_end(last, project.repair)),
                    schemas.PROPOSAL_MARK: CHECK,
                }
            )
    out = pd.DataFrame(proposals, columns=CHECK_COLUMNS + EVIDENCE_COLUMNS)
    out["records"] = out["records"].astype("Int64")
    out = out.sort_values(["site_id", "date_start", "check_id"]).reset_index(drop=True)
    tally = [
        {"table": "calsmp", "reason": why, "rows": int(n)}
        for why, n in reason[reason != ""].value_counts().items()
    ]
    return out, pd.DataFrame(tally, columns=["table", "reason", "rows"])


def write_proposals(project: ProjectConfig) -> dict:
    """Read ``data/interim/calsmp/``, write ``proposed_checks.csv`` beside it, return counts.

    Never writes ``data/registry/checks.csv``: a proposal enters it only by hand.
    """
    folder = project.resolve(project.paths.interim) / "calsmp"
    paths = {"events": folder / "events.parquet", "pulls": folder / "pulls.json"}
    missing = [p.name for p in paths.values() if not p.exists()]
    if missing:
        raise FileNotFoundError(
            f"no CARB plume notice tables ({', '.join(missing)}) in {folder}; "
            "run `mw ingest plume-notices` (or `mw ingest plume-notices --offline`) first"
        )
    events = schemas.calsmp_events.validate(pd.read_parquet(paths["events"]))
    pulls = json.loads(paths["pulls"].read_text())
    proposals, left_out = propose(events, pulls, project)
    proposals.to_csv(folder / OUT_FILE, index=False)
    counts: dict[str, object] = {
        "written": str(folder / OUT_FILE),
        "proposals": len(proposals),
        "carb_plume_notice": len(proposals),
        "landfills": int(proposals["site_id"].nunique()),
        "events_behind_them": int(proposals["records"].sum()) if len(proposals) else 0,
    }
    for row in left_out.itertuples():
        counts[f"left out ({row.table}): {row.reason}"] = row.rows
    return counts
