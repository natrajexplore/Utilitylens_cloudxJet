# SYNTHETIC FIXTURE — the API on the invented cache from conftest.py.
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from utilitylens.api import create_app, validate_zones
from utilitylens.scout import Scout
from utilitylens.store import Store

Q = {"team": "t-1", "map": "FakeMap"}


@pytest.fixture
def client(fake_cache):
    scout = Scout(Store(fake_cache))
    with TestClient(create_app(scout), base_url="http://127.0.0.1",
                    client=("127.0.0.1", 50000)) as c:
        yield c
    scout.store.close()


def test_picker_routes(client):
    assert client.get("/api/teams").json()[0]["team_id"] == "t-1"
    assert client.get("/api/teams/t-1/maps").json()[0]["map"] == "FakeMap"
    assert len(client.get("/api/teams/t-1/series").json()) == 4
    assert client.get("/api/summary").json()["tables"]["rounds"] == 96 // 2


def test_rejects_non_loopback_client(fake_cache):
    scout = Scout(Store(fake_cache))
    try:
        with TestClient(create_app(scout), base_url="http://127.0.0.1",
                        client=("198.51.100.12", 50000)) as remote:
            assert remote.get("/health").status_code == 403
    finally:
        scout.store.close()


def test_screens(client):
    a = client.get("/api/atlas", params={**Q, "kinds": ["smoke", "wall"], "t_max": 20}).json()
    assert set(a["counts"]) == {"smoke", "wall"}
    assert client.get("/api/setups", params={**Q, "side": "attacker"}).json()["setups"]
    assert client.get("/api/operator", params=Q).json()["players"][0]["op_rounds"] == 48
    assert client.get("/api/drift", params={**Q, "side": "attacker", "last_n": 1}).json()["recent_rounds"] == 12
    assert client.get("/api/counters", params=Q).json()["cards"]
    assert client.get("/api/dossier", params={"team": "t-1"}).json()["pages"][0]["map"] == "FakeMap"


def test_silhouette_png_and_meta(client):
    r = client.get("/api/silhouette/FakeMap.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
    meta = client.get("/api/silhouette/FakeMap.json").json()
    assert meta["n_points"] > 0 and meta["bounds"]["max_x"] > meta["bounds"]["min_x"]


@pytest.mark.parametrize("params", [
    {"team": "../etc", "map": "FakeMap"},
    {"team": "t-1", "map": "x;DROP TABLE rounds"},
    {"team": "t-1", "map": "FakeMap", "side": "both"},
])
def test_bad_inputs_are_rejected(client, params):
    assert client.get("/api/setups", params=params).status_code == 422


def test_bad_query_ranges(client):
    assert client.get("/api/atlas", params={**Q, "rounds": "eco"}).status_code == 422
    assert client.get("/api/drift", params={**Q, "last_n": 0}).status_code == 422


def test_zones_round_trip_and_write_checks(client, fake_cache):
    zones = {"B Site": [[0, 0], [100, 0], [100, 100]]}
    r = client.put("/api/zones/FakeMap", json=zones)
    assert r.status_code == 200 and r.json() == {"map": "FakeMap", "zones": 1}
    assert client.get("/api/zones/FakeMap").json() == {"B Site": [[0.0, 0.0], [100.0, 0.0], [100.0, 100.0]]}
    saved = json.loads((fake_cache.parent / "zones.json").read_text(encoding="utf-8"))
    assert list(saved) == ["FakeMap"]
    assert client.put("/api/zones/FakeMap", json=zones,
                      headers={"origin": "https://evil.example.com"}).status_code == 403
    assert client.put("/api/zones/FakeMap", content=json.dumps(zones),
                      headers={"content-type": "text/plain"}).status_code == 415
    assert client.put("/api/zones/FakeMap", json={"x": [[0, 0]]}).status_code == 422
    assert client.put("/api/zones/FakeMap", json={}).json()["zones"] == 0
    assert client.get("/api/zones/FakeMap").json() == {}


def test_validate_zones():
    with pytest.raises(ValueError):
        validate_zones([])
    with pytest.raises(ValueError):
        validate_zones({"<script>": [[0, 0], [1, 0], [1, 1]]})
    with pytest.raises(ValueError):
        validate_zones({"A": [[0, 0], [1, 0], [True, 1]]})
    with pytest.raises(ValueError):
        validate_zones({"A": [[0, 0], [1, 0], [1e9, 1]]})


def test_missing_cache_is_503(tmp_path, monkeypatch):
    monkeypatch.setenv("UTILITYLENS_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "none"))
    with TestClient(create_app(Scout(Store(tmp_path / "missing.duckdb"))),
                    base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as c:
        r = c.get("/api/teams")
    assert r.status_code == 503 and "make ingest" in r.json()["detail"]


def test_api_and_web_csp(client):
    r = client.get("/api/teams")
    assert r.headers["content-security-policy"].startswith("default-src 'none'")
    assert r.headers["x-frame-options"] == "DENY"
