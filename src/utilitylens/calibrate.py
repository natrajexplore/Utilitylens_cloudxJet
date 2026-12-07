"""Calibrate projectile launch speeds against damage events (Phase 2.4, ASSUMPTIONS A8).

Idea: a damaging projectile (molly, snake bite, shock bolt…) hurts players near where
it lands, so the first victim's position after a cast is a noisy sample of the landing
area. For each ability we try a grid of launch speeds and keep the one that minimises
the median distance between the estimated landing point and those victims.

Only aggregate fit results (speed, n, median error) leave this module; no positions
are written anywhere. The fitted speeds are game-physics constants, not data extracts.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from .casts import Cast
from .feed import Damage, parse_ts
from .landing import DEFAULT_GRAVITY, projectile_landing

# Damage within this window after the cast is attributed to it (seconds).
MATCH_WINDOW_S = (0.2, 8.0)
SPEED_GRID = tuple(range(500, 4001, 100))  # cm/s
MIN_PAIRS = 30  # below this a fit is reported but should not be trusted


@dataclass(frozen=True)
class Pair:
    cast: Cast
    damage: Damage
    dt_s: float


@dataclass(frozen=True)
class FitResult:
    ability: str
    n: int
    guess_speed: float | None
    best_speed: float
    median_err_guess_cm: float | None
    median_err_best_cm: float

    @property
    def trusted(self) -> bool:
        return self.n >= MIN_PAIRS

    @property
    def improvement(self) -> float | None:
        """Relative reduction of the median error vs the guess (0.25 = 25 % better)."""
        if not self.median_err_guess_cm:
            return None
        return 1.0 - self.median_err_best_cm / self.median_err_guess_cm


def match_damage(
    casts: Iterable[Cast],
    damages: Iterable[Damage],
    abilities: set[str],
    window: tuple[float, float] = MATCH_WINDOW_S,
) -> list[Pair]:
    """Pair each cast of a damaging ability with the FIRST matching damage after it.

    A match needs the same game, caster == attacker, source == ability and a delay in
    `window`. If the same player cast the same ability again before the damage, the
    damage is ambiguous and the earlier cast is skipped. Victims without a position are
    ignored.
    """
    lo, hi = window
    by_key: dict[tuple[str, str, str], list[tuple[datetime, Damage]]] = defaultdict(list)
    for d in damages:
        ts = parse_ts(d.occurred_at)
        if (ts is None or d.source not in abilities or d.attacker_id is None
                or d.victim_xy is None):
            continue
        by_key[(d.game_id, d.attacker_id, d.source)].append((ts, d))
    for rows in by_key.values():
        rows.sort(key=lambda r: r[0])

    casts_by_key: dict[tuple[str, str, str], list[tuple[datetime, Cast]]] = defaultdict(list)
    for c in casts:
        ts = parse_ts(c.occurred_at)
        if ts is None or c.ability not in abilities:
            continue
        casts_by_key[(c.game_id, c.player_id, c.ability)].append((ts, c))

    pairs: list[Pair] = []
    for key, cs in casts_by_key.items():
        cs.sort(key=lambda r: r[0])
        dmg = by_key.get(key, [])
        for i, (cts, cast) in enumerate(cs):
            next_cast = cs[i + 1][0] if i + 1 < len(cs) else None
            for dts, d in dmg:
                dt = (dts - cts).total_seconds()
                if dt < lo:
                    continue
                if dt > hi:
                    break
                if next_cast is not None and dts >= next_cast:
                    break  # ambiguous: a later cast could have done it
                pairs.append(Pair(cast, d, dt))
                break
    return pairs


def landing_error_cm(pair: Pair, speed: float, gravity: float = DEFAULT_GRAVITY) -> float | None:
    res = projectile_landing(pair.cast.caster_state(), launch_speed=speed, gravity=gravity)
    if res is None or pair.damage.victim_xy is None:
        return None
    vx, vy = pair.damage.victim_xy
    return ((res[0] - vx) ** 2 + (res[1] - vy) ** 2) ** 0.5


def _median_err(pairs: Sequence[Pair], speed: float, gravity: float) -> float | None:
    errs = [e for p in pairs if (e := landing_error_cm(p, speed, gravity)) is not None]
    return statistics.median(errs) if errs else None


def fit_speed(
    ability: str,
    pairs: Sequence[Pair],
    guess_speed: float | None = None,
    speeds: Iterable[float] = SPEED_GRID,
    gravity: float = DEFAULT_GRAVITY,
) -> FitResult | None:
    """Grid search for the launch speed with the smallest median landing error."""
    if not pairs:
        return None
    best: tuple[float, float] | None = None
    for s in speeds:
        err = _median_err(pairs, s, gravity)
        if err is not None and (best is None or err < best[1]):
            best = (s, err)
    if best is None:
        return None
    guess_err = _median_err(pairs, guess_speed, gravity) if guess_speed else None
    return FitResult(ability, len(pairs), guess_speed, best[0], guess_err, best[1])


def fit_all(
    pairs: Iterable[Pair],
    guesses: dict[str, float | None],
    **kw: object,
) -> list[FitResult]:
    """One FitResult per ability, most pairs first."""
    grouped: dict[str, list[Pair]] = defaultdict(list)
    for p in pairs:
        if p.cast.ability:
            grouped[p.cast.ability].append(p)
    out = [r for a, ps in grouped.items()
           if (r := fit_speed(a, ps, guesses.get(a), **kw)) is not None]  # type: ignore[arg-type]
    return sorted(out, key=lambda r: -r.n)


# --- the model that was adopted: heading + a fitted distance (A8, Phase 2.4) -----------
# On held-out series this beat the ballistic fit for every damaging projectile: aim
# pitch is too noisy a signal without walls/bounces, while the horizontal heading is
# reliable. See docs/ASSUMPTIONS.md A8 for the numbers.

DISTANCE_GRID = tuple(range(0, 4001, 100))  # cm
MIN_SERIES = 10  # a distance fitted on fewer series is not trusted


@dataclass(frozen=True)
class RayFit:
    ability: str
    n: int
    n_series: int
    distance_cm: float
    median_err_cm: float
    median_err_caster_cm: float
    holdout_err_cm: float | None  # fit on even-hash series, scored on odd-hash series

    @property
    def trusted(self) -> bool:
        return self.n >= MIN_PAIRS and self.n_series >= MIN_SERIES


def ray_error_cm(pair: Pair, distance: float) -> float | None:
    """Distance from the victim to the point `distance` along the caster's heading."""
    if pair.damage.victim_xy is None:
        return None
    (px, py, _), (hx, hy, _) = pair.cast.position, pair.cast.view
    norm = (hx * hx + hy * hy) ** 0.5
    if norm < 1e-9:
        return None
    x, y = px + hx / norm * distance, py + hy / norm * distance
    vx, vy = pair.damage.victim_xy
    return ((x - vx) ** 2 + (y - vy) ** 2) ** 0.5


