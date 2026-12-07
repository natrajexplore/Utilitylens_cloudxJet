# SYNTHETIC FIXTURE — every id, name, time and coordinate below is invented; no GRID data.
from __future__ import annotations

from conftest import write_zst_jsonl

from utilitylens.feed import (
    Kill,
    PositionSample,
    Round,
    kill_weapon,
    parse_events,
    parse_feed,
    parse_ts,
    xy,
)
from utilitylens.gridio import EventRef

T = "2030-01-01T00:00:{:06.3f}Z"  # seconds → timestamp


def ts(s: float) -> str:
    return T.format(s)


def ref(event: dict, t: float, session: int = 0) -> EventRef:
    return EventRef(session=session, sequence_number=None, occurred_at=ts(t),
                    envelope_id=None, event=event)


def round_start(game="g-1", rnd="r-1", n=1, sides=(("t-a", "attacker"), ("t-b", "defender"))):
    return {"type": "game-started-round",
            "actor": {"type": "game", "id": game, "state": {"map": {"name": "FakeMap"}}},
            "target": {"type": "round", "id": rnd, "state": {
                "sequenceNumber": n, "teams": [{"id": t, "side": s} for t, s in sides]}}}


def freeze_end(rnd="r-1"):
    return {"type": "round-ended-freezetime", "actor": {"type": "round", "id": rnd},
            "target": {"type": "freezetime", "id": "fz"}}


def won(team="t-a", rnd="r-1", win_type="fake_win"):
    return {"type": "team-won-round",
            "actor": {"type": "team", "id": team,
                      "state": {"side": "attacker", "round": {"winType": win_type}}},
            "target": {"type": "round", "id": rnd}}


def round_end(game="g-1", rnd="r-1"):
    return {"type": "game-ended-round", "actor": {"type": "game", "id": game},
            "target": {"type": "round", "id": rnd}}


def kill(killer="p-1", victim="p-6", kteam="t-a", vteam="t-b", weapons=("fakegun",),
         first=False):
    # Note: actor.state.game.id / stateDelta.round.id are the PLAYER id in real feeds (A18).
    return {"type": "player-killed-player",
            "actor": {"type": "player", "id": killer, "state": {
                "teamId": kteam, "game": {"id": killer, "position": {"x": 100, "y": -200.5}}},
                "stateDelta": {"round": {"id": killer, "firstKill": first,
                                         "weaponKills": {w: 1 for w in weapons}}}},
            "target": {"type": "player", "id": victim, "state": {
                "teamId": vteam, "game": {"id": victim, "position": {"x": 300.0, "y": 400}}}}}


def with_state(event: dict, game="g-1", players=(("t-a", "p-1", 1, 2), ("t-b", "p-6", 3, 4))):
    teams: dict[str, list] = {}
    for team, pid, x, y in players:
        teams.setdefault(team, []).append({"id": pid, "alive": True, "position": {"x": x, "y": y}})
    event = dict(event)
    event["seriesState"] = {"games": [
        {"id": "g-other", "teams": [{"id": "t-z", "players": [
            {"id": "p-z", "position": {"x": 9, "y": 9}}]}]},
        {"id": game, "teams": [{"id": t, "players": ps} for t, ps in teams.items()]}]}
    return event


def tick():
    return {"type": "player-moved", "actor": {"type": "player", "id": "p-1"}}


def records(refs, **kw):
    out = list(parse_events(refs, "s-fake", **kw))
    return ([r for r in out if isinstance(r, Round)], [r for r in out if isinstance(r, Kill)],
            [r for r in out if isinstance(r, PositionSample)])


# --- helpers -------------------------------------------------------------------------------

def test_parse_ts():
    assert parse_ts("2030-01-01T00:00:01.500Z").microsecond == 500000
    assert parse_ts("garbage") is None
    assert parse_ts(None) is None


def test_xy_rejects_bad_positions():
    assert xy({"x": 1, "y": 2.5}) == (1.0, 2.5)
    assert xy({"x": "1", "y": 2}) is None
    assert xy({"x": True, "y": 2}) is None
    assert xy({"x": 1}) is None
    assert xy(None) is None


def test_kill_weapon_single_key_only():
    assert kill_weapon(kill(weapons=("fakegun",))) == "fakegun"
    assert kill_weapon(kill(weapons=())) is None
    assert kill_weapon(kill(weapons=("a", "b"))) is None
    assert kill_weapon({}) is None


# --- rounds --------------------------------------------------------------------------------

