# SYNTHETIC FIXTURE — an invented data root (series, teams, games, rosters, one feed and
# one supplement) built in tmp at test time. No GRID data; nothing here is committed.
from __future__ import annotations

import duckdb
import pytest
from conftest import write_csv, write_zst_jsonl, zst_compress

from utilitylens import config, ingest

T0 = "2030-01-01T00:00:{:06.3f}Z"


def ts(s: float) -> str:
    return T0.format(s)


def env(i, t, *events):
    return {"id": f"e{i}", "sequenceNumber": i, "occurredAt": ts(t), "events": list(events)}


def players_state(game="g-1"):
    return {"games": [{"id": game, "teams": [
        {"id": "t-10", "players": [{"id": "p-1", "alive": True, "position": {"x": 10, "y": 20},
                                     "inventory": {"items": [{"name": "Fakepistol"},
                                                             {"name": "Operator"}]}}]},
        {"id": "t-30", "players": [{"id": "p-6", "alive": True, "position": {"x": 30, "y": 40}}]},
    ]}]}


FEED = [
    env(1, 0, {"type": "grid-started-feed"}),
    env(2, 1, {"type": "game-started-round",
               "actor": {"type": "game", "id": "g-1", "state": {"map": {"name": "FakeMap"}}},
               "target": {"type": "round", "id": "r-1", "state": {"sequenceNumber": 1, "teams": [
                   {"id": "t-10", "side": "attacker"}, {"id": "t-30", "side": "defender"}]}}}),
    env(3, 31, {"type": "round-ended-freezetime", "actor": {"type": "round", "id": "r-1"},
                "target": {"type": "freezetime", "id": "fz"}, "seriesState": players_state()}),
    env(4, 40, {"type": "player-killed-player",
                "actor": {"type": "player", "id": "p-1", "state": {
                    "teamId": "t-10", "game": {"id": "p-1", "position": {"x": 1, "y": 2}}},
                    "stateDelta": {"round": {"id": "p-1", "firstKill": True,
                                             "weaponKills": {"fakegun": 1}}}},
                "target": {"type": "player", "id": "p-6", "state": {
                    "teamId": "t-30", "game": {"id": "p-6", "position": {"x": 3, "y": 4}}}},
                "seriesState": players_state()}),
    env(41, 59, {"type": "player-completed-plantBomb",
                 "actor": {"type": "player", "id": "p-1", "state": {
                     "teamId": "t-10", "game": {"position": {"x": 5, "y": 6}}}},
                 "target": {"type": "objective", "id": "fake-obj"}}),
    env(5, 80, {"type": "team-won-round",
                "actor": {"type": "team", "id": "t-10",
                          "state": {"side": "attacker", "round": {"winType": "fake_win"}}},
                "target": {"type": "round", "id": "r-1"}}),
    env(6, 85, {"type": "game-ended-round", "actor": {"type": "game", "id": "g-1"},
                "target": {"type": "round", "id": "r-1"}}),
]


def frame(offset):
    return {"offset_ms": offset, "position": {"x": 0.0, "y": 0.0, "z": 0.0},
            "view": {"x": 1.0, "y": 0.0, "z": 0.0}, "velocity": {"x": 0, "y": 0, "z": 0}}


