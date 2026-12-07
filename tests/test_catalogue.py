# SYNTHETIC FIXTURE — catalogue rules only; ability ids in the fixtures are invented.
from __future__ import annotations

import pytest

from utilitylens.catalogue import (
    CATEGORIES,
    KINDS,
    CatalogueError,
    load_catalogue,
    missing_abilities,
)

SLOTS = {"ABILITY_1", "ABILITY_2", "GRENADE", "ULTIMATE", "PASSIVE"}


@pytest.fixture(scope="module")
def shipped():
    return load_catalogue()


def test_shipped_catalogue_is_filled(shipped):
    assert len(shipped) >= 100


def test_every_row_is_well_formed(shipped):
    for aid, a in shipped.items():
        assert a.character, aid
        assert a.slot in SLOTS, aid
        assert a.category in CATEGORIES and a.kind in KINDS, aid


def test_physics_present_where_the_method_needs_it(shipped):
    for aid, a in shipped.items():
        if a.category == "projectile":
            assert a.launch_speed, aid
        if a.category == "aim_ray":
            assert a.max_range, aid
        if a.category in {"map_targeted", "self", "other"}:
            assert a.launch_speed is None and a.max_range is None, aid


def test_only_damage_calibrated_rows_are_unflagged(shipped):
    # Phase 2.4 cleared `verify` only for damaging projectiles fitted to damage events
    # (A8): they use heading + a fitted distance. Everything else is still a guess.
    calibrated = {aid for aid, a in shipped.items() if not a.verify}
    assert len(calibrated) >= 5
    for aid in calibrated:
        a = shipped[aid]
        assert a.category == "aim_ray" and a.max_range, aid
        assert a.kind in {"molly", "trap"}, aid


def test_core_utility_is_filterable(shipped):
    kinds = {a.kind for a in shipped.values()}
    assert {"smoke", "flash", "molly", "recon", "wall"} <= kinds


def test_duplicate_keys_are_rejected(tmp_path):
    p = tmp_path / "dup.yaml"
    p.write_text("fake-a:\n  category: self\nfake-a:\n  category: other\n", encoding="utf-8")
    with pytest.raises(CatalogueError, match="duplicate key 'fake-a'"):
        load_catalogue(p)


def test_nested_duplicate_keys_are_rejected(tmp_path):
    p = tmp_path / "dup.yaml"
    p.write_text("fake-a:\n  category: self\n  category: other\n", encoding="utf-8")
    with pytest.raises(CatalogueError, match="duplicate key 'category'"):
        load_catalogue(p)


def test_missing_abilities():
    cat = {"fake-a": object()}
    assert missing_abilities(cat, ["fake-a", "fake-b", None, ""]) == {"fake-b"}  # type: ignore[arg-type]
