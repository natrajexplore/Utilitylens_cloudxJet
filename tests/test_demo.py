# SYNTHETIC FIXTURE — the demo exporter on the invented cache from conftest.py.
from __future__ import annotations

import json

import pytest
from conftest import build_fake_cache

from utilitylens import demo
from utilitylens import scout as scout_mod
from utilitylens.config import cache_dir
from utilitylens.scout import Scout
from utilitylens.store import Store

TEAMS = {"t-1": {"name": "Fake Foxes", "events": "Fake Cup"},
         "t-2": {"name": "Cloud9 Fake", "events": "Fake Cup"}}
PLAYERS = {"p-1": "FakeAce", "p-2": "FakeSmokes", **{f"p-9{i}": f"FakeFoe{i}" for i in range(5)}}


def _use_fake_names(mp):
    mp.setattr(scout_mod, "team_names", lambda: TEAMS)
    mp.setattr(scout_mod, "player_names", lambda: PLAYERS)


@pytest.fixture
def scout(fake_cache, monkeypatch):
    """A fresh cache, for tests that run or break the exporter themselves."""
    _use_fake_names(monkeypatch)
    s = Scout(Store(fake_cache))
    yield s
    s.store.close()


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    """One finished export for the tests that only read it: (folder, scout)."""
    root = tmp_path_factory.mktemp("demo")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("UTILITYLENS_CACHE_DIR", str(root))
        mp.setenv("STL_DATA_DIR", str(root / "no-data-here"))
        _use_fake_names(mp)
        s = Scout(Store(build_fake_cache(root / "utilitylens.duckdb")))
        yield demo.export(s, ["t-1"])[0], s
        s.store.close()


@pytest.fixture
def out(shared):
    return shared[0]


def read(out, path):
    return json.loads((out / "data" / path).read_text(encoding="utf-8"))


def test_writes_every_file_the_web_app_asks_for(out):
    base = out / "data" / "fake-foxes" / "FakeMap"
    want = {f"atlas-{s}-{r}-{w}.json" for s in ("all", "attacker", "defender")
            for r in ("all", "pistol", "gun") for w in ("all", "won", "lost")}
    for s in ("attacker", "defender"):
        want |= {f"setups-{s}.json", f"counters-{s}.json", f"drift-{s}-patch.json"}
        want |= {f"drift-{s}-{n}.json" for n in (2, 3, 4, 5, 6)}
    assert {p.name for p in base.iterdir()} == want | {"operator.json"}
    assert read(out, "teams.json")[0]["team_id"] == "fake-foxes"
    assert {p.name for p in (out / "data" / "maps").iterdir()} == {
        "FakeMap.png", "FakeMap.json", "FakeMap-zones.json"}


def test_no_grid_id_in_any_file(shared):
    out, scout = shared
    ids = demo.grid_ids(scout.store)
    assert {"800001", "g-0", "r-1", "t-1", "p-1"} <= ids
    for p in out.rglob("*.json"):
        for s in demo.strings(json.loads(p.read_text(encoding="utf-8"))):
            assert s not in ids, p.name
            assert "800001" not in s and "g-0" not in s, p.name


def test_numbers_match_the_local_app(shared):
    out, scout = shared
    local = scout.setups("t-1", "FakeMap", "attacker")
    shown = read(out, "fake-foxes/FakeMap/setups-attacker.json")
    assert [(s["name"], s["n"], s["wins"]) for s in shown["setups"]] == \
           [(s["name"], s["n"], s["wins"]) for s in local["setups"]]
    a = scout.atlas("t-1", "FakeMap", "attacker", rounds="pistol")
    b = read(out, "fake-foxes/FakeMap/atlas-attacker-pistol-all.json")
    assert (b["n_rounds"], b["counts"], len(b["points"])) == \
           (a["n_rounds"], a["counts"], len(a["points"]))
    drift = scout.drift_json("t-1", "FakeMap", "attacker", 2)
    assert read(out, "fake-foxes/FakeMap/drift-attacker-2.json")["recent_rounds"] == drift["recent_rounds"]


