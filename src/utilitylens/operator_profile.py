"""Operator profiler (Phase 3.3, PRODUCT_SPEC M5).

Per player of the scouted team: Operator rounds (round loadout, A6), opening duels
(first kill of the round, A2), hold spots (DBSCAN on the positions they got Operator kills
from) with kill-angle lines, timing of the first Operator kill, and a side split.

Descriptive counts only, each with its n: no ratings, scores or player rankings (Riot
policy, AGENTS.md §3). Players are listed by how often they hold the Operator.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from statistics import median

import numpy as np

from .stats import wilson_interval

OPERATOR = "operator"
HOLD_EPS_CM = 700.0
HOLD_MIN_KILLS = 2
MAX_LINES_PER_HOLD = 12


@dataclass(frozen=True)
class KillEvent:
    round_key: str
    side: str | None  # the scouted team's side in that round
    t_round_s: float | None
    killer_id: str | None
    victim_id: str | None
    killer_team_id: str | None
    weapon: str | None
    killer_xy: tuple[float, float] | None
    victim_xy: tuple[float, float] | None
    opening: bool


@dataclass(frozen=True)
class LoadoutEvent:
    round_key: str
    side: str | None
    player_id: str
    primary: str | None


@dataclass(frozen=True)
class Hold:
    x: float
    y: float
    n: int
    median_t_s: float | None
    sides: dict[str, int]
    lines: tuple[tuple[float, float, float, float], ...]  # killer x, y → victim x, y


@dataclass(frozen=True)
class Rate:
    k: int
    n: int

    @property
    def rate(self) -> float | None:
        return self.k / self.n if self.n else None

    @property
    def ci(self) -> tuple[float, float] | None:
        return wilson_interval(self.k, self.n) if self.n else None

    def as_dict(self) -> dict:
        return {"k": self.k, "n": self.n, "rate": self.rate, "ci": self.ci}


@dataclass
class PlayerProfile:
    player_id: str
    rounds: int = 0
    op_rounds: int = 0
    by_side: dict[str, dict[str, int]] = field(default_factory=dict)
    openings: Rate = Rate(0, 0)
    op_openings: Rate = Rate(0, 0)
    op_kills: int = 0
    first_op_kill_median_s: float | None = None
    holds: list[Hold] = field(default_factory=list)

    @property
    def op_share(self) -> float | None:
        return self.op_rounds / self.rounds if self.rounds else None


def find_holds(kills: Sequence[KillEvent], eps: float = HOLD_EPS_CM,
               min_kills: int = HOLD_MIN_KILLS) -> list[Hold]:
    """Cluster the killer positions of Operator kills; largest hold first."""
    placed = [k for k in kills if k.killer_xy is not None]
    if len(placed) < min_kills:
        return []
    from sklearn.cluster import DBSCAN

    pts = np.asarray([k.killer_xy for k in placed], dtype=float)
    labels = DBSCAN(eps=eps, min_samples=min_kills).fit(pts).labels_
    holds = []
    for lab in set(labels) - {-1}:
        members = [k for k, m in zip(placed, labels, strict=True) if m == lab]
        xs = [k.killer_xy[0] for k in members]  # type: ignore[index]
        ys = [k.killer_xy[1] for k in members]  # type: ignore[index]
        times = [k.t_round_s for k in members if k.t_round_s is not None]
        lines = tuple((k.killer_xy[0], k.killer_xy[1], k.victim_xy[0], k.victim_xy[1])  # type: ignore[index]
                      for k in members if k.victim_xy is not None)[:MAX_LINES_PER_HOLD]
        holds.append(Hold(float(np.mean(xs)), float(np.mean(ys)), len(members),
                          median(times) if times else None,
                          dict(Counter(k.side for k in members if k.side)), lines))
    return sorted(holds, key=lambda h: (-h.n, h.x, h.y))


def profile(team_id: str, kills: Iterable[KillEvent], loadouts: Iterable[LoadoutEvent],
            min_op_rounds: int = 1) -> list[PlayerProfile]:
    """Operator profiles of `team_id`'s players who held an Operator at least once."""
    kills = list(kills)
    players: dict[str, PlayerProfile] = {}
    op_rounds: dict[str, set[str]] = defaultdict(set)
    for lo in loadouts:
        p = players.setdefault(lo.player_id, PlayerProfile(lo.player_id))
        p.rounds += 1
        side = p.by_side.setdefault(lo.side or "unknown", {"rounds": 0, "op_rounds": 0})
        side["rounds"] += 1
        if lo.primary == OPERATOR:
            p.op_rounds += 1
            side["op_rounds"] += 1
            op_rounds[lo.player_id].add(lo.round_key)

    by_player_kills: dict[str, list[KillEvent]] = defaultdict(list)
    openings: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])  # att, won, op att, op won
    for k in kills:
        if k.killer_team_id == team_id and k.killer_id and k.weapon == OPERATOR:
            by_player_kills[k.killer_id].append(k)
        if not k.opening:
            continue
        ours = k.killer_id if k.killer_team_id == team_id else k.victim_id
        if not ours or ours not in players:
            continue
        o = openings[ours]
        won = k.killer_team_id == team_id
        o[0] += 1
        o[1] += won
        if k.round_key in op_rounds[ours]:
            o[2] += 1
            o[3] += won

    out = []
    for pid, p in players.items():
        op_k = by_player_kills.get(pid, [])
        if p.op_rounds < min_op_rounds and not op_k:
            continue
        att, won, op_att, op_won = openings.get(pid, [0, 0, 0, 0])
        p.openings, p.op_openings = Rate(won, att), Rate(op_won, op_att)
        p.op_kills = len(op_k)
        first: dict[str, float] = {}
        for k in op_k:
            if k.t_round_s is not None and (k.round_key not in first or k.t_round_s < first[k.round_key]):
                first[k.round_key] = k.t_round_s
        p.first_op_kill_median_s = median(first.values()) if first else None
        p.holds = find_holds(op_k)
        out.append(p)
    return sorted(out, key=lambda p: (-p.op_rounds, -p.op_kills, p.player_id))
