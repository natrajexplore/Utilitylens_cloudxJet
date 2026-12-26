# SYNTHETIC FIXTURE — runs the scouting service on the invented cache from conftest.py.
from __future__ import annotations

import pytest

from utilitylens.scout import Scout, halo_cm
from utilitylens.stats import fmt_broadcast_clock
from utilitylens.store import CacheMissing, Store


@pytest.fixture
def scout(fake_cache):
    s = Scout(Store(fake_cache))
    yield s
    s.store.close()


def test_missing_cache_has_a_helpful_error(tmp_path):
    with pytest.raises(CacheMissing, match="make ingest"):
        Store(tmp_path / "nope.duckdb").teams()


def test_picker(scout):
    teams = {t["team_id"]: t for t in scout.teams()}
    assert teams["t-1"]["series"] == 4 and teams["t-1"]["rounds"] == 48
    assert teams["t-1"]["name"] == "t-1"  # no data clone → id as name
    assert scout.maps("t-1") == [{"map": "FakeMap", "games": 4, "rounds": 48}]
    assert [s["series_id"] for s in scout.series("t-1")][-1] == "800004"


def test_sites_are_inferred_from_plants(scout):
    names = sorted(s.name for s in scout.sites("FakeMap"))
    assert names == ["E site", "W site"]


def test_atlas_filters(scout):
    a = scout.atlas("t-1", "FakeMap")
    assert a["n_rounds"] == 48 and a["counts"] == {"smoke": 48, "flash": 48, "wall": 12}
    assert all(p["estimated"] for p in a["points"]) and "estimates" in a["note"]
    early = scout.atlas("t-1", "FakeMap", kinds=["smoke"], t_max=15)
    assert early["counts"] == {"smoke": 24}
    assert scout.atlas("t-1", "FakeMap", side="defender")["n_rounds"] == 0
    assert scout.atlas("t-1", "FakeMap", rounds="pistol")["n_rounds"] == 4  # round 1 of each game
    assert scout.atlas("t-1", "FakeMap", result="won")["n_rounds"] == 24


def test_setups_find_both_scripted_executes(scout):
    s = scout.setups("t-1", "FakeMap", "attacker")
    assert s["n_rounds"] == 48
    sizes = sorted(x["n"] for x in s["setups"])
    assert sum(sizes) >= 36 and len(s["setups"]) >= 2
    west = next(x for x in s["setups"] if "W site" in x["sites"])
    assert west["win_rate"] == 1.0 and west["timing"][0] == "0:10"
    assert any("W site" in t["setup"] or "E site" in t["setup"] for t in s["tells"])


def test_setups_list_the_rounds_to_check_on_video(scout):
    s = scout.setups("t-1", "FakeMap", "attacker")
    for x in s["setups"]:
        assert len(x["rounds"]) == x["n"]
        assert [r["date"] for r in x["rounds"]] == sorted((r["date"] for r in x["rounds"]), reverse=True)
    west = next(x for x in s["setups"] if "W site" in x["sites"])
    first = west["rounds"][0]
    assert first["opponent"] == "t-2" and first["event"] == "Fake Cup"
    assert first["won"] is True and first["site"] == "W site" and first["round_no"] % 2 == 0
    assert {"clock": "1:30", "kind": "smoke", "zone": "W site"} in first["utility"]  # cast at 0:10
    same_match = [r["round_no"] for r in west["rounds"] if r["game"] == first["game"]]
    assert same_match == sorted(same_match)
    # the dossier stays a one-page summary
    assert "rounds" not in scout.dossier("t-1")["pages"][0]["sides"]["attacker"]["setups"][0]


def test_broadcast_clock_counts_down():
    assert [fmt_broadcast_clock(t) for t in (-3, 0, 10, 45)] == ["buy", "1:40", "1:30", "0:55"]


def test_operator_profile(scout):
    (p,) = scout.operator("t-1", "FakeMap")["players"]
    assert p["player_id"] == "p-1" and p["op_rounds"] == 48 and p["op_kills"] == 48
    assert p["openings"]["n"] == 16 and p["openings"]["k"] == 16
    assert p["holds"] and p["holds"][0]["n"] >= 40 and p["holds"][0]["lines"]


def test_drift_flags_the_new_wall(scout):
    d = scout.drift_json("t-1", "FakeMap", "attacker", last_n=1)
    assert d["recent_rounds"] == 12 and d["baseline_rounds"] == 36
    assert any(t["label"] == "new" and t["token"].startswith("wall@") for t in d["tokens"])
    assert d["mix"]["wall"] == {"recent": 1.0, "baseline": 0.0}
    by_patch = scout.drift_json("t-1", "FakeMap", "attacker", by_patch=True)
    assert by_patch["split"] == "patch 9.1" and by_patch["recent_rounds"] == 12


def test_counters_and_dossier(scout):
    cards = scout.counters("t-1", "FakeMap", "attacker")["cards"]
    kinds = {c["kind"] for c in cards}
    assert {"change", "setup", "operator"} <= kinds
    assert all(c["evidence"] and c["n"] >= 1 for c in cards)
    dossier = scout.dossier("t-1")
    (page,) = dossier["pages"]
    assert page["map"] == "FakeMap" and page["sides"]["attacker"]["setups"]
    assert page["sides"]["defender"]["setups"] == []  # t-1 never defends here


def test_halo_grows_with_uncertainty():
    assert halo_cm(1.0) < halo_cm(0.5) < halo_cm(0.0) == halo_cm(None)


def test_cues_are_counted_per_display_zone_not_per_cell(fake_cache):
    """Two cells with the same display name must be one cue with the combined counts."""
    import duckdb

    con = duckdb.connect(str(fake_cache))
    # wall at 0:05: one north cell in the old series, a different north cell in the last one
    con.execute("UPDATE casts SET kind = 'wall', t_round_s = 5, land_x = 0, land_y = 6100 "
                "WHERE kind = 'flash' AND series_id <> '800004'")
    con.execute("UPDATE casts SET land_x = 0, land_y = 9100 WHERE kind = 'wall' AND series_id = '800004'")
    con.close()
    s = Scout(Store(fake_cache))
    try:
        d = s.drift_json("t-1", "FakeMap", "attacker", last_n=1)
        assert not any(t["token"] == "wall@N" for t in d["tokens"])  # used in every old round too
        assert len({t["token"] for t in d["tokens"]}) == len(d["tokens"])
    finally:
        s.store.close()