def cast(i, ability, t=35.0, in_grid=True):
    return {"series_id": "900002", "game_id": "g-1", "grid_event_id": f"ev-{i}" if in_grid else None,
            "in_grid": in_grid, "occurred_at": ts(t), "player_id": "p-1", "ability": ability,
            "slot": "ABILITY_1", "charges_consumed": 1, "frame_before": frame(-100),
            "frame_after": frame(100), "interpolated": {"weight": 0.5, **frame(0)},
            "quality": "ok"}


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "fake-grid"
    write_csv(r / "val" / "series.csv", ["series_id", "event", "stage", "scheduled_start"], [
        ["900002", "Fake Masters", "Groups", "2026-03-10T12:00:00Z"],
        ["900003", "Fake Masters", "Groups", "2026-03-11T12:00:00Z"],
        ["900004", "Fake Masters", "Groups", "2026-03-12T12:00:00Z"],
    ])
    write_csv(r / "meta" / "teams.csv", ["team_id", "name", "other_names", "title"], [
        ["t-10", "Sky Owls", "", "val"], ["t-30", "River Foxes", "", "val"],
        ["t-31", "River Foxes Academy", "", "val"]])
    write_csv(r / "meta" / "games.csv",
              ["series_id", "game_id", "map", "patch", "session", "session_valid", "team1_id",
               "team2_id", "winner_team_id", "title"], [
        ["900002", "g-1", "FakeMap", "9.99", "0", "True", "t-10", "t-30", "t-10", "val"],
        ["900003", "g-2", "FakeMap", "9.99", "0", "True", "t-10", "t-30", "", "val"],
        ["900004", "g-3", "FakeMap", "9.99", "0", "False", "t-30", "t-10", "", "val"],
    ])
    write_csv(r / "meta" / "rosters.csv",
              ["title", "game_id", "team_id", "player_id", "character_name"],
              [["val", "g-1", "t-10", "p-1", "FakeAgent"]])
    (r / "val-ability-supplements").mkdir(parents=True)
    write_zst_jsonl(r / "val" / "events_900002_grid.jsonl.zst", FEED)
    write_zst_jsonl(r / "val-ability-supplements" / "900002.jsonl.zst",
                    [cast(1, "snake-bite"), cast(2, "fake-unknown"), cast(3, "x", in_grid=False)])
    (r / "val" / "events_900003_grid.jsonl.zst").write_bytes(b"not zstd at all")  # corrupt
    monkeypatch.setenv("STL_DATA_DIR", str(r))
    monkeypatch.setenv("UTILITYLENS_CACHE_DIR", str(tmp_path / "cache"))
    return r


def counts(con):
    return {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("series", "games", "rounds", "kills", "casts", "pos_samples", "plants",
                      "loadouts", "ingest_log")}


def run(ids, force=False):
    con = ingest.connect()
    try:
        return ingest.run(con, ids, ingest.load_context(), force=force), counts(con), con
    except Exception:
        con.close()
        raise


# --- end to end -----------------------------------------------------------------------------

def test_ingest_one_series_writes_every_table(root, tmp_path):
    (res,), c, con = run(["900002"])
    try:
        assert res.status == "ingested" and res.counts["rounds"] == 1
        assert c == {"series": 1, "games": 1, "rounds": 1, "kills": 1, "casts": 2,
                     "pos_samples": 4, "plants": 1, "loadouts": 1, "ingest_log": 1}
        assert con.execute("SELECT t_round_s, team_id, x, y FROM plants").fetchone() == (
            28.0, "t-10", 5.0, 6.0)
        assert dict(con.execute("SELECT player_id, primary_weapon FROM loadouts").fetchall()) == {
            "p-1": "operator"}  # p-6 lists no inventory: no row
        rnd = con.execute("SELECT round_no, map, winner_team_id, win_type, team_a_id, team_a_side,"
                          " team_b_side, complete FROM rounds").fetchone()
        assert rnd == (1, "FakeMap", "t-10", "fake_win", "t-10", "attacker", "defender", True)
        kill = con.execute("SELECT t_round_s, weapon, is_opening, killer_x, victim_y FROM kills").fetchone()
        assert kill == (9.0, "fakegun", True, 1.0, 4.0)
        casts = dict(con.execute("SELECT ability, land_method FROM casts").fetchall())
        assert casts == {"snake-bite": "aim_ray", "fake-unknown": "caster_position"}
        agent, side, t = con.execute(
            "SELECT agent, side, t_round_s FROM casts WHERE ability = 'snake-bite'").fetchone()
        assert (agent, side, t) == ("FakeAgent", "attacker", 4.0)
        s = con.execute("SELECT has_supplement, low_rate, stage FROM series").fetchone()
        assert s == (True, False, "Groups")
        assert con.execute("SELECT session_valid FROM games").fetchone() == (True,)
        assert {r[0] for r in con.execute("SELECT DISTINCT map FROM pos_samples").fetchall()} == {"FakeMap"}
    finally:
        con.close()
    assert (tmp_path / "cache" / "utilitylens.duckdb").is_file()


