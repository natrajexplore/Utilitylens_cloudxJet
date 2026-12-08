# SYNTHETIC FIXTURE — every value below is invented; no GRID data.
from __future__ import annotations

import json
from pathlib import Path

import pytest


def zst_compress(data: bytes) -> bytes:
    """Same choice as gridio: stdlib on Python 3.14+, else the zstandard package."""
    try:
        from compression import zstd
    except ImportError:
        import zstandard

        return zstandard.ZstdCompressor().compress(data)
    return zstd.compress(data)


def write_zst_jsonl(path: Path, rows: list[dict]) -> Path:
    data = "\n".join(json.dumps(r) for r in rows).encode("utf-8")
    path.write_bytes(zst_compress(data))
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


# --- a synthetic DuckDB cache for the analytics / API tests ---------------------------------
# Team t-1 ("attackers") plays FakeMap against t-2 in 4 invented series of 12 rounds.
# Two scripted setups alternate: even rounds smoke the west cell at 0:10 and plant west;
# odd rounds smoke the east cell at 0:25 and plant east. The last series adds a new wall
# at 0:05 in every round (for "what changed"). Player p-1 holds an Operator every round
# and gets Operator kills from one spot.

FAKE_SERIES = ["800001", "800002", "800003", "800004"]


def build_fake_cache(path: Path) -> Path:
    import duckdb

    from utilitylens import ingest

    con = duckdb.connect(str(path))
    ingest.ensure_schema(con)
    series, games, rounds, casts, kills, plants, loadouts, samples, log = ([] for _ in range(9))
    for si, sid in enumerate(FAKE_SERIES):
        gid = f"g-{si}"
        series.append((sid, "Fake Cup", "Groups", f"2030-0{si + 1}-01T12:00:00Z", True, False, None))
        games.append((gid, sid, "FakeMap", "9.0" if si < 3 else "9.1", "0", True, "t-1", "t-2", "t-1"))
        log.append((sid, None, 1.0, 12, 0, 0, 0, 0, ingest.SCHEMA_VERSION))
        for rn in range(1, 13):
            rid = f"r-{rn}"
            west = rn % 2 == 0
            rounds.append((sid, 0, gid, rid, rn, "FakeMap", "", "", "", "t-1" if west else "t-2",
                           "elim", "t-1", "attacker", "t-2", "defender", True))
            sx, t = (-5000.0, 10.0) if west else (5000.0, 25.0)
            def cast(i, kind, t, x, y, method="aim_ray", sid=sid, gid=gid, rid=rid, rn=rn):
                return (f"{gid}:{rid}:{i}", sid, gid, rid, rn, t, "", "p-2", "t-1", "FakeAgent",
                        "attacker", f"fake-{kind}", "ABILITY_1", "aim_ray", kind, 0.0, 0.0, 0.0,
                        0.0, 0.0, 0.0, 1.0, 0.0, 0.0, "ok", "interpolated", False, 1.0, x, y,
                        method, 0.8)
            casts.append(cast(0, "smoke", t, sx + 100, 200.0))
            casts.append(cast(1, "flash", t + 2, sx + 300, 100.0))
            if si == 3:
                casts.append(cast(2, "wall", 5.0, 0.0, 3000.0))
            plants.append((sid, gid, rid, rn, 40.0, "p-2", "t-1", sx + rn * 10, 0.0))
            loadouts.append((sid, gid, rid, rn, "p-1", "t-1", "operator"))
            loadouts.append((sid, gid, rid, rn, "p-2", "t-1", "vandal"))
            kills.append((sid, gid, rid, rn, 8.0 + rn % 3, "p-1", "t-1", f"p-9{rn % 5}", "t-2",
                          "operator", 1000.0 + rn * 5, 1000.0, 3000.0, 1200.0, rn % 3 == 0, False))
            for k in range(30):  # walkable area: two bars
                samples.append((sid, gid, rid, rn, "FakeMap", float(k), "p-1", "t-1",
                                -6000.0 + k * 400, 0.0 + (k % 5) * 100, True))
    for table, rows in [("series", series), ("games", games), ("rounds", rounds),
                        ("casts", casts), ("kills", kills), ("plants", plants),
                        ("loadouts", loadouts), ("pos_samples", samples), ("ingest_log", log)]:
        ingest._insert(con, table, rows)
    con.close()
    return path


@pytest.fixture
def fake_cache(tmp_path: Path, monkeypatch) -> Path:
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setenv("UTILITYLENS_CACHE_DIR", str(cache))
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "no-data-here"))
    return build_fake_cache(cache / "utilitylens.duckdb")
