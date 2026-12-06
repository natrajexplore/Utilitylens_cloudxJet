# SYNTHETIC FIXTURE — invented cast records.
import math

import pytest

from utilitylens.landing import choose_caster_state, estimate_landing, projectile_landing


def frame(px=0.0, py=0.0, pz=100.0, view=(1.0, 0.0, 0.0), vel=(0.0, 0.0, 0.0), offset=0):
    return {
        "offset_ms": offset,
        "position": {"x": px, "y": py, "z": pz},
        "view": dict(zip("xyz", view)),
        "velocity": dict(zip("xyz", vel)),
    }


def rec(quality="ok", **kw):
    return {
        "quality": quality,
        "interpolated": frame(**kw),
        "frame_before": frame(offset=-150, px=-10),
        "frame_after": frame(offset=600, px=50),
    }


def test_flat_throw_falls_from_height():
    state = choose_caster_state(rec())
    x, y, t = projectile_landing(state, launch_speed=1000, gravity=1000, ground_z=0)
    # z: 100 - 0.5*1000*t^2 = 0 -> t = sqrt(0.2)
    assert t == pytest.approx(math.sqrt(0.2))
    assert x == pytest.approx(1000 * math.sqrt(0.2)) and y == pytest.approx(0)


def test_lob_lands_back_at_cast_height():
    s = 1 / math.sqrt(2)
    state = choose_caster_state(rec(view=(s, 0.0, s)))
    x, _, t = projectile_landing(state, launch_speed=1000, gravity=1000)
    assert t == pytest.approx(2 * 1000 * s / 1000)
    assert x == pytest.approx(1000 * s * t)


def test_max_range_clamps():
    state = choose_caster_state(rec())
    x, _, _ = projectile_landing(state, launch_speed=1000, gravity=1000, ground_z=0, max_range=100)
    assert x == pytest.approx(100)


def test_gap_exceeded_uses_closest_frame():
    state = choose_caster_state(rec(quality="gap_exceeded"))
    assert state.source == "frame_before" and state.position[0] == -10


def test_missing_both_has_no_state():
    est = estimate_landing({"quality": "missing_both", "interpolated": None}, "projectile")
    assert est.x is None and est.confidence == 0.0


def test_map_targeted_never_fakes_a_point():
    est = estimate_landing(rec(), "map_targeted", {"launch_speed": 1000})
    assert est.x is None and est.method == "map_targeted_unknown"


def test_low_rate_halves_confidence():
    hi = estimate_landing(rec(), "projectile", {"launch_speed": 1000})
    lo = estimate_landing(rec(), "projectile", {"launch_speed": 1000}, low_rate=True)
    assert lo.confidence == pytest.approx(hi.confidence / 2)


def test_aim_ray_uses_horizontal_direction():
    est = estimate_landing(rec(view=(0.0, 0.6, 0.8)), "aim_ray", {"max_range": 500})
    assert est.x == pytest.approx(0) and est.y == pytest.approx(500)
