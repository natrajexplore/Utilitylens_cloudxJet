# SYNTHETIC FIXTURE — edge cases on the invented cache from conftest.py (Phase 5).
from __future__ import annotations

import duckdb
import pytest
from conftest import write_csv

from utilitylens import scout as scout_mod
from utilitylens.scout import Scout
from utilitylens.store import Store


def edit(cache, *sql):
    con = duckdb.connect(str(cache))
    for s in sql:
        con.execute(s)
    con.close()


def make(cache):
    return Scout(Store(cache))


def test_invalid_session_games_are_excluded_everywhere(fake_cache):
    edit(fake_cache, "UPDATE games SET session_valid = false WHERE series_id = '800001'")
    sc = make(fake_cache)
    try:
        assert sc.maps("t-1")[0]["rounds"] == 36
        assert sc.atlas("t-1", "FakeMap")["n_rounds"] == 36
        assert sc.operator("t-1", "FakeMap")["players"][0]["op_rounds"] == 36
    finally:
        sc.store.close()


def test_low_rate_series_are_flagged(fake_cache):
    edit(fake_cache, "UPDATE series SET low_rate = true WHERE series_id = '800002'",
         "UPDATE casts SET low_rate = true, weight = 0.5 WHERE series_id = '800002'")
    sc = make(fake_cache)
    try:
        a = sc.atlas("t-1", "FakeMap")
        assert a["n_low_rate_rounds"] == 12
        assert sum(p["low_rate"] for p in a["points"]) == 24
        assert sc.setups("t-1", "FakeMap", "attacker")["n_low_rate_rounds"] == 12
    finally:
        sc.store.close()


def test_missing_supplement_still_gives_rounds_kills_and_operator(fake_cache):
    edit(fake_cache, "DELETE FROM casts", "UPDATE series SET has_supplement = false")
    sc = make(fake_cache)
    try:
        a = sc.atlas("t-1", "FakeMap")
        assert a["n_rounds"] == 48 and a["points"] == []
        s = sc.setups("t-1", "FakeMap", "attacker")
        assert s["n_rounds"] == 48 and s["n_no_utility"] == 48
        assert s["setups"] == []  # empty bags never form a fake "setup"
        assert sc.operator("t-1", "FakeMap")["players"]
        assert all(not x["has_supplement"] for x in sc.series("t-1"))
        assert isinstance(sc.counters("t-1", "FakeMap", "attacker")["cards"], list)
    finally:
        sc.store.close()


def test_unknown_team_and_map_are_empty_not_errors(fake_cache):
    sc = make(fake_cache)
    try:
        assert sc.maps("nobody") == []
        assert sc.setups("nobody", "FakeMap")["setups"] == []
        d = sc.drift_json("nobody", "FakeMap")
        assert d["recent_rounds"] == 0 and d["split"] == "not enough series for a baseline"
        assert sc.dossier("nobody")["pages"] == []
        assert sc.atlas("t-1", "NoSuchMap")["n_rounds"] == 0
    finally:
        sc.store.close()


def test_one_series_has_no_baseline(fake_cache):
    edit(fake_cache, "DELETE FROM rounds WHERE series_id <> '800001'")
    sc = make(fake_cache)
    try:
        assert sc.drift_json("t-1", "FakeMap", "attacker")["recent_rounds"] == 0
    finally:
        sc.store.close()


def test_game_changers_team_is_flagged(fake_cache, tmp_path, monkeypatch):
    root = tmp_path / "fake-grid"
    write_csv(root / "meta" / "teams.csv", ["title", "team_id", "name", "events"], [
        ["val", "t-1", "Fake Owls GC", "Game Changers Fake Split"],
        ["val", "t-2", "Fake Foxes", "Fake Masters"]])
    monkeypatch.setenv("STL_DATA_DIR", str(root))
    scout_mod.team_names.cache_clear()
    sc = make(fake_cache)
    try:
        teams = {t["team_id"]: t for t in sc.teams()}
        assert teams["t-1"]["game_changers"] and teams["t-1"]["name"] == "Fake Owls GC"
        assert not teams["t-2"]["game_changers"]
    finally:
        sc.store.close()
        scout_mod.team_names.cache_clear()


@pytest.mark.parametrize("events,expected", [
    ("VCT Game Changers 2026; Fake", True), ("Champions", False), ("", False)])
def test_is_game_changers(events, expected):
    assert scout_mod.is_game_changers(events) is expected


def test_corrupt_zones_file_is_ignored(fake_cache):
    (fake_cache.parent / "zones.json").write_text("{not json", encoding="utf-8")
    assert scout_mod.load_zones() == {}
    (fake_cache.parent / "zones.json").write_text("[1, 2]", encoding="utf-8")
    assert scout_mod.load_zones() == {}
