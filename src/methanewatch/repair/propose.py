"""Proposed dated records for the before/after test, from the landfills' reports to EPA (ADR 0030).

Every row of ``data/registry/checks.csv`` is entered by hand from a source document (ADR 0010).
The reports landfills file with EPA twice a year (ADR 0028) hold thousands of dated rows, too
many to enter one by one. This step turns them into a short list of *proposals* that a person
checks against the report before entering. It writes ``data/interim/webfire/proposed_checks.csv``
and never writes the registry.

What becomes a proposal:

- **Wells and collection system expansions** a report lists with an installation date, grouped
  into installation campaigns: dates in one report at most ``GAP_DAYS`` apart are one campaign.
  One campaign is one ``operator-repair`` proposal of kind ``well-field``, dated from its first to
  its last installation.
- **Surface readings over 500 ppm that carry an end date**, grouped the same way by the date they
  were found (one survey). One survey is one ``operator-repair`` proposal of kind
  ``leak-repair``, dated from the first reading found to the last end date.

What does not:

- A surface reading with no end date. The date it was found is not the date anything was done.
- Wellhead pressure and temperature readings. Each is put right by adjusting that one well, as
  a matter of routine; they are not events at the scale of the landfill.
- Rows whose dates are plainly slips (see ``screen``). They are counted, with the reason.

Each proposal holds the columns of ``checks.csv`` in the same order, so an accepted row can be
pasted in, followed by evidence columns that are never pasted. The last of these, ``hand_check``,
marks the file as proposals: the checks schema refuses any table that has it.
"""

from __future__ import annotations

import pandas as pd

from methanewatch import schemas
from methanewatch.config import ProjectConfig, RepairWindows
from methanewatch.ingest import webfire

GAP_DAYS = 14  # dates in one report this close together are one campaign or one survey
MARGIN_DAYS = 92  # one quarter: how far outside its report's period a date may fall
OUT_FILE = "proposed_checks.csv"

# The columns of data/registry/checks.csv, in its order (a test holds the two together)
CHECK_COLUMNS = [
    "check_id",
    "site_id",
    "check_type",
    "regulator",
    "repair_kind",
    "date_start",
    "date_end",
    "date_confidence",
    "description",
    "source_doc",
    "source_doc_title",
    "source_url",
    "source_page",
    "entered_on",
]
EVIDENCE_COLUMNS = [
    "report_rows",
    "first_date",
    "last_date",
    "readings_without_end_date",
    "document_id",
    "document_url",
    "report_period",
    "period_note",
    "match_confirmed",
    "after_window_ends",
    schemas.PROPOSAL_MARK,
]

WELLS = "wells"
LEAKS = "leaks"
KINDS = {WELLS: "well-field", LEAKS: "leak-repair"}
DESCRIPTIONS = {
    WELLS: (
        "Gas wells or collection system expansions installed, as listed in the operator's "
        "twice-yearly report to EPA under the federal landfill air rule."
    ),
    LEAKS: (
        "Surface methane readings over the federal landfill air rule's limit, found in one "
        "survey and each listed with an end date, as listed in the operator's twice-yearly "
        "report to EPA."
    ),
}
SHEETS = {WELLS: webfire.S_WELLS, LEAKS: webfire.S_OVER}

# Why a report row gives no proposal
R_NOT_STANDING = "its report was replaced or could not be read"
R_WELLHEAD = "wellhead or other reading (not proposed)"
R_NO_END = "surface reading with no end date (found-on is not a repair date)"
R_NO_DATE = "no date"
R_DUPLICATE = "listed twice in the same report"
R_AFTER_SUBMITTED = "dated after the report was submitted"
R_OUTSIDE = f"more than {MARGIN_DAYS} days outside the report's period"
R_END_FIRST = "ends before it starts"

PERIOD_UNUSABLE = (
    "The report's period is missing, given twice, or ends before it starts; its dates were "
    "checked only against the date the report was submitted."
)
CHECK_CONFIRMED = "Open the report, compare the rows and dates, then paste the first 14 columns."
CHECK_UNCONFIRMED = (
    "The landfill's match to this EPA facility is not confirmed in webfire_crosswalk.csv: "
    "first check that the report's address is this landfill's. " + CHECK_CONFIRMED
)


def confirmed_sites(crosswalk: pd.DataFrame) -> dict[str, bool]:
    """Whether each site's match to EPA's listing has been checked by hand: every row of a site
    listed under two names must be."""
    return crosswalk.groupby("site_id")["confirmed"].all().to_dict()


