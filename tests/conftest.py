# SYNTHETIC FIXTURE — every value below is invented; no GRID data.
from __future__ import annotations

import json
from pathlib import Path

import pytest


def write_zst_jsonl(path: Path, rows: list[dict]) -> Path:
    import zstandard

    data = "\n".join(json.dumps(r) for r in rows).encode("utf-8")
    path.write_bytes(zstandard.ZstdCompressor().compress(data))
    return path


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


@pytest.fixture
def fake_data_root(tmp_path: Path) -> Path:
    """Invented series/teams/games tables, built at test time (no CSV is ever committed)."""
    root = tmp_path / "fake-grid"
    write_csv(root / "val" / "series.csv", ["series_id", "event", "scheduled_start"], [
        ["900001", "VCT Americas 2099 Kickoff", "2025-02-01T18:00:00Z"],
        ["900002", "Fake Masters", "2026-03-10T12:00:00Z"],
        ["900003", "Game Changers Fake Split", "2026-05-05T09:00:00Z"],
        ["900004", "Fake Masters", "2026-06-01T12:00:00Z"],
    ])
    write_csv(root / "meta" / "teams.csv", ["team_id", "name", "other_names", "title"], [
        ["t-10", "Sky Owls", "OWL; Sky Owls GC", "val"],
        ["t-20", "Owlbear Esports", "", "val"],
        ["t-30", "River Foxes", "RFX", "val"],
        ["t-40", "Sky Owls", "", "lol"],
    ])
    write_csv(root / "meta" / "games.csv",
              ["series_id", "game_id", "team1_id", "team2_id", "session_valid", "title"], [
        ["900002", "g-1", "t-10", "t-30", "true", "val"],
        ["900001", "g-2", "t-30", "t-10", "true", "val"],
        ["900001", "g-3", "t-30", "t-10", "true", "val"],
        ["900003", "g-4", "t-10", "t-20", "false", "val"],
        ["900004", "g-5", "t-20", "t-10", "TRUE", "val"],
        ["900099", "g-6", "t-10", "t-30", "true", "val"],
    ])
    return root


@pytest.fixture
def fake_feed(tmp_path: Path) -> Path:
    """Two sessions; session 0 rolls back game g-1."""
    envs = [
        {"id": "e1", "sequenceNumber": 1, "occurredAt": "2099-01-01T00:00:00.000Z",
         "seriesId": "s-test", "events": [{"id": "x1", "type": "grid-started-feed"}]},
        {"id": "e2", "sequenceNumber": 2, "occurredAt": "2099-01-01T00:00:01.000Z",
         "seriesId": "s-test", "events": [
             {"id": "x2", "type": "series-started-game", "target": {"id": "g-1"}}]},
        {"id": "e3", "sequenceNumber": 3, "occurredAt": "2099-01-01T00:00:02.000Z",
         "seriesId": "s-test", "events": [
             {"id": "x3", "type": "series-!started-game", "target": {"id": "g-1"}}]},
        {"id": "e4", "sequenceNumber": 1, "occurredAt": "2099-01-01T01:00:00.000Z",
         "seriesId": "s-test", "events": [{"id": "x4", "type": "grid-started-feed"}]},
        {"id": "e5", "sequenceNumber": 2, "occurredAt": "2099-01-01T01:00:01.000Z",
         "seriesId": "s-test", "events": [
             {"id": "x5", "type": "team-won-round", "includesFullState": True,
              "seriesState": {"games": [{"id": "g-2"}]}}]},
    ]
    return write_zst_jsonl(tmp_path / "events_s-test_grid.jsonl.zst", envs)
