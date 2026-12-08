# SYNTHETIC FIXTURE — uses the fake_feed fixture only.
import pytest
from conftest import write_zst_jsonl, zst_compress

from utilitylens.gridio import (
    iter_events,
    iter_sessions,
    last_full_state,
    read_jsonl_zst,
    rolled_back_game_ids,
    rolled_back_game_ids_in_file,
)

ROLLBACK_CASES = [
    ("empty", [], {}),
    (
        "first-envelope-without-start",
        [
            {"id": "e-1", "events": [{"type": "round-started"}]},
            {"id": "e-2", "events": [{"type": "series-!started-game", "target": {"id": "g-1"}}]},
        ],
        {0: {"g-1"}},
    ),
    (
        "three-sessions",
        [
            {"id": "e-1", "events": [{"type": "grid-started-feed"}]},
            {"id": "e-2", "events": [{"type": "series-!started-game", "target": {"id": "g-1"}}]},
            {"id": "e-3", "events": [{"type": "grid-started-feed"}]},
            {"id": "e-4", "events": [{"type": "series-!started-game", "target": {"id": "g-2"}}]},
            {"id": "e-5", "events": [{"type": "grid-started-feed"}]},
            {"id": "e-6", "events": [{"type": "series-!started-game", "target": {"id": "g-3"}}]},
        ],
        {0: {"g-1"}, 1: {"g-2"}, 2: {"g-3"}},
    ),
    (
        "start-as-second-event",
        [
            {"id": "e-1", "events": [{"type": "round-started"}]},
            {"id": "e-2", "events": [
                {"type": "round-ended"},
                {"type": "grid-started-feed"},
                {"type": "series-!started-game", "target": {"id": "g-2"}},
            ]},
        ],
        {1: {"g-2"}},
    ),
    (
        "same-game-id-only-in-session-zero",
        [
            {"id": "e-1", "events": [
                {"type": "grid-started-feed"},
                {"type": "series-!started-game", "target": {"id": "g-1"}},
            ]},
            {"id": "e-2", "events": [
                {"type": "grid-started-feed"},
                {"type": "series-started-game", "target": {"id": "g-1"}},
            ]},
        ],
        {0: {"g-1"}},
    ),
    (
        "two-rollbacks-in-session",
        [{"id": "e-1", "events": [
            {"type": "series-!started-game", "target": {"id": "g-1"}},
            {"type": "series-!started-game", "target": {"id": "g-2"}},
        ]}],
        {0: {"g-1", "g-2"}},
    ),
    (
        "numeric-game-id",
        [{"id": "e-1", "events": [
            {"type": "series-!started-game", "target": {"id": 17}},
        ]}],
        {0: {"17"}},
    ),
    (
        "missing-or-null-target",
        [{"id": "e-1", "events": [
            {"type": "series-!started-game"},
            {"type": "series-!started-game", "target": None},
            {"type": "series-!started-game", "target": {"id": None}},
        ]}],
        {},
    ),
]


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


def test_iter_sessions_empty():
    assert list(iter_sessions([])) == []


def test_iter_sessions_first_envelope_without_start():
    envelopes = [
        {"id": "e-1", "events": [{"type": "round-started"}]},
        {"id": "e-2", "events": [{"type": "round-ended"}]},
        {"id": "e-3", "events": [{"type": "grid-started-feed"}]},
    ]

    assert [session for session, _ in iter_sessions(envelopes)] == [0, 0, 1]


def test_iter_sessions_three_sessions():
    envelopes = [
        {"id": "e-1", "events": [{"type": "grid-started-feed"}]},
        {"id": "e-2", "events": [{"type": "round-started"}]},
        {"id": "e-3", "events": [{"type": "grid-started-feed"}]},
        {"id": "e-4", "events": [{"type": "round-ended"}]},
        {"id": "e-5", "events": [{"type": "grid-started-feed"}]},
    ]

    assert [session for session, _ in iter_sessions(envelopes)] == [0, 0, 1, 1, 2]


