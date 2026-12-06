# SYNTHETIC FIXTURE — uses fake_data_root (invented teams, series and games).
from utilitylens.index import find_team, is_low_rate, series_for_team


def ids(teams):
    return [t["team_id"] for t in teams]


def test_find_team_by_exact_id(fake_data_root):
    assert ids(find_team("t-30", root=fake_data_root)) == ["t-30"]


def test_find_team_exact_name_beats_substring(fake_data_root):
    # "sky owls" also substring-matches nothing else, but title filter drops the lol team
    assert ids(find_team("  SKY   owls ", root=fake_data_root)) == ["t-10"]


def test_find_team_alias(fake_data_root):
    assert ids(find_team("rfx", root=fake_data_root)) == ["t-30"]


def test_find_team_exact_alias_beats_substring(fake_data_root):
    # "owl" is an alias of t-10 and also a substring of "Owlbear Esports"
    assert ids(find_team("owl", root=fake_data_root)) == ["t-10"]


def test_find_team_substring_is_ambiguous(fake_data_root):
    assert set(ids(find_team("ow", root=fake_data_root))) == {"t-10", "t-20"}


def test_find_team_empty_query(fake_data_root):
    assert find_team("   ", root=fake_data_root) == []


def test_series_for_team_skips_invalid_and_sorts_by_date(fake_data_root):
    # g-4 (900003) is session_valid=false; 900099 is missing from series.csv (kept, sorted first)
    assert series_for_team("t-10", root=fake_data_root) == ["900099", "900001", "900002", "900004"]


def test_series_for_team_include_invalid(fake_data_root):
    assert "900003" in series_for_team("t-10", root=fake_data_root, valid_only=False)


def test_series_for_team_since(fake_data_root):
    assert series_for_team("t-10", root=fake_data_root, since="2026-01-01") == ["900002", "900004"]


def test_series_for_team_events(fake_data_root):
    got = series_for_team("t-10", root=fake_data_root, events=["masters"])
    assert got == ["900002", "900004"]


def test_series_for_team_unknown_team(fake_data_root):
    assert series_for_team("t-999", root=fake_data_root) == []


def test_is_low_rate(fake_data_root):
    assert is_low_rate("900001", root=fake_data_root)
    assert not is_low_rate("900002", root=fake_data_root)
    assert not is_low_rate("does-not-exist", root=fake_data_root)
