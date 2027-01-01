# Build plan — Dec 6 2026 → submit Jan 11 2027 (IST)

How to use: open the repo in PyCharm, start a **Claude Agent session in JetBrains Air**,
and run `/phase <n>` or paste the prompt for the task. One task per session. Tick the
box when tests pass, then `/log-ai-session`. Tasks marked **[Junie]** are deliberately
given to Junie so the AI showcase shows both agents.

---

## Phase 0 — Setup (Dec 6–8)
- [ ] Register on cloud9.devpost.com, claim All Products Pack + AI Ultimate codes.
- [ ] Install PyCharm + WebStorm + DataGrip (All Products Pack), add the **Air** plugin,
      connect Claude Agent (your Claude subscription) and Junie.
- [ ] Clone data next to the repo (sparse, VALORANT only):
  ```bash
  git clone --filter=blob:none --sparse https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git
  cd stl-hackathon-2026-grid-starter && git sparse-checkout set val val-ability-supplements meta
  ```
- [ ] Create **public** GitHub repo `utilitylens`, push this kit, confirm "MIT license"
      shows in the About sidebar.
- [ ] `make setup && make test` green. Hooks installed (`make guard` works).
- [x] Post `docs/DISCORD_QUESTIONS.md` questions on the Cloud9 Discord. *(Dec 31: Q1, Q3, Q4
      already answered there; Q2 posted, waiting for a reply)*
- [ ] Start the screenshot folder for `AI_SHOWCASE.md` (outside the repo until curated).

## Phase S — Security hardening (done Dec 6, see SECURITY.md)
- [x] Hooks fail closed; portable launcher (`scripts/pyrun.sh`) fixes the Windows
      `python3` stub that made the Claude hook fail open.
- [x] Block hook bypasses (`--no-verify`, `commit -n`, `core.hooksPath`), `git add *`/`:/`,
      `--force-with-lease`, and decompressing feeds to disk.
- [x] Write/Edit hook: no data-like or secret files inside the repo.
- [x] Guard: secret scanning, more data formats, `--tracked`/`--history`, pre-push hook.
- [x] Config: series-ID allow-list (no path traversal), case-safe containment, cache
      must be gitignored.
- [x] API: loopback-only `serve()`, TrustedHost (DNS rebinding), strict CORS,
      security headers.
- [x] Feed reader: line cap + content-free errors. Catalogue: `safe_load` + schema.
- [x] CI: guard (full history) → lint → tests → pip-audit, `contents: read`.

## Phase 1 — Learn the data safely (Dec 8–10)
- [x] **1.1 Probe.** *(done Dec 7: 3 series + CSV headers; A1–A6, A9–A12, A14–A16 resolved, A7 plant site must be inferred; found + fixed the full-state bug A14)* Prompt:
  > Run `/probe-data` on 3 VALORANT series: one VCT Americas 2025 (low-rate), one 2026
  > Masters, one Game Changers. Resolve as many rows of docs/ASSUMPTIONS.md as you can
  > (field paths only, no values). Propose the exact JSON paths for rounds, kills,
  > weapons, positions, plant site, inventory. Don't write ingest code yet.
- [x] **1.2 Index.** *(done Dec 6; column names verified Dec 7, separator corrected)* Prompt:
  > Extend `utilitylens/index.py`: load val/series.csv and meta/{teams,games,rosters,
  > players,tournaments}.csv; functions `find_team(name_or_id)`, `series_for_team(team_id,
  > since=None, events=None)`, `is_low_rate(series_id)`. Follow teams by ID. Synthetic-CSV
  > unit tests only.
- [x] **1.3 [Junie] Tests for gridio.py** (sessions + rollbacks) with synthetic envelopes.

## Phase 2 — Ingest to DuckDB (Dec 10–15)
- [x] **2.1 Feed parser.** Prompt:
  > Implement `utilitylens/feed.py` using the verified paths from ASSUMPTIONS.md:
  > per session, drop rolled-back games, emit rounds (start, freeze end, end, winner,
  > sides), kills (t_in_round, killer/victim ids, weapon, positions, opening flag) and
  > down-sampled position samples (every 2 s per player). Pure generator functions +
  > tests with synthetic envelopes.
- [x] **2.2 Casts join.** Prompt:
  > Implement `utilitylens/casts.py`: stream the supplement, keep `in_grid`, choose the
  > position per quality rules (AGENTS.md §2), join to rounds by game_id + occurred_at,
  > attach team/agent from rosters, flag low_rate. Tests with synthetic records for every
  > quality value.
- [x] **2.3 Ability catalogue.** *(done Dec 7: 111 ids, 100 % coverage; Miks, Veto and Harbor rows checked against published ability descriptions)* Prompt:
  > List every distinct (character, ability, slot) in the casts. Draft
  > `abilities.yaml` with category (projectile/aim_ray/map_targeted/self/other), and
  > initial speed/range guesses marked `verify: true`. Explain each uncertain row to me
  > so I can confirm it.
