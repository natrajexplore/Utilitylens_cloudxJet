"""Estimate where an ability lands from the caster's state at cast time.

Landing points are NOT in the data. Everything here is an estimate, carries a method
and a confidence, and must be labelled "estimated" in the UI.
Units: centimetres, seconds; z is up (supplement frame).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

Vec3 = tuple[float, float, float]

DEFAULT_GRAVITY = 980.0  # cm/s^2. VERIFY: A8 — calibrate against damage events.
QUALITY_BASE_CONF = {
    "ok": 0.85,
    "gap_exceeded": 0.5,
    "missing_after": 0.5,
    "missing_before": 0.5,
    "missing_both": 0.0,
}
METHOD_FACTOR = {"projectile": 1.0, "aim_ray": 0.9, "self": 1.0, "other": 0.6}


@dataclass(frozen=True)
class CasterState:
    position: Vec3
    view: Vec3
    velocity: Vec3
    quality: str
    source: str  # "interpolated" | "frame_before" | "frame_after"


@dataclass(frozen=True)
class LandingEstimate:
    x: float | None
    y: float | None
    flight_time_s: float | None
    method: str
    confidence: float


def _vec(d: dict[str, Any] | None) -> Vec3 | None:
    if not d:
        return None
    try:
        return (float(d["x"]), float(d["y"]), float(d["z"]))
    except (KeyError, TypeError, ValueError):
        return None


def choose_caster_state(record: dict[str, Any]) -> CasterState | None:
    """Apply the supplement README's quality rules to pick the caster state.

    - ok / missing_after / missing_before: use `interpolated`
    - gap_exceeded: don't use `interpolated`; use the frame closest in time
    - missing_both: no usable state
    """
    quality = record.get("quality", "missing_both")
    if quality == "missing_both":
        return None

    if quality == "gap_exceeded":
        frames = [
            (name, record.get(name))
            for name in ("frame_before", "frame_after")
            if record.get(name)
        ]
        if not frames:
            return None
        name, frame = min(frames, key=lambda nf: abs(float(nf[1].get("offset_ms", 1e9))))
    else:
        name, frame = "interpolated", record.get("interpolated")

    if not frame:
        return None
    pos, view, vel = _vec(frame.get("position")), _vec(frame.get("view")), _vec(frame.get("velocity"))
    if pos is None or view is None:
        return None
    return CasterState(pos, view, vel or (0.0, 0.0, 0.0), quality, name)


def projectile_landing(
    state: CasterState,
    launch_speed: float,
    gravity: float = DEFAULT_GRAVITY,
    ground_z: float | None = None,
    inherit_velocity: bool = True,
    max_range: float | None = None,
) -> tuple[float, float, float] | None:
    """Ballistic landing (no drag, no bounces). Returns (x, y, t) or None."""
    px, py, pz = state.position
    vx, vy, vz = (c * launch_speed for c in state.view)
    if inherit_velocity:
        vx, vy, vz = vx + state.velocity[0], vy + state.velocity[1], vz + state.velocity[2]
    gz = pz if ground_z is None else ground_z
    # pz + vz t - 0.5 g t^2 = gz  ->  0.5 g t^2 - vz t - (pz - gz) = 0
    disc = vz * vz + 2.0 * gravity * (pz - gz)
    if gravity <= 0 or disc < 0:
        return None
    t = (vz + math.sqrt(disc)) / gravity
    if t <= 0:
        return None
    lx, ly = px + vx * t, py + vy * t
    if max_range is not None:
        dx, dy = lx - px, ly - py
        dist = math.hypot(dx, dy)
        if dist > max_range > 0:
            k = max_range / dist
            lx, ly = px + dx * k, py + dy * k
    return lx, ly, t


def aim_ray_landing(state: CasterState, max_range: float) -> tuple[float, float]:
    """Point along the horizontal aim direction at max_range (walls handled later)."""
    px, py, _ = state.position
    hx, hy = state.view[0], state.view[1]
    norm = math.hypot(hx, hy)
    if norm < 1e-9:
        return px, py
    return px + hx / norm * max_range, py + hy / norm * max_range


def estimate_landing(
    record: dict[str, Any],
    category: str,
    params: dict[str, float] | None = None,
    low_rate: bool = False,
) -> LandingEstimate:
    """Dispatch on ability category (see abilities.yaml)."""
    return estimate_from_state(choose_caster_state(record), category, params, low_rate)


def estimate_from_state(
    state: CasterState | None,
    category: str,
    params: dict[str, float] | None = None,
    low_rate: bool = False,
) -> LandingEstimate:
    """Same as `estimate_landing`, for a caster state that was already chosen."""
    params = params or {}
    if state is None:
        return LandingEstimate(None, None, None, "no_state", 0.0)

    conf = QUALITY_BASE_CONF.get(state.quality, 0.3) * (0.5 if low_rate else 1.0)

    if category == "map_targeted":
        # Aim direction says nothing about where it lands. Never fake a point.
        return LandingEstimate(None, None, None, "map_targeted_unknown", 0.0)

    if category == "projectile" and "launch_speed" in params:
        res = projectile_landing(
            state,
            launch_speed=params["launch_speed"],
            gravity=params.get("gravity", DEFAULT_GRAVITY),
            max_range=params.get("max_range"),
            inherit_velocity=bool(params.get("inherit_velocity", True)),
        )
        if res:
            x, y, t = res
            return LandingEstimate(x, y, t, "projectile", round(conf * METHOD_FACTOR["projectile"], 3))

    if category == "aim_ray" and "max_range" in params:
        x, y = aim_ray_landing(state, params["max_range"])
        return LandingEstimate(x, y, None, "aim_ray", round(conf * METHOD_FACTOR["aim_ray"], 3))

    # self / other / missing params: plot at the caster
    x, y, _ = state.position
    method = "self" if category == "self" else "caster_position"
    factor = METHOD_FACTOR["self"] if category == "self" else METHOD_FACTOR["other"]
    return LandingEstimate(x, y, None, method, round(conf * factor, 3))
