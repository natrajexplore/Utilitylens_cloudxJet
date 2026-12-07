"""Casts join: ability supplement ⨝ rounds ⨝ rosters → one `Cast` per usable cast.

Rules (AGENTS.md §2, supplement README, docs/ASSUMPTIONS.md A15, A16, A21–A23):
- Keep `in_grid` casts by default (others are mostly buy-phase/between-round signatures).
- Pick the caster state by quality via `landing.choose_caster_state`: `interpolated`
  normally, the frame with the smaller |offset_ms| for `gap_exceeded`, skip `missing_both`.
- A cast belongs to the round of the same `game_id` whose [start, end] holds its
  `occurred_at`. `t_in_round` is measured from freeze end like `feed.Kill` (negative =
  buy phase). Casts of dropped (rolled-back) games find no round and are dropped.
- Team and agent come from `meta/rosters.csv` by (game_id, player_id); side comes from
  the round, because sides swap at half time.
- Low-rate (~1 Hz) casts are flagged from the frame gap itself, falling back to the
  series flag, and get `weight = LOW_RATE_WEIGHT` so aggregates can down-weight them.
"""

from __future__ import annotations

import bisect
import dataclasses
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .catalogue import Ability
from .config import val_supplement_path
from .feed import Round, parse_ts
from .gridio import read_jsonl_zst
from .index import meta_table
from .landing import CasterState, Vec3, choose_caster_state, estimate_from_state

# 5 Hz frames are ~200 ms apart, 1 Hz frames ~1000 ms (supplement README).
LOW_RATE_GAP_MS = 600.0
LOW_RATE_WEIGHT = 0.5  # design choice, not a data fact: halve the vote of imprecise casts

# meta/rosters.csv columns, verified A21
ROSTER_GAME, ROSTER_PLAYER, ROSTER_TEAM, ROSTER_AGENT = (
    "game_id", "player_id", "team_id", "character_name")


@dataclass(frozen=True)
class RosterEntry:
    team_id: str
    agent: str | None


@dataclass(frozen=True)
class Cast:
    series_id: str
    game_id: str
    round_id: str
    round_number: int | None
    t_in_round: float | None
    occurred_at: str
    grid_event_id: str | None
    player_id: str
    team_id: str | None
    agent: str | None
    side: str | None
    ability: str | None
    slot: str | None
    charges: int | None
    position: Vec3
    view: Vec3
    velocity: Vec3
    quality: str
    source: str  # interpolated | frame_before | frame_after
    low_rate: bool
    weight: float
    # filled by land_cast(); landing points are ESTIMATES (AGENTS.md §2)
    category: str | None = None
    kind: str | None = None
    land_x: float | None = None
    land_y: float | None = None
    land_method: str | None = None
    land_conf: float | None = None

    def caster_state(self) -> CasterState:
        return CasterState(self.position, self.view, self.velocity, self.quality, self.source)


# --- rosters ----------------------------------------------------------------------------

def roster_lookup(rows: Iterable[dict[str, str]]) -> dict[tuple[str, str], RosterEntry]:
    """(game_id, player_id) → team and agent. Rows missing an id are skipped."""
    out: dict[tuple[str, str], RosterEntry] = {}
    for r in rows:
        gid, pid, tid = r.get(ROSTER_GAME), r.get(ROSTER_PLAYER), r.get(ROSTER_TEAM)
        if gid and pid and tid:
            out[(gid, pid)] = RosterEntry(team_id=tid, agent=r.get(ROSTER_AGENT) or None)
    return out


def load_rosters(root: Path | None = None) -> dict[tuple[str, str], RosterEntry]:
    return roster_lookup(meta_table("rosters", root=root))


# --- rounds -----------------------------------------------------------------------------

class RoundIndex:
    """Find the round of a game that contains a timestamp.

    A round with no end (cut off by a session break) runs until the game's next round.
    """

    def __init__(self, rounds: Iterable[Round]):
        by_game: dict[str, list[tuple[datetime, datetime | None, Round]]] = {}
        for r in rounds:
            start = parse_ts(r.started_at)
            if start is not None:
                by_game.setdefault(r.game_id, []).append((start, parse_ts(r.ended_at), r))
        self._starts: dict[str, list[datetime]] = {}
        self._rows: dict[str, list[tuple[datetime, datetime | None, Round]]] = {}
        for gid, rows in by_game.items():
            rows.sort(key=lambda x: x[0])
            self._rows[gid] = rows
            self._starts[gid] = [s for s, _, _ in rows]

    def find(self, game_id: str, ts: datetime) -> Round | None:
        starts = self._starts.get(game_id)
        if not starts:
            return None
        i = bisect.bisect_right(starts, ts) - 1
        if i < 0:
            return None
        _, end, rnd = self._rows[game_id][i]
        if end is None:
            nxt = starts[i + 1] if i + 1 < len(starts) else None
            return rnd if nxt is None or ts < nxt else None
        return rnd if ts <= end else None


