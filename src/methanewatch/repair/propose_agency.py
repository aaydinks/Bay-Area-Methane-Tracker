"""Proposed dated records from agency sources: the air district's notices and ECHO's inspections
(ADR 0032, following ADR 0030).

Every row of ``data/registry/checks.csv`` is entered by hand from a source document (ADR 0010).
This step reads the tables ``mw ingest notices`` writes and proposes rows for a person to
check. It writes ``data/interim/notices/proposed_checks.csv`` and never writes the registry.

What becomes a proposal:

- **The air district's notices** under a landfill's site number, grouped as ADR 0030 groups
  report rows: notices at one landfill issued at most ``GAP_DAYS`` apart are one proposal.
  Each is an ``air-district-notice`` dated from the first notice issued to the last.
- **Inspections at the landfill that ECHO lists** (an evaluation ECHO marks as on site, other
  than a review of the operator's records), grouped the same way per landfill and agency. One
  by the air district is an ``air-district-inspection``. One by EPA or by the state is
  ``other``: ``checks.csv`` has no type for them, and adding one would need a database change.
- **Notices by another air district that ECHO lists** (a local informal action of the notice
  type, outside the Bay Area), grouped the same way, as ``air-district-notice``. Those
  districts publish no table like the Bay Area's, so ECHO's entry is the only public record;
  it gives no rule section.

What does not:

- A notice the air district cancelled ("further investigation showed no violations occurred").
- ECHO's copies of the Bay Area Air District's notices: the district's own table lists the
  same notices with the rule section, and is the one cited.
- ECHO's other informal actions (warning letters and the like), and any by the state.
- ECHO's formal actions: an order or settlement, dated when it was entered, not an event at
  the landfill.
- An evaluation done away from the landfill, or a review of the operator's records.
- A record dated after the pull (a slip), or with no date.
- A record whose test "after" window ends before the satellite record starts
  (``ingest.start`` in ``config/project.yaml``): the test could never run on it.

The columns of ``checks.csv`` come first, in its order, then evidence columns that are never
pasted. The last, ``hand_check``, marks the file as proposals: the checks schema refuses it.
"""

from __future__ import annotations

import json

import pandas as pd

from methanewatch import schemas
from methanewatch.config import ProjectConfig
from methanewatch.ingest import echo, notices
from methanewatch.repair.propose import CHECK_COLUMNS, GAP_DAYS, after_window_end

OUT_FILE = "proposed_checks.csv"
EVIDENCE_COLUMNS = [
    "records",
    "first_date",
    "last_date",
    "record_ids",
    "record_kinds",
    "sections",
    "landfill_gas_rule_notices",
    "statuses",
    "agency",
    "agency_ids",
    "registry_id",
    "match_confirmed",
    "may_concern_neighbour",
    "after_window_ends",
    schemas.PROPOSAL_MARK,
]

NOTICE = "air-district-notice"
INSPECTION = "air-district-inspection"
OTHER = "other"
EPA = "US EPA"

DESCRIPTIONS = {
    "notice-gas": (
        "One or more notices the air district issued, at least one citing its landfill gas "
        "rule (Regulation 8, Rule 34), as listed in its public table of notices. Each date is "
        "the day a notice was issued; what it concerns may be earlier. A notice is the "
        "agency's statement and can be contested, corrected or settled."
    ),
    "notice-other": (
        "One or more notices the air district issued, citing rules other than its landfill "
        "gas rule, as listed in its public table of notices. Each date is the day a notice "
        "was issued; what it concerns may be earlier. A notice is the agency's statement and "
        "can be contested, corrected or settled."
    ),
    "notice-echo": (
        "One or more notices the air district issued, as EPA's ECHO service lists them. Each "
        "date is the day ECHO gives for a notice; what it concerns may be earlier. A notice is "
        "the agency's statement and can be contested, corrected or settled."
    ),
    "local": (
        "An inspection or evaluation at the landfill by the air district, as EPA's ECHO "
        "service lists it. The date is the one ECHO gives for when it was finished."
    ),
    "epa": (
        "An inspection or evaluation at the landfill by US EPA, as EPA's ECHO service lists "
        "it. The date is the one ECHO gives for when it was finished."
    ),
    "state": (
        "An inspection or evaluation at the landfill by the state's air agency, as EPA's ECHO "
        "service lists it. The date is the one ECHO gives for when it was finished."
    ),
}

