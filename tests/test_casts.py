# SYNTHETIC FIXTURE — every id, ability, time and coordinate below is invented; no GRID data.
from __future__ import annotations

from collections import Counter

import pytest
from conftest import write_csv, write_zst_jsonl

from utilitylens.casts import (
    LOW_RATE_WEIGHT,
    RosterEntry,
    RoundIndex,
    build_casts,
    frame_gap_ms,
    is_low_rate,
    load_casts,
    load_rosters,
    roster_lookup,
)
from utilitylens.feed import Round, parse_ts


def ts(s: float) -> str:
    return f"2030-01-01T00:{int(s // 60):02d}:{s % 60:06.3f}Z"


def rnd(game="g-1", rid="r-1", n=1, start=0.0, freeze=30.0, end=100.0,
        sides=(("t-a", "attacker"), ("t-b", "defender"))):
    return Round(series_id="s-fake", session=0, game_id=game, round_id=rid, number=n,
                 map_name="FakeMap", started_at=ts(start),
                 freeze_end_at=None if freeze is None else ts(freeze),
                 ended_at=None if end is None else ts(end), winner_team_id=None,
                 win_type=None, sides=tuple(sides), complete=end is not None)


def frame(offset, px=0.0):
    return {"offset_ms": offset, "position": {"x": px, "y": 1.0, "z": 2.0},
            "view": {"x": 1.0, "y": 0.0, "z": 0.0}, "velocity": {"x": 0, "y": 0, "z": 0}}


def rec(quality="ok", t=40.0, game="g-1", player="p-1", in_grid=True,
        before=-100, after=100, **over):
    r = {"series_id": "s-fake", "game_id": game, "grid_event_id": "ev-1" if in_grid else None,
         "in_grid": in_grid, "occurred_at": ts(t), "player_id": player,
         "ability": "fake-smoke", "slot": "ABILITY_1", "charges_consumed": 1,
         "frame_before": frame(before, px=-5.0), "frame_after": frame(after, px=5.0),
         "interpolated": {"weight": 0.5, **frame(0, px=0.0)}, "quality": quality}
    r.update(over)
    return r


ROSTER = {("g-1", "p-1"): RosterEntry("t-a", "FakeAgent"),
          ("g-2", "p-1"): RosterEntry("t-a", "OtherAgent")}


def casts(records, rounds=None, **kw):
    stats: Counter[str] = Counter()
    out = list(build_casts(records, rounds if rounds is not None else [rnd()], ROSTER,
                           "s-fake", stats=stats, **kw))
    return out, stats


# --- quality rules (every value) ----------------------------------------------------------

@pytest.mark.parametrize("quality", ["ok", "missing_after", "missing_before"])
def test_interpolated_used_for_normal_qualities(quality):
    (c,), _ = casts([rec(quality)])
    assert c.source == "interpolated" and c.position == (0.0, 1.0, 2.0) and c.quality == quality


def test_gap_exceeded_uses_nearest_frame():
    (c,), _ = casts([rec("gap_exceeded", before=-80, after=4000)])
    assert c.source == "frame_before" and c.position[0] == -5.0
    (c,), _ = casts([rec("gap_exceeded", before=-3000, after=50)])
    assert c.source == "frame_after" and c.position[0] == 5.0


def test_missing_both_is_dropped():
    out, stats = casts([rec("missing_both", interpolated=None, frame_before=None,
                            frame_after=None)])
    assert out == [] and stats["drop_no_state"] == 1


def test_malformed_record_is_counted_not_raised():
    out, stats = casts([rec("gap_exceeded", frame_before={"offset_ms": "x"}),
                        rec(game=None), rec(occurred_at="nope")])
    assert out == [] and stats["drop_bad_record"] == 3


# --- in_grid -------------------------------------------------------------------------------

def test_not_in_grid_dropped_by_default_and_kept_on_request():
    out, stats = casts([rec(in_grid=False)])
    assert out == [] and stats["drop_not_in_grid"] == 1
    out, _ = casts([rec(in_grid=False)], in_grid_only=False)
    assert len(out) == 1 and out[0].grid_event_id is None


# --- round join ----------------------------------------------------------------------------

def test_joins_round_and_times_from_freeze_end():
    (c,), _ = casts([rec(t=42.5)])
    assert (c.game_id, c.round_id, c.round_number, c.t_in_round) == ("g-1", "r-1", 1, 12.5)


def test_buy_phase_cast_has_negative_time():
    (c,), _ = casts([rec(t=10)])
    assert c.t_in_round == -20.0


def test_round_without_freeze_end_times_from_start():
    (c,), _ = casts([rec(t=10)], rounds=[rnd(freeze=None)])
    assert c.t_in_round == 10.0


