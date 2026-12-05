"""EPA's ECHO service: dated Clean Air Act records at a landfill (ADR 0032).

Checked live on 2026-12-04:

- ECHO's per-facility report service (``echodata.epa.gov/echo/dfr_rest_services.get_dfr``)
  did not answer that day: every request timed out with no reply, while ``echo.epa.gov``
  itself answered at once.
- ECHO's own bulk file of the same Clean Air Act records, the ICIS-Air dataset, is at
  https://echo.epa.gov/files/echodownloads/ICIS-AIR_downloads.zip (about 70 MB, rebuilt
  weekly, no login). The fields are defined on ECHO's "ICIS-Air Download Summary" page.
- Each Clean Air Act record belongs to an *air programme id* (``PGM_SYS_ID``). For a Bay Area
  plant it ends in the air district's own site number (``CABAA00006085A9013`` is site A9013).
  Several programme ids can share one EPA registry id: Newby Island's registry id
  110006533117 holds the landfill (A9013) and the recyclery next door (A5472). So records
  are matched by programme id, which keeps a neighbour's records apart.
- Four files are read: facilities (name and address, to check a match), inspections and
  evaluations (``ICIS-AIR_FCES_PCES.csv``: who did it, on site or not, and the date),
  informal actions and formal actions (the date and the type). Rows repeat when a record
  has more than one programme; one row is kept per record.

What is never read: the file of case histories with their priority flags, the stack tests
with their pass or fail, any penalty, and any compliance status. A record here is the
agency's own entry in a federal database, not a finding by this project.
"""

from __future__ import annotations

import shutil
import zipfile
from datetime import date
from pathlib import Path

import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest

SOURCE = "epa-echo"
DOWNLOAD = "https://echo.epa.gov/files/echodownloads/ICIS-AIR_downloads.zip"
ARCHIVE = "ICIS-AIR_downloads.zip"
REPORT = "https://echo.epa.gov/detailed-facility-report?fid={registry_id}"

F_FACILITIES = "ICIS-AIR_FACILITIES.csv"
F_EVALUATIONS = "ICIS-AIR_FCES_PCES.csv"
F_INFORMAL = "ICIS-AIR_INFORMAL_ACTIONS.csv"
F_FORMAL = "ICIS-AIR_FORMAL_ACTIONS.csv"
READ = (F_FACILITIES, F_EVALUATIONS, F_INFORMAL, F_FORMAL)

# STATE_EPA_FLAG: who recorded the activity
AGENCIES = {"L": "local", "S": "state", "E": "epa"}
# ECHO's code for a local air district, to CARB's name for it (as checks.csv's regulator)
DISTRICTS = {
    "BAA": "Bay Area",
    "SAC": "Sacramento Metro",
    "SJV": "San Joaquin Valley Unified",
    "YSA": "Yolo-Solano",
    "NSO": "Northern Sonoma",
}
CHUNK = 500_000


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _download(url: str, path: Path) -> None:
    with (
        httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as client,
        client.stream("GET", url, timeout=600) as r,
    ):
        r.raise_for_status()
        with path.open("wb") as fh:
            for block in r.iter_bytes(1 << 20):
                fh.write(block)


def finished_pulls(raw_root: Path) -> list[Path]:
    """Pull directories with a manifest, oldest first."""
    pulls = sorted((raw_root / SOURCE).glob(f"{SOURCE}-*"))
    return [p for p in pulls if (p / "manifest.json").exists()]


def pull(raw_root: Path) -> Path:
    """Save ECHO's ICIS-Air file as it is served. A pull that fails removes its folder."""
    manifest = PullManifest.start(SOURCE, DOWNLOAD, {})
    pull_dir = raw_root / SOURCE / manifest.pull_id
    pull_dir.mkdir(parents=True, exist_ok=True)
    path = pull_dir / ARCHIVE
    try:
        _download(DOWNLOAD, path)
        with zipfile.ZipFile(path) as z:
            missing = sorted(set(READ) - set(z.namelist()))
            dated = {i.filename: date(*i.date_time[:3]).isoformat() for i in z.infolist()}
        if missing:
            raise ValueError(f"ECHO's ICIS-Air file no longer holds {missing}")
    except BaseException:
        shutil.rmtree(pull_dir, ignore_errors=True)
        raise
    manifest.params = {"files_dated": {f: dated[f] for f in READ}}
    manifest.finish(pull_dir, [path], n_records=len(dated))
    return pull_dir


def pull_date(pull_dir: Path) -> date:
    """The day (UTC) a pull was made, from its id."""
    stamp = pull_dir.name.removeprefix(f"{SOURCE}-")
    return pd.Timestamp(stamp[:8]).date()


def read_crosswalk(path: Path) -> pd.DataFrame:
    """The hand-kept match of landfills to ECHO's air programme ids.

    A landfill may have several (its own permit, and a record EPA opened for an inspection); a
    programme id belongs to one landfill. ``shared`` is true when the id's registry record also
    holds a neighbouring plant, or the id sits at an address shared with one, so a record under
    it may concern the neighbour. A landfill with no match has a blank id and the reason.
    """
    xw = pd.read_csv(path, dtype=str, keep_default_na=False)
    for col in ("confirmed", "shared"):
        xw[col] = xw[col].str.lower() == "true"
    matched = xw[xw["air_id"] != ""]
    repeated = sorted(set(matched.loc[matched["air_id"].duplicated(), "air_id"]))
    if repeated:
        raise ValueError(f"ECHO air programme ids {repeated} are matched more than once")
    return xw