# Why a record gives no proposal
R_CANCELLED = "notice cancelled by the air district"
R_AFTER_PULL = "dated after the source was read"
R_NO_DATE = "no date"
R_TOO_EARLY = "its after window ends before the satellite record starts"
R_ECHO_NOTICE = "ECHO's copy of a Bay Area notice (the district's own table is used)"
R_OTHER_ACTION = "another kind of informal action, or one by the state"
# ECHO's name for the informal action that is an air district's notice
ECHO_NOTICE_KIND = "Notice of Violation"
R_FORMAL = "an order or settlement, dated when it was entered"
R_OFF_SITE = "an evaluation done away from the landfill"
R_RECORDS = "a review of the operator's records or reports"

CHECK = "Compare the dates and numbers with the source, then paste the first 14 columns."
CHECK_NOTICE = (
    "Open the air district's table of notices and type each number in record_ids into its "
    "Search box. " + CHECK
)
CHECK_ECHO = (
    "Open ECHO's report for the facility (source_url) and find each record in record_ids "
    "among its Clean Air Act inspections or actions. " + CHECK
)
UNCONFIRMED = (
    "The landfill's match to this record is not confirmed in {file}: first check that the "
    "record's address is this landfill's. "
)
SHARED = (
    "The record's facility also covers, or shares an address with, a neighbouring plant (see "
    "echo_crosswalk.csv): check that the record concerns the landfill. "
)


def _day(value: pd.Timestamp) -> str:
    return f"{value:%Y-%m-%d}"


def _groups(rows: pd.DataFrame, keys: list[str], date: str) -> pd.Series:
    """A group number per row: within one set of ``keys``, dates at most ``GAP_DAYS`` apart."""
    rows = rows.sort_values([*keys, date])
    gap = rows[date].diff().dt.days > GAP_DAYS
    new_key = (rows[keys] != rows[keys].shift()).any(axis=1)
    return (gap | new_key).cumsum().reindex(rows.index)


def _too_early(end: pd.Series, project: ProjectConfig) -> pd.Series:
    start = pd.Timestamp(project.ingest.start)
    return end.map(lambda d: after_window_end(d, project.repair) < start)


def _statuses(values: pd.Series) -> str:
    counts = values.value_counts()
    return "; ".join(f"{s}: {n}" for s, n in sorted(counts.items()))


def propose_notices(
    table: pd.DataFrame, pulled: pd.Timestamp, project: ProjectConfig
) -> tuple[list[dict], pd.Series]:
    """Proposals from the air district's notices, and the reason each notice is left out."""
    reason = pd.Series("", index=table.index)
    reason[table["issued"] > pulled] = R_AFTER_PULL
    reason[(reason == "") & (table["status"] == notices.CANCELLED)] = R_CANCELLED
    reason[(reason == "") & _too_early(table["issued"], project)] = R_TOO_EARLY
    kept = table[reason == ""]
    proposals = []
    if kept.empty:
        return proposals, reason
    kept = kept.assign(group=_groups(kept, ["site_id"], "issued"))
    for _, g in kept.groupby("group"):
        g = g.sort_values(["issued", "notice_number"])
        first, last = g["issued"].min(), g["issued"].max()
        numbers = list(g["notice_number"])
        gas = int(g["landfill_gas_rule"].sum())
        match = bool(g["confirmed"].all())
        check = (
            CHECK_NOTICE
            if match
            else UNCONFIRMED.format(file="notices_crosswalk.csv") + (CHECK_NOTICE)
        )
        doc = "notice" if len(numbers) == 1 else "notices"
        proposals.append(
            {
                "check_id": f"baaqmd-{numbers[0]}",
                "site_id": g["site_id"].iloc[0],
                "check_type": NOTICE,
                "regulator": notices.DISTRICT,
                "repair_kind": None,
                "date_start": _day(first),
                "date_end": _day(last),
                "date_confidence": "exact",
                "description": DESCRIPTIONS["notice-gas" if gas else "notice-other"],
                "source_doc": f"Bay Area Air District {doc} {', '.join(numbers)}",
                "source_doc_title": None,
                "source_url": notices.PAGE,
                "source_page": "The table of notices issued; search for each notice number",
                "entered_on": None,
                "records": len(g),
                "first_date": _day(first),
                "last_date": _day(last),
                "record_ids": "; ".join(numbers),
                "record_kinds": None,
                "sections": "; ".join(sorted(set(g["section"].dropna()))),
                "landfill_gas_rule_notices": gas,
                "statuses": _statuses(g["status"]),
                "agency": "air district",
                "agency_ids": "; ".join(sorted(set(g["district_site"]))),
                "registry_id": None,
                "match_confirmed": match,
                "may_concern_neighbour": False,
                "after_window_ends": _day(after_window_end(last, project.repair)),
                schemas.PROPOSAL_MARK: check,
            }
        )
    return proposals, reason