def test_incremental_skip_and_force_without_duplicates(root):
    run(["900002"])[2].close()
    (res,), c, con = run(["900002"])
    con.close()
    assert res.status == "skipped" and c["rounds"] == 1
    (res,), c, con = run(["900002"], force=True)
    con.close()
    assert res.status == "ingested" and c["rounds"] == 1 and c["casts"] == 2
    assert c["ingest_log"] == 2  # the log keeps history


def test_older_schema_is_reingested_without_force(root):
    run(["900002"])[2].close()
    con = ingest.connect()
    con.execute("UPDATE ingest_log SET schema_version = ?", [ingest.SCHEMA_VERSION - 1])
    con.close()
    (res,), c, con = run(["900002"])
    con.close()
    assert res.status == "ingested" and c["rounds"] == 1 and c["plants"] == 1


def test_bad_series_fails_alone_and_leaves_nothing_behind(root):
    results, c, con = run(["900003", "900002", "900004"])
    con.close()
    status = {r.series_id: r.status for r in results}
    assert status == {"900003": "failed", "900002": "ingested", "900004": "missing"}
    failed = next(r for r in results if r.series_id == "900003")
    assert failed.error and len(failed.error) <= 200
    assert c["series"] == 1 and c["games"] == 1  # nothing from 900003 was kept


def test_invalid_series_id_is_rejected(root):
    con = ingest.connect()
    try:
        with pytest.raises(ValueError):
            ingest.ingest_series(con, "../escape", ingest.load_context())
    finally:
        con.close()


def test_connect_rejects_repo_path_outside_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "fake-grid"))
    outside_cache = config.REPO_ROOT / "docs" / "not-a-real-cache.duckdb"
    monkeypatch.setattr(duckdb, "connect", lambda *_: pytest.fail("rejected paths must not be opened"))
    with pytest.raises(ValueError, match="inside the repo"):
        ingest.connect(outside_cache)


def test_connect_rejects_grid_data_path(monkeypatch, tmp_path):
    grid_dir = tmp_path / "fake-grid"
    monkeypatch.setenv("STL_DATA_DIR", str(grid_dir))
    monkeypatch.setattr(duckdb, "connect", lambda *_: pytest.fail("rejected paths must not be opened"))
    with pytest.raises(ValueError, match="GRID data"):
        ingest.connect(grid_dir / "derived.duckdb")
    assert not (grid_dir / "derived.duckdb").exists()


def test_connect_allows_external_temporary_path(tmp_path, monkeypatch):
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "fake-grid"))
    path = tmp_path / "temporary.duckdb"
    con = ingest.connect(path)
    try:
        assert path.is_file()
    finally:
        con.close()


def test_connect_allows_cache_path_under_repo_root(tmp_path, monkeypatch):
    project = tmp_path / "project"
    cache = project / ".cache"
    cache.mkdir(parents=True)
    monkeypatch.setattr(ingest, "REPO_ROOT", project)
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "fake-grid"))
    path = cache / "temporary.duckdb"
    con = ingest.connect(path)
    try:
        assert path.is_file()
    finally:
        con.close()


def test_ingest_preserves_feed_format_error_message(root):
    feed_path = root / "val" / "events_900002_grid.jsonl.zst"
    feed_path.write_bytes(zst_compress(b'{"synthetic":'))
    con = ingest.connect()
    try:
        result = ingest.ingest_series(con, "900002", ingest.load_context(), force=True)
    finally:
        con.close()
    assert result.error and result.error.startswith("FeedFormatError:")
    assert "invalid JSON at column" in result.error
    assert "synthetic" not in result.error


