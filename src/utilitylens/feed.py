"""Feed parser: GRID VALORANT events → rounds, kills and down-sampled positions.

Pure generators over `gridio.EventRef`s; no I/O except in `parse_feed`. Field paths are
the verified ones in docs/ASSUMPTIONS.md (A1–A4, A14, A17–A19).

Key facts the parser relies on:
- A round is opened by `game-started-round` (actor = game, target = round) and closed by
  `game-ended-round`; `team-won-round` (actor = team) in between names the winner.
- `round-ended-freezetime` marks the start of the action phase. All `t_in_round` values
  are seconds since that moment (or since round start if it is missing).
- On kill events `actor.state.game.id` / `actor.stateDelta.round.id` are the PLAYER's id
  (A18), so the current game and round come from the round events, never from kills.
- Every event carries a seriesState with all player positions (A19); samples are taken
  from it, at most one per player per `sample_every` seconds of the action phase.
- Rounds of games rolled back by `series-!started-game` are dropped (A5), per session.
- Plants carry the planter's position but no site (A7); loadouts come from the first
  seriesState inventories after freeze end (A6).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .gridio import EventRef, iter_events, rolled_back_game_ids_in_file

ROUND_START = "game-started-round"
ROUND_END = "game-ended-round"
FREEZE_END = "round-ended-freezetime"
ROUND_WON = "team-won-round"
KILL = "player-killed-player"
DAMAGE = "player-damaged-player"
PLANT = "player-completed-plantBomb"

# Primary weapons by in-game price (highest first): a player's round loadout is the most
# expensive primary in their inventory after freeze end (A6). Names as the feed spells
# them in `inventory.items[].name`; Operator, Vandal, Phantom, Guardian, Bulldog, Bucky,
# Stinger, Marshal and Outlaw were seen in kill keys / inventories.
# VERIFY: Odin, Ares, Judge and Spectre spellings (not yet seen in a probed inventory).
PRIMARY_WEAPONS = ("operator", "odin", "vandal", "phantom", "outlaw", "guardian", "bulldog",
                   "judge", "ares", "spectre", "marshal", "stinger", "bucky")
_PRIMARY_RANK = {w: i for i, w in enumerate(PRIMARY_WEAPONS)}

DEFAULT_SAMPLE_EVERY_S = 2.0

XY = tuple[float, float]


@dataclass(frozen=True)
class Round:
    series_id: str
    session: int
    game_id: str
    round_id: str
    number: int | None
    map_name: str | None
    started_at: str
    freeze_end_at: str | None
    ended_at: str | None
    winner_team_id: str | None
    win_type: str | None
    sides: tuple[tuple[str, str], ...]  # (team_id, side), sorted by team_id
    complete: bool  # False if the session ended before game-ended-round

    def side_of(self, team_id: str) -> str | None:
        return dict(self.sides).get(team_id)


@dataclass(frozen=True)
class Kill:
    series_id: str
    session: int
    game_id: str
    round_id: str
    round_number: int | None
    t_in_round: float | None
    killer_id: str | None
    killer_team_id: str | None
    victim_id: str | None
    victim_team_id: str | None
    weapon: str | None  # None when the weapon can't be derived (A2)
    killer_xy: XY | None
    victim_xy: XY | None
    opening: bool
    teamkill: bool


@dataclass(frozen=True)
class PositionSample:
    series_id: str
    session: int
    game_id: str
    round_id: str
    round_number: int | None
    t_in_round: float
    player_id: str
    team_id: str
    x: float
    y: float
    alive: bool | None


@dataclass(frozen=True)
class Damage:
    """One damage event (only emitted with `include_damage=True`; used for calibration)."""

    series_id: str
    session: int
    game_id: str
    round_id: str
    occurred_at: str
    t_in_round: float | None
    attacker_id: str | None
    victim_id: str | None
    source: str | None  # weapon or ability id (A25)
    attacker_xy: XY | None
    victim_xy: XY | None


@dataclass(frozen=True)
class Plant:
    """A completed spike plant. The feed has no site field (A7): the site is inferred
    later from the planter's position."""

    series_id: str
    session: int
    game_id: str
    round_id: str
    round_number: int | None
    t_in_round: float | None
    planter_id: str | None
    team_id: str | None
    xy: XY | None


@dataclass(frozen=True)
class Loadout:
    """A player's primary weapon for a round, read once from the first seriesState after
    freeze end (buys are over by then). `primary` is None on eco/pistol-only rounds."""

    series_id: str
    session: int
    game_id: str
    round_id: str
    round_number: int | None
    player_id: str
    team_id: str
    primary: str | None


Record = Round | Kill | PositionSample | Damage | Plant | Loadout


# --- small, defensive accessors ---------------------------------------------------------

def _get(d: Any, *path: str) -> Any:
    for key in path:
        if not isinstance(d, dict):
            return None
        d = d.get(key)
    return d


def _str(v: Any) -> str | None:
    return None if v is None or v == "" else str(v)


