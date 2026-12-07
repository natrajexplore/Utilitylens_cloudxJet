# SYNTHETIC FIXTURE — uses the fake_feed fixture only.
from utilitylens.gridio import (
    iter_events,
    iter_sessions,
    last_full_state,
    read_jsonl_zst,
    rolled_back_game_ids,
    rolled_back_game_ids_in_file,
)


def test_reads_all_envelopes(fake_feed):
    assert len(list(read_jsonl_zst(fake_feed))) == 5


def test_sessions_split_on_started_feed(fake_feed):
    sessions = [s for s, _ in iter_sessions(read_jsonl_zst(fake_feed))]
    assert sessions == [0, 0, 0, 1, 1]


def test_rollbacks_are_per_session(fake_feed):
    assert rolled_back_game_ids(read_jsonl_zst(fake_feed)) == {0: {"g-1"}}


def test_iter_events_carries_metadata(fake_feed):
    refs = list(iter_events(fake_feed))
    assert [r.event["id"] for r in refs] == ["x1", "x2", "x3", "x4", "x5"]
    assert refs[-1].session == 1 and refs[-1].sequence_number == 2


def test_last_full_state_per_session(fake_feed):
    assert last_full_state(fake_feed) == {1: {"games": [{"id": "g-2"}]}}


def test_last_full_state_ignores_full_flag_without_state(tmp_path):
    # Real feeds end with a full-flagged grid-ended-feed that carries NO seriesState
    # (ASSUMPTIONS A14); it must not wipe the last real snapshot.
    from conftest import write_zst_jsonl

    envs = [
        {"id": "e1", "sequenceNumber": 1, "events": [
            {"id": "y1", "type": "grid-started-feed", "includesFullState": True}]},
        {"id": "e2", "sequenceNumber": 2, "events": [
            {"id": "y2", "type": "team-won-round", "includesFullState": True,
             "seriesState": {"games": [{"id": "g-9"}]}}]},
        {"id": "e3", "sequenceNumber": 3, "events": [
            {"id": "y3", "type": "grid-ended-feed", "includesFullState": True}]},
    ]
    feed = write_zst_jsonl(tmp_path / "events_s-x_grid.jsonl.zst", envs)
    assert last_full_state(feed) == {0: {"games": [{"id": "g-9"}]}}


def test_fast_rollback_scan_matches_full_scan(fake_feed):
    assert rolled_back_game_ids_in_file(fake_feed) == rolled_back_game_ids(read_jsonl_zst(fake_feed))
