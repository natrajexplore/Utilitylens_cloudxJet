# SYNTHETIC FIXTURE — guard behaviour only.
import importlib.util
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


guard = load("guard_no_data")
bash_guard = load("claude_bash_guard")


@pytest.mark.parametrize("path", [
    "val/events_1_grid.jsonl.zst", "out.jsonl", ".cache/utilitylens.duckdb",
    "stl-hackathon-2026-grid-starter/README.md", "notebooks/meta/teams.csv",
    "series.csv", "x/rosters.csv", "sil.npy",
])
def test_blocks_data_paths(path):
    assert guard.path_problem(path)


@pytest.mark.parametrize("path", [
    "src/utilitylens/landing.py", "docs/BUILD_PLAN.md", "web/src/main.ts", ".idea/misc.xml",
])
def test_allows_code_paths(path):
    assert guard.path_problem(path) is None


def test_content_signature_and_marker():
    blob = '{"seriesStateDelta": {}}'
    assert guard.content_problem(blob)
    assert guard.content_problem("# SYNTHETIC FIXTURE\n" + blob) is None


@pytest.mark.parametrize("cmd", [
    "git add -A", "git add .", "git add --all", "cd x && git add . && git commit -m hi",
    "git commit -am 'wip'", "git commit -a -m wip", "git push --force origin main",
])
def test_bash_guard_blocks(cmd):
    assert bash_guard.verdict(cmd)


@pytest.mark.parametrize("cmd", [
    "git add src/utilitylens/landing.py tests/test_landing.py", "git add ./src/x.py",
    "git commit -m 'add map silhouette'", "git commit --amend", "git push origin main", "ls -la",
])
def test_bash_guard_allows(cmd):
    assert bash_guard.verdict(cmd) is None