# --- records ----------------------------------------------------------------------------

def frame_gap_ms(record: dict[str, Any]) -> float | None:
    """frame_after.offset_ms - frame_before.offset_ms, or None if either is missing."""
    before, after = record.get("frame_before"), record.get("frame_after")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return None
    a, b = after.get("offset_ms"), before.get("offset_ms")
    if not isinstance(a, int | float) or not isinstance(b, int | float):
        return None
    return float(a) - float(b)


def is_low_rate(record: dict[str, Any], series_low_rate: bool = False) -> bool:
    """Frame gap is the ground truth (README: ~1000 ms vs ~200 ms); else the series flag.

    Only `ok` records are judged by their gap: on other qualities a large gap usually
    means the caster died (gap_exceeded) or a frame is missing, not a 1 Hz series.
    """
    gap = frame_gap_ms(record)
    if record.get("quality") != "ok" or gap is None:
        return series_low_rate
    return gap > LOW_RATE_GAP_MS


def _t_in_round(rnd: Round, ts: datetime) -> float | None:
    t0 = parse_ts(rnd.freeze_end_at) or parse_ts(rnd.started_at)
    return None if t0 is None else (ts - t0).total_seconds()


def _int(v: Any) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def build_casts(
    records: Iterable[dict[str, Any]],
    rounds: Iterable[Round] | RoundIndex,
    roster: dict[tuple[str, str], RosterEntry],
    series_id: str,
    series_low_rate: bool = False,
    in_grid_only: bool = True,
    stats: Counter[str] | None = None,
) -> Iterator[Cast]:
    """Join supplement records to rounds and rosters. `stats` counts every drop reason."""
    index = rounds if isinstance(rounds, RoundIndex) else RoundIndex(rounds)
    stats = stats if stats is not None else Counter()
    for rec in records:
        stats["records"] += 1
        if in_grid_only and rec.get("in_grid") is not True:
            stats["drop_not_in_grid"] += 1
            continue
        gid, pid = rec.get("game_id"), rec.get("player_id")
        ts = parse_ts(rec.get("occurred_at"))
        if not isinstance(gid, str) or not isinstance(pid, str) or ts is None:
            stats["drop_bad_record"] += 1
            continue
        try:
            state = choose_caster_state(rec)
        except (TypeError, ValueError, AttributeError):
            stats["drop_bad_record"] += 1
            continue
        if state is None:
            stats["drop_no_state"] += 1
            continue
        rnd = index.find(gid, ts)
        if rnd is None:
            stats["drop_no_round"] += 1
            continue
        entry = roster.get((gid, pid))
        if entry is None:
            stats["no_roster"] += 1  # kept: the cast is still real, just unlabelled
        team_id = entry.team_id if entry else None
        low = is_low_rate(rec, series_low_rate)
        stats["kept"] += 1
        stats["kept_low_rate"] += low
        yield Cast(
            series_id=series_id, game_id=gid, round_id=rnd.round_id,
            round_number=rnd.number, t_in_round=_t_in_round(rnd, ts),
            occurred_at=rec["occurred_at"],
            grid_event_id=rec.get("grid_event_id") if isinstance(rec.get("grid_event_id"), str) else None,
            player_id=pid, team_id=team_id, agent=entry.agent if entry else None,
            side=rnd.side_of(team_id) if team_id else None,
            ability=rec.get("ability") if isinstance(rec.get("ability"), str) else None,
            slot=rec.get("slot") if isinstance(rec.get("slot"), str) else None,
            charges=_int(rec.get("charges_consumed")),
            position=state.position, view=state.view, velocity=state.velocity,
            quality=state.quality, source=state.source,
            low_rate=low, weight=LOW_RATE_WEIGHT if low else 1.0,
        )


def land_cast(cast: Cast, catalogue: dict[str, Ability]) -> Cast:
    """Attach category, kind and the landing estimate. Unknown abilities → 'other'."""
    ab = catalogue.get(cast.ability or "")
    category = ab.category if ab else "other"
    est = estimate_from_state(cast.caster_state(), category,
                              ab.landing_params() if ab else None, low_rate=cast.low_rate)
    return dataclasses.replace(
        cast, category=category, kind=ab.kind if ab else "other",
        land_x=est.x, land_y=est.y, land_method=est.method, land_conf=est.confidence)


def load_casts(
    series_id: str,
    rounds: Iterable[Round] | RoundIndex,
    roster: dict[tuple[str, str], RosterEntry],
    series_low_rate: bool = False,
    in_grid_only: bool = True,
    stats: Counter[str] | None = None,
) -> Iterator[Cast]:
    """Stream one series' supplement. A series without a supplement yields nothing."""
    path = val_supplement_path(series_id)
    if not path.is_file():
        if stats is not None:
            stats["no_supplement"] += 1
        return
    yield from build_casts(read_jsonl_zst(path), rounds, roster, series_id,
                           series_low_rate, in_grid_only, stats)