def _ray_median(pairs: Sequence[Pair], d: float) -> float | None:
    errs = [e for p in pairs if (e := ray_error_cm(p, d)) is not None]
    return statistics.median(errs) if errs else None


def best_distance(pairs: Sequence[Pair], grid: Iterable[float] = DISTANCE_GRID) -> tuple[float, float] | None:
    best: tuple[float, float] | None = None
    for d in grid:
        m = _ray_median(pairs, d)
        if m is not None and (best is None or m < best[1]):
            best = (d, m)
    return best


def _half(series_id: str) -> int:
    import zlib

    return zlib.crc32(series_id.encode()) % 2


def fit_ray(ability: str, pairs: Sequence[Pair]) -> RayFit | None:
    """Fit the distance on all pairs, and once more on half the series for a holdout score."""
    best = best_distance(pairs)
    if best is None:
        return None
    train = [p for p in pairs if _half(p.cast.series_id) == 0]
    test = [p for p in pairs if _half(p.cast.series_id) == 1]
    holdout = None
    if train and test and (tb := best_distance(train)) is not None:
        holdout = _ray_median(test, tb[0])
    return RayFit(
        ability=ability, n=len(pairs), n_series=len({p.cast.series_id for p in pairs}),
        distance_cm=best[0], median_err_cm=best[1],
        median_err_caster_cm=_ray_median(pairs, 0.0) or 0.0, holdout_err_cm=holdout,
    )


def fit_all_rays(pairs: Iterable[Pair]) -> list[RayFit]:
    grouped: dict[str, list[Pair]] = defaultdict(list)
    for p in pairs:
        if p.cast.ability:
            grouped[p.cast.ability].append(p)
    out = [r for a, ps in grouped.items() if (r := fit_ray(a, ps)) is not None]
    return sorted(out, key=lambda r: -r.n)
