# SYNTHETIC FIXTURE — invented casts, damage events and positions; no GRID data.
from __future__ import annotations

import dataclasses
import math

import pytest

from utilitylens.calibrate import FitResult, fit_all, fit_speed, landing_error_cm, match_damage
from utilitylens.casts import Cast, land_cast
from utilitylens.catalogue import Ability
from utilitylens.feed import Damage, damage_source, parse_events
from utilitylens.gridio import EventRef
from utilitylens.landing import DEFAULT_GRAVITY


def ts(s: float) -> str:
    return f"2030-01-01T00:{int(s // 60):02d}:{s % 60:06.3f}Z"


S2 = 1 / math.sqrt(2)


def cast(t=10.0, player="p-1", ability="fake-molly", game="g-1", x=0.0, view=(S2, 0.0, S2),
         low_rate=False):
    return Cast(series_id="s", game_id=game, round_id="r-1", round_number=1, t_in_round=t,
                occurred_at=ts(t), grid_event_id=None, player_id=player, team_id="t-a",
                agent="FakeAgent", side="attacker", ability=ability, slot="ABILITY_1",
                charges=1, position=(x, 0.0, 0.0), view=view, velocity=(0.0, 0.0, 0.0),
                quality="ok", source="interpolated", low_rate=low_rate,
                weight=0.5 if low_rate else 1.0)


def lob_distance(speed: float, g: float = DEFAULT_GRAVITY) -> float:
    return speed * speed / g  # 45° lob landing back at cast height


def damage(t=12.0, attacker="p-1", source="fake-molly", game="g-1", victim_xy=(0.0, 0.0)):
    return Damage(series_id="s", session=0, game_id=game, round_id="r-1", occurred_at=ts(t),
                  t_in_round=t, attacker_id=attacker, victim_id="p-9", source=source,
                  attacker_xy=None, victim_xy=victim_xy)


# --- matching ------------------------------------------------------------------------------

def test_first_damage_in_window_is_matched():
    pairs = match_damage([cast(t=10)], [damage(t=10.1), damage(t=12), damage(t=13)],
                         {"fake-molly"})
    assert len(pairs) == 1 and pairs[0].dt_s == 2.0


def test_match_requires_same_player_ability_and_game():
    ds = [damage(attacker="p-2"), damage(source="fake-other"), damage(game="g-2")]
    assert match_damage([cast()], ds, {"fake-molly", "fake-other"}) == []


def test_damage_outside_window_is_ignored():
    assert match_damage([cast(t=10)], [damage(t=30)], {"fake-molly"}) == []


def test_damage_after_a_second_cast_is_ambiguous_for_the_first():
    pairs = match_damage([cast(t=10), cast(t=11)], [damage(t=12)], {"fake-molly"})
    assert [p.cast.occurred_at for p in pairs] == [ts(11)]


def test_non_damaging_abilities_and_missing_victims_are_skipped():
    assert match_damage([cast(ability="fake-smoke")], [damage(source="fake-smoke")],
                        {"fake-molly"}) == []
    assert match_damage([cast()], [damage(victim_xy=None)], {"fake-molly"}) == []


# --- fitting -------------------------------------------------------------------------------

def test_fit_recovers_the_true_speed():
    true = 1400.0
    casts = [cast(t=10 + 20 * i, x=100.0 * i) for i in range(5)]
    dmg = [damage(t=11 + 20 * i, victim_xy=(100.0 * i + lob_distance(true), 0.0))
           for i in range(5)]
    pairs = match_damage(casts, dmg, {"fake-molly"})
    r = fit_speed("fake-molly", pairs, guess_speed=900.0)
    assert r.best_speed == pytest.approx(true) and r.median_err_best_cm < 1.0
    assert r.median_err_guess_cm > 500 and r.improvement > 0.99
    assert r.n == 5 and not r.trusted


def test_landing_error_is_planar_distance():
    pair = match_damage([cast()], [damage(victim_xy=(lob_distance(1000), 300.0))],
                        {"fake-molly"})[0]
    assert landing_error_cm(pair, 1000) == pytest.approx(300.0)


def test_fit_all_groups_by_ability_and_handles_empty():
    pairs = match_damage([cast(), cast(t=40, ability="fake-bolt")],
                         [damage(), damage(t=41, source="fake-bolt")],
                         {"fake-molly", "fake-bolt"})
    rs = fit_all(pairs, {"fake-molly": 1000.0})
    assert sorted(r.ability for r in rs) == ["fake-bolt", "fake-molly"]
    assert next(r for r in rs if r.ability == "fake-bolt").guess_speed is None
    assert fit_speed("x", []) is None


def test_improvement_without_guess():
    r = FitResult("a", 40, None, 1000.0, None, 100.0)
    assert r.improvement is None and r.trusted


# --- feed: damage records ------------------------------------------------------------------

def _ref(event, t):
    return EventRef(session=0, sequence_number=None, occurred_at=ts(t), envelope_id=None,
                    event=event)