def _periods(filings: pd.DataFrame) -> pd.DataFrame:
    """One row per standing report: its period where it can be used, and when it was filed.

    A period is usable when the report gives exactly one and it does not end before it starts.
    """
    standing = filings[~filings["superseded"] & filings["has_template"]]
    one = standing.groupby("document_id")["record_id"].transform("size") == 1
    standing = standing.assign(one=one)
    per = standing.drop_duplicates("document_id").set_index("document_id")
    usable = per["one"] & per["period_start"].notna() & per["period_end"].notna()
    usable &= per["period_start"] <= per["period_end"]
    return per.assign(usable=usable)[
        ["site_id", "submitted", "url", "workbook", "period_start", "period_end", "usable"]
    ]


def screen(rows: pd.DataFrame, dates: list[str], periods: pd.DataFrame) -> pd.Series:
    """The reason each row is left out as a slip, or "" when it is kept.

    The first of ``dates`` must be given. A date is plainly a slip when it falls after the
    report was submitted, or more than ``MARGIN_DAYS`` (one quarter; surface monitoring is
    quarterly, so a reading may carry over from the previous survey) outside the report's
    period. When the report's own period is unusable, only the submission date is checked. A
    row that ends before it starts is a slip.
    """
    per = periods.reindex(rows["document_id"]).set_index(rows.index)
    margin = pd.Timedelta(days=MARGIN_DAYS)
    reason = pd.Series("", index=rows.index)
    outside = pd.Series(False, index=rows.index)
    late = pd.Series(False, index=rows.index)
    for column in dates:
        when = rows[column]
        late |= when.notna() & (when > per["submitted"])
        early = when < per["period_start"] - margin
        after = when > per["period_end"] + margin
        outside |= per["usable"].fillna(False).astype(bool) & when.notna() & (early | after)
    if len(dates) > 1:
        reason[rows[dates[1]] < rows[dates[0]]] = R_END_FIRST
    reason[outside] = R_OUTSIDE
    reason[late] = R_AFTER_SUBMITTED
    reason[rows[dates[0]].isna()] = R_NO_DATE
    return reason


def _groups(rows: pd.DataFrame, date: str) -> pd.Series:
    """A group number for each row: within one report, dates at most ``GAP_DAYS`` apart."""
    rows = rows.sort_values(["document_id", date])
    gap = rows[date].diff().dt.days > GAP_DAYS
    new_report = rows["document_id"].ne(rows["document_id"].shift())
    return (gap | new_report).cumsum().reindex(rows.index)


def _day(value: pd.Timestamp) -> str:
    return f"{value:%Y-%m-%d}"


def after_window_end(end: pd.Timestamp, windows: RepairWindows) -> pd.Timestamp:
    """The last day of the test's "after" window for a record that ends on ``end`` (exact date)."""
    return end + pd.Timedelta(days=windows.gap_days + round(windows.window_months * 30.4375))


