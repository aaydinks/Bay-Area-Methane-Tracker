"""Climate TRACE's modelled emissions for each landfill, shown as another group's model (ADR 0053).

Checked live on 2026-12-19:

- **The API.** Climate TRACE's public API, version 7 (``https://api.climatetrace.org/v7``,
  OpenAPI file at ``/v7/docs/openapi.json``, API version 7.3.0), needs no account.
  ``/v7/metadata`` names the data release (``dataVersion`` "v5.13.0", released 2026-11-23) and
  the months it covers (``temporalCoverage`` 2015-01 to 2026-09). ``/v7/sources`` lists the
  sources of one subsector in one area for one year and one gas, ranked by emissions; California
  is the area ``gadmId=USA.5_1`` ("California State", from ``/v7/admins``). It lists 203
  sources in ``solid-waste-disposal`` for 2025, every one a "Sanitary Landfill" with a centroid.
  One gas per call: a comma list is refused ("ch4,co2 is not a valid gas").
  ``/v7/sources/<id>`` gives one source's yearly figures for a span of years and Climate
  TRACE's confidence labels for each year.
- **Which gases.** For 2025 the list carries a figure above zero at every California landfill
  for methane (``ch4``), non-methane volatile organic compounds (``nmvoc``) and fine particles
  (``pm2_5``), all in tonnes. CO2 and N2O read 0 everywhere, though the sector's method says it
  does not estimate them; black carbon, organic carbon, CO, NOx, NH3 and SO2 read 0
  everywhere; ``pm10``, ``h2s`` and ``vocs`` give no list. None of these is read.
- **How the figures are made**, in the solid-waste method (v5.12.0, October 2026): a US landfill
  that reports to EPA's Greenhouse Gas Reporting Program gets its reported methane, carried
  forward unchanged after the last reported year; others are modelled from waste and area.
  At sites with plume detections in at least five separate months (Carbon Mapper's Tanager,
  EMIT, aircraft and others), the estimate is scaled by a factor fitted to those plumes. The
  API does not say which sites were scaled, so every figure from this source stays off the
  public site (``config/data_terms.yaml``). NMVOC and fine particles are a fixed share of the
  methane figure: the same share at every California landfill in 2025.

These are another group's modelled figures. They are never part of the project's estimate, its
model, the operator comparison or any ranking.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import geopandas as gpd
import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from methanewatch import schemas
from methanewatch.provenance import PullManifest, finished_pulls

SOURCE = "climate-trace"  # the key of this source in config/data_terms.yaml
API = "https://api.climatetrace.org/v7"
DOCS = f"{API}/docs/index.html"
SUBSECTOR = "solid-waste-disposal"
AREA = "USA.5_1"  # California State, as /v7/admins names it
LIMIT = 1000  # the most one list call returns; a full list means a page was missed
FIRST_YEAR = 2021  # the first year /v7/sources/<id> serves
SEARCH_M = 3000  # sources this close to a landfill's outline are pulled and listed for a check
CRS_M = "EPSG:32610"

# The gases read, each with its measure id in config/metrics.yaml and the unit Climate TRACE
# gives its emissions factor in (its emissions are in tonnes).
GASES = {
    "ch4": ("ct_ch4", "t of CH4 per t of waste"),
    "nmvoc": ("ct_nmvoc", "t of NMVOC per t of waste"),
    "pm2_5": ("ct_pm25", "t of PM2_5 per t of waste"),
}
NAME = "ct_source_name"
RELEASE = "ct_release"
CONFIDENCE = "ct_ch4_confidence"
UNITS = {
    NAME: "name",
    RELEASE: "release",
    CONFIDENCE: "label",
    **{metric_id: "t/yr" for metric_id, _ in GASES.values()},
}
CONFIDENCE_LABELS = ["very low", "low", "medium", "high", "very high"]

# Words that say what kind of place a name is, not which place: dropped before names are
# compared. "&" is read as "and".
GENERIC_WORDS = frozenset(
    {
        *("landfill", "lf", "slf", "sanitary", "disposal", "site", "facility", "recycling"),
        *("county", "city", "of", "the", "and", "at", "inc", "company", "solid", "waste"),
        *("resource", "recovery", "center", "rubbish"),
    }
)

# confirmed: by the rule of ADR 0053, rechecked on every run. confirmed-by-hand: a person checked
# the match against the source (for a point outside the outline, or names that differ); not
# rechecked against the rule. check: awaiting a hand check, not shown. none: no source near.
BY_HAND = "confirmed-by-hand"
SHOWN = ["confirmed", BY_HAND]
STATUSES = ["confirmed", BY_HAND, "check", "none"]
CROSSWALK_COLUMNS = ["site_id", "ct_source_id", "ct_name", "status", "notes"]


# ---- pull -----------------------------------------------------------------------------------


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30))
def _get(client: httpx.Client, url: str, params: dict | None = None) -> dict | list:
    r = client.get(url, params=params, timeout=120)
    r.raise_for_status()
    return r.json()


def newest_full_year(metadata: dict) -> int:
    """The newest calendar year the release covers in full, from its ``temporalCoverage``."""
    end = str(metadata["temporalCoverage"]["end"])
    m = re.fullmatch(r"(\d{4})-(\d{2})", end)
    if not m:
        raise ValueError(f"Climate TRACE's coverage ends {end!r}; expected YYYY-MM")
    year, month = int(m.group(1)), int(m.group(2))
    return year if month == 12 else year - 1


def release(metadata: dict) -> str:
    version = metadata.get("dataVersion")
    if not isinstance(version, str) or not version:
        raise ValueError("Climate TRACE's metadata names no data release")
    return version


def check_list(payload: object, gas: str, year: int) -> list[dict]:
    """One gas's list of California landfills, refused when its layout is not the one read."""
    if not isinstance(payload, list) or not payload:
        raise ValueError(f"Climate TRACE gave no list of landfills for {gas} in {year}")
    if len(payload) >= LIMIT:
        raise ValueError(f"Climate TRACE's {gas} list is full ({LIMIT}); some may be missing")
    unit = GASES[gas][1]
    for s in payload:
        problem = None
        if s.get("subsector") != SUBSECTOR or s.get("gas") != gas or s.get("year") != year:
            problem = "another subsector, gas or year"
        elif s.get("emissionsFactorUnits") != unit:
            problem = f"unit {s.get('emissionsFactorUnits')!r}, not {unit!r}"
        elif not isinstance(s.get("emissionsQuantity"), int | float) or s["emissionsQuantity"] < 0:
            problem = "a figure that is not a number of tonnes"
        elif not isinstance(s.get("id"), int) or not s.get("name"):
            problem = "no id or name"
        elif not all(
            isinstance(s.get("centroid", {}).get(k), int | float) for k in ("longitude", "latitude")
        ):
            problem = "no point"
        if problem:
            raise ValueError(f"Climate TRACE's {gas} list has {problem} (source {s.get('id')})")
    ids = [s["id"] for s in payload]
    if len(set(ids)) != len(ids):
        raise ValueError(f"Climate TRACE's {gas} list names a source twice")
    return payload


