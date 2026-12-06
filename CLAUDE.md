# CLAUDE.md — UtilityLens

@AGENTS.md

## How Claude is used on this project (matters for judging)
The rules require "at least one JetBrains tool", and Stage One judging is pass/fail on
"reasonably applies the required JetBrains tools". So Claude runs **inside JetBrains**:
- Primary: Claude Agent in **JetBrains Air** (Air plugin in PyCharm / WebStorm, or the
  Air terminal with the Claude subscription).
- Secondary: **Junie** for tests, refactors and review passes, so both agents show up in
  the AI showcase.
- **DataGrip** to explore the local DuckDB cache (`.cache/utilitylens.duckdb`).
Do not suggest moving the work to a non-JetBrains editor.

## Commands
- `make setup` — venv + deps + git hooks
- `make test` — pytest (synthetic fixtures only)
- `make probe SERIES=<id>` — cheap schema probe of one VALORANT feed
- `make ingest` — build the DuckDB cache from `$STL_DATA_DIR` (gitignored)
- `make api` — FastAPI on :8000 · `make web` — Vite dev server on :5173
- `make guard` — check staged files for data leaks

## Slash commands (in `.claude/commands/`)
- `/phase <n>` — run the next task of a build phase from `docs/BUILD_PLAN.md`
- `/probe-data <series_id>` — learn the schema safely and update `docs/ASSUMPTIONS.md`
- `/compliance-audit` — check the repo against `docs/COMPLIANCE_CHECKLIST.md`
- `/log-ai-session` — append this session to `AI_SHOWCASE.md`

## Working style
- Read `docs/BUILD_PLAN.md` and pick up the first unchecked task of the current phase.
- Before coding against a data field you have not seen, probe it. Field paths in the
  scaffold marked `# VERIFY:` are educated guesses.
- Keep the coach as the user: every screen must answer "what will this opponent do,
  and what should we do about it?"
- When a phase task is done: tests green → tick the box in BUILD_PLAN.md →
  `/log-ai-session` → commit with explicit paths.
