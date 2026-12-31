"""The periods a fit can cover, each with its own passes, instruments and plume search.

The project's estimate covers the passes since ``ingest.start`` (the current period). Carbon
Mapper's aircraft campaigns from before that day make a second, earlier period (decision record
0060): the same model and priors, fitted on its own passes with its own instruments, so neither
period's passes can move the other's estimates.

A fit records its period in its run manifest. A manifest with none is of the current period,
since every fit made before there was a second one is.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from methanewatch.config import InstrumentsConfig
from methanewatch.model import searched


@dataclass(frozen=True)
class Period:
    name: str
    folder: str = ""  # under data/interim; holds detections.parquet
    build_step: str = "mw coverage build"

    def detections(self, interim: Path) -> Path:
        return interim / self.folder / "detections.parquet"

    def plume_tables(self, interim: Path) -> dict[str, int]:
        """Rows in each plume table whose search covers this period's scenes, by source."""
        if self.name == CURRENT.name:
            return searched.plume_tables(interim)
        path = interim / self.folder / "plumes.parquet"
        return {EARLIER_SOURCE: len(pd.read_parquet(path))} if path.exists() else {}

    def label(self, det: pd.DataFrame) -> str:
        """The ``period`` column of the estimates: ``all`` for the current period, else the
        first and last year of the passes fitted."""
        if self.name == CURRENT.name:
            return "all"
        years = pd.to_datetime(det["acquired_utc"], utc=True).dt.year
        first, last = int(years.min()), int(years.max())
        return str(first) if first == last else f"{first} to {last}"


CURRENT = Period("current")
# The source whose plume list covers the earlier scenes (ingest/carbonmapper_history.py)
EARLIER_SOURCE = "carbonmapper-history"
EARLIER = Period("earlier", "carbonmapper_history", "mw ingest carbonmapper-history --offline")
PERIODS = {p.name: p for p in (CURRENT, EARLIER)}


def get(name: str) -> Period:
    if name not in PERIODS:
        raise ValueError(f"no period named {name!r}; choose from {sorted(PERIODS)}")
    return PERIODS[name]


def of_run(manifest: dict) -> Period:
    """The period a model run, or a check of one, was made for."""
    return get(manifest.get("period") or CURRENT.name)


def wrong_period(det: pd.DataFrame, instruments: InstrumentsConfig, period: Period) -> list[str]:
    """Instruments in ``det`` whose detection curve belongs to another period."""
    return sorted(
        name
        for name in det["instrument"].unique()
        if name in instruments.instruments and instruments.instruments[name].period != period.name
    )
