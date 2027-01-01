# AI-Powered Workflow Story — UtilityLens

> Bonus prize entry (Best AI-Powered Workflow Story). Judged on how clearly and
> completely it shows the use of JetBrains IDEs, Junie and JetBrains Air to build the
> project. Fill the sections as you go; the session log is filled by `/log-ai-session`.

## TL;DR (write last, 4–5 lines)
- Built a ~5,300-line Python + TypeScript scouting tool (plus ~2,900 lines of tests) in ___ weeks, solo, with a day job.
- **Junie** in PyCharm wrote the feed-session and property tests and ran the data-safety review;
  **Claude Code** did most of the implementation. How I reviewed the diffs: ___.
- Biggest win: ___. Biggest correction I had to make: ___.

## The setup
| Tool | Used for |
|---|---|
| PyCharm + Junie | feed-session, rollback and property tests; data-safety review and fixes |
| Claude Code | ingest pipeline, landing model, analytics, API, web app |
| DataGrip | exploring the local DuckDB cache, checking aggregates |
| AGENTS.md / CLAUDE.md / .junie/guidelines.md | one rulebook shared by both agents |
| Guard hooks | Claude Code PreToolUse hook + git pre-commit hook that block data leaks |

Screenshot: Junie's data-safety review in PyCharm → `docs/showcase/junie-2.6.png`

## Three stories worth telling (judges remember stories)
1. **Teaching agents a licence.** The GRID data must never enter git. How AGENTS.md +
   hooks made both agents follow that, and the moment the hook blocked a commit.
2. **Probing without leaking.** `probe_schema.py` prints key paths and types only, so the
   agent learned the schema without seeing or copying values. Assumptions log before/after.
3. **Where I overruled the agent.** e.g. map-targeted smokes: the agent wanted to
   project them along the aim ray; I stopped it because the aim says nothing about
   where a map-targeted ability lands. Now the UI shows "unknown landing" instead.

## Before / after numbers
| Task | Estimate by hand | With agents | Notes |
|---|---|---|---|
| Schema discovery | | | |
| Ingest pipeline | | | |
| UI first version | | | |

## What I'd tell another team
- ___

## Session log
<!-- /log-ai-session appends entries below this line -->

### 2026-12-06 · Phase S (security) + 1.2 + 3.2 core · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** harden the data-licence guards before any data touches the repo; build the data-independent index and setup-fingerprint core.
- **What the agent did:**
  - Found the Claude Bash hook was **failing open** on Windows (`python3` Store stub exits 49 instead of running the guard). Added `scripts/pyrun.sh`; hooks now fail closed.
  - Guard: secret scanning, more data formats, `--history`/`--tracked`, pre-push hook, a Write/Edit hook, blocks on `--no-verify`/`core.hooksPath`/decompression; CI workflow; `SECURITY.md` threat model (T1–T14).
  - Fixed series-ID path traversal and a case-insensitive Windows bypass of the "data outside repo" check; API is loopback-only with DNS-rebinding protection and security headers.
  - `index.py` (1.2) and `setups.py` + `stats.py` (3.2 core: Jaccard clustering, Wilson-interval tells). Tests 39 → 129, all synthetic.
- **IDE features that helped:** —
- **Human correction:** — (fill in: what you changed after reviewing the diff)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-06-security.png`

### 2026-12-07 · Phase 1.1 (probe) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** learn the GRID schema without leaking data; resolve docs/ASSUMPTIONS.md.
- **What the agent did:**
  - Sparse-cloned the starter data next to the repo; added a header-only `probe_schema.py --csv` mode and probed value *shapes* (digits→9, letters→a), never values.
  - Probed 3 series (low-rate VCT Americas 2025, Masters 2025, GC 2026) + the two-session file: resolved 12 assumptions, including the weapon (only in a `weaponKills` delta key) and the plant site (A7: not in the data, so it must be inferred from position).
  - **Found a real bug:** feeds end with a full-flagged event that has no `seriesState`, which silently wiped the last snapshot in `last_full_state()` and the probe. Fixed both, regression test added.
  - Corrected the `other_names` separator guess (`|` → `"; "`). Tests 129 → 130.
- **IDE features that helped:** —
- **Human correction:** — (fill in)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-07-probe.png`