def _dmg_event(source="fake-molly", n_sources=1):
    return {"type": "player-damaged-player",
            "actor": {"type": "player", "id": "p-1", "state": {"game": {"position": {"x": 1, "y": 2}}},
                      "stateDelta": {"round": {"damageDealtSources": [
                          {"source": {"name": source}}] * n_sources}}},
            "target": {"type": "player", "id": "p-9", "state": {"game": {"position": {"x": 3, "y": 4}}}}}


def test_damage_source():
    assert damage_source(_dmg_event()) == "fake-molly"
    assert damage_source(_dmg_event(n_sources=2)) is None
    assert damage_source({}) is None


def test_damage_records_only_on_request():
    start = {"type": "game-started-round", "actor": {"type": "game", "id": "g-1"},
             "target": {"type": "round", "id": "r-1", "state": {}}}
    refs = [_ref(start, 0), _ref(_dmg_event(), 5)]
    assert not any(isinstance(r, Damage) for r in parse_events(refs, "s"))
    (d,) = [r for r in parse_events(refs, "s", include_damage=True) if isinstance(r, Damage)]
    assert (d.game_id, d.attacker_id, d.victim_id, d.source) == ("g-1", "p-1", "p-9", "fake-molly")
    assert d.victim_xy == (3.0, 4.0) and d.attacker_xy == (1.0, 2.0) and d.t_in_round == 5.0


# --- land_cast -----------------------------------------------------------------------------

CAT = {
    "fake-molly": Ability("fake-molly", "FakeAgent", "ABILITY_1", "projectile", "molly",
                          launch_speed=1000.0),
    "fake-smoke": Ability("fake-smoke", "FakeAgent", "ABILITY_2", "map_targeted", "smoke"),
    "fake-wall": Ability("fake-wall", "FakeAgent", "ABILITY_2", "aim_ray", "wall",
                         max_range=500.0),
}


def test_land_cast_projectile():
    c = land_cast(cast(), CAT)
    assert (c.category, c.kind, c.land_method) == ("projectile", "molly", "projectile")
    assert c.land_x == pytest.approx(lob_distance(1000)) and c.land_y == pytest.approx(0)
    assert 0 < c.land_conf <= 1


def test_land_cast_map_targeted_never_gets_a_point():
    c = land_cast(cast(ability="fake-smoke"), CAT)
    assert (c.land_x, c.land_y, c.land_method, c.land_conf) == (
        None, None, "map_targeted_unknown", 0.0)
    assert c.kind == "smoke"


def test_land_cast_aim_ray_and_unknown_ability():
    c = land_cast(cast(ability="fake-wall", view=(1.0, 0.0, 0.0)), CAT)
    assert (c.land_x, c.land_y, c.land_method) == (500.0, 0.0, "aim_ray")
    u = land_cast(cast(ability="never-seen"), CAT)
    assert (u.category, u.kind, u.land_method) == ("other", "other", "caster_position")
    assert (u.land_x, u.land_y) == (0.0, 0.0)


def test_low_rate_halves_confidence():
    hi, lo = land_cast(cast(), CAT), land_cast(cast(low_rate=True), CAT)
    assert lo.land_conf == pytest.approx(hi.land_conf / 2)


# --- adopted model: heading + fitted distance ---------------------------------------------

from utilitylens.calibrate import best_distance, fit_all_rays, fit_ray, ray_error_cm


def _ray_pairs(n, d_true, series=lambda i: f"s-{i}"):
    casts = [dataclasses.replace(cast(t=10 + 20 * i, x=1000.0 * i, view=(0.6, 0.0, 0.8)),
                                 series_id=series(i)) for i in range(n)]
    dmg = [damage(t=11 + 20 * i, victim_xy=(1000.0 * i + d_true, 0.0)) for i in range(n)]
    return match_damage(casts, dmg, {"fake-molly"})


def test_ray_error_uses_horizontal_heading_only():
    pair = _ray_pairs(1, 1500)[0]  # view pitched up 0.8: pitch must not shorten the ray
    assert ray_error_cm(pair, 1500) == pytest.approx(0.0)
    straight_up = dataclasses.replace(pair, cast=dataclasses.replace(pair.cast, view=(0, 0, 1)))
    assert ray_error_cm(straight_up, 1000) is None


def test_best_distance_recovers_truth():
    d, err = best_distance(_ray_pairs(6, 1700))
    assert d == 1700 and err == pytest.approx(0.0)
    assert best_distance([]) is None


def test_fit_ray_reports_holdout_and_trust():
    pairs = _ray_pairs(40, 2000)
    r = fit_ray("fake-molly", pairs)
    assert r.distance_cm == 2000 and r.n == 40 and r.n_series == 40
    assert r.holdout_err_cm == pytest.approx(0.0)
    assert r.median_err_caster_cm == pytest.approx(2000.0)
    assert r.trusted
    few_series = fit_ray("fake-molly", _ray_pairs(40, 2000, series=lambda i: f"s-{i % 3}"))
    assert not few_series.trusted  # 40 pairs but only 3 series


def test_fit_all_rays_groups_by_ability():
    assert [r.ability for r in fit_all_rays(_ray_pairs(3, 900))] == ["fake-molly"]
