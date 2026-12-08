# SYNTHETIC FIXTURE — security behaviour only; fake secrets are assembled at runtime.
import importlib.util
import json
from pathlib import Path

import pytest
from conftest import write_zst_jsonl, zst_compress
from fastapi.testclient import TestClient

from utilitylens import config
from utilitylens.api import app, is_loopback, serve
from utilitylens.catalogue import CatalogueError, load_catalogue, parse_catalogue
from utilitylens.gridio import FeedFormatError, read_jsonl_zst

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


guard = load("guard_no_data")
bash_guard = load("claude_bash_guard")
write_guard = load("claude_write_guard")


# --- config: path traversal and data/cache placement ----------------------------------
@pytest.mark.parametrize("sid", ["../../etc/passwd", "..", "a/b", "a\\b", "", "x" * 65, "1;rm", " 1"])
def test_series_id_rejects_traversal(sid):
    with pytest.raises(ValueError):
        config.val_feed_path(sid)


def test_series_id_accepts_normal():
    assert config.validate_series_id("2843069") == "2843069"


def test_data_dir_inside_repo_refused(monkeypatch):
    monkeypatch.setenv("STL_DATA_DIR", str(config.REPO_ROOT / "somedata"))
    with pytest.raises(RuntimeError):
        config.data_dir()


def test_data_dir_inside_repo_refused_case_insensitive_on_windows(monkeypatch):
    import os

    if os.name != "nt":
        pytest.skip("case-insensitive paths are a Windows concern")
    monkeypatch.setenv("STL_DATA_DIR", str(config.REPO_ROOT).upper() + "\\x")
    with pytest.raises(RuntimeError):
        config.data_dir()


def test_cache_dir_must_be_gitignored_location(monkeypatch, tmp_path):
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "grid"))
    monkeypatch.setenv("UTILITYLENS_CACHE_DIR", "src/oops")
    with pytest.raises(RuntimeError):
        config.cache_dir(create=False)
    monkeypatch.setenv("UTILITYLENS_CACHE_DIR", ".cache/sub")
    assert config.cache_dir(create=False).name == "sub"
    monkeypatch.setenv("UTILITYLENS_CACHE_DIR", str(tmp_path / "grid" / "cache"))
    with pytest.raises(RuntimeError):
        config.cache_dir(create=False)


# --- API ------------------------------------------------------------------------------
client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def test_health_has_disclaimer_and_security_headers():
    r = client.get("/health")
    assert r.status_code == 200 and "Riot Games" in r.json()["disclaimer"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]


def test_app_rejects_non_loopback_client():
    remote = TestClient(app, base_url="http://127.0.0.1", client=("203.0.113.8", 50000))
    assert remote.get("/health").status_code == 403


def test_dns_rebinding_host_rejected():
    r = client.get("/health", headers={"host": "evil.example.com"})
    assert r.status_code == 400