### 2026-12-07 · Phase 2.1 (feed parser) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** turn GRID feeds into rounds, kills and 2 s position samples, based only on verified fields.
- **What the agent did:**
  - Probed event shapes (field names and types only) before coding, which **caught a trap:** on kill events the `game.id`/`round.id` fields hold the *player* id. The parser instead follows the open round (A18). It also found that round ids repeat across games (A20).
  - `src/utilitylens/feed.py`: pure generators (`parse_events`, `parse_feed`) with typed records; drops rolled-back games per session and flushes unfinished rounds as `complete=False`.
  - `tests/test_feed.py`: 19 synthetic tests (lifecycle, rollback, sessions, weapon rules, sampling cadence, end-to-end `.zst`). Tests 130 → 149.
  - Smoke test on 4 real series, counts only: every round has a winner and both sides, 100 % of kills have positions, 94–98 % have a weapon (the rest are ability kills), exactly 1 opening kill per round, about 1–5 s per series.
- **IDE features that helped:** —
- **Human correction:** — (fill in)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-07-feed.png`

### 2026-12-07 · Phase 2.2 (casts join) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** turn the ability supplement into labelled casts: position by quality rules, round, team, agent, side, low-rate flag.
- **What the agent did:**
  - Read the supplement README and probed field names only (rosters CSV headers, ability-event shape) before coding.
  - `src/utilitylens/casts.py`: `RoundIndex` (bisect by game + time; an open round runs until the next one), roster lookup, quality rules reused from `landing.py`, low-rate detection from the frame gap itself, drop reasons counted in `stats` rather than silently lost.
  - `tests/test_casts.py`: 23 synthetic tests covering every quality value, the side swap at half time, buy-phase casts, malformed records and streaming. Tests 149 → 172.
  - Smoke test on 4 real series (counts only): 100 % of kept casts labelled with team, agent and side; low-rate flag matched exactly the VCT Americas series; investigated the only drops (2 %, one game with gaps between rounds) and logged it as A23 instead of guessing.
- **IDE features that helped:** —
- **Human correction:** — (fill in)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-07-casts.png`

### 2026-12-07 · Phase 2.3 (ability catalogue) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** one catalogue row per ability in the data: landing method, utility kind and first physics guesses.
- **What the agent did:**
  - Scanned all 856 supplements (names and counts only, in ~1 min). Found that (agent, ability, slot) is **not** a stable key: slots change across patches and rare agent labels are roster noise (A24). Keyed the catalogue by ability id.
  - `abilities.yaml`: 111 abilities, generated from one reviewed table; every number marked `verify: true` until Phase 2.4.
  - Loader hardening: duplicate YAML keys are now an error (plain `safe_load` silently keeps the last one). Added `missing_abilities()`. A coverage check caught one ability the first draft left out (`storm-surge`). Final coverage is 111/111.
  - `tests/test_catalogue.py`: 8 tests (shipped-catalogue rules, duplicate keys). Tests 172 → 180.
