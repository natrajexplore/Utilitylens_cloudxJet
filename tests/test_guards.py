# SYNTHETIC FIXTURE — guard behaviour only.
import importlib.util
import subprocess
import sys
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


@pytest.mark.parametrize("path", [
    "report.PDF", "report.htmL", "report.HTM", "image.PNG", "image.jpeg",
    "docs/results.JSON", "DOCS\\SHOWCASE\\nested\\evidence.png",
])
def test_blocks_exports_by_default(path):
    assert guard.path_problem(path)


@pytest.mark.parametrize("path", [".csv", ".pem"])
def test_blocks_suffix_only_names(path):
    assert guard.path_problem(path)


@pytest.mark.parametrize("path", [
    "docs/showcase/junie.png", "DOCS\\SHOWCASE\\JUNIE.PNG", "web/index.html",
    "WEB\\INDEX.HTML", ".claude/settings.json", ".CLAUDE\\SETTINGS.JSON",
])
def test_allows_only_intended_exports(path):
    assert guard.path_problem(path) is None


def test_content_signature_and_marker_scope():
    blob = '{"seriesStateDelta": {}}'
    marked = "# SYNTHETIC FIXTURE\n" + blob
    assert guard.content_problem(blob, "notes/sample.py")
    assert guard.content_problem(marked, "docs/sample.py")
    assert guard.content_problem(marked, "tests/sample.json")
    assert guard.content_problem(marked, "tests/nested/sample.py")
    assert guard.content_problem(marked, "scripts/probe_schema.py")
    assert guard.content_problem(marked, "scripts/claude_write_guard.py")
    assert guard.content_problem(marked, "tests/sample.py") is None
    assert guard.content_problem(marked, "SCRIPTS\\GUARD_NO_DATA.PY") is None


def test_staged_unlisted_json_is_blocked_in_temporary_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True, text=True)
    export = repo / "docs" / "export.json"
    export.parent.mkdir()
    export.write_text('{"synthetic": true}\n', encoding="utf-8")
    subprocess.run(["git", "add", "docs/export.json"], cwd=repo, check=True,
                   capture_output=True, text=True)

    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "guard_no_data.py"), "--staged"],
        cwd=repo, capture_output=True, text=True, check=False,
    )

    assert result.returncode == 1
    assert "docs/export.json" in result.stderr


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