def test_round_keys_still_join_setups_and_dossier_to_the_atlas(out):
    points = read(out, "fake-foxes/FakeMap/atlas-attacker-all-all.json")["points"]
    known = {p["round"] for p in points}
    setups = read(out, "fake-foxes/FakeMap/setups-attacker.json")["setups"]
    page = read(out, "fake-foxes/dossier.json")["pages"][0]
    for s in setups + page["sides"]["attacker"]["setups"]:
        assert s["round_keys"] and set(s["round_keys"]) <= known


def test_positions_are_rounded_and_casters_hidden_when_not_drawn(out):
    for p in read(out, "fake-foxes/FakeMap/atlas-all-all-all.json")["points"]:
        assert p["x"] % 50 == 0 and p["y"] % 50 == 0
        assert p["cast_x"] is None and "agent" not in p
    assert demo.position(1024.9) == 1000 and demo.position([[26, None]]) == [[50, None]]


def test_start_page_has_a_finding_and_the_last_cloud9_match(out):
    e = read(out, "start.json")[0]
    assert e["card"]["n"] >= 1 and e["card"]["evidence"]
    assert e["met"] == {"team": "Cloud9 Fake", "date": "2030-04-01"}


def test_a_field_nobody_reviewed_stops_the_export(scout, monkeypatch):
    real = Scout.operator
    monkeypatch.setattr(Scout, "operator",
                        lambda self, t, m: {**real(self, t, m), "new_field": 1})
    with pytest.raises(demo.DemoError, match="new_field"):
        demo.export(scout, ["t-1"])
    assert not (cache_dir() / "demo").exists()  # nothing half-finished is left to upload


def test_an_id_inside_text_stops_the_export(scout, monkeypatch):
    real = Scout.counters
    monkeypatch.setattr(Scout, "counters", lambda self, t, m, s=None: {
        **real(self, t, m, s),
        "cards": [{"kind": "setup", "title": "x", "body": "see 800002.", "evidence": "", "n": 3}]})
    with pytest.raises(demo.DemoError, match="GRID id"):
        demo.export(scout, ["t-1"])


def test_a_missing_name_stops_the_export(scout, monkeypatch):
    monkeypatch.setattr(scout_mod, "player_names", dict)
    with pytest.raises(demo.DemoError, match="no name"):
        demo.export(scout, ["t-1"])


def test_limits(scout, monkeypatch):
    for bad in ([], ["t-1", "t-1"], ["a", "b", "c", "d"]):
        with pytest.raises(demo.DemoError, match="different teams"):
            demo.export(scout, bad)
    with pytest.raises(demo.DemoError, match="maps per team"):
        demo.export(scout, ["t-1"], max_maps=4)
    with pytest.raises(demo.DemoError, match="make ingest"):
        demo.export(scout, ["t-404"])
    monkeypatch.setattr(demo, "MAX_FILE_BYTES", 10)
    with pytest.raises(demo.DemoError, match="limit"):
        demo.export(scout, ["t-1"])


def test_only_replaces_its_own_folder(scout):
    demo.export(scout, ["t-1"])
    out, _ = demo.export(scout, ["t-1"])  # a second run replaces the first
    (out / demo.MANIFEST).unlink()
    with pytest.raises(demo.DemoError, match="not written by"):
        demo.export(scout, ["t-1"])
    assert (out / "data" / "teams.json").is_file()


def test_web_build_is_copied_with_noindex_and_security_headers(scout, tmp_path):
    web = tmp_path / "dist-demo"
    web.mkdir()
    with pytest.raises(demo.DemoError, match="build:demo"):
        demo.export(scout, ["t-1"], web=web)
    (web / "index.html").write_text("<html><head></head></html>", encoding="utf-8")
    out, _ = demo.export(scout, ["t-1"], web=web)
    assert 'content="noindex, nofollow"' in (out / "index.html").read_text(encoding="utf-8")
    headers = (out / "_headers").read_text(encoding="utf-8")
    assert "X-Robots-Tag: noindex" in headers and "Content-Security-Policy: default-src 'self'" in headers