def test_round_lifecycle():
    rounds, _, _ = records([
        ref(round_start(), 0), ref(freeze_end(), 30), ref(won(), 80), ref(round_end(), 85)])
    assert len(rounds) == 1
    r = rounds[0]
    assert (r.game_id, r.round_id, r.number, r.map_name) == ("g-1", "r-1", 1, "FakeMap")
    assert r.started_at == ts(0) and r.freeze_end_at == ts(30) and r.ended_at == ts(85)
    assert (r.winner_team_id, r.win_type, r.complete) == ("t-a", "fake_win", True)
    assert r.side_of("t-a") == "attacker" and r.side_of("t-b") == "defender"


def test_unfinished_round_is_flushed_incomplete():
    rounds, _, _ = records([ref(round_start(), 0), ref(freeze_end(), 30)])
    assert len(rounds) == 1 and not rounds[0].complete and rounds[0].ended_at is None


def test_round_restart_closes_previous_round():
    rounds, _, _ = records([
        ref(round_start(rnd="r-1"), 0),
        ref(round_start(rnd="r-2", n=2), 50), ref(round_end(rnd="r-2"), 90)])
    assert [(r.round_id, r.complete) for r in rounds] == [("r-1", False), ("r-2", True)]


def test_events_for_other_rounds_are_ignored():
    rounds, _, _ = records([
        ref(round_start(), 0), ref(won(rnd="r-x"), 10), ref(round_end(rnd="r-x"), 11),
        ref(round_end(), 20)])
    assert len(rounds) == 1 and rounds[0].winner_team_id is None and rounds[0].ended_at == ts(20)


def test_winner_side_fills_missing_sides():
    rounds, _, _ = records([ref(round_start(sides=()), 0), ref(won(), 5), ref(round_end(), 6)])
    assert rounds[0].sides == (("t-a", "attacker"),)


def test_events_outside_rounds_are_ignored():
    rounds, kills, samples = records([ref(with_state(kill()), 1), ref(won(), 2)])
    assert (rounds, kills, samples) == ([], [], [])


def test_rolled_back_game_is_dropped_per_session():
    refs = [ref(round_start(game="g-1"), 0), ref(kill(), 1), ref(round_end(game="g-1"), 2),
            ref(round_start(game="g-1"), 0, session=1), ref(round_end(game="g-1"), 2, session=1)]
    rounds, kills, _ = records(refs, rolled_back={0: {"g-1"}})
    assert [r.session for r in rounds] == [1] and kills == []


def test_session_change_flushes_and_resets():
    refs = [ref(round_start(), 0), ref(freeze_end(), 1),
            ref(round_end(), 5, session=1)]  # same ids, new session: must not close r-1
    rounds, _, _ = records(refs)
    assert [(r.session, r.complete) for r in rounds] == [(0, False)]


# --- kills ---------------------------------------------------------------------------------

def test_kill_fields_and_time_from_freeze_end():
    _, kills, _ = records([
        ref(round_start(), 0), ref(freeze_end(), 30), ref(kill(first=True), 42.5),
        ref(kill(killer="p-2", weapons=()), 50), ref(round_end(), 60)])
    k = kills[0]
    assert (k.game_id, k.round_id, k.round_number) == ("g-1", "r-1", 1)
    assert k.t_in_round == 12.5
    assert (k.killer_id, k.killer_team_id, k.victim_id, k.victim_team_id) == (
        "p-1", "t-a", "p-6", "t-b")
    assert k.weapon == "fakegun" and k.opening and not k.teamkill
    assert k.killer_xy == (100.0, -200.5) and k.victim_xy == (300.0, 400.0)
    assert kills[1].weapon is None and not kills[1].opening


def test_kill_before_freeze_end_uses_round_start():
    _, kills, _ = records([ref(round_start(), 0), ref(kill(), 4), ref(round_end(), 5)])
    assert kills[0].t_in_round == 4.0


def test_teamkill_flag():
    _, kills, _ = records([ref(round_start(), 0), ref(kill(vteam="t-a"), 1)])
    assert kills[0].teamkill


def test_bad_timestamp_gives_none_time():
    bad = EventRef(session=0, sequence_number=None, occurred_at="nope", envelope_id=None,
                   event=kill())
    _, kills, _ = records([ref(round_start(), 0), bad])
    assert kills[0].t_in_round is None


# --- position samples ---------------------------------------------------------------------

def test_samples_only_after_freeze_end_and_every_2s():
    refs = [ref(with_state(round_start()), 0), ref(with_state(tick()), 10),  # buy phase
            ref(with_state(freeze_end()), 30),                              # t=0
            ref(with_state(tick()), 31), ref(with_state(tick()), 32),       # t=1 skip, t=2 keep
            ref(with_state(tick()), 33.9), ref(with_state(tick()), 34.0),   # skip, keep
            ref(with_state(round_end()), 34.5)]
    _, _, samples = records(refs)
    p1 = [s.t_in_round for s in samples if s.player_id == "p-1"]
    assert p1 == [0.0, 2.0, 4.0]
    assert {s.player_id for s in samples} == {"p-1", "p-6"}  # other game's player excluded
    s = samples[0]
    assert (s.team_id, s.x, s.y, s.alive, s.game_id, s.round_id) == (
        "t-a", 1.0, 2.0, True, "g-1", "r-1")


