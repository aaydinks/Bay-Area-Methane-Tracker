"""Provenance for raw pulls and model runs.

Every download writes ``data/raw/<source>/<pull_id>/manifest.json``; every
model run writes ``data/processed/runs/<run_id>.json``. Published figures cite
the ``run_id``.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_id(prefix: str, when: datetime | None = None) -> str:
    """Sortable identifier such as ``carbonmapper-20261003T143000Z``."""
    when = when or utcnow()
    return f"{prefix}-{when.strftime('%Y%m%dT%H%M%SZ')}"


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def git_sha(repo: Path | None = None) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip()


@dataclass
class PullManifest:
    pull_id: str
    source: str
    endpoint: str
    params: dict[str, Any]
    started_at: str
    finished_at: str | None = None
    n_records: int | None = None
    files: dict[str, str] = field(default_factory=dict)  # relative path -> sha256
    git_sha: str | None = None

    @classmethod
    def start(cls, source: str, endpoint: str, params: dict[str, Any]) -> PullManifest:
        now = utcnow()
        return cls(
            pull_id=new_id(source, now),
            source=source,
            endpoint=endpoint,
            params=params,
            started_at=now.isoformat(),
            git_sha=git_sha(),
        )

    def finish(self, pull_dir: Path, files: Iterable[Path], n_records: int) -> Path:
        self.finished_at = utcnow().isoformat()
        self.n_records = n_records
        self.files = {str(p.relative_to(pull_dir)): sha256_file(p) for p in files}
        out = pull_dir / "manifest.json"
        out.write_text(json.dumps(asdict(self), indent=2, sort_keys=True))
        return out


def read_manifests(raw_root: Path) -> list[dict[str, Any]]:
    """Collect every pull manifest under ``raw_root`` (for ``provenance.parquet``)."""
    return [json.loads(p.read_text()) for p in sorted(raw_root.glob("*/*/manifest.json"))]


_PULL_STAMP = re.compile(r"-(\d{8}T\d{6}Z)(?:-\d+)?$")


class PullChanged(ValueError):
    """A saved download no longer matches its manifest."""


def pull_time(pull_id: str) -> datetime:
    """When a pull started, read from the end of its id (``...-20261003T143000Z``)."""
    m = _PULL_STAMP.search(pull_id)
    if not m:
        raise ValueError(f"no start time in pull id {pull_id!r}")
    return datetime.strptime(m.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def through(pulls: Iterable[Path], when: datetime | None) -> list[Path]:
    """The pulls started at or before ``when``, in the order given; all of them when None."""
    pulls = list(pulls)
    return pulls if when is None else [p for p in pulls if pull_time(p.name) <= when]


def finished_pulls(source_dir: Path, prefix: str, when: datetime | None = None) -> list[Path]:
    """Pull folders of ``source_dir`` named ``<prefix>...`` that have a manifest, oldest first.

    A folder with no manifest is a pull that did not finish, and is ignored. With ``when``,
    only pulls started at or before it are returned.
    """
    pulls = sorted(p for p in source_dir.glob(f"{prefix}*") if (p / "manifest.json").exists())
    return through(pulls, when)


def verify_pull(pull_dir: Path, files: Iterable[str] | None = None) -> int:
    """Check a pull's files against the hashes in its manifest; return how many were checked.

    ``files`` are paths relative to the pull folder; by default every file the manifest lists.
    Raises ``PullChanged`` when a file is missing, is not listed, or has another hash.
    """
    path = pull_dir / "manifest.json"
    if not path.exists():
        raise PullChanged(f"{pull_dir.name} has no manifest")
    listed = json.loads(path.read_text()).get("files") or {}
    names = sorted(listed) if files is None else sorted(set(files))
    for name in names:
        if name not in listed:
            raise PullChanged(f"{pull_dir.name}/{name} is not listed in the pull's manifest")
        if not (pull_dir / name).exists():
            raise PullChanged(f"{pull_dir.name}/{name} is listed in the manifest but missing")
        if sha256_file(pull_dir / name) != listed[name]:
            raise PullChanged(f"{pull_dir.name}/{name} differs from the hash in its manifest")
    return len(names)


def verify_files(files: Iterable[Path]) -> int:
    """``verify_pull`` for loose files: each is checked in the nearest folder above it that
    has a manifest. Returns how many were checked."""
    by_pull: dict[Path, list[str]] = {}
    for f in files:
        pull_dir = next((d for d in f.parents if (d / "manifest.json").exists()), None)
        if pull_dir is None:
            raise PullChanged(f"{f} is not inside a pull with a manifest")
        by_pull.setdefault(pull_dir, []).append(str(f.relative_to(pull_dir)))
    return sum(verify_pull(d, names) for d, names in sorted(by_pull.items()))


def git_dirty(repo: Path | None = None) -> bool | None:
    """True when tracked files differ from HEAD, so the run is not reproducible from git_sha."""
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return bool(out.stdout.strip())


def config_hashes(config_dir: Path | None = None) -> dict[str, str]:
    from methanewatch.config import CONFIG_DIR

    config_dir = config_dir or CONFIG_DIR
    return {p.name: sha256_file(p) for p in sorted(config_dir.glob("*.yaml"))}


def run_manifest(run_id: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """What a published number depends on: code version, config, library versions, and whether
    model code is compiled with exact arithmetic (decision record 0043)."""
    import numpy
    import pymc
    import pytensor

    from methanewatch.model import numerics

    compiled = numerics.settings()
    return {
        "run_id": run_id,
        "created_at": utcnow().isoformat(),
        "git_sha": git_sha(),
        "git_dirty": git_dirty(),
        "config_sha256": config_hashes(),
        "versions": {
            "pymc": pymc.__version__,
            "pytensor": pytensor.__version__,
            "numpy": numpy.__version__,
            "nutpie": compiled["nutpie"],
            "numba": compiled["numba"],
        },
        "numba_fastmath": compiled["numba_fastmath"],
        **(extra or {}),
    }
