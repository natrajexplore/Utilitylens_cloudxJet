"""Setup fingerprints and early tells (docs/ARCHITECTURE.md, "Setup fingerprints").

1. Each (team, game, round) becomes a bag of tokens `kind@zone@bucket` built from the
   team's utility in that round (zones = coach polygons, else 15 m grid cells; 10 s buckets; casts up to 0:45).
2. Rounds are clustered by Jaccard distance (average linkage, distance threshold).
3. A setup = a cluster with n >= min_n → share, round win % (Wilson CI), timing band,
   sites hit, and its signature tokens.
4. Tells: early, time-free tokens `kind@zone` seen before the cutoff (default 0:20) that
   go with a setup: P(setup | token), lift over the base rate, Wilson CI. Hidden if n < 3.

Pure functions over plain dataclasses: no DuckDB, no GRID schema, fully unit-testable.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from .stats import fmt_clock, quantile, wilson_interval

Point = tuple[float, float]
Polygon = Sequence[Point]

DEFAULT_BUCKET_S = 10.0  # A13 tuned (scripts/tune_setups.py, METHODOLOGY.md)
DEFAULT_TELL_CUTOFF_S = 20.0
DEFAULT_THRESHOLD = 0.85  # A13 tuned; Jaccard distance in [0, 1] (average linkage)
DEFAULT_CELL_CM = 1500.0  # A13 tuned: 15 m grid cells when no coach zone covers a point
DEFAULT_HORIZON_S: float | None = 45.0  # A13 tuned: later casts are reactions, not the setup
MIN_N = 3
UNKNOWN_ZONE = "unknown"


# --- zones ----------------------------------------------------------------------------
def point_in_polygon(x: float, y: float, poly: Polygon) -> bool:
    """Even-odd ray casting. Points exactly on an edge may fall either way."""
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            x_cross = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < x_cross:
                inside = not inside
    return inside


def zone_for(
    x: float | None,
    y: float | None,
    zones: Mapping[str, Polygon] | None = None,
    cell_cm: float = DEFAULT_CELL_CM,
) -> str:
    """Coach-named zone if the point is inside one (first match wins), else a grid cell."""
    if x is None or y is None or math.isnan(x) or math.isnan(y):
        return UNKNOWN_ZONE
    for name, poly in (zones or {}).items():
        if len(poly) >= 3 and point_in_polygon(x, y, poly):
            return name
    return f"cell{math.floor(x / cell_cm)}_{math.floor(y / cell_cm)}"


# --- round bags -----------------------------------------------------------------------
@dataclass(frozen=True)
class Cast:
    """One utility use, already placed in a zone. `kind` is the UI filter category."""

    kind: str
    zone: str
    t_round_s: float


def token(cast: Cast, bucket_s: float = DEFAULT_BUCKET_S) -> str:
    b = int(max(0.0, cast.t_round_s) // bucket_s * bucket_s)
    return f"{cast.kind}@{cast.zone}@{b}"


def early_token(cast: Cast) -> str:
    return f"{cast.kind}@{cast.zone}"


@dataclass(frozen=True)
class RoundBag:
    round_key: str
    tokens: frozenset[str]
    early_tokens: frozenset[str]
    cast_times: tuple[float, ...]
    won: bool | None = None
    site: str | None = None
    casts: tuple[Cast, ...] = ()  # in time order, for the video check list


def build_round(
    round_key: str,
    casts: Iterable[Cast],
    won: bool | None = None,
    site: str | None = None,
    bucket_s: float = DEFAULT_BUCKET_S,
    tell_cutoff_s: float = DEFAULT_TELL_CUTOFF_S,
) -> RoundBag:
    cs = sorted(casts, key=lambda c: c.t_round_s)
    return RoundBag(
        round_key=round_key,
        tokens=frozenset(token(c, bucket_s) for c in cs),
        early_tokens=frozenset(early_token(c) for c in cs if c.t_round_s < tell_cutoff_s
                               and c.zone != UNKNOWN_ZONE),
        cast_times=tuple(c.t_round_s for c in cs),
        won=won,
        site=site or None,
        casts=tuple(cs),
    )


# --- clustering -----------------------------------------------------------------------
def jaccard_distance(a: frozenset[str], b: frozenset[str]) -> float:
    if not a and not b:
        return 0.0
    return 1.0 - len(a & b) / len(a | b)


def distance_matrix(rounds: Sequence[RoundBag]) -> np.ndarray:
    n = len(rounds)
    d = np.zeros((n, n), dtype=float)
    for i in range(n):
        for j in range(i + 1, n):
            d[i, j] = d[j, i] = jaccard_distance(rounds[i].tokens, rounds[j].tokens)
    return d


def cluster_rounds(rounds: Sequence[RoundBag], threshold: float = DEFAULT_THRESHOLD) -> list[list[int]]:
    """Average-linkage clusters of round indices, largest first (ties: earliest round)."""
    n = len(rounds)
    if n == 0:
        return []
    if n == 1:
        return [[0]]
    from sklearn.cluster import AgglomerativeClustering

    labels = AgglomerativeClustering(
        n_clusters=None, metric="precomputed", linkage="average", distance_threshold=threshold
    ).fit(distance_matrix(rounds)).labels_
    groups: dict[int, list[int]] = {}
    for i, lab in enumerate(labels):
        groups.setdefault(int(lab), []).append(i)
    return sorted(groups.values(), key=lambda g: (-len(g), g[0]))


# --- setups and tells -----------------------------------------------------------------
def pretty_token(tok: str) -> str:
    """'smoke@B-Main@15' → 'smoke B-Main 0:15'; 'smoke@Mid' → 'smoke Mid'."""
    parts = tok.split("@")
    if len(parts) == 3 and parts[2].isdigit():
        return f"{parts[0]} {parts[1]} {fmt_clock(int(parts[2]))}"
    return " ".join(parts)


@dataclass(frozen=True)
class Setup:
    setup_id: str
    name: str
    n: int
    share: float
    round_keys: tuple[str, ...]
    signature: tuple[str, ...]
    wins: int
    decided: int
    win_rate: float | None
    win_ci: tuple[float, float] | None
    timing_band_s: tuple[float, float] | None
    sites: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Tell:
    setup_id: str
    setup_name: str
    token: str
    support: int
    hits: int
    p: float
    ci: tuple[float, float]
    base_rate: float
    lift: float
    cutoff_s: float = DEFAULT_TELL_CUTOFF_S

    def describe(self) -> str:
        return (f"{pretty_token(self.token)} before {fmt_clock(self.cutoff_s)} → "
                f"{self.setup_name} {round(self.p * 100)}% (n={self.support})")


@dataclass(frozen=True)
class Fingerprint:
    setups: list[Setup]
    tells: list[Tell]
    n_rounds: int
    n_rare_rounds: int  # rounds in clusters smaller than min_n (hidden, still counted)
    n_no_utility: int = 0  # rounds with no cast at all (e.g. no supplement): never a setup


def _summarise(sid: str, members: Sequence[RoundBag], total: int, sig_share: float) -> Setup:
    n = len(members)
    counts = Counter(t for r in members for t in r.tokens)
    signature = tuple(t for t, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
                      if c / n >= sig_share)
    decided = [r for r in members if r.won is not None]
    wins = sum(1 for r in decided if r.won)
    sites = Counter(r.site for r in members if r.site)
    times = [t for r in members for t in r.cast_times]
    top_site = sites.most_common(1)[0][0] if sites else None
    lead = pretty_token(signature[0]) if signature else "mixed utility"
    name = f"{top_site + ' · ' if top_site else ''}{lead}"
    return Setup(
        setup_id=sid,
        name=name,
        n=n,
        share=n / total,
        round_keys=tuple(r.round_key for r in members),
        signature=signature,
        wins=wins,
        decided=len(decided),
        win_rate=wins / len(decided) if decided else None,
        win_ci=wilson_interval(wins, len(decided)) if decided else None,
        timing_band_s=(quantile(times, 0.25), quantile(times, 0.75)) if times else None,
        sites=dict(sites.most_common()),
    )


def find_tells(
    rounds: Sequence[RoundBag],
    clusters: Mapping[str, Sequence[int]],
    names: Mapping[str, str],
    min_n: int = MIN_N,
    min_lift: float = 1.2,
    per_setup: int = 3,
    cutoff_s: float = DEFAULT_TELL_CUTOFF_S,
) -> list[Tell]:
    """Best early tokens per setup, ranked by the Wilson lower bound of P(setup | token)."""
    total = len(rounds)
    if total == 0:
        return []
    support = Counter(t for r in rounds for t in r.early_tokens)
    tells: list[Tell] = []
    for sid, idxs in clusters.items():
        members = set(idxs)
        base = len(members) / total
        hits = Counter(t for i in members for t in rounds[i].early_tokens)
        cands = []
        for tok, h in hits.items():
            sup = support[tok]
            if sup < min_n or h < 2:
                continue
            p = h / sup
            lift = p / base if base else 0.0
            if lift < min_lift:
                continue
            cands.append(Tell(sid, names[sid], tok, sup, h, p, wilson_interval(h, sup), base,
                              lift, cutoff_s))
        cands.sort(key=lambda t: (-t.ci[0], -t.lift, t.token))
        tells.extend(cands[:per_setup])
    tells.sort(key=lambda t: (-t.ci[0], t.setup_id, t.token))
    return tells


def fingerprint(
    rounds: Sequence[RoundBag],
    threshold: float = DEFAULT_THRESHOLD,
    min_n: int = MIN_N,
    signature_share: float = 0.6,
    cutoff_s: float = DEFAULT_TELL_CUTOFF_S,
) -> Fingerprint:
    """Cluster rounds into setups (n >= min_n shown) and find their early tells."""
    rounds = list(rounds)
    # Empty bags are identical to each other (distance 0) and would form a fake setup.
    with_utility = [i for i, r in enumerate(rounds) if r.tokens]
    clusters = [[with_utility[j] for j in c]
                for c in cluster_rounds([rounds[i] for i in with_utility], threshold)
                if len(c) >= min_n]
    shown = {f"S{i + 1}": c for i, c in enumerate(clusters)}
    setups = [_summarise(sid, [rounds[i] for i in idxs], len(rounds), signature_share)
              for sid, idxs in shown.items()]
    names = {s.setup_id: s.name for s in setups}
    tells = find_tells(rounds, shown, names, min_n=min_n, cutoff_s=cutoff_s)
    n_shown = sum(len(c) for c in clusters)
    n_empty = len(rounds) - len(with_utility)
    return Fingerprint(setups, tells, len(rounds), len(rounds) - n_shown - n_empty, n_empty)