def test_sample_every_is_configurable():
    refs = [ref(round_start(), 0), ref(with_state(freeze_end()), 0),
            ref(with_state(tick()), 1), ref(with_state(tick()), 2)]
    _, _, samples = records(refs, sample_every=1.0)
    assert [s.t_in_round for s in samples if s.player_id == "p-1"] == [0.0, 1.0, 2.0]


def test_samples_skip_players_without_position():
    ev = with_state(freeze_end())
    ev["seriesState"]["games"][1]["teams"][0]["players"][0].pop("position")
    _, _, samples = records([ref(round_start(), 0), ref(ev, 1)])
    assert [s.player_id for s in samples] == ["p-6"]


# --- end to end over a .jsonl.zst --------------------------------------------------------

def test_parse_feed_two_passes_with_rollback(tmp_path):
    def env(i, t, *events):
        return {"id": f"e{i}", "sequenceNumber": i, "occurredAt": ts(t), "events": list(events)}

    envs = [
        env(1, 0, {"type": "grid-started-feed"}),
        env(2, 1, round_start(game="g-1")), env(3, 2, kill()), env(4, 3, round_end(game="g-1")),
        env(5, 4, {"type": "series-!started-game", "target": {"type": "game", "id": "g-1"}}),
        env(6, 5, round_start(game="g-2", rnd="r-9")), env(7, 6, freeze_end("r-9")),
        env(8, 7, kill()), env(9, 8, won(rnd="r-9")), env(10, 9, round_end("g-2", "r-9")),
    ]
    feed = write_zst_jsonl(tmp_path / "events_s-fake_grid.jsonl.zst", envs)
    out = list(parse_feed(feed, "s-fake"))
    rounds = [r for r in out if isinstance(r, Round)]
    kills = [r for r in out if isinstance(r, Kill)]
    assert [r.game_id for r in rounds] == ["g-2"]
    assert [(k.game_id, k.t_in_round) for k in kills] == [("g-2", 1.0)]
    assert rounds[0].series_id == "s-fake" and rounds[0].winner_team_id == "t-a"


# --- plants and loadouts (Phase 3) -----------------------------------------------------------

from utilitylens.feed import Loadout, Plant, primary_weapon


def test_primary_weapon_picks_most_expensive_known_primary():
    items = [{"name": "Classic"}, {"name": "Vandal"}, {"name": "Operator"}, {"name": "Spike"}]
    assert primary_weapon(items) == "operator"
    assert primary_weapon([{"name": "Sheriff"}, {"name": "lightShield"}]) is None
    assert primary_weapon(None) is None and primary_weapon([{"x": 1}]) is None


def test_plants_and_one_loadout_per_player_per_round():
    from utilitylens.gridio import EventRef

    def ref(event, s):
        return EventRef(session=0, sequence_number=None,
                        occurred_at=f"2030-01-01T00:00:{s:06.3f}Z", envelope_id=None, event=event)

    def state(weapon):
        return {"games": [{"id": "g-1", "teams": [{"id": "t-1", "players": [
            {"id": "p-1", "position": {"x": 0, "y": 0},
             "inventory": {"items": [{"name": weapon}]}}]}]}]}

    start = {"type": "game-started-round", "actor": {"type": "game", "id": "g-1"},
             "target": {"type": "round", "id": "r-1", "state": {}}}
    freeze = {"type": "round-ended-freezetime", "actor": {"type": "round", "id": "r-1"},
              "seriesState": state("Phantom")}
    later = {"type": "fake-event", "seriesState": state("Operator")}  # a pickup: ignored
    plant = {"type": "player-completed-plantBomb", "actor": {"type": "player", "id": "p-1",
             "state": {"teamId": "t-1", "game": {"position": {"x": 7, "y": 8}}}}}
    recs = list(parse_events([ref(start, 1), ref(freeze, 10), ref(later, 20), ref(plant, 30)], "s"))
    (lo,) = [r for r in recs if isinstance(r, Loadout)]
    assert (lo.player_id, lo.team_id, lo.primary) == ("p-1", "t-1", "phantom")
    (pl,) = [r for r in recs if isinstance(r, Plant)]
    assert (pl.t_in_round, pl.team_id, pl.xy) == (20.0, "t-1", (7.0, 8.0))
