#!/usr/bin/env python3
"""Block GRID data (or anything derived from it) and secrets from entering git.

Usage:
  guard_no_data.py --staged          check staged files: paths + content (pre-commit)
  guard_no_data.py --history         check every path ever committed, on any ref (pre-push, CI)
  guard_no_data.py --tracked         check every tracked file: paths + content (CI)
  guard_no_data.py --stdin           check paths piped on stdin
  guard_no_data.py PATH [PATH ...]   check given paths (+ content if the file exists)

Exit 1 with a message if anything looks like data or a secret. Test Python files and this
guard may use the SYNTHETIC FIXTURE marker for invented GRID-shaped JSON; it never excuses
a secret.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

BLOCKED_SUFFIXES = {
    # GRID feeds and caches
    ".zst", ".jsonl", ".ndjson", ".parquet", ".sqlite", ".sqlite3", ".duckdb", ".wal",
    ".db", ".npy", ".npz",
    # tabular / serialized extracts (derived datasets)
    ".csv", ".tsv", ".feather", ".arrow", ".pkl", ".pickle", ".h5", ".hdf5", ".xlsx",
    ".xls", ".joblib",
    # reports and image exports
    ".pdf", ".html", ".htm", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp",
    ".tif", ".tiff", ".svg", ".ico", ".avif", ".heic", ".heif",
    # secrets
    ".pem", ".key", ".p12", ".pfx",
}
BLOCKED_NAMES = {
    "series.csv", "teams.csv", "players.csv", "games.csv", "rosters.csv",
    "characters.csv", "tournaments.csv", "zones.json",
    ".env", "id_rsa", "id_ed25519", "credentials.json", ".netrc", ".pypirc",
}
ALLOWED_NAMES = {".env.example"}
ALLOWED_JSON_PATHS = {
    ".claude/settings.json", "web/package.json", "web/package-lock.json", "web/tsconfig.json",
}
BLOCKED_DIRS = {"stl-hackathon-2026-grid-starter", ".cache", "meta", "data", "exports"}

CONTENT_SIGNATURES = (
    '"seriesStateDelta":',
    '"seriesState":',
    '"grid_event_id":',
    '"includesFullState": true',
    '"frame_before": {',
)
SECRET_PATTERNS = {
    "private key": re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"),
    "AWS access key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})\b"),
    "Anthropic API key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    "OpenAI-style API key": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{32,}\b"),
    "Slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
}
MAX_BYTES = 5 * 1024 * 1024
MARKER = "SYNTHETIC FIXTURE"


def path_problem(path: str) -> str | None:
    p = PurePosixPath(path.replace("\\", "/"))
    name = p.name.casefold()
    normalized = p.as_posix().casefold()
    if name in ALLOWED_NAMES:
        return None
    if name in BLOCKED_NAMES or (name.startswith(".env.") and name not in ALLOWED_NAMES):
        return "secret file or copy of a GRID index/meta file"
    if any(part.casefold() in BLOCKED_DIRS for part in p.parts[:-1]):
        return "inside a data/cache directory"
    if normalized == "web/index.html":
        return None
    if len(p.parts) == 3 and p.parts[0].casefold() == "docs" \
            and p.parts[1].casefold() == "showcase" and p.suffix.casefold() == ".png":
        return None
    if name.endswith(".json") and normalized not in ALLOWED_JSON_PATHS:
        return "file isn't on the JSON allow-list"
    if any(name.endswith(suffix) for suffix in BLOCKED_SUFFIXES):
        return f"data- or secret-like file type '{p.suffix or name}'"
    return None


def secret_problem(text: str) -> str | None:
    for label, pattern in SECRET_PATTERNS.items():
        if pattern.search(text):
            return f"looks like it contains a {label}"
    return None


def _marker_allowed(path: str) -> bool:
    p = PurePosixPath(path.replace("\\", "/"))
    normalized = p.as_posix().casefold()
    if len(p.parts) == 2 and p.parts[0].casefold() == "tests" and p.suffix.casefold() == ".py":
        return True
    return normalized == "scripts/guard_no_data.py"


def content_problem(text: str, path: str) -> str | None:
    secret = secret_problem(text)
    if secret:
        return secret
    if MARKER in text and _marker_allowed(path):
        return None
    for sig in CONTENT_SIGNATURES:
        if sig in text:
            return f"contains GRID-like JSON ({sig!r}); add '{MARKER}' only if it is synthetic"
    return None


def blob_problem(blob: bytes, path: str) -> str | None:
    if len(blob) > MAX_BYTES:
        return f"large file ({len(blob) // 1024} KB) — data dumps are not allowed"
    return content_problem(blob.decode("utf-8", errors="ignore"), path)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def _staged_blob(path: str) -> bytes | None:
    try:
        return subprocess.run(["git", "show", f":{path}"], capture_output=True, check=True).stdout
    except subprocess.CalledProcessError:
        return None  # deleted file


def _disk_blob(path: str) -> bytes | None:
    p = Path(path)
    if not p.is_file():
        return None
    if p.stat().st_size > MAX_BYTES:
        return b"\0" * (MAX_BYTES + 1)
    return p.read_bytes()


def check(paths: list[str], content: str | None = None) -> list[str]:
    """content: None (paths only), 'staged' (index blobs) or 'disk' (working tree)."""
    problems = []
    for path in paths:
        if not path.strip():
            continue
        reason = path_problem(path)
        if reason is None and content:
            blob = _staged_blob(path) if content == "staged" else _disk_blob(path)
            if blob is not None:
                reason = blob_problem(blob, path)
        if reason:
            problems.append(f"  {path}: {reason}")
    return problems


def history_paths() -> list[str]:
    out = _git("log", "--all", "--name-only", "--pretty=format:")
    return sorted({line for line in out.splitlines() if line.strip()})


def main(argv: list[str]) -> int:
    if "--staged" in argv:
        out = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR")
        paths, content = out.splitlines(), "staged"
    elif "--history" in argv:
        paths, content = history_paths(), None
    elif "--tracked" in argv:
        paths, content = _git("ls-files").splitlines(), "disk"
    elif "--stdin" in argv:
        paths, content = sys.stdin.read().splitlines(), None
    else:
        paths, content = [a for a in argv if not a.startswith("--")], "disk"

    problems = check(paths, content)
    if problems:
        print("BLOCKED: possible GRID data or secret in git (licence + AGENTS.md rule 1):",
              file=sys.stderr)
        print("\n".join(problems), file=sys.stderr)
        print("Unstage with: git restore --staged <path>  (first commit: git rm --cached <path>)",
              file=sys.stderr)
        return 1
    print(f"guard_no_data: {len([p for p in paths if p.strip()])} path(s) clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
