"""Index-first access to series.csv and meta/*.csv (AGENTS.md: don't glob feeds).

Teams and series are followed by ID, never by name. Every ID is a string. Column names
live in the constants below so a probe finding is a one-line fix.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from pathlib import Path

from .config import data_dir

# --- column names -------------------------------------------------------------------
# VERIFY: A10 — val/series.csv columns
SERIES_ID, SERIES_EVENT, SERIES_START = "series_id", "event", "scheduled_start"
# VERIFY: A11 — meta/games.csv columns
GAME_SERIES, GAME_TEAM1, GAME_TEAM2, GAME_VALID = "series_id", "team1_id", "team2_id", "session_valid"
# VERIFY: A12 — meta/teams.csv columns and the separator inside other_names
TEAM_ID, TEAM_NAME, TEAM_OTHER_NAMES, TITLE = "team_id", "name", "other_names", "title"
OTHER_NAMES_SEP = "|"

LOW_RATE_EVENT_HINT = "VCT Americas"  # 2025 Kickoff/Stage 1/Stage 2 sample at ~1 Hz
FALSE_VALUES = {"false", "0", "no", "f"}


def _rows(path: Path) -> Iterator[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def val_series(root: Path | None = None) -> list[dict[str, str]]:
    return list(_rows((root or data_dir()) / "val" / "series.csv"))


def meta_table(name: str, title: str = "val", root: Path | None = None) -> list[dict[str, str]]:
    """Rows of meta/<name>.csv for one title. Tables without a title column pass through."""
    rows = _rows((root or data_dir()) / "meta" / f"{name}.csv")
    return [r for r in rows if r.get(TITLE) in (None, "", title)]


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def find_team(query: str, root: Path | None = None) -> list[dict[str, str]]:
    """Exact team_id first; then exact name/alias; then substring. Case-insensitive.

    Returns a list because names are ambiguous: callers must pick by ID.
    """
    teams = meta_table("teams", root=root)
    exact_id = [t for t in teams if t.get(TEAM_ID) == query.strip()]
    if exact_id:
        return exact_id
    q = _norm(query)
    if not q:
        return []

    def names(t: dict[str, str]) -> list[str]:
        alts = (t.get(TEAM_OTHER_NAMES) or "").split(OTHER_NAMES_SEP)
        return [_norm(n) for n in [t.get(TEAM_NAME, ""), *alts] if n.strip()]

    exact = [t for t in teams if q in names(t)]
    if exact:
        return exact
    return [t for t in teams if any(q in n for n in names(t))]


def _series_lookup(root: Path | None) -> dict[str, dict[str, str]]:
    return {s[SERIES_ID]: s for s in val_series(root) if s.get(SERIES_ID)}


def series_for_team(
    team_id: str,
    root: Path | None = None,
    valid_only: bool = True,
    since: str | None = None,
    events: Iterable[str] | None = None,
) -> list[str]:
    """Series IDs where the team played (from meta/games.csv, by ID), oldest first.

    since:  ISO date 'YYYY-MM-DD'; keeps series scheduled on or after it.
    events: case-insensitive substrings; keeps series whose event matches any of them.
    Series missing from series.csv are dropped when a date/event filter is given.
    """
    team_id = str(team_id)
    wanted: list[str] = []
    for g in meta_table("games", root=root):
        if team_id not in (g.get(GAME_TEAM1), g.get(GAME_TEAM2)):
            continue
        if valid_only and (g.get(GAME_VALID) or "").strip().lower() in FALSE_VALUES:
            continue
        sid = g.get(GAME_SERIES)
        if sid and sid not in wanted:
            wanted.append(sid)

    lookup = _series_lookup(root)
    ev = [_norm(e) for e in events or [] if e.strip()]
    out = []
    for sid in wanted:
        s = lookup.get(sid)
        if s is None:
            if since or ev:
                continue
            out.append(sid)
            continue
        if since and (s.get(SERIES_START) or "")[:10] < since:
            continue
        if ev and not any(e in _norm(s.get(SERIES_EVENT, "")) for e in ev):
            continue
        out.append(sid)
    out.sort(key=lambda sid: (lookup.get(sid, {}).get(SERIES_START) or "", sid))
    return out


def is_low_rate_event(event: str, scheduled_start: str) -> bool:
    """Heuristic flag; the supplement's frame gaps are the ground truth (casts.py)."""
    return LOW_RATE_EVENT_HINT.lower() in (event or "").lower() and (scheduled_start or "").startswith("2025")


def is_low_rate(series_id: str, root: Path | None = None) -> bool:
    """True if the series belongs to the ~1 Hz VCT Americas 2025 set. Unknown → False."""
    s = _series_lookup(root).get(str(series_id))
    return bool(s) and is_low_rate_event(s.get(SERIES_EVENT, ""), s.get(SERIES_START, ""))