- **IDE features that helped:** —
- **Human correction:** asked the agent to make sure every row is valid. The agent then checked the newest agents (Miks, Veto) and the Harbor 11.10 rework against published ability descriptions and fixed 11 rows. The rework also explained the slot changes seen in the data (A24)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-07-catalogue.png`

### 2026-12-07 · Phase 2.4 (landing model v1 + calibration) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** attach a labelled landing estimate to every cast and replace guessed physics with numbers fitted to the data.
- **What the agent did:**
  - Probed damage events (source = weapon or ability id, A25), then added an opt-in `Damage` record to `feed.py`, `land_cast()` to `casts.py` and `calibrate.py` (cast → first-damage matching, speed and distance fits, holdout).
  - **Let the data overrule the plan:** the ballistic arc the spec called for left 11–16 m of median error. Two simple baselines showed a heading + fitted distance did better for every ability. The agent confirmed it on held-out series (6.6–10.3 m vs 15–25 m for "at the caster") before adopting it for 8 abilities, and kept guesses flagged where no ground truth exists.
  - Every probe and fit printed aggregates only. The one diagnostic cache lived in gitignored `.cache/` and was deleted afterwards. Tests 180 → 199.
- **IDE features that helped:** —
- **Human correction:** — (fill in)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-07-calibration.png`

### 2026-12-07 · Phase 2.5 (`make ingest`) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** one command that builds the local DuckDB cache for an opponent's season, incrementally and safely.
- **What the agent did:**
  - `src/utilitylens/ingest.py`: schema defined once (`TABLES` drives DDL and inserts); incremental by series id; **one transaction per series**, so a crash never leaves half a series; per-series error isolation with content-free messages; ambiguous team names list the ids to choose from; no `--db` flag, so it can only write inside the validated cache dir. Built-in progress bar rather than a new dependency.
  - **Profiled instead of guessing:** the first season run took 13 s per series. `cProfile` showed the cause was a full extra JSON pass for rollbacks and slow row inserts. Fixes: pre-filter lines before parsing in the rollback pass, and column-wise inserts through DuckDB's NumPy scan (with explicit type casts). Result: **248 s → 90 s** for one team's season (19 series), with identical row counts.
  - Consistency checks on the real cache (counts only): no orphan kills or casts, no duplicate rounds or cast ids. Tests 199 → 212 (12 ingest tests, end to end on an invented data root).
- **IDE features that helped:** — (DataGrip: open `.cache/utilitylens.duckdb`, then screenshot)
- **Human correction:** — (fill in)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-07-ingest-datagrip.png`

### 2026-12-07 · Phase 3.1–3.5 (analytics) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** turn the cache into maps, setups, Operator habits, changes and counter cards.
- **What the agent did:**
  - Added `silhouette`, `sites`, `operator_profile`, `drift`, `counters`, `labels`, `store` and `scout`, plus `plants` and `loadouts` tables (older caches rebuild themselves).
  - The planned clustering settings found **no** setups on real rounds. `scripts/tune_setups.py` compared settings with a split-half check, and the limits are written down in METHODOLOGY.
- **IDE features that helped:** —
- **Human correction:** — (fill in)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-07-setups.png`

### 2026-12-07 · Phase 4.1–4.4 (API + web app) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** the full coach workflow in the browser, ending in a printable dossier.
- **What the agent did:**
  - FastAPI routes (loopback only, validated input, read-only cache) and a Vite + TypeScript + Canvas UI with a zone editor.
  - Looked at the rendered screens, not only the tests. That caught halos fogging the map, a speckled outline, and cue counts that were true of one grid cell but labelled as a whole area.
