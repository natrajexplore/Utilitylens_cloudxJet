# SYNTHETIC FIXTURE — invented plants, kills, loadouts and round bags; no GRID data.
from __future__ import annotations

from collections import Counter

import pytest

from utilitylens.counters import change_cards, counter_cards, operator_cards, setup_cards
from utilitylens.drift import drift, label_setup, split_recent
from utilitylens.operator_profile import KillEvent, LoadoutEvent, Rate, find_holds, profile
from utilitylens.setups import Cast, build_round, fingerprint
from utilitylens.sites import Site, assign_site, compass, infer_sites

# --- sites ---------------------------------------------------------------------------------


def test_compass_labels():
    assert compass(1, 0) == "E" and compass(0, 1) == "N" and compass(-1, -1) == "SW"
    assert compass(0, 0) == "C"


def test_infer_sites_names_by_direction_and_zone():
    west = [(-5000 + i * 10, i * 5) for i in range(10)]
    east = [(5000 + i * 10, i * 5) for i in range(10)]
    stray = [(0, 9000)]
    sites = infer_sites(west + east + stray)
    assert sorted(s.name for s in sites) == ["E site", "W site"] and all(s.inferred for s in sites)
    zoned = infer_sites(west + east, zones={"B Site": [(4000, -500), (6000, -500), (6000, 500), (4000, 500)]})
    assert {s.name: s.inferred for s in zoned} == {"B Site": False, "W site": True}


def test_infer_sites_needs_points():
    assert infer_sites([(0, 0), (1, 1)]) == []


def test_assign_site_radius():
    sites = [Site("W site", -5000, 0, 10), Site("E site", 5000, 0, 10)]
    assert assign_site(-4800, 100, sites) == "W site"
    assert assign_site(0, 0, sites) is None and assign_site(None, 0, sites) is None


# --- operator ------------------------------------------------------------------------------


def kill(rk, killer="p-1", team="t-1", weapon="operator", xy=(0.0, 0.0), opening=False, t=10.0,
         victim="p-9", side="defender"):
    return KillEvent(rk, side, t, killer, victim, team, weapon, xy, (500.0, 0.0), opening)


def test_holds_cluster_killer_positions():
    ks = [kill(f"r{i}", xy=(i * 10.0, 0.0)) for i in range(5)] + [kill("far", xy=(9000.0, 0.0))]
    (h,) = find_holds(ks)
    assert h.n == 5 and h.median_t_s == 10.0 and h.sides == {"defender": 5} and len(h.lines) == 5
    assert find_holds(ks[:1]) == []


def test_profile_counts_op_rounds_openings_and_side_split():
    loadouts = [LoadoutEvent(f"r{i}", "defender" if i < 4 else "attacker", "p-1",
                             "operator" if i < 3 else "vandal") for i in range(6)]
    loadouts += [LoadoutEvent(f"r{i}", "defender", "p-2", "phantom") for i in range(6)]
    kills = [kill("r0", opening=True, t=5.0), kill("r1", t=12.0), kill("r1", t=7.0),
             kill("r4", killer="p-8", team="t-2", victim="p-1", weapon="vandal", opening=True)]
    (p,) = profile("t-1", kills, loadouts)  # p-2 never held an Operator
    assert (p.player_id, p.rounds, p.op_rounds) == ("p-1", 6, 3)
    assert p.by_side == {"defender": {"rounds": 4, "op_rounds": 3},
                         "attacker": {"rounds": 2, "op_rounds": 0}}
    assert (p.openings.k, p.openings.n) == (1, 2)  # won r0, lost r4
    assert (p.op_openings.k, p.op_openings.n) == (1, 1)
    assert p.op_kills == 3 and p.first_op_kill_median_s == 6.0  # r0: 5 s, r1: 7 s


def test_rate():
    assert Rate(0, 0).rate is None and Rate(0, 0).ci is None
    assert Rate(3, 4).as_dict()["rate"] == 0.75


# --- drift ---------------------------------------------------------------------------------


def bag(key, kind, zone, t=10.0, won=True):
    return build_round(key, [Cast(kind, zone, t)], won=won)


def test_label_setup():
    assert label_setup(3, 5, 0, 20) == "new"
    assert label_setup(0, 5, 6, 20) == "abandoned"
    assert label_setup(4, 5, 6, 20) == "more"
    assert label_setup(0, 1, 6, 20) == "stable"  # one recent round is not enough evidence
    assert label_setup(1, 10, 10, 20) == "less"


def test_split_recent_last_n_and_patch():
    order = ["s1", "s2", "s3", "s4"]
    assert split_recent(order, 2) == ({"s3", "s4"}, "last 2 series")
    patches = {"s1": "9.0", "s2": "9.0", "s3": "9.1", "s4": "9.1"}
    assert split_recent(order, 1, patches, by_patch=True) == ({"s3", "s4"}, "patch 9.1")