def check_detail(payload: object, source_id: int, year: int) -> dict:
    """One source's yearly methane and confidence labels, refused when the layout differs."""
    if not isinstance(payload, dict) or payload.get("id") != source_id:
        raise ValueError(f"Climate TRACE gave no record for source {source_id}")
    years = {e.get("year") for e in payload.get("emissions") or [] if e.get("gas") == "ch4"}
    if year not in years:
        raise ValueError(f"Climate TRACE's record for source {source_id} has no {year} methane")
    return payload


def _points(sources: list[dict]) -> gpd.GeoDataFrame:
    df = pd.DataFrame(
        {
            "source_id": [str(s["id"]) for s in sources],
            "lon": [float(s["centroid"]["longitude"]) for s in sources],
            "lat": [float(s["centroid"]["latitude"]) for s in sources],
        }
    )
    return gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs="EPSG:4326")


def near_sites(points: gpd.GeoDataFrame, sites: gpd.GeoDataFrame, within_m: float) -> list[str]:
    """Source ids whose point lies within ``within_m`` of any landfill's outline."""
    pts = points.to_crs(CRS_M)
    outlines = sites.to_crs(CRS_M).geometry
    near = pts.geometry.apply(lambda p: bool((outlines.distance(p) <= within_m).any()))
    return sorted(pts.loc[near, "source_id"], key=int)


