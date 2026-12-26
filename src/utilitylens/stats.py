"""Small, dependency-free statistics used across the analytics.

Every rate the coach sees comes with its n and a Wilson score interval: honest at the
small sample sizes typical of scouting (a team plays a map maybe 5–15 times a season).
"""

from __future__ import annotations

import math
from collections.abc import Sequence


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for k successes in n trials. n=0 → (0, 1)."""
    if n <= 0:
        return 0.0, 1.0
    if not 0 <= k <= n:
        raise ValueError(f"need 0 <= k <= n, got k={k}, n={n}")
    p = k / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def quantile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated quantile (numpy's default), without numpy."""
    if not values:
        raise ValueError("quantile of empty sequence")
    xs = sorted(values)
    pos = (len(xs) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def fmt_clock(seconds: float) -> str:
    """Round time as m:ss (coaches read round timers, not seconds)."""
    s = max(0, round(seconds))
    return f"{s // 60}:{s % 60:02d}"


ACTION_PHASE_S = 100  # VERIFY: A30, the broadcast round clock counts down from 1:40


def fmt_broadcast_clock(seconds: float) -> str:
    """Round time as the countdown a viewer sees; buy-phase casts read "buy"."""
    return "buy" if seconds < 0 else fmt_clock(ACTION_PHASE_S - seconds)