def test_cors_only_local_web():
    ok = client.get("/health", headers={"origin": "http://localhost:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.get("/health", headers={"origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in bad.headers


def test_write_methods_not_allowed():
    assert client.post("/health").status_code == 405


@pytest.mark.parametrize("host,ok", [("127.0.0.1", True), ("::1", True), ("[::1]", True),
                                     ("localhost", True), ("0.0.0.0", False),
                                     ("192.168.1.5", False), ("example.com", False)])
def test_is_loopback(host, ok):
    assert is_loopback(host) is ok


def test_serve_refuses_public_bind():
    with pytest.raises(SystemExit):
        serve(host="0.0.0.0")


# --- feed reader robustness -----------------------------------------------------------
def test_bad_json_reports_line_without_content(tmp_path):
    p = tmp_path / "bad.jsonl.zst"
    p.write_bytes(zst_compress(b'{"a": 1}\n{"secret-ish": \n'))
    with pytest.raises(FeedFormatError) as e:
        list(read_jsonl_zst(p))
    assert e.value.line_no == 2 and "secret-ish" not in str(e.value)
    assert list(read_jsonl_zst(p, skip_bad=True)) == [{"a": 1}]


def test_non_object_and_oversized_lines(tmp_path):
    p = write_zst_jsonl(tmp_path / "x.jsonl.zst", [{"ok": 1}])
    big = tmp_path / "big.jsonl.zst"
    big.write_bytes(zst_compress(b"[1,2]\n" + b'{"k": "' + b"x" * 200 + b'"}\n'))
    with pytest.raises(FeedFormatError):
        list(read_jsonl_zst(big))
    with pytest.raises(FeedFormatError):
        list(read_jsonl_zst(big, max_line_chars=100, skip_bad=False))
    assert list(read_jsonl_zst(big, max_line_chars=100, skip_bad=True)) == []
    assert list(read_jsonl_zst(p)) == [{"ok": 1}]


# --- ability catalogue ----------------------------------------------------------------
def test_shipped_catalogue_loads():
    assert isinstance(load_catalogue(), dict)


def test_catalogue_validation():
    ok = parse_catalogue({"fake-molly": {"category": "projectile", "kind": "molly",
                                         "launch_speed": 1500, "max_range": 3000}})
    assert ok["fake-molly"].landing_params()["launch_speed"] == 1500.0
    for bad in [
        {"a": {"category": "teleport"}},
        {"a": {"category": "projectile"}},                       # missing speed
        {"a": {"category": "self", "launch_speed": -1}},
        {"a": {"category": "self", "launch_speed": float("inf")}},
        {"a": {"category": "self", "launch_speed": True}},
        {"a": {"category": "self", "evil": 1}},
        ["not", "a", "mapping"],
    ]:
        with pytest.raises(CatalogueError):
            parse_catalogue(bad)


def test_catalogue_rejects_python_object_tags(tmp_path):
    import yaml

    p = tmp_path / "evil.yaml"
    p.write_text("a: !!python/object/apply:os.system ['echo pwned']\n", encoding="utf-8")
    with pytest.raises(yaml.YAMLError):
        load_catalogue(p)


# --- data + secret guard --------------------------------------------------------------
FAKE_SECRETS = [
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "ghp_" + "a" * 36,
    "sk-ant-" + "api03-" + "x" * 30,
    "-----BEGIN " + "RSA PRIVATE KEY-----",
    "xoxb-" + "1234567890-abc",
]


@pytest.mark.parametrize("secret", FAKE_SECRETS)
def test_guard_blocks_secrets_even_with_marker(secret):
    assert guard.content_problem("# SYNTHETIC FIXTURE\nkey = " + secret, "tests/test_security.py")


@pytest.mark.parametrize("path", [".env", "config/.env.local", "certs/server.pem", "notes/x.csv",
                                  "out/extract.pkl", "a/b.feather", "Data/x.txt", "zones.json"])
def test_guard_blocks_more_paths(path):
    assert guard.path_problem(path)


def test_guard_allows_env_example():
    assert guard.path_problem(".env.example") is None


def test_guard_disk_mode_reads_content(tmp_path):
    f = tmp_path / "notes.md"
    f.write_text('{"seriesState": {}}', encoding="utf-8")
    assert guard.check([str(f)], content="disk")


# --- Claude hooks ---------------------------------------------------------------------
@pytest.mark.parametrize("cmd", [
    "git commit --no-verify -m x", "git commit -n -m x", "git push --no-verify",
    "git -c core.hooksPath=/dev/null commit -m x", "git push --force-with-lease",
    "git push origin +main", "git add *", "git add :/",
    "zstd -d events_1_grid.jsonl.zst", "unzstd big.zst", "zstdcat a.zst > out.jsonl",
])
def test_bash_guard_blocks_bypasses(cmd):
    assert bash_guard.verdict(cmd)


@pytest.mark.parametrize("cmd", [
    "git commit -m 'note: fix landing'", "git commit --amend --no-edit", "zstd --version",
    "python -m pytest -q", "git push origin main",
])
def test_bash_guard_still_allows(cmd):
    assert bash_guard.verdict(cmd) is None


def run_hook(mod, payload, monkeypatch, capsys):
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO(payload))
    return mod.main()


def test_hooks_fail_closed_on_bad_payload(monkeypatch, capsys):
    assert run_hook(bash_guard, "not json", monkeypatch, capsys) == 2
    assert run_hook(write_guard, "not json", monkeypatch, capsys) == 2


def test_write_guard_blocks_data_files_in_repo(monkeypatch, capsys):
    repo = config.REPO_ROOT
    payload = json.dumps({"tool_input": {"file_path": str(repo / "notes" / "dump.jsonl"), "content": "{}"}})
    assert run_hook(write_guard, payload, monkeypatch, capsys) == 2
    leak = json.dumps({"tool_input": {"file_path": str(repo / "docs" / "x.md"),
                                      "content": '{"seriesStateDelta": {}}'}})
    assert run_hook(write_guard, leak, monkeypatch, capsys) == 2


def test_write_guard_allows_code_cache_and_outside(monkeypatch, capsys, tmp_path):
    repo = config.REPO_ROOT
    for path, content in [(repo / "src" / "utilitylens" / "x.py", "print(1)"),
                          (repo / ".cache" / "zones.json", "{}"),
                          (tmp_path / "anything.jsonl", "{}")]:
        payload = json.dumps({"tool_input": {"file_path": str(path), "content": content}})
        assert run_hook(write_guard, payload, monkeypatch, capsys) == 0


def test_write_guard_edit_fragment_checks_secrets_only(monkeypatch, capsys):
    target = str(config.REPO_ROOT / "tests" / "conftest.py")
    frag = json.dumps({"tool_input": {"file_path": target, "new_string": '"seriesState": {}'}})
    assert run_hook(write_guard, frag, monkeypatch, capsys) == 0
    sec = json.dumps({"tool_input": {"file_path": target, "new_string": FAKE_SECRETS[0]}})
    assert run_hook(write_guard, sec, monkeypatch, capsys) == 2
