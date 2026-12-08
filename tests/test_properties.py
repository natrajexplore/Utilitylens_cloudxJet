# SYNTHETIC FIXTURE — generated rounds use invented identifiers and values.
import random
from collections import Counter

import pytest

from utilitylens.drift import drift
from utilitylens.setups import Cast, build_round, fingerprint

KINDS = ("smoke", "flash", "recon", "molly")
ZONES = ("A-Main", "Mid", "B-Site", "unknown")


def generated_case(seed):
    rng = random.Random(seed)
    rounds = []
    series_of = {}
    kinds_by_round = {}
    series_ids = []

    for i in range(rng.randint(0, 40)):
        key = f"seed-{seed}-round-{i}"
        casts = [Cast(rng.choice(KINDS), rng.choice(ZONES), rng.uniform(-20, 44))
                 for _ in range(rng.randint(0, 4))]
        rounds.append(build_round(key, casts, won=rng.choice((True, False, None))))
        series_id = f"seed-{seed}-series-{i // 4}"
        series_of[key] = series_id
        kinds_by_round[key] = Counter(cast.kind for cast in casts)
        if series_id not in series_ids:
            series_ids.append(series_id)

    recent_series = {series_id for series_id in series_ids if rng.choice((True, False))}
    return rounds, series_of, kinds_by_round, recent_series


def assert_fingerprint_properties(rounds, fp):
    assert fp.n_rounds == len(rounds)
    assert sum(setup.n for setup in fp.setups) + fp.n_rare_rounds + fp.n_no_utility == len(rounds)
    assert all(setup.n >= 3 for setup in fp.setups)

    setup_keys = [key for setup in fp.setups for key in setup.round_keys]
    assert len(setup_keys) == len(set(setup_keys))
    assert not {r.round_key for r in rounds if not r.tokens}.intersection(setup_keys)

    for tell in fp.tells:
        assert tell.support >= 3
        assert 2 <= tell.hits <= tell.support
        assert tell.ci[0] - 1e-9 <= tell.p <= tell.ci[1] + 1e-9

    for setup in fp.setups:
        if setup.win_rate is not None:
            assert setup.win_ci is not None
            assert setup.win_ci[0] - 1e-9 <= setup.win_rate <= setup.win_ci[1] + 1e-9


def assert_drift_properties(rounds, fp, result):
    assert result.recent_n + result.baseline_n == len(rounds)
    setups_by_id = {setup.setup_id: setup for setup in fp.setups}
    assert {change.setup_id for change in result.setups} == set(setups_by_id)
    for change in result.setups:
        assert change.recent + change.baseline == setups_by_id[change.setup_id].n
        if change.label == "new":
            assert change.recent >= 3
    for token_change in result.tokens:
        if token_change.label == "new":
            assert token_change.recent >= 3


@pytest.mark.parametrize("seed", range(50))
def test_generated_rounds_preserve_fingerprint_and_drift_properties(seed):
    rounds, series_of, kinds_by_round, recent_series = generated_case(seed)
    fp = fingerprint(rounds)
    assert_fingerprint_properties(rounds, fp)
    assert fingerprint(rounds) == fp

    result = drift(rounds, series_of, recent_series, fp, kinds_by_round)
    assert_drift_properties(rounds, fp, result)


@pytest.mark.parametrize("n_rounds", [0, 1, 2])
def test_fingerprint_and_drift_with_fewer_than_three_rounds(n_rounds):
    rounds = [build_round(f"small-{i}", [Cast("smoke", "Mid", 5)])
              for i in range(n_rounds)]
    fp = fingerprint(rounds)
    assert_fingerprint_properties(rounds, fp)
    assert fp.setups == []
    assert fp.n_rare_rounds == n_rounds

    result = drift(rounds, {}, set(), fp, {})
    assert_drift_properties(rounds, fp, result)


def test_all_rounds_without_utility_are_counted_separately():
    rounds = [build_round(f"empty-{i}", [], won=bool(i % 2)) for i in range(5)]
    fp = fingerprint(rounds)

    assert_fingerprint_properties(rounds, fp)
    assert fp.setups == []
    assert fp.n_rare_rounds == 0
    assert fp.n_no_utility == len(rounds)
    result = drift(rounds, {r.round_key: f"series-{i // 3}" for i, r in enumerate(rounds)},
                   {"series-0"}, fp, {})
    assert_drift_properties(rounds, fp, result)


def test_three_identical_rounds_form_one_setup():
    rounds = [build_round(f"identical-{i}", [Cast("smoke", "Mid", 5)], won=True)
              for i in range(3)]
    fp = fingerprint(rounds)

    assert_fingerprint_properties(rounds, fp)
    assert len(fp.setups) == 1
    assert fp.setups[0].n == 3


def test_drift_with_no_recent_series_uses_all_rounds_as_baseline():
    rounds = [build_round(f"old-{i}", [Cast("smoke", "Mid", 5)]) for i in range(6)]
    series_of = {r.round_key: f"series-{i // 3}" for i, r in enumerate(rounds)}
    fp = fingerprint(rounds)

    result = drift(rounds, series_of, set(), fp, {})

    assert (result.recent_n, result.baseline_n) == (0, len(rounds))
    assert_drift_properties(rounds, fp, result)
    assert all(change.recent == 0 for change in result.setups)
    assert result.tokens == []


def test_drift_when_every_series_is_recent_has_empty_baseline():
    rounds = [build_round(f"recent-{i}", [Cast("smoke", "Mid", 5)]) for i in range(6)]
    series_of = {r.round_key: f"series-{i // 3}" for i, r in enumerate(rounds)}
    kinds_by_round = {r.round_key: Counter({"smoke": 1}) for r in rounds}
    fp = fingerprint(rounds)

    result = drift(rounds, series_of, {"series-0", "series-1"}, fp, kinds_by_round)

    assert (result.recent_n, result.baseline_n) == (len(rounds), 0)
    assert_drift_properties(rounds, fp, result)
    assert all(change.label == "new" for change in result.setups)
    assert all(change.label == "new" for change in result.tokens)