def _read(archive: Path, name: str, ids: set[str] | None = None) -> pd.DataFrame:
    """One file of the archive as text, only the rows of ``ids`` when given."""
    parts = []
    with zipfile.ZipFile(archive) as z, z.open(name) as fh:
        for chunk in pd.read_csv(fh, dtype=str, keep_default_na=False, chunksize=CHUNK):
            parts.append(chunk if ids is None else chunk[chunk["PGM_SYS_ID"].isin(ids)])
    return pd.concat(parts, ignore_index=True)


def facilities(archive: Path, state: str = "CA") -> pd.DataFrame:
    """ECHO's Clean Air Act facilities in one state: the list a match is checked against."""
    fac = _read(archive, F_FACILITIES)
    return fac[fac["STATE"] == state].reset_index(drop=True)


def check_crosswalk(crosswalk: pd.DataFrame, fac: pd.DataFrame) -> list[str]:
    """Matched programme ids that ECHO no longer lists, or lists under another registry id."""
    known = dict(zip(fac["PGM_SYS_ID"], fac["REGISTRY_ID"], strict=True))
    problems = []
    for row in crosswalk[crosswalk["air_id"] != ""].itertuples():
        if row.air_id not in known:
            problems.append(f"{row.site_id}: ECHO no longer lists {row.air_id}")
        elif known[row.air_id] != row.registry_id:
            problems.append(
                f"{row.site_id}: {row.air_id} is now under registry id {known[row.air_id]}"
            )
    return problems


def _dates(values: pd.Series) -> pd.Series:
    """ECHO writes 08-31-2010 in one file and 08/31/2010 in others."""
    return pd.to_datetime(values.str.replace("/", "-"), format="%m-%d-%Y", errors="coerce")


def _text(values: pd.Series) -> pd.Series:
    return values.str.strip().replace({"": None})


def events(archive: Path, crosswalk: pd.DataFrame, fac: pd.DataFrame) -> pd.DataFrame:
    """Every dated Clean Air Act record under a matched programme id, one row per record."""
    xw = crosswalk[crosswalk["air_id"] != ""]
    ids = set(xw["air_id"])
    district = {
        p: DISTRICTS.get(code)
        for p, code in zip(fac["PGM_SYS_ID"], fac["LOCAL_CONTROL_REGION_CODE"], strict=True)
    }
    ev = _read(archive, F_EVALUATIONS, ids).drop_duplicates(["PGM_SYS_ID", "ACTIVITY_ID"])
    ev = pd.DataFrame(
        {
            "air_id": ev["PGM_SYS_ID"],
            "activity_id": ev["ACTIVITY_ID"],
            "event": "evaluation",
            "date": _dates(ev["ACTUAL_END_DATE"]),
            "flag": ev["STATE_EPA_FLAG"],
            "kind": _text(ev["COMP_MONITOR_TYPE_DESC"]),
            "on_site": ev["COMP_MONITOR_TYPE_DESC"].str.contains("On-Site", regex=False),
            "purpose": _text(ev["ACTIVITY_PURPOSE_DESC"]),
            "programs": _text(ev["PROGRAM_CODES"]),
        }
    )
    actions = []
    for name, event, date_col in (
        (F_INFORMAL, "informal-action", "ACHIEVED_DATE"),
        (F_FORMAL, "formal-action", "SETTLEMENT_ENTERED_DATE"),
    ):
        got = _read(archive, name, ids).drop_duplicates(["PGM_SYS_ID", "ACTIVITY_ID"])
        actions.append(
            pd.DataFrame(
                {
                    "air_id": got["PGM_SYS_ID"],
                    "activity_id": got["ACTIVITY_ID"],
                    "event": event,
                    "date": _dates(got[date_col]),
                    "flag": got["STATE_EPA_FLAG"],
                    "kind": _text(got["ENF_TYPE_DESC"]),
                    "on_site": False,
                    "purpose": None,
                    "programs": None,
                }
            )
        )
    out = pd.concat([ev, *actions], ignore_index=True)
    unknown = sorted(set(out["flag"]) - set(AGENCIES))
    if unknown:
        raise ValueError(f"ECHO records carry agency flags not seen before: {unknown}")
    out["agency"] = out.pop("flag").map(AGENCIES)
    out["regulator"] = [
        district.get(a) if agency == "local" else None
        for a, agency in zip(out["air_id"], out["agency"], strict=True)
    ]
    out = out.merge(
        xw[["air_id", "site_id", "registry_id", "confirmed", "shared"]], on="air_id", how="left"
    )
    columns = list(schemas.echo_events.columns)
    return out[columns].sort_values(["site_id", "date", "air_id"]).reset_index(drop=True)


def report_url(registry_id: str) -> str:
    """ECHO's page for a facility, where its inspections and actions are listed."""
    return REPORT.format(registry_id=registry_id)