def pull(
    raw_root: Path,
    sites: gpd.GeoDataFrame,
    client: httpx.Client | None = None,
    pause_s: float = 0.2,
    also: tuple[str, ...] = (),
) -> Path:
    """Download the release's California landfill lists and the records of those near a site.

    The release is read before and after, and the pull is refused if it changed in between, so
    every file comes from one release. Everything is fetched and checked before the folder is
    made, so a failed pull leaves nothing behind. The API is a beta service that asks for low
    volume: one list call per gas and one record call per nearby source, with a short pause.
    ``also`` names further sources whose record is wanted (matches confirmed by hand that lie
    beyond the search distance); one that is not in this release's list is skipped.
    """
    files: dict[str, object] = {}
    with client or httpx.Client(headers={"User-Agent": "methanewatch"}, follow_redirects=True) as c:
        metadata = _get(c, f"{API}/metadata")
        version, year = release(metadata), newest_full_year(metadata)
        files["metadata.json"] = metadata
        lists = {}
        for gas in GASES:
            params = {
                "subsectors": SUBSECTOR,
                "gadmId": AREA,
                "year": year,
                "gas": gas,
                "limit": LIMIT,
            }
            lists[gas] = check_list(_get(c, f"{API}/sources", params), gas, year)
            files[f"sources-{gas}.json"] = lists[gas]
        listed = {str(s["id"]) for s in lists["ch4"]}
        near = near_sites(_points(lists["ch4"]), sites, SEARCH_M)
        near = sorted(set(near) | (set(also) & listed), key=int)
        for source_id in near:
            time.sleep(pause_s)
            params = {
                "start": str(FIRST_YEAR),
                "end": str(year),
                "timeGranularity": "year",
                "gas": "ch4",
            }
            detail = _get(c, f"{API}/sources/{source_id}", params)
            files[f"source/{source_id}.json"] = check_detail(detail, int(source_id), year)
        after = _get(c, f"{API}/metadata")
        if release(after) != version:
            raise ValueError(
                f"Climate TRACE's release changed during the pull ({version} to {release(after)})"
            )
    manifest = PullManifest.start(
        SOURCE,
        API,
        {
            "release": version,
            "year": year,
            "area": AREA,
            "subsector": SUBSECTOR,
            "gases": list(GASES),
            "search_m": SEARCH_M,
            "sources_near_sites": len(near),
        },
    )
    pull_dir = raw_root / SOURCE / manifest.pull_id
    paths = []
    for name, payload in files.items():
        path = pull_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=1, sort_keys=True))
        paths.append(path)
    manifest.finish(pull_dir, paths, n_records=len(lists["ch4"]))
    return pull_dir


def pulls(raw_root: Path) -> list[Path]:
    """Finished pulls, oldest first."""
    return finished_pulls(raw_root / SOURCE, f"{SOURCE}-")


# ---- read a pull ----------------------------------------------------------------------------


def pull_params(pull_dir: Path) -> dict:
    return json.loads((pull_dir / "manifest.json").read_text())["params"]


def read_pull(pull_dir: Path) -> pd.DataFrame:
    """Every California landfill of a pull: its figures for the pull's year, one row each.

    The confidence label is filled in only for the sources whose record was pulled (those near
    a landfill).
    """
    params = pull_params(pull_dir)
    year = int(params["year"])
    lists = {
        gas: check_list(json.loads((pull_dir / f"sources-{gas}.json").read_text()), gas, year)
        for gas in GASES
    }
    base = lists["ch4"]
    out = pd.DataFrame(
        {
            "source_id": [str(s["id"]) for s in base],
            "name": [s["name"] for s in base],
            "asset_type": [s.get("assetType") for s in base],
            "lon": [float(s["centroid"]["longitude"]) for s in base],
            "lat": [float(s["centroid"]["latitude"]) for s in base],
        }
    )
    for gas, (metric_id, _) in GASES.items():
        figures = {str(s["id"]): float(s["emissionsQuantity"]) for s in lists[gas]}
        out[metric_id] = out["source_id"].map(figures)
    labels = {}
    for path in sorted((pull_dir / "source").glob("*.json")):
        detail = json.loads(path.read_text())
        mine = [c for c in detail.get("confidence") or [] if c.get("year") == year]
        if mine and mine[0].get("ch4_emissions"):
            labels[str(detail["id"])] = mine[0]["ch4_emissions"]
    out[CONFIDENCE] = out["source_id"].map(labels)
    out["year"] = year
    out["release"] = params["release"]
    return schemas.climate_trace_sources.validate(
        out.sort_values("source_id", key=lambda s: s.astype(int), ignore_index=True)
    )