def test_picks_the_right_round_and_game():
    rounds = [rnd(rid="r-1", start=0, end=100), rnd(rid="r-2", n=2, start=110, freeze=140, end=200),
              rnd(game="g-2", rid="r-1", start=0, end=300)]
    out, _ = casts([rec(t=150), rec(t=150, game="g-2")], rounds=rounds)
    assert [(c.game_id, c.round_id) for c in out] == [("g-1", "r-2"), ("g-2", "r-1")]
    assert out[1].agent == "OtherAgent"


def test_cast_between_rounds_or_unknown_game_is_dropped():
    rounds = [rnd(rid="r-1", start=10, end=100), rnd(rid="r-2", start=110, end=200)]
    out, stats = casts([rec(t=105), rec(t=50, game="g-rolled-back"), rec(t=5)], rounds=rounds)
    assert out == [] and stats["drop_no_round"] == 3


def test_open_round_runs_until_next_round():
    rounds = [rnd(rid="r-1", start=0, end=None), rnd(rid="r-2", start=110, end=200)]
    idx = RoundIndex(rounds)
    assert idx.find("g-1", parse_ts(ts(105))).round_id == "r-1"
    assert idx.find("g-1", parse_ts(ts(115))).round_id == "r-2"
    assert RoundIndex([rnd(end=None)]).find("g-1", parse_ts(ts(3000))).round_id == "r-1"


# --- roster and side -----------------------------------------------------------------------

def test_team_agent_and_side_from_roster_and_round():
    (c,), _ = casts([rec()])
    assert (c.team_id, c.agent, c.side) == ("t-a", "FakeAgent", "attacker")


def test_side_follows_the_round_after_swap():
    swapped = rnd(sides=(("t-a", "defender"), ("t-b", "attacker")))
    (c,), _ = casts([rec()], rounds=[swapped])
    assert c.side == "defender"


def test_unknown_player_is_kept_unlabelled():
    (c,), stats = casts([rec(player="p-unknown")])
    assert (c.team_id, c.agent, c.side) == (None, None, None) and stats["no_roster"] == 1


def test_roster_lookup_skips_incomplete_rows():
    rows = [{"game_id": "g", "player_id": "p", "team_id": "t", "character_name": ""},
            {"game_id": "g", "player_id": "", "team_id": "t"}]
    assert roster_lookup(rows) == {("g", "p"): RosterEntry("t", None)}


def test_load_rosters_filters_title(tmp_path):
    header = ["title", "series_id", "game_id", "team_id", "player_id", "character_name"]
    write_csv(tmp_path / "meta" / "rosters.csv", header,
              [["val", "s", "g-1", "t-a", "p-1", "FakeAgent"],
               ["lol", "s", "g-9", "t-z", "p-9", "NotValorant"]])
    assert load_rosters(tmp_path) == {("g-1", "p-1"): RosterEntry("t-a", "FakeAgent")}


# --- low rate ------------------------------------------------------------------------------

def test_frame_gap():
    assert frame_gap_ms(rec(before=-150, after=60)) == 210.0
    assert frame_gap_ms(rec(frame_after=None)) is None


def test_low_rate_from_gap_then_series_flag():
    assert is_low_rate(rec(before=-500, after=500))
    assert not is_low_rate(rec(before=-100, after=100))
    assert not is_low_rate(rec(before=-100, after=100), series_low_rate=True)  # gap wins
    assert is_low_rate(rec(frame_after=None, quality="missing_after"), series_low_rate=True)
    # a dead caster's huge gap is not a 1 Hz series
    assert not is_low_rate(rec("gap_exceeded", before=-80, after=9000))


def test_low_rate_casts_are_down_weighted():
    out, stats = casts([rec(before=-500, after=500), rec()])
    assert [(c.low_rate, c.weight) for c in out] == [(True, LOW_RATE_WEIGHT), (False, 1.0)]
    assert stats["kept"] == 2 and stats["kept_low_rate"] == 1


# --- streaming ---------------------------------------------------------------------------

def test_load_casts_streams_supplement(tmp_path, monkeypatch):
    path = write_zst_jsonl(tmp_path / "s-fake.jsonl.zst", [rec(), rec("missing_both",
                           interpolated=None, frame_before=None, frame_after=None)])
    monkeypatch.setattr("utilitylens.casts.val_supplement_path", lambda sid: path)
    stats: Counter[str] = Counter()
    out = list(load_casts("s-fake", [rnd()], ROSTER, stats=stats))
    assert len(out) == 1 and stats["records"] == 2


def test_load_casts_without_supplement(tmp_path, monkeypatch):
    monkeypatch.setattr("utilitylens.casts.val_supplement_path", lambda sid: tmp_path / "none")
    stats: Counter[str] = Counter()
    assert list(load_casts("s-fake", [rnd()], ROSTER, stats=stats)) == []
    assert stats["no_supplement"] == 1