def propose_echo(
    events: pd.DataFrame, pulled: pd.Timestamp, project: ProjectConfig
) -> tuple[list[dict], pd.Series]:
    """Proposals from ECHO: inspections at the landfill, and the notices of air districts that
    publish no table of their own. Returns them and the reason each record is left out."""
    reason = pd.Series("", index=events.index)
    kind = events["kind"].fillna("")
    informal = events["event"] == "informal-action"
    notice = informal & (events["agency"] == "local") & (kind == ECHO_NOTICE_KIND)
    reason[informal & ~notice] = R_OTHER_ACTION
    reason[notice & (events["regulator"] == notices.DISTRICT)] = R_ECHO_NOTICE
    reason[events["event"] == "formal-action"] = R_FORMAL
    evaluation = events["event"] == "evaluation"
    reason[evaluation & ~events["on_site"]] = R_OFF_SITE
    records = kind.str.contains("Record/Report Review", regex=False)
    reason[(reason == "") & evaluation & records] = R_RECORDS
    reason[(reason == "") & events["date"].isna()] = R_NO_DATE
    reason[(reason == "") & (events["date"] > pulled)] = R_AFTER_PULL
    dated = (reason == "") & events["date"].notna()
    reason[dated & _too_early(events["date"].where(dated, pulled), project)] = R_TOO_EARLY
    kept = events[reason == ""]
    proposals = []
    if kept.empty:
        return proposals, reason
    kept = kept.assign(group=_groups(kept, ["site_id", "event", "agency"], "date"))
    for _, g in kept.groupby("group"):
        g = g.sort_values(["date", "activity_id"])
        first, last = g["date"].min(), g["date"].max()
        agency = g["agency"].iloc[0]
        is_notice = g["event"].iloc[0] == "informal-action"
        ids = list(g["activity_id"])
        match = bool(g["confirmed"].all())
        shared = bool(g["shared"].any())
        check = (UNCONFIRMED.format(file="echo_crosswalk.csv") if not match else "") + (
            SHARED if shared else ""
        )
        registry = g["registry_id"].iloc[0]
        if is_notice:
            check_type, regulator = NOTICE, g["regulator"].iloc[0]
        elif agency == "local":
            check_type, regulator = INSPECTION, g["regulator"].iloc[0]
        else:
            check_type, regulator = OTHER, EPA if agency == "epa" else None
        record = "record" if len(ids) == 1 else "records"
        proposals.append(
            {
                "check_id": f"echo-{ids[0]}",
                "site_id": g["site_id"].iloc[0],
                "check_type": check_type,
                "regulator": regulator,
                "repair_kind": None,
                "date_start": _day(first),
                "date_end": _day(last),
                "date_confidence": "exact",
                "description": DESCRIPTIONS["notice-echo" if is_notice else agency],
                "source_doc": f"EPA ECHO Clean Air Act {record} {', '.join(ids)}",
                "source_doc_title": None,
                "source_url": echo.report_url(registry),
                "source_page": "Detailed facility report, Clean Air Act "
                + ("enforcement actions" if is_notice else "inspections and evaluations")
                + ", air programme "
                + ", ".join(sorted(set(g["air_id"]))),
                "entered_on": None,
                "records": len(g),
                "first_date": _day(first),
                "last_date": _day(last),
                "record_ids": "; ".join(ids),
                # ECHO's own name for a notice is not repeated
                "record_kinds": None if is_notice else "; ".join(sorted(set(g["kind"].dropna()))),
                "sections": None,
                "landfill_gas_rule_notices": None,
                "statuses": None,
                "agency": {"local": "air district", "epa": "US EPA", "state": "state"}[agency],
                "agency_ids": "; ".join(sorted(set(g["air_id"]))),
                "registry_id": registry,
                "match_confirmed": match,
                "may_concern_neighbour": shared,
                "after_window_ends": _day(after_window_end(last, project.repair)),
                schemas.PROPOSAL_MARK: check + CHECK_ECHO,
            }
        )
    return proposals, reason