def test_iter_sessions_start_as_second_event_in_envelope():
    envelopes = [
        {"id": "e-1", "events": [{"type": "grid-started-feed"}]},
        {"id": "e-2", "events": [
            {"type": "round-started"},
            {"type": "grid-started-feed"},
        ]},
        {"id": "e-3", "events": [{"type": "round-ended"}]},
    ]

    assert [session for session, _ in iter_sessions(envelopes)] == [0, 1, 1]


@pytest.mark.parametrize(
    ("_case", "envelopes", "expected"),
    ROLLBACK_CASES,
    ids=[case[0] for case in ROLLBACK_CASES],
)
def test_rolled_back_game_ids_cases(_case, envelopes, expected):
    assert rolled_back_game_ids(envelopes) == expected


@pytest.mark.parametrize(
    ("case", "envelopes", "expected"),
    ROLLBACK_CASES,
    ids=[case[0] for case in ROLLBACK_CASES],
)
def test_rolled_back_game_ids_in_file_matches_full_scan(tmp_path, case, envelopes, expected):
    path = write_zst_jsonl(tmp_path / f"{case}.jsonl.zst", envelopes)

    full_scan = rolled_back_game_ids(read_jsonl_zst(path))
    assert full_scan == expected
    assert rolled_back_game_ids_in_file(path) == full_scan


@pytest.mark.parametrize(
    ("raw_text", "expected"),
    [
        (
            '\n{"id":"e-1","events":[{"type":"series-!started-game","target":{"id":"g-1"}}]}',
            {0: {"g-1"}},
        ),
        (
            ('{"id":"e-1","events":[{"type":"grid-started-feed"}]}\n\n'
             '{"id":"e-2","events":[{"type":"series-!started-game","target":{"id":"g-2"}}]}'),
            {0: {"g-2"}},
        ),
        (
            '{"id":"e-1","events":[{"type":"series-!started-game","target":{"id":"g-3"}}]}\n\n',
            {0: {"g-3"}},
        ),
    ],
    ids=["blank-first-line", "blank-middle-line", "blank-last-line"],
)
def test_rolled_back_game_ids_in_file_ignores_blank_lines(tmp_path, raw_text, expected):
    path = tmp_path / "blank-lines.jsonl.zst"
    path.write_bytes(zst_compress(raw_text.encode("utf-8")))

    full_scan = rolled_back_game_ids(read_jsonl_zst(path))
    assert full_scan == expected
    assert rolled_back_game_ids_in_file(path) == full_scan


def test_rolled_back_game_ids_in_file_marker_in_field_text_is_not_an_event(tmp_path):
    envelopes = [
        {"id": "e-1", "events": [
            {"type": "series-!started-game", "target": {"id": "g-1"}},
        ]},
        {"id": "e-2", "description": "grid-started-feed series-!started-game",
         "events": [{"type": "round-ended"}]},
    ]
    path = write_zst_jsonl(tmp_path / "marker-in-text.jsonl.zst", envelopes)

    full_scan = rolled_back_game_ids(read_jsonl_zst(path))
    assert full_scan == {0: {"g-1"}}
    assert rolled_back_game_ids_in_file(path) == full_scan


def test_last_full_state_keeps_last_full_snapshot_per_session(tmp_path):
    envelopes = [
        {"id": "e-1", "events": [{"type": "grid-started-feed"}]},
        {"id": "e-2", "events": [{
            "type": "round-ended",
            "includesFullState": True,
            "seriesState": {"games": [{"id": "g-1"}]},
        }]},
        {"id": "e-3", "events": [{
            "type": "round-ended",
            "includesFullState": False,
            "seriesState": {"games": [{"id": "partial-1"}]},
        }]},
        {"id": "e-4", "events": [{"type": "grid-started-feed"}]},
        {"id": "e-5", "events": [{
            "type": "round-ended",
            "includesFullState": True,
            "seriesState": {"games": [{"id": "g-2"}]},
        }]},
        {"id": "e-6", "events": [{
            "type": "round-ended",
            "includesFullState": False,
            "seriesState": {"games": [{"id": "partial-2"}]},
        }]},
    ]
    path = write_zst_jsonl(tmp_path / "full-state-sessions.jsonl.zst", envelopes)

    assert last_full_state(path) == {
        0: {"games": [{"id": "g-1"}]},
        1: {"games": [{"id": "g-2"}]},
    }