def test_drift_new_token_and_mix():
    old = [bag(f"o{i}", "smoke", "A") for i in range(6)]
    new = [bag(f"n{i}", "wall", "B") for i in range(3)]
    rounds = old + new
    series_of = {r.round_key: ("s1" if r.round_key.startswith("o") else "s2") for r in rounds}
    kinds = {r.round_key: Counter([next(iter(r.tokens)).split("@")[0]]) for r in rounds}
    fp = fingerprint(rounds)
    d = drift(rounds, series_of, {"s2"}, fp, kinds, "last 1 series")
    assert (d.recent_n, d.baseline_n) == (3, 6)
    assert {s.label for s in d.setups} == {"new", "abandoned"}
    new_tok = next(t for t in d.tokens if t.label == "new")
    assert new_tok.token == "wall@B" and "3 of the last 3 rounds" in new_tok.describe()
    assert any(t.label == "dropped" and t.token == "smoke@A" for t in d.tokens)
    assert d.mix == {"smoke": (0.0, 1.0), "wall": (1.0, 0.0)}


def test_drift_without_recent_rounds():
    rounds = [bag(f"o{i}", "smoke", "A") for i in range(4)]
    d = drift(rounds, {r.round_key: "s1" for r in rounds}, set(), fingerprint(rounds), {})
    assert d.recent_n == 0 and d.tokens == [] and change_cards(d) == []


# --- counter cards -------------------------------------------------------------------------


def test_cards_are_deterministic_and_carry_evidence():
    rounds = [bag(f"r{i}", "smoke", "Mid", t=20.0, won=i % 2 == 0) for i in range(6)]
    fp = fingerprint(rounds)
    (c,) = setup_cards(fp)
    assert "0:20" in c.body and "Have info utility out by 0:17" in c.body and c.n == 6
    assert counter_cards(fp) == counter_cards(fp)


def test_operator_card_needs_three_rounds():
    loadouts = [LoadoutEvent(f"r{i}", "defender", "p-1", "operator") for i in range(3)]
    kills = [kill(f"r{i}", xy=(0.0, i * 5.0)) for i in range(3)]
    (card,) = operator_cards(profile("t-1", kills, loadouts), {"p-1": "FakeName"})
    assert card.title == "Operator: FakeName" and "Main hold: 3 Operator kills" in card.body
    assert operator_cards(profile("t-1", kills[:1], loadouts[:2])) == []


@pytest.mark.parametrize("n_cards", [0, 3])
def test_counter_cards_limit(n_cards):
    rounds = [bag(f"r{i}", "smoke", "Mid") for i in range(6)]
    assert len(counter_cards(fingerprint(rounds), limit=n_cards)) <= n_cards


# --- display labels --------------------------------------------------------------------------

from utilitylens.labels import MAP_PLACED, ZoneLabeler, relabel_fingerprint


def test_zone_labels():
    sites = [Site("W site", -5000, 0, 10), Site("E site", 5000, 0, 10)]
    lab = ZoneLabeler(sites, cell_cm=1000)
    assert lab.zone("cell-5_0") == "W site"  # centre (-4500, 500)
    assert lab.zone("cell0_0") == "mid"
    assert lab.zone("cell0_6") == "N"
    assert lab.zone("unknown") == MAP_PLACED and lab.zone("B Main") == "B Main"
    assert lab.token("smoke@cell0_6@10") == "smoke@N@10"
    assert ZoneLabeler([], 1000).zone("cell1_1") == "cell1_1"  # no sites: keep the cell


def test_relabel_fingerprint_renames_setups_and_tells():
    rounds = [build_round(f"r{i}", [Cast("smoke", "cell0_6", 5.0), Cast("flash", "cell0_7", 6.0)])
              for i in range(5)]
    fp = fingerprint(rounds)
    named = relabel_fingerprint(fp, ZoneLabeler([Site("W site", -5000, 0, 5),
                                                 Site("E site", 5000, 0, 5)], 1000))
    assert "cell" not in named.setups[0].name and "N" in named.setups[0].name
    assert all("cell" not in t for t in named.setups[0].signature)


def test_setup_name_leads_with_a_telling_token():
    rounds = [build_round(f"r{i}", [Cast("other", "unknown", 1.0), Cast("smoke", "cell0_6", 5.0)])
              for i in range(4)]
    named = relabel_fingerprint(fingerprint(rounds), ZoneLabeler([Site("W site", -5000, 0, 5),
                                                                  Site("E site", 5000, 0, 5)], 1000))
    assert named.setups[0].name == "smoke N 0:00"