- [x] **2.4 Landing model v1.** *(done Dec 7: catalogue wired via `land_cast`; ballistic arc lost to heading + fitted distance on held-out series, adopted for 8 damaging abilities, A8)* Already scaffolded in `landing.py`; wire it to the
      catalogue and store land_x/land_y/method/conf. Add calibration for damaging
      projectiles using `player-damaged-player` events near the cast time.
- [x] **2.5 `make ingest`.** *(done Dec 7: one team's 2025–26 season = 19 series in 90 s (4.6 s/series), 15 MB cache; re-run with nothing new: 0.3 s)* CLI `python -m utilitylens.ingest --team <id|name> --since
      2025-06-01` writing to `.cache/utilitylens.duckdb`, incremental by series id, with a
      progress bar and a summary. Measure runtime for one team's season; note it.
- [x] **2.6 [Junie] Review pass:** "Review src/utilitylens for any path where data could
      be written outside .cache or committed; review tests use only synthetic data."
- [ ] Open the DuckDB in **DataGrip**, sanity-check counts, take screenshots.

## Phase 3 — Analytics (Dec 15–21)
- [x] **3.1 Silhouette.** density raster per map from pos_samples (log-scaled, blurred,
      thresholded) → PNG served by the API. Test on synthetic points.
- [x] **3.2 Setups + tells.** *(core done Dec 6: `setups.py` + `stats.py`, 20 synthetic tests; real rounds + tuning done Dec 7)* Implement per ARCHITECTURE.md; expose `setups(team, map,
      side)` returning setups with n, win %, timing band, best tells (Wilson interval).
      Tune the clustering threshold; write the tuning note into METHODOLOGY.md.
- [x] **3.3 Operator profiler.** OP rounds, opening duels (first kill of round),
      hold-spot clusters (DBSCAN on killer positions), angle lines, side split.
- [x] **3.4 What changed.** recent N series vs baseline; patch boundary from games.csv.
- [x] **3.5 Counter cards.** deterministic templates from setup/OP stats.
- [x] **3.6 [Junie]** property-style tests for setups and drift edge cases (n<3, empty).

## Phase 4 — API + UI (Dec 21–29)
- [x] **4.1 FastAPI** endpoints: /teams, /maps, /atlas, /setups, /operator, /drift,
      /silhouette/{map}.png, /dossier. Bind 127.0.0.1.
- [x] **4.2 Web app (WebStorm).** Vite + TypeScript + Canvas. Screens: picker → Atlas
      (time slider, category toggles, uncertainty halos) → Setups → Operator → What
      changed. Agree a style direction before coding: dark tactical theme, your own
      colour palette and icons, no Riot art. Footer with Riot disclaimer.
- [x] **4.3 Zone editor:** coach draws/names polygons, saved to `.cache/zones.json`.
- [x] **4.4 Dossier** print view, one page per map; test "Save as PDF" in Chrome.

## Phase 5 — Hardening (Dec 29–Jan 4)
- [x] Fresh-clone test on a second machine or clean folder following README only.
      *(Dec 7: passed from a GitHub clone of `ee25f9b`, Git Bash steps, existing data folder; fixed the README's PowerShell claim)*
- [x] Performance: ingest + first screen timings recorded in README.
- [ ] `/compliance-audit` → fix every finding.
      *(Dec 7: audit run. Open, human: `.idea/`/`.air/` evidence, showcase screenshots, AI_SHOWCASE blanks, VOD spot-check)*
- [x] Setups screen lists the rounds to check on video (match, round, broadcast clock);
      without it the VOD spot-check could not be done. *(Dec 26)*
- [ ] VOD spot-check (human): follow the rules in METHODOLOGY.md → Validation.
- [ ] One real Claude Agent session in **JetBrains Air** + screenshot. Only then name Air
      (and WebStorm, if used) in README, Devpost and AI_SHOWCASE; removed Dec 25 for lack
      of evidence.
- [x] Edge cases: team with GC-only data, low-rate series, invalid sessions, missing
      supplement.

## Phase 5b — Hosted demo (Dec 31–Jan 4)
- [x] Static exporter with safety checks, demo mode in the web app, tests. *(Dec 31)*
- [ ] Human: ingest the three teams, run `make demo-export`, review it with `make demo-view`.
- [ ] Human: create the hosting account and upload `.cache/demo/`; test the link in a private window.
- [ ] Add the link to the README and Devpost draft.

## Phase 6 — Story (Jan 4–9)
- [x] Record video per `docs/DEMO_VIDEO_SCRIPT.md` (< 3:00), upload public to YouTube.
      *(Jan 1: https://youtu.be/20tBG9YYzhk, 2:10)*
- [ ] Finish `docs/METHODOLOGY.md`, `AI_SHOWCASE.md` (+ screenshots), README.
- [ ] Optional: LinkedIn post linking AI_SHOWCASE (extra visibility for the bonus prize).

## Phase 7 — Submit (Jan 10–11)
- [ ] Fill Devpost from `docs/DEVPOST_SUBMISSION.md`. Submit by **Jan 11, 21:00 IST**.
- [ ] Final `make guard` on the whole history:
      `git log --all --name-only --pretty=format: | sort -u | python scripts/guard_no_data.py --stdin`
- [ ] Keep the repo and video public and unchanged through Feb 3 2027.