def parse_ts(s: str | None) -> datetime | None:
    """ISO-8601 with `Z` (verified shape `YYYY-MM-DDTHH:MM:SS.fffZ`). Bad input → None."""
    if not s or not isinstance(s, str):
        return None
    try:
        return datetime.fromisoformat(s)  # 3.11+ accepts a trailing Z
    except ValueError:
        return None


def xy(pos: Any) -> XY | None:
    """`{x, y}` → (x, y) floats; anything else → None. Positions are 2D cm (A1)."""
    if not isinstance(pos, dict):
        return None
    x, y = pos.get("x"), pos.get("y")
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    if not isinstance(x, int | float) or not isinstance(y, int | float):
        return None
    return float(x), float(y)


def damage_source(event: dict[str, Any]) -> str | None:
    """`actor.stateDelta.round.damageDealtSources[0].source.name` (A25: always one entry)."""
    srcs = _get(event, "actor", "stateDelta", "round", "damageDealtSources")
    if isinstance(srcs, list) and len(srcs) == 1:
        return _str(_get(srcs[0], "source", "name"))
    return None


def kill_weapon(event: dict[str, Any]) -> str | None:
    """The weapon is the single key that changed in the killer's per-round weaponKills (A2).

    Zero keys (ability/spike kills) or several keys (ambiguous) → None.
    """
    wk = _get(event, "actor", "stateDelta", "round", "weaponKills")
    if isinstance(wk, dict) and len(wk) == 1:
        return _str(next(iter(wk)))
    return None


def primary_weapon(items: Any) -> str | None:
    """Most expensive primary among `inventory.items[].name` (case-insensitive)."""
    best: str | None = None
    for it in items if isinstance(items, list) else []:
        name = _str(_get(it, "name"))
        w = name.lower() if name else None
        if w in _PRIMARY_RANK and (best is None or _PRIMARY_RANK[w] < _PRIMARY_RANK[best]):
            best = w
    return best


