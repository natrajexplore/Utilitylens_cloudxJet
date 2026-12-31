# AGENTS.md — rules for every coding agent on UtilityLens

Applies to Claude Agent / Claude Code (via JetBrains Air), Junie, and any ACP agent.
Read this file fully before touching code. These rules come from the hackathon's
Official Rules and the GRID data license; breaking them can disqualify the entry.

## 0. What we are building
UtilityLens: a VALORANT scouting tool for pro and Game Changers coaches
(Cloud9 x JetBrains "Sky's The Limit" 2026, Category 1). It turns GRID event feeds
plus the ability-position supplement into opponent utility setups, Operator
tendencies and a printable opponent dossier. Full spec: `docs/PRODUCT_SPEC.md`.

## 1. Data rules (hard, no exceptions)
- The GRID data lives OUTSIDE this repo. Path comes from `STL_DATA_DIR`
  (default `../stl-hackathon-2026-grid-starter`). Never copy it in.
- Never commit: `*.zst`, `*.jsonl`, `*.parquet`, `*.duckdb`, `*.sqlite`, anything under
  `.cache/`, copies of `meta/*.csv` or `series.csv`, or ANY extract, fixture, JSON
  snapshot, screenshot-of-a-table-as-data, or cache derived from the data.
- Test fixtures must be synthetic (hand-written fake IDs and values). Never paste
  real events into tests or docs.
- Never `git add -A` / `git add .`. Add paths explicitly. Run
  `git diff --cached --name-only` before every commit. The guard hooks
  (`scripts/guard_no_data.py`) must stay enabled.
- Never upload data or derived datasets anywhere (no hosted DB or API, no model training
  that outlives the hackathon). One exception, allowed by the organisers
  (`docs/DISCORD_QUESTIONS.md` Q1): the static demo written by `make demo-export`. Only
  the human uploads it, after reviewing it. It never enters git, not even a results branch.
- Stream files line by line (`utilitylens.gridio.read_jsonl_zst`). Never decompress the
  corpus to disk. Ask the human before decompressing more than one file.
- Inspect schema cheaply: first few envelopes + last envelope; never print a full
  `seriesState`. Use `python scripts/probe_schema.py <series_id>`.

## 2. Data correctness rules
- `seriesState` is partial unless `includesFullState` is true. Absence ≠ deletion.
  Removals are explicit `!` events (e.g. `series-!started-game`).
- Drop events for games rolled back by `series-!started-game` (replayed maps).
- 3 files hold two feed sessions; `sequenceNumber` restarts at each
  `grid-started-feed`. Treat each session separately.
- Check `session_valid` in `meta/games.csv` before counting a result.
- Follow teams/players by ID, never by name. All IDs are strings.
- Ability supplement: prefer `interpolated.position`; if `quality == gap_exceeded`
  use the frame with the smaller `|offset_ms|`; skip `missing_both`.
  Flag VCT Americas 2025 low-rate (~1 Hz) series and down-weight them.
- Positions are centimetres; supplement z is up. Landing points are NOT in the data —
  they are estimates and must be labelled as estimates in the UI.
- Mark every assumption you could not verify from the data with `# VERIFY:` and list
  it in `docs/ASSUMPTIONS.md`.

## 3. Riot / IP rules
- No Riot art: no agent portraits, ability icons, official minimaps, logos or game
  audio. Maps are drawn from the data itself (position-density silhouette).
  Agent/ability/map names as plain text only.
- No player ratings, MMR/ELO-style rankings or "best player" scores (Riot policy).
- No betting/odds features. No monetisation.
- Riot disclaimer must stay in README and the app footer (see README).

## 4. Engineering rules
- Python 3.12+ backend (`src/utilitylens`), FastAPI API, DuckDB local cache in
  `.cache/` (gitignored). Frontend in `web/` (TypeScript + Vite + Canvas).
- Every analytics function gets a unit test with synthetic data. `make test` must
  pass before a commit.
- Small, reviewable diffs. One phase task per agent session (see `docs/BUILD_PLAN.md`).
- After each session, append an entry to `AI_SHOWCASE.md` → "Session log"
  (agent, JetBrains tool, task, what worked, what you corrected).
- Never write secrets into the repo. `.env` is gitignored; `.env.example` is not.