def methane_series(pull_dir: Path) -> pd.DataFrame:
    """Yearly methane of each source whose record was pulled: source_id, year, ch4_t."""
    rows = []
    for path in sorted((pull_dir / "source").glob("*.json")):
        detail = json.loads(path.read_text())
        rows += [
            {
                "source_id": str(detail["id"]),
                "year": int(e["year"]),
                "ch4_t": float(e["emissionsQuantity"]),
            }
            for e in detail.get("emissions") or []
            if e.get("gas") == "ch4"
        ]
    return pd.DataFrame(rows, columns=["source_id", "year", "ch4_t"])


# ---- match to the registry ------------------------------------------------------------------


def name_words(name: str) -> frozenset[str]:
    """The words of a name that say which place it is: lower case, "&" read as "and", words
    split at anything that is not a letter or digit, and generic words dropped."""
    words = re.split(r"[^0-9a-z]+", str(name).casefold().replace("&", " and "))
    return frozenset(w for w in words if w and w not in GENERIC_WORDS)


def names_agree(a: str, b: str) -> bool:
    """Two names agree when every distinctive word of one is in the other."""
    wa, wb = name_words(a), name_words(b)
    return bool(wa) and bool(wb) and (wa <= wb or wb <= wa)


def _provisional(site) -> bool:
    return str(getattr(site, "polygon_source", "") or "").startswith("provisional")


def candidates(
    sources: pd.DataFrame, sites: gpd.GeoDataFrame, within_m: float = SEARCH_M
) -> pd.DataFrame:
    """Every source within ``within_m`` of a landfill's outline, with what the match rule reads.

    ``inside`` is true when the source's point lies inside or on the outline (no buffer).
    """
    pts = gpd.GeoDataFrame(
        sources[["source_id", "name"]],
        geometry=gpd.points_from_xy(sources["lon"], sources["lat"]),
        crs="EPSG:4326",
    ).to_crs(CRS_M)
    rows = []
    for site in sites.to_crs(CRS_M).itertuples():
        dist = pts.distance(site.geometry)
        for i in dist.index[dist <= within_m]:
            rows.append(
                {
                    "site_id": site.site_id,
                    "site_name": site.name,
                    "source_id": pts.loc[i, "source_id"],
                    "ct_name": pts.loc[i, "name"],
                    "distance_m": round(float(dist[i]), 1),
                    "inside": bool(dist[i] == 0),
                    "names_agree": names_agree(site.name, pts.loc[i, "name"]),
                    "outline_provisional": _provisional(site),
                }
            )
    cols = [
        "site_id",
        "site_name",
        "source_id",
        "ct_name",
        "distance_m",
        "inside",
        "names_agree",
        "outline_provisional",
    ]
    return pd.DataFrame(rows, columns=cols).sort_values(
        ["site_id", "distance_m"], ignore_index=True
    )


def suggest(cands: pd.DataFrame, sites: gpd.GeoDataFrame) -> pd.DataFrame:
    """A crosswalk row for every landfill, by the rule of ADR 0053.

    ``confirmed`` when exactly one source lies inside the outline with a name that agrees, and
    that source is inside no other landfill's outline. ``check`` when any source is within the
    search distance otherwise. ``none`` when no source is.
    """
    strong = cands[cands["inside"] & cands["names_agree"]]
    inside_elsewhere = cands[cands["inside"]].groupby("source_id")["site_id"].nunique()
    rows = []
    for site in sites.itertuples():
        mine = cands[cands["site_id"] == site.site_id]
        hit = strong[strong["site_id"] == site.site_id]
        if len(hit) == 1 and inside_elsewhere.get(hit.iloc[0]["source_id"], 0) == 1:
            r = hit.iloc[0]
            note = "Point inside the outline; names agree."
            if r["outline_provisional"]:
                note += " The outline is a provisional buffer."
            rows.append([site.site_id, r["source_id"], r["ct_name"], "confirmed", note])
        elif len(mine):
            parts = []
            for r in mine.itertuples():
                where = (
                    "inside the outline"
                    if r.inside
                    else f"{r.distance_m:,.0f} m outside the outline"
                )
                agree = "names agree" if r.names_agree else "names differ"
                parts.append(f"{r.source_id} '{r.ct_name}', {where}, {agree}")
            first = mine.iloc[0]
            rows.append(
                [
                    site.site_id,
                    first["source_id"],
                    first["ct_name"],
                    "check",
                    "Awaiting a hand check. " + "; ".join(parts) + ".",
                ]
            )
        else:
            rows.append(
                [
                    site.site_id,
                    "",
                    "",
                    "none",
                    f"No Climate TRACE landfill within {SEARCH_M:,} m of the outline.",
                ]
            )
    return pd.DataFrame(rows, columns=CROSSWALK_COLUMNS)