def _sides(round_target: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for t in _get(round_target, "state", "teams") or []:
        tid, side = _str(_get(t, "id")), _str(_get(t, "side"))
        if tid and side:
            out[tid] = side
    return out


# --- the parser -------------------------------------------------------------------------

@dataclass
class _Open:
    """Mutable state of the round being read."""

    game_id: str
    round_id: str
    number: int | None
    map_name: str | None
    started_at: str
    t0: datetime | None  # round start; replaced by freeze end once seen
    sides: dict[str, str]
    freeze_end_at: str | None = None
    winner: str | None = None
    win_type: str | None = None
    loadouts_done: bool = False

    def t(self, ts: datetime | None) -> float | None:
        if ts is None or self.t0 is None:
            return None
        return (ts - self.t0).total_seconds()


def parse_events(
    refs: Iterable[EventRef],
    series_id: str,
    rolled_back: dict[int, set[str]] | None = None,
    sample_every: float = DEFAULT_SAMPLE_EVERY_S,
    include_damage: bool = False,
) -> Iterator[Record]:
    """Turn a stream of events into Round / Kill / PositionSample (/ Damage) records.

    Kills and samples are yielded as they occur; a Round is yielded when it ends (or,
    marked `complete=False`, when its session ends first). Positions are sampled only in
    the action phase (after freeze end).
    """
    rolled_back = rolled_back or {}
    session: int | None = None
    cur: _Open | None = None
    last_sample: dict[str, float] = {}

    def close(ended_at: str | None, complete: bool) -> Round:
        assert cur is not None
        return Round(
            series_id=series_id, session=session or 0, game_id=cur.game_id,
            round_id=cur.round_id, number=cur.number, map_name=cur.map_name,
            started_at=cur.started_at, freeze_end_at=cur.freeze_end_at, ended_at=ended_at,
            winner_team_id=cur.winner, win_type=cur.win_type,
            sides=tuple(sorted(cur.sides.items())), complete=complete,
        )

    for ref in refs:
        if ref.session != session:
            if cur is not None:
                yield close(None, complete=False)
            session, cur, last_sample = ref.session, None, {}
        e = ref.event
        etype = e.get("type")
        ts = parse_ts(ref.occurred_at)

        if etype == ROUND_START:
            if cur is not None:  # previous round never ended
                yield close(None, complete=False)
            cur, last_sample = None, {}
            game_id = _str(_get(e, "actor", "id"))
            round_id = _str(_get(e, "target", "id"))
            if not game_id or not round_id or game_id in rolled_back.get(ref.session, set()):
                continue
            number = _get(e, "target", "state", "sequenceNumber")
            cur = _Open(
                game_id=game_id, round_id=round_id,
                number=number if isinstance(number, int) and not isinstance(number, bool) else None,
                map_name=_str(_get(e, "actor", "state", "map", "name")),
                started_at=ref.occurred_at, t0=ts, sides=_sides(e.get("target") or {}),
            )
            continue

        if cur is None:
            continue

        if etype == FREEZE_END and _str(_get(e, "actor", "id")) == cur.round_id:
            cur.freeze_end_at = ref.occurred_at
            cur.t0 = ts or cur.t0
            last_sample = {}
        elif etype == ROUND_WON and _str(_get(e, "target", "id")) == cur.round_id:
            cur.winner = _str(_get(e, "actor", "id"))
            cur.win_type = _str(_get(e, "actor", "state", "round", "winType"))
            side = _str(_get(e, "actor", "state", "side"))
            if cur.winner and side and cur.winner not in cur.sides:
                cur.sides[cur.winner] = side
        elif etype == KILL:
            killer_team = _str(_get(e, "actor", "state", "teamId"))
            victim_team = _str(_get(e, "target", "state", "teamId"))
            yield Kill(
                series_id=series_id, session=ref.session, game_id=cur.game_id,
                round_id=cur.round_id, round_number=cur.number, t_in_round=cur.t(ts),
                killer_id=_str(_get(e, "actor", "id")), killer_team_id=killer_team,
                victim_id=_str(_get(e, "target", "id")), victim_team_id=victim_team,
                weapon=kill_weapon(e),
                killer_xy=xy(_get(e, "actor", "state", "game", "position")),
                victim_xy=xy(_get(e, "target", "state", "game", "position")),
                opening=_get(e, "actor", "stateDelta", "round", "firstKill") is True,
                teamkill=bool(killer_team) and killer_team == victim_team,
            )
        elif etype == DAMAGE and include_damage:
            yield Damage(
                series_id=series_id, session=ref.session, game_id=cur.game_id,
                round_id=cur.round_id, occurred_at=ref.occurred_at, t_in_round=cur.t(ts),
                attacker_id=_str(_get(e, "actor", "id")), victim_id=_str(_get(e, "target", "id")),
                source=damage_source(e),
                attacker_xy=xy(_get(e, "actor", "state", "game", "position")),
                victim_xy=xy(_get(e, "target", "state", "game", "position")),
            )
        elif etype == PLANT:
            yield Plant(
                series_id=series_id, session=ref.session, game_id=cur.game_id,
                round_id=cur.round_id, round_number=cur.number, t_in_round=cur.t(ts),
                planter_id=_str(_get(e, "actor", "id")),
                team_id=_str(_get(e, "actor", "state", "teamId")),
                xy=xy(_get(e, "actor", "state", "game", "position")),
            )
        elif etype == ROUND_END and _str(_get(e, "target", "id")) == cur.round_id:
            yield close(ref.occurred_at, complete=True)
            cur, last_sample = None, {}
            continue

        if cur.freeze_end_at is not None and not cur.loadouts_done:
            loadouts = list(_loadouts(e, cur, ref.session, series_id))
            if loadouts:
                cur.loadouts_done = True
                yield from loadouts
        if cur.freeze_end_at is not None:
            t = cur.t(ts)
            if t is not None:
                yield from _samples(e, cur, ref.session, series_id, t, last_sample, sample_every)

    if cur is not None:
        yield close(None, complete=False)


def _loadouts(e: dict[str, Any], cur: _Open, session: int, series_id: str) -> Iterator[Loadout]:
    """One Loadout per player, from the first seriesState that lists inventories."""
    for g in _get(e, "seriesState", "games") or []:
        if _str(_get(g, "id")) != cur.game_id:
            continue
        for team in _get(g, "teams") or []:
            team_id = _str(_get(team, "id"))
            for p in _get(team, "players") or []:
                pid = _str(_get(p, "id"))
                items = _get(p, "inventory", "items")
                if not pid or not team_id or not isinstance(items, list):
                    continue
                yield Loadout(series_id=series_id, session=session, game_id=cur.game_id,
                              round_id=cur.round_id, round_number=cur.number, player_id=pid,
                              team_id=team_id, primary=primary_weapon(items))
        return


def _samples(
    e: dict[str, Any], cur: _Open, session: int, series_id: str, t: float,
    last_sample: dict[str, float], every: float,
) -> Iterator[PositionSample]:
    for g in _get(e, "seriesState", "games") or []:
        if _str(_get(g, "id")) != cur.game_id:
            continue
        for team in _get(g, "teams") or []:
            team_id = _str(_get(team, "id"))
            for p in _get(team, "players") or []:
                pid = _str(_get(p, "id"))
                pos = xy(_get(p, "position"))
                if not pid or not team_id or pos is None:
                    continue
                prev = last_sample.get(pid)
                if prev is not None and t - prev < every:
                    continue
                last_sample[pid] = t
                alive = _get(p, "alive")
                yield PositionSample(
                    series_id=series_id, session=session, game_id=cur.game_id,
                    round_id=cur.round_id, round_number=cur.number, t_in_round=t,
                    player_id=pid, team_id=team_id, x=pos[0], y=pos[1],
                    alive=alive if isinstance(alive, bool) else None,
                )
        return


def parse_feed(
    path: str | Path,
    series_id: str,
    sample_every: float = DEFAULT_SAMPLE_EVERY_S,
    include_damage: bool = False,
) -> Iterator[Record]:
    """Two streaming passes over one feed: find rollbacks, then parse."""
    rolled_back = rolled_back_game_ids_in_file(path)
    yield from parse_events(iter_events(path), series_id, rolled_back, sample_every,
                            include_damage)