def propose(
    table: pd.DataFrame, events: pd.DataFrame, pulls: dict, project: ProjectConfig
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Proposals from both sources, sorted by landfill and date, and a tally of the records
    left out by reason."""
    district_pulled = pd.Timestamp(pulls["district"]["pulled"])
    echo_pulled = pd.Timestamp(pulls["echo"]["pulled"])
    from_notices, n_reason = propose_notices(table, district_pulled, project)
    from_echo, e_reason = propose_echo(events, echo_pulled, project)
    out = pd.DataFrame(from_notices + from_echo, columns=CHECK_COLUMNS + EVIDENCE_COLUMNS)
    for col in ("records", "landfill_gas_rule_notices"):
        out[col] = out[col].astype("Int64")
    out = out.sort_values(["site_id", "date_start", "check_id"]).reset_index(drop=True)
    tally = []
    for name, reasons in (("notices", n_reason), ("echo", e_reason)):
        for why, n in reasons[reasons != ""].value_counts().items():
            tally.append({"table": name, "reason": why, "rows": int(n)})
    return out, pd.DataFrame(tally, columns=["table", "reason", "rows"])


def write_proposals(project: ProjectConfig) -> dict:
    """Read ``data/interim/notices/``, write ``proposed_checks.csv`` beside it, return counts.

    Never writes ``data/registry/checks.csv``: a proposal enters it only by hand.
    """
    folder = project.resolve(project.paths.interim) / "notices"
    paths = {
        "district_notices": folder / "district_notices.parquet",
        "echo_events": folder / "echo_events.parquet",
        "pulls": folder / "pulls.json",
    }
    missing = [p.name for p in paths.values() if not p.exists()]
    if missing:
        raise FileNotFoundError(
            f"no agency tables ({', '.join(missing)}) in {folder}; "
            "run `mw ingest notices` (or `mw ingest notices --offline`) first"
        )
    table = schemas.district_notices.validate(pd.read_parquet(paths["district_notices"]))
    events = schemas.echo_events.validate(pd.read_parquet(paths["echo_events"]))
    pulls = json.loads(paths["pulls"].read_text())
    proposals, left_out = propose(table, events, pulls, project)
    proposals.to_csv(folder / OUT_FILE, index=False)
    types = proposals["check_type"].value_counts()
    counts: dict[str, object] = {
        "written": str(folder / OUT_FILE),
        "proposals": len(proposals),
        "air_district_notice": int(types.get(NOTICE, 0)),
        "air_district_inspection": int(types.get(INSPECTION, 0)),
        "other (EPA or state inspections)": int(types.get(OTHER, 0)),
        "of the notices, from ECHO (outside the Bay Area)": int(
            ((proposals["check_type"] == NOTICE) & proposals["check_id"].str.startswith("echo-"))
            .astype(bool)
            .sum()
        ),
        "landfills": int(proposals["site_id"].nunique()),
        "from_unconfirmed_matches": int((~proposals["match_confirmed"].astype(bool)).sum()),
        "may_concern_a_neighbouring_plant": int(proposals["may_concern_neighbour"].sum()),
        "records_behind_them": int(proposals["records"].sum()) if len(proposals) else 0,
    }
    for row in left_out.itertuples():
        counts[f"left out ({row.table}): {row.reason}"] = row.rows
    return counts
