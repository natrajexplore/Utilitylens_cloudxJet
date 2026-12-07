# SYNTHETIC FIXTURE — invented rounds, zones and casts.
import pytest

from utilitylens.setups import (
    UNKNOWN_ZONE,
    Cast,
    build_round,
    cluster_rounds,
    fingerprint,
    jaccard_distance,
    point_in_polygon,
    pretty_token,
    token,
    zone_for,
)
from utilitylens.stats import fmt_clock, quantile, wilson_interval

SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]


# --- stats ----------------------------------------------------------------------------
def test_wilson_known_value():
    lo, hi = wilson_interval(7, 9)
    assert lo == pytest.approx(0.4526, abs=1e-3) and hi == pytest.approx(0.9368, abs=1e-3)


def test_wilson_edges():
    assert wilson_interval(0, 0) == (0.0, 1.0)
    lo, hi = wilson_interval(0, 5)
    assert lo == 0.0 and 0 < hi < 0.6
    with pytest.raises(ValueError):
        wilson_interval(4, 3)


def test_quantile_and_clock():
    assert quantile([1, 2, 3, 4], 0.5) == 2.5
    assert fmt_clock(75) == "1:15" and fmt_clock(-3) == "0:00"
    with pytest.raises(ValueError):
        quantile([], 0.5)


# --- zones and tokens -----------------------------------------------------------------
def test_point_in_polygon():
    assert point_in_polygon(5, 5, SQUARE)
    assert not point_in_polygon(15, 5, SQUARE)


def test_zone_for_prefers_coach_zone_then_grid():
    zones = {"Mid": SQUARE}
    assert zone_for(5, 5, zones) == "Mid"
    assert zone_for(2500, -10, zones, cell_cm=1000) == "cell2_-1"
    assert zone_for(None, 3) == UNKNOWN_ZONE
    assert zone_for(float("nan"), 3) == UNKNOWN_ZONE


def test_token_buckets_and_clamps():
    assert token(Cast("smoke", "Mid", 17.9)) == "smoke@Mid@10"  # 10 s buckets (A13)
    assert token(Cast("smoke", "Mid", 17.9), bucket_s=5.0) == "smoke@Mid@15"
    assert token(Cast("smoke", "Mid", -2.0)) == "smoke@Mid@0"
    assert pretty_token("smoke@B-Main@15") == "smoke B-Main 0:15"
    assert pretty_token("flash@A") == "flash A"


def test_build_round_early_tokens_respect_cutoff_and_unknown():
    r = build_round("g:1", [Cast("smoke", "Mid", 12), Cast("molly", "B", 30),
                            Cast("recon", UNKNOWN_ZONE, 5)])
    assert r.early_tokens == {"smoke@Mid"}
    assert r.cast_times == (5, 12, 30)


def test_jaccard():
    a, b = frozenset({"x", "y"}), frozenset({"y", "z"})
    assert jaccard_distance(a, b) == pytest.approx(1 - 1 / 3)
    assert jaccard_distance(frozenset(), frozenset()) == 0.0
    assert jaccard_distance(a, frozenset()) == 1.0


# --- clustering + fingerprint ---------------------------------------------------------
def b_split(i, won=True):
    return build_round(f"b{i}", [Cast("smoke", "Mid", 12), Cast("smoke", "B-Main", 22),
                                 Cast("molly", "B-Site", 31)], won=won, site="B")


def a_exec(i, won=False):
    return build_round(f"a{i}", [Cast("flash", "A-Main", 8), Cast("smoke", "A-Heaven", 26),
                                 Cast("molly", "A-Site", 34)], won=won, site="A")


def default_round(i):
    return build_round(f"d{i}", [Cast("recon", f"cell{i}_0", 40)], won=None)


def test_cluster_edge_cases():
    assert cluster_rounds([]) == []
    assert cluster_rounds([b_split(0)]) == [[0]]


def test_fingerprint_finds_two_setups_and_hides_rare():
    rounds = [b_split(i, won=i < 3) for i in range(4)] + [a_exec(i) for i in range(3)] + [default_round(1)]
    fp = fingerprint(rounds)
    assert fp.n_rounds == 8 and fp.n_rare_rounds == 1
    assert [s.n for s in fp.setups] == [4, 3]
    b = fp.setups[0]
    assert b.setup_id == "S1" and b.sites == {"B": 4} and b.name.startswith("B · ")
    assert b.wins == 3 and b.decided == 4 and b.win_rate == 0.75
    assert b.win_ci[0] < 0.75 < b.win_ci[1]
    assert b.timing_band_s[0] <= 22 <= b.timing_band_s[1]
    assert "smoke@Mid@10" in b.signature


def test_tells_point_to_the_right_setup():
    rounds = [b_split(i) for i in range(4)] + [a_exec(i) for i in range(3)]
    fp = fingerprint(rounds)
    by_token = {t.token: t for t in fp.tells}
    mid = by_token["smoke@Mid"]
    assert mid.setup_id == "S1" and mid.support == 4 and mid.p == 1.0
    assert mid.lift == pytest.approx(7 / 4)
    assert "before 0:20" in mid.describe() and "(n=4)" in mid.describe()
    # smoke@B-Main is at 0:22, after the cutoff → never a tell
    assert "smoke@B-Main" not in by_token


def test_tells_hidden_below_min_n():
    rounds = [b_split(i) for i in range(2)] + [a_exec(i) for i in range(2)]
    fp = fingerprint(rounds)
    assert fp.setups == [] and fp.tells == [] and fp.n_rare_rounds == 4


def test_undecided_rounds_have_no_win_rate():
    rounds = [build_round(f"x{i}", [Cast("smoke", "Mid", 5)]) for i in range(3)]
    s = fingerprint(rounds).setups[0]
    assert s.win_rate is None and s.win_ci is None and s.decided == 0


def test_fingerprint_is_deterministic():
    rounds = [b_split(i) for i in range(4)] + [a_exec(i) for i in range(3)]
    assert fingerprint(rounds) == fingerprint(list(rounds))
