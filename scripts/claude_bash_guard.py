#!/usr/bin/env python3
"""Claude Code PreToolUse hook for the Bash tool (wired in .claude/settings.json).

Blocks risky commands before they run:
  - bulk staging: `git add -A`, `--all`, `.`, `*`, `:/`; `git commit -a/-am`
  - hook bypass: `--no-verify` / `git commit -n`, `core.hooksPath` overrides
  - force pushes, including `--force-with-lease` and `+refspec`
  - decompressing GRID feeds to disk (`zstd -d`, `unzstd`, `zstdcat ... >`)
  - `git commit` when staged files fail scripts/guard_no_data.py
Exit code 2 blocks the tool call and shows stderr to Claude. The hook fails CLOSED:
an unreadable payload is blocked rather than waved through.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

_ARGS = r"(?:[^;&|\n]*\s)?"  # any args before the flag, within one command
BULK_ADD = re.compile(r"\bgit\s+add\s+" + _ARGS + r"(-A|--all|\.|\*|:/)(?=\s|$|;|&|\|)")
COMMIT_ALL = re.compile(r"\bgit\s+commit\s+" + _ARGS + r"-(?:a|am|[a-z]*a[a-z]*)\b")
COMMIT = re.compile(r"\bgit\s+commit\b")
NO_VERIFY = re.compile(r"\bgit\s+(?:commit|push|merge|rebase|am)\b[^;&|\n]*(\s--no-verify\b)")
COMMIT_N = re.compile(r"\bgit\s+commit\s+" + _ARGS + r"-[a-zA-Z]*n[a-zA-Z]*\b")
HOOKS_PATH = re.compile(r"\bgit\b[^;&|\n]*core\.hooksPath")
FORCE_PUSH = re.compile(r"\bgit\s+push\b[^;&|\n]*(\s--force(?:-with-lease)?\b|\s-f\b|\s\+\S)")
DECOMPRESS = re.compile(
    r"\b(?:unzstd|zstd\s+" + _ARGS + r"-(?:d|-decompress)\b|zstdcat\b[^;&|\n]*>)"
)


def verdict(command: str) -> str | None:
    if BULK_ADD.search(command):
        return "Bulk `git add` is not allowed here. Add explicit paths (AGENTS.md rule 1)."
    if COMMIT_ALL.search(command):
        return "`git commit -a` is not allowed. Stage explicit paths, then commit."
    if NO_VERIFY.search(command) or COMMIT_N.search(command) or HOOKS_PATH.search(command):
        return "Bypassing git hooks is not allowed: the data guard must run (AGENTS.md rule 1)."
    if FORCE_PUSH.search(command):
        return "Force push needs the human's explicit approval."
    if DECOMPRESS.search(command):
        return ("Don't decompress GRID feeds to disk; stream them with "
                "utilitylens.gridio.read_jsonl_zst (AGENTS.md rule 1).")
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        command = (payload.get("tool_input") or {}).get("command", "")
    except (json.JSONDecodeError, AttributeError):
        print("claude_bash_guard: unreadable hook payload; blocking to stay safe.", file=sys.stderr)
        return 2
    reason = verdict(command)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    if COMMIT.search(command):
        guard = Path(__file__).with_name("guard_no_data.py")
        res = subprocess.run(
            [sys.executable, str(guard), "--staged"], capture_output=True, text=True, check=False
        )
        if res.returncode != 0:
            print(res.stderr or "guard_no_data failed", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