- **IDE features that helped:** —
- **Human correction:** — (fill in)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-07-atlas.png`

### 2026-12-07 · Phase 5 (hardening) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** prove it runs from scratch and fails gracefully.
- **What the agent did:**
  - Clean-folder install following the README, with timings. `make` was missing on Windows, so the README now lists plain commands.
  - Edge-case tests (invalid sessions, 1 Hz series, no supplement, unknown team) and a real Game Changers team run end to end. Rounds without ability data no longer form a fake setup. Tests 212 → 276.
- **IDE features that helped:** —
- **Human correction:** — (fill in)
- **Time saved (estimate):** —
- **Screenshot:** `docs/showcase/2026-12-07-dossier.png`

### 2026-12-07 · Phase 5–6 (fresh-clone test, video script) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** prove a judge can run the public repo, and write a video script the app can back up.
- **What the agent did:**
  - Cloned from GitHub and followed the README: install, 276 tests, ingest, web build, every screen. Found and fixed a wrong claim that the manual steps work in Windows PowerShell.
  - Rehearsed the demo clicks in the real app. The old draft promised features that don't exist (halo hover, duels by side) and invented numbers, so the script was rewritten around what the screens show.
- **IDE features that helped:** —
- **Human correction:** — (fill in)
- **Time saved (estimate):** —
- **Screenshot:** —

### 2026-12-08 · Phase 5 (new Python setup) · agent: Claude Code (Opus 5.5) · IDE: terminal — edit if run from the Air terminal
- **Goal:** get the project running again after the virtualenv lost its Python install.
- **What the agent did:**
  - Rebuilt `.venv` on Python 3.15 and found 21 tests failing or erroring: the test helpers always imported `zstandard`, which the project doesn't install on Python 3.14+.
  - Added one `zst_compress` helper in `tests/conftest.py` (stdlib first, like `gridio.py`) and used it in `tests/test_security.py`. App code unchanged.
  - 276 tests and lint pass; the local app starts and reads the existing cache.
- **IDE features that helped:** —
- **Human correction:** installed Python; approved the fix before commit. (add more if needed)
- **Time saved (estimate):** — (fill in)
- **Screenshot:** `docs/showcase/2026-12-08-python-setup.png`

### 2026-12-08 · Phase 1.3 · agent: Junie · IDE: PyCharm
- **Goal:** add synthetic edge-case coverage for feed sessions, rollbacks and full-state snapshots.
- **What the agent did:**
  - Added session and rollback tests plus file-scan parity cases for blank lines and marker text.
  - Reproduced and fixed the blank-first-line failure in `rolled_back_game_ids_in_file`.
  - Verified 301 tests pass and Ruff checks are clean.
- **IDE features that helped:** —
- **Human correction:** (fill in)
- **Time saved (estimate):** (fill in)
- **Screenshot:** `docs/showcase/junie-1.3.png`

### 2026-12-08 · Phase 2.6 · agent: Junie · IDE: PyCharm
- **Goal:** close the selected data-containment and exception-redaction findings with synthetic regression tests.
- **What the agent did:**
  - Hardened artifact-path and marker checks in `scripts/guard_no_data.py`, including path-aware checking from `claude_write_guard.py`.
  - Enforced loopback clients in `api.py` and validated explicit DuckDB paths and ingest error messages in `ingest.py`.
  - Added synthetic tests for guard paths, client addresses, path confinement and safe ingest errors; all 325 tests and Ruff checks pass.
  - Left finding 3 unchanged because it affects only Claude's edit hook; the commit guard still scans the whole file.
  - Left finding 4 unchanged because an external cache folder is deliberate; a warning was added to `SECURITY.md`.
  - Left finding 8 unchanged because `/docs` only loads page assets from a CDN; there is no sign that match data is sent.
- **IDE features that helped:** —
- **Human correction:** Chose which of the 8 findings to fix (1, 2, 5, 6, 7). A review with Claude Code then found that the new JSON allow-list let newly staged files through, so I sent it back to Junie for a fixed list and a regression test.
- **Time saved (estimate):** (fill in)
- **Screenshot:** `docs/showcase/junie-2.6.png`

### 2026-12-08 · Phase 3.6 · agent: Junie · IDE: PyCharm
- **Goal:** add synthetic property-style coverage for setup fingerprints and drift edge cases.
- **What the agent did:**
  - Added `tests/test_properties.py` with 50 seeded generated cases and checks for fingerprint and drift invariants.
  - Covered small and no-utility inputs, identical rounds, no recent series, and a direct empty-baseline drift call.
  - Confirmed the app's `Scout.drift()` prevents an empty baseline from producing “new” labels; left source behavior unchanged.
  - Verified 382 tests pass, Ruff passes, and the focused file completes in 1.60 seconds.
- **IDE features that helped:** —
- **Human correction:** (fill in)
- **Time saved (estimate):** (fill in)
- **Screenshot:** `docs/showcase/junie-3.6.png`

### 2026-12-25 · Phase 5 (compliance audit) · agent: Claude Code (Opus 5.6) · IDE: (fill in)
- **Goal:** audit the repo against the hackathon rules and make every public claim match the evidence.
- **What the agent did:**
  - Data guard clean on all tracked files and on every path in history; web app builds from a fresh clone.
  - Removed Air and WebStorm from the README, Devpost draft and this file, because the repo had no evidence of either.
  - Reworded "tells predict setups" to "go with" in the app and docs, to match METHODOLOGY; corrected the Operator claim (duels are not split by side) and stale README status rows.
  - 382 tests, lint and the web build pass.
- **IDE features that helped:** —
- **Human correction:** (fill in)
- **Time saved (estimate):** (fill in)
- **Screenshot:** —

### 2026-12-26 · Phase 5 (video check list) · agent: Claude Code (Opus 5.6) · IDE: (fill in)
- **Goal:** make the VOD spot-check possible; the setups screen showed how many rounds a setup had, but not which ones.
- **What the agent did:**
  - Each setup now lists its rounds: opponent, date, round number, result and utility on the broadcast clock (A30, still to confirm on video).
  - Wrote the matching rules into METHODOLOGY before any video was checked, so misses can't be explained away later.
  - Checked the screen in a browser on an invented cache; the round list now scrolls while the map stays in view. Tests 382 → 384.
- **IDE features that helped:** —
- **Human correction:** (fill in)
- **Time saved (estimate):** (fill in)
- **Screenshot:** —

### 2026-12-31 · Phase 0 (organiser questions) · agent: Claude Code (Opus 5.6) · IDE: terminal
- **Goal:** get written answers to the four open rules questions.
- **What the agent did:**
  - Searched the organiser's Discord replies in the browser; three questions were already answered, so only the JetBrains-tools question was posted.
  - Reworded that question first: the draft named Air and WebStorm, which the repo has no evidence of.
  - Recorded the answers with links in `docs/DISCORD_QUESTIONS.md`, and added `NOTICE.md` so values fitted to the data are not offered under MIT.
- **IDE features that helped:** —
- **Human correction:** (fill in)
- **Time saved (estimate):** (fill in)
- **Screenshot:** —

### 2026-12-31 · Phase 5b (hosted demo) · agent: Claude Code (Opus 5.6) · IDE: terminal
- **Goal:** give judges a link that opens without a setup, and keep the data licence.
- **What the agent did:**
  - Wrote `demo.py`: static results for up to 3 teams, a reviewed field list that stops on anything new, no GRID ids, positions rounded to 0.5 m.
  - Added a demo mode to the web app; the normal build contains none of it.
  - Clicked through every screen and filter on an invented cache. Tests 384 → 396.
- **IDE features that helped:** —
- **Human correction:** (fill in)
- **Time saved (estimate):** (fill in)
- **Screenshot:** —

### 2027-01-01 · Phase 6 (demo video) · agent: Claude Code (Opus 5.6) · IDE: terminal
- **Goal:** record the demo video from `docs/DEMO_VIDEO_SCRIPT.md`.
- **What the agent did:**
  - Loaded the script's team into a temporary cache outside the repo (with permission), recorded the real app by scripted clicks in headless Chrome, and deleted the cache afterwards.
  - Read every spoken number off the app first. Narration is the offline Windows voice; the mouse pointer is drawn in.
  - Used only the two existing JetBrains screenshots; cropped the Junie one to leave out a local path and names.
  - Filled in the Devpost draft in the browser, with every claim checked against the repo. The eligibility declarations, the terms and the final submit stay with the human.
- **IDE features that helped:** —
- **Human correction:** (fill in)
- **Time saved (estimate):** (fill in)
- **Screenshot:** —