def test_ingest_redacts_non_feed_exception_message(root, monkeypatch):
    def fail_with_event_text(*args, **kwargs):
        raise RuntimeError("synthetic event payload must not be printed")

    monkeypatch.setattr(ingest, "parse_feed", fail_with_event_text)
    con = ingest.connect()
    try:
        result = ingest.ingest_series(con, "900002", ingest.load_context(), force=True)
    finally:
        con.close()
    assert result.error == "RuntimeError"
    assert "synthetic event payload" not in ingest.summarize([result], 0)


# --- CLI ------------------------------------------------------------------------------------

def test_main_by_team_skips_invalid_sessions(root, capsys):
    # 900004's only game has session_valid=False, so it is not selected (AGENTS.md §2)
    assert ingest.main(["--team", "Sky Owls", "--since", "2026-03-11", "--quiet"]) == 1  # 900003 corrupt
    out = capsys.readouterr()
    assert "team Sky Owls (t-10): 1 series" in out.err
    assert "0 ingested, 0 skipped (already cached), 1 failed" in out.out and "cache:" in out.out


def test_main_ambiguous_team_lists_ids(root):
    with pytest.raises(SystemExit, match="2 teams match 'river'") as exc:
        ingest.main(["--team", "river"])
    assert "t-30" in str(exc.value) and "t-31" in str(exc.value)


def test_main_unknown_team(root):
    with pytest.raises(SystemExit, match="no team matches"):
        ingest.main(["--team", "nobody"])


def test_main_series_dedupes(root, capsys):
    assert ingest.main(["--series", "900002", "900002", "--quiet"]) == 0
    assert "series: 1 ingested" in capsys.readouterr().out


# --- helpers --------------------------------------------------------------------------------

def test_schema_is_idempotent(tmp_path):
    con = duckdb.connect(str(tmp_path / "x.duckdb"))
    ingest.ensure_schema(con)
    ingest.ensure_schema(con)
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    assert set(ingest.TABLES) <= tables
    con.close()


def test_insert_types_nulls_and_width(tmp_path):
    con = duckdb.connect(str(tmp_path / "x.duckdb"))
    ingest.ensure_schema(con)
    rows = [("g-1", "s", None, None, "0", True, "t-1", "t-2", None),
            ("g-2", "s", None, None, "1", None, "t-1", "t-2", None)]  # all-NULL columns too
    ingest._insert(con, "games", rows)
    assert con.execute("SELECT count(*), count(map), count(session_valid) FROM games").fetchall() == [(2, 0, 1)]
    assert con.execute("SELECT typeof(session_valid), typeof(map) FROM games LIMIT 1").fetchall() == [
        ("BOOLEAN", "VARCHAR")]
    ingest._insert(con, "pos_samples", [("s", "g", "r", 1, "M", 2.5, "p", "t", 1, 2, True)])
    assert con.execute("SELECT typeof(x), x, t_round_s FROM pos_samples").fetchall() == [("DOUBLE", 1.0, 2.5)]
    with pytest.raises(ValueError, match="row width"):
        ingest._insert(con, "games", [("too", "short")])
    con.close()


def test_bool_parsing():
    assert ingest._bool("True") and ingest._bool("1")
    assert ingest._bool("False") is False and ingest._bool("no") is False
    assert ingest._bool("") is None and ingest._bool(None) is None


def test_summarize():
    r = [ingest.SeriesResult("a", "ingested", 2.0), ingest.SeriesResult("b", "skipped"),
         ingest.SeriesResult("c", "failed", error="Boom: x")]
    r[0].counts.update(rounds=3, kills=4, casts=5, pos_samples=6)
    text = ingest.summarize(r, 3.0)
    assert "1 ingested, 1 skipped" in text and "3 rounds, 4 kills, 5 casts, 6 position" in text
    assert "2.0s per ingested series" in text and "failed: c: Boom: x" in text


def test_main_cached_refreshes_what_is_cached(root, capsys):
    assert ingest.main(["--cached", "--quiet"]) == 0  # no cache yet: nothing to do
    assert "nothing to ingest" in capsys.readouterr().err
    assert ingest.main(["--series", "900002", "--quiet"]) == 0
    assert ingest.main(["--cached", "--quiet"]) == 0
    assert "0 ingested, 1 skipped" in capsys.readouterr().out
