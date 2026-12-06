#!/usr/bin/env python3
"""Claude Code PreToolUse hook for Write/Edit/NotebookEdit (wired in .claude/settings.json).

Stops an agent from creating data-like or secret files inside the repo (e.g. dumping a
feed extract to `notes/sample.jsonl`, or writing `.env`). Files outside the repo are
not this hook's business. Exit code 2 blocks the tool call; fails CLOSED on a bad payload.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _guard():
    spec = importlib.util.spec_from_file_location("guard_no_data", REPO / "scripts" / "guard_no_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def verdict(file_path: str, content: str | None = None, fragment: bool = False) -> str | None:
    """fragment=True: `content` is an Edit snippet, so only secrets are checked (the
    SYNTHETIC FIXTURE marker lives elsewhere in the file)."""
    if not file_path:
        return None
    m = re.match(r"^/([a-zA-Z])/(.*)$", file_path)
    if os.name == "nt" and m:  # Git Bash / MSYS form: /d/x → D:/x
        file_path = f"{m.group(1).upper()}:/{m.group(2)}"
    p = Path(file_path)
    if not p.is_absolute():
        p = REPO / p
    real, repo = os.path.normcase(str(p.resolve())), os.path.normcase(str(REPO))
    if not (real == repo or real.startswith(repo + os.sep)):
        return None
    rel = os.path.relpath(real, repo)
    guard = _guard()
    if rel.replace("\\", "/").startswith(".cache/"):
        return None  # gitignored cache is where derived data belongs
    reason = guard.path_problem(rel)
    if reason is None and content:
        reason = guard.secret_problem(content) if fragment else guard.content_problem(content)
    if reason:
        return f"Blocked write to {rel}: {reason} (AGENTS.md rule 1)."
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        ti = payload.get("tool_input") or {}
    except (json.JSONDecodeError, AttributeError):
        print("claude_write_guard: unreadable hook payload; blocking to stay safe.", file=sys.stderr)
        return 2
    path = ti.get("file_path") or ti.get("notebook_path") or ""
    if ti.get("content") is not None:
        reason = verdict(path, ti.get("content"))
    else:
        reason = verdict(path, ti.get("new_string") or ti.get("new_source"), fragment=True)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