def read_crosswalk(path: Path) -> pd.DataFrame:
    """The registry's match of landfills to Climate TRACE sources. Only ``confirmed`` rows are
    shown; one source belongs to one landfill only."""
    xw = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in CROSSWALK_COLUMNS if c not in xw.columns]
    if missing:
        raise ValueError(f"{path.name} has no column {missing}")
    bad = sorted(set(xw["status"]) - set(STATUSES))
    if bad:
        raise ValueError(f"{path.name} has statuses {bad}; allowed: {STATUSES}")
    if xw["site_id"].duplicated().any():
        raise ValueError(f"{path.name} lists a landfill twice")
    confirmed = xw[xw["status"].isin(SHOWN)]
    if (confirmed["ct_source_id"] == "").any():
        raise ValueError(f"{path.name} has a confirmed row with no Climate TRACE source")
    repeated = confirmed[confirmed["ct_source_id"].duplicated(keep=False)]
    if len(repeated):
        raise ValueError(
            "Climate TRACE sources confirmed for more than one landfill: "
            f"{sorted(repeated['site_id'])}"
        )
    return xw


def source_url(source_id: str, year: int) -> str:
    """The source's page on Climate TRACE's map."""
    return f"https://climatetrace.org/explore/#admin=&gas=co2e&year={year}&timeframe=100&sector=&asset={source_id}"


def measures(
    sources: pd.DataFrame,
    crosswalk: pd.DataFrame,
    cands: pd.DataFrame,
    sites: gpd.GeoDataFrame,
    *,
    pull_id: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``site_metrics`` rows for each confirmed landfill, and the confirmed rows left out.

    A match confirmed by the rule is shown only while it still holds in this pull: the source is
    listed, its point is inside the landfill's outline and the names agree. Otherwise it is left
    out with the reason, for a fresh hand check. A match confirmed by hand needs only to be
    listed. A row is ``confirmed`` when a person checked the match or the outline is not
    provisional.
    """
    by_id = sources.set_index("source_id")
    by_site = sites.set_index("site_id")
    rows, left_out = [], []
    for x in crosswalk[crosswalk["status"].isin(SHOWN)].itertuples():
        if x.site_id not in by_site.index:
            left_out.append((x.site_id, x.ct_source_id, "not in the site table"))
            continue
        if x.ct_source_id not in by_id.index:
            left_out.append((x.site_id, x.ct_source_id, "not in this release's California list"))
            continue
        by_hand = x.status == BY_HAND
        if not by_hand:
            c = cands[(cands["site_id"] == x.site_id) & (cands["source_id"] == x.ct_source_id)]
            if c.empty or not bool(c.iloc[0]["inside"]):
                left_out.append((x.site_id, x.ct_source_id, "point no longer inside the outline"))
                continue
            if not bool(c.iloc[0]["names_agree"]):
                left_out.append((x.site_id, x.ct_source_id, "names no longer agree"))
                continue
        s = by_id.loc[x.ct_source_id]
        cells: list[tuple[str, float | None, str | None]] = [
            (NAME, None, s["name"]),
            (RELEASE, None, s["release"]),
            *[(metric_id, float(s[metric_id]), None) for metric_id, _ in GASES.values()],
        ]
        if isinstance(s[CONFIDENCE], str):
            cells.insert(3, (CONFIDENCE, None, s[CONFIDENCE]))
        site = by_site.loc[x.site_id]
        rows += [
            {
                "site_id": x.site_id,
                "metric_id": metric_id,
                "period": str(int(s["year"])),
                "source": SOURCE,
                "value": value,
                "value_text": text,
                "unit": UNITS[metric_id],
                "kind": "context",
                "confirmed": by_hand
                or not str(site.get("polygon_source") or "").startswith("provisional"),
                "source_id": x.ct_source_id,
                "url": source_url(x.ct_source_id, int(s["year"])),
                "pull_id": pull_id,
            }
            for metric_id, value, text in cells
        ]
    out = pd.DataFrame(rows, columns=[*schemas.site_metrics.columns, "pull_id"])
    gone = pd.DataFrame(left_out, columns=["site_id", "ct_source_id", "reason"])
    return schemas.site_metrics.validate(out), gone
