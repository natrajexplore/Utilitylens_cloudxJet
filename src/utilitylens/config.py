"""Paths and settings. The GRID data always lives outside the repo.

Security notes (see SECURITY.md):
- `STL_DATA_DIR` must resolve OUTSIDE the repo (licence: data never enters git).
- The cache dir must be outside the repo or inside the gitignored `.cache/`.
- Series IDs are validated before they are used to build a path (no traversal).
- Path checks resolve symlinks and are case-insensitive on Windows.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = "../stl-hackathon-2026-grid-starter"
DEFAULT_CACHE_DIR = ".cache"

# GRID series IDs are numeric strings today; allow a conservative superset.
_SERIES_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _load_dotenv(path: Path = REPO_ROOT / ".env") -> None:
    """Minimal .env loader (KEY=VALUE lines); real env vars win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def _norm(p: Path) -> str:
    return os.path.normcase(str(p.resolve()))


def is_within(child: Path, parent: Path) -> bool:
    """True if `child` is `parent` or below it (symlinks resolved, case-safe)."""
    c, p = _norm(child), _norm(parent)
    return c == p or c.startswith(p.rstrip(os.sep) + os.sep)


def _resolve(raw: str) -> Path:
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = REPO_ROOT / p
    return p.resolve()


def validate_series_id(series_id: str) -> str:
    """Reject anything that could escape the data directory when used in a path."""
    if not isinstance(series_id, str) or not _SERIES_ID_RE.fullmatch(series_id):
        raise ValueError(f"invalid series id: {series_id!r}")
    return series_id


def data_dir() -> Path:
    p = _resolve(os.environ.get("STL_DATA_DIR", DEFAULT_DATA_DIR))
    if is_within(p, REPO_ROOT):
        raise RuntimeError(
            f"STL_DATA_DIR={p} is inside the project repo. Keep the GRID data clone "
            "next to the repo, not inside it (data licence + AGENTS.md rule 1)."
        )
    return p


def cache_dir(create: bool = True) -> Path:
    p = _resolve(os.environ.get("UTILITYLENS_CACHE_DIR", DEFAULT_CACHE_DIR))
    if is_within(p, REPO_ROOT) and not is_within(p, REPO_ROOT / DEFAULT_CACHE_DIR):
        raise RuntimeError(
            f"UTILITYLENS_CACHE_DIR={p} is inside the repo but not under .cache/. Derived "
            "data must stay in a gitignored location (AGENTS.md rule 1)."
        )
    if is_within(p, data_dir()):
        raise RuntimeError("UTILITYLENS_CACHE_DIR must not be inside the GRID data clone.")
    if create:
        p.mkdir(parents=True, exist_ok=True)
    return p


def duckdb_path() -> Path:
    return cache_dir() / "utilitylens.duckdb"


def zones_path() -> Path:
    return cache_dir() / "zones.json"


def val_feed_path(series_id: str) -> Path:
    return data_dir() / "val" / f"events_{validate_series_id(series_id)}_grid.jsonl.zst"


def val_supplement_path(series_id: str) -> Path:
    return data_dir() / "val-ability-supplements" / f"{validate_series_id(series_id)}.jsonl.zst"
