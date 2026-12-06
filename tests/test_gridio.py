# SYNTHETIC FIXTURE — uses the fake_feed fixture only.
from utilitylens.gridio import (
    iter_events,
    iter_sessions,
    last_full_state,
    read_jsonl_zst,
    rolled_back_game_ids,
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