def propose(
    filings: pd.DataFrame,
    over_limit: pd.DataFrame,
    wells: pd.DataFrame,
    confirmed: dict[str, bool],
    windows: RepairWindows,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Proposals from the three report tables, and a tally of the rows left out by reason.

    ``confirmed`` says, per site, whether its match to EPA's listing has been checked by hand
    (``confirmed_sites``). Returns the proposals, sorted by site and date, and a table with one
    row per (table, reason) and how many rows it covers.
    """
    periods = _periods(filings)
    tally: list[dict] = []

    def count(table: str, reasons: pd.Series) -> None:
        for reason, n in reasons[reasons != ""].value_counts().items():
            tally.append({"table": table, "reason": reason, "rows": int(n)})

    # surface readings with an end date; every other row is counted with its reason
    over = over_limit
    reason = pd.Series("", index=over.index)
    reason[~over["document_id"].isin(periods.index)] = R_NOT_STANDING
    reason[(reason == "") & (over["kind"] != webfire.SURFACE)] = R_WELLHEAD
    surface = reason == ""
    reason[surface & over["end"].isna()] = R_NO_END
    candidates = over[reason == ""]
    reason[candidates.index] = screen(candidates, ["start", "end"], periods)
    count("over_limit", reason)
    leaks = over[reason == ""]
    unended = over[surface & over["end"].isna()]

    # wells with a date, each listed once
    standing = wells["document_id"].isin(periods.index)
    w_reason = pd.Series(R_NOT_STANDING, index=wells.index)
    added = wells[standing]
    w_reason[standing] = screen(added, ["installed"], periods)
    w_reason[(w_reason == "") & wells.duplicated(["document_id", "name", "installed"])] = (
        R_DUPLICATE
    )
    count("wells", w_reason)
    installed = wells[w_reason == ""]

    proposals = []
    for kind, table, date in ((WELLS, installed, "installed"), (LEAKS, leaks, "start")):
        if table.empty:
            continue
        table = table.assign(group=_groups(table, date))
        for _, g in table.groupby("group"):
            doc = g["document_id"].iloc[0]
            report = periods.loc[doc]
            site = report["site_id"]
            first, last = g[date].min(), g[date].max()
            end = g["end"].max() if kind == LEAKS else last
            if kind == LEAKS:
                same = unended[unended["document_id"] == doc]
                without_end = int(same["start"].between(first, last).sum())
            else:
                without_end = None
            match = bool(confirmed.get(site, False))
            proposals.append(
                {
                    "check_id": f"webfire-{doc}-{kind}-{first:%Y%m%d}",
                    "site_id": site,
                    "check_type": "operator-repair",
                    "regulator": None,
                    "repair_kind": KINDS[kind],
                    "date_start": _day(first),
                    "date_end": _day(end),
                    "date_confidence": "exact",
                    "description": DESCRIPTIONS[kind],
                    "source_doc": f"EPA WebFIRE report {doc}",
                    "source_doc_title": None,
                    "source_url": report["url"],
                    "source_page": f"{report['workbook']}, sheet {SHEETS[kind]}",
                    "entered_on": None,
                    "report_rows": len(g),
                    "first_date": _day(first),
                    "last_date": _day(last),
                    "readings_without_end_date": without_end,
                    "document_id": doc,
                    "document_url": report["url"],
                    "report_period": (
                        webfire.period_text(report["period_start"], report["period_end"])
                        if pd.notna(report["period_start"]) and pd.notna(report["period_end"])
                        else None
                    ),
                    "period_note": None if report["usable"] else PERIOD_UNUSABLE,
                    "match_confirmed": match,
                    "after_window_ends": _day(after_window_end(end, windows)),
                    schemas.PROPOSAL_MARK: CHECK_CONFIRMED if match else CHECK_UNCONFIRMED,
                }
            )
    out = pd.DataFrame(proposals, columns=CHECK_COLUMNS + EVIDENCE_COLUMNS)
    out["readings_without_end_date"] = out["readings_without_end_date"].astype("Int64")
    out = out.sort_values(["site_id", "date_start", "repair_kind"]).reset_index(drop=True)
    left_out = pd.DataFrame(tally, columns=["table", "reason", "rows"])
    return out, left_out


def write_proposals(project: ProjectConfig) -> dict:
    """Read ``data/interim/webfire/``, write ``proposed_checks.csv`` beside it, return counts.

    Never writes ``data/registry/checks.csv``: a proposal enters it only by hand.
    """
    folder = project.resolve(project.paths.interim) / "webfire"
    paths = {name: folder / f"{name}.parquet" for name in ("filings", "over_limit", "wells")}
    missing = [p.name for p in paths.values() if not p.exists()]
    if missing:
        raise FileNotFoundError(
            f"no report tables ({', '.join(missing)}) in {folder}; "
            "run `mw ingest webfire` (or `mw ingest webfire --offline`) first"
        )
    filings = schemas.webfire_filings.validate(pd.read_parquet(paths["filings"]))
    over = schemas.webfire_over_limit.validate(pd.read_parquet(paths["over_limit"]))
    wells = schemas.webfire_wells.validate(pd.read_parquet(paths["wells"]))
    registry = project.resolve(project.paths.registry)
    crosswalk = webfire.read_crosswalk(registry / "webfire_crosswalk.csv")
    proposals, left_out = propose(filings, over, wells, confirmed_sites(crosswalk), project.repair)
    proposals.to_csv(folder / OUT_FILE, index=False)
    counts: dict[str, object] = {
        "written": str(folder / OUT_FILE),
        "proposals": len(proposals),
        "well_field": int((proposals["repair_kind"] == KINDS[WELLS]).sum()),
        "leak_repair": int((proposals["repair_kind"] == KINDS[LEAKS]).sum()),
        "landfills": int(proposals["site_id"].nunique()),
        "from_unconfirmed_matches": int((~proposals["match_confirmed"].astype(bool)).sum()),
        "most_at_one_landfill": int(proposals.groupby("site_id").size().max())
        if len(proposals)
        else 0,
        "report_rows_behind_them": int(proposals["report_rows"].sum()),
    }
    for row in left_out.itertuples():
        counts[f"left out ({row.table}): {row.reason}"] = row.rows
    return counts
