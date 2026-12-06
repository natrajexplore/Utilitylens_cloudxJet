# UtilityLens

**See the opponent's utility before they throw it.**

[![ci](https://github.com/natrajexplore/Utilitylens_cloudxJet/actions/workflows/ci.yml/badge.svg)](https://github.com/natrajexplore/Utilitylens_cloudxJet/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)
![Built with JetBrains](https://img.shields.io/badge/built%20with-PyCharm%20%C2%B7%20WebStorm%20%C2%B7%20DataGrip%20%C2%B7%20Air%20%C2%B7%20Junie-black.svg)
![Data stays local](https://img.shields.io/badge/data-stays%20on%20your%20laptop-orange.svg)

UtilityLens is a VALORANT scouting tool for **pro and Game Changers coaching staff**.
It turns GRID event feeds and the ability-position supplement into an opponent's
recurring utility setups, the early "tells" that predict them, Operator tendencies and
a printable one-page dossier per map.

Built for **Cloud9 x JetBrains: Sky's The Limit 2026**, Category 1 (VALORANT / Game
Changers), with PyCharm, WebStorm, DataGrip, JetBrains Air (Claude Agent) and Junie.
How the AI workflow was used: [AI_SHOWCASE.md](AI_SHOWCASE.md).

> **Status: in active development.** The analytics core, data access layer and security
> controls are built and tested; the ingest pipeline and UI are next. See
> [What works today](#what-works-today) and [docs/BUILD_PLAN.md](docs/BUILD_PLAN.md).

---

## The problem

Before a match, an analyst needs to know *where and when* the opponent throws utility
and how their Operator player holds angles. Today that means hours of VOD review per
map. Box scores say who won a duel. They don't say *"their controller smokes Mid
around 0:12, and when that happens they hit B three times out of four."*

**UtilityLens answers that in minutes, and every number shows its sample size.**

Every screen answers one coaching question:
> **What will this opponent do, and what should we do about it?**

## What the coach gets

| Feature | What it shows |
|---|---|
| **Utility Atlas** | Opponent smokes, flashes and mollies on a map drawn from the data, with a round-time slider and uncertainty halos around each *estimated* landing point |
| **Setup fingerprints** | Named recurring setups: frequency, round win % with a confidence interval, timing band, sites hit |
| **Early tells** | The earliest cast that predicts a setup, e.g. *"smoke Mid before 0:20 → B split 78% (n=9)"* |
| **Operator profiler** | Hold-spot clusters, kill-angle lines, opening-duel record per player and side |
| **What changed** | New and abandoned setups since a patch or over the last N series |
| **Counter-plan cards** | Rule-based prompts, e.g. *"B smokes land 0:20–0:30 → have info utility ready by 0:18"* |
| **Dossier** | One printable page per map (browser → Save as PDF) |

## What makes it different

1. **Landing points, not standing points.** The ability supplement gives cast position,
   aim and velocity. An ability-aware throw model (ballistic projectiles, aim-ray
   placements, map-targeted abilities) estimates *where the utility lands*. Each
   estimate carries a method and a confidence, and the UI labels it "estimated".
   Map-targeted abilities never get a fake point.
2. **Setup fingerprints + tells.** Each round becomes a bag of `kind@zone@time` tokens.
   Rounds are clustered by Jaccard distance into setups, and early tokens are ranked
   by how well they predict a setup: P(setup | token), lift over the base rate, and a
   Wilson score interval. Anything with n < 3 is hidden.
3. **IP-safe maps drawn from the data.** No Riot minimaps. Each map's outline is rebuilt
   from player-position density, so all the art is our own.
4. **Honest numbers.** Sample sizes everywhere. Invalid sessions are excluded, replayed
   maps dropped, and low-rate (~1 Hz) series flagged and down-weighted.
5. **Game Changers as first class.** Same pipeline, GC teams in the picker. GC scouting
   has the fewest existing tools.
6. **No LLM on the data.** Insights are computed, not generated. That makes them
   reproducible, and no licensed data is sent to a third-party API.

## How it works

```
 ../stl-hackathon-2026-grid-starter   (outside the repo, $STL_DATA_DIR, never committed)
   ├── val/series.csv, val/events_*_grid.jsonl.zst
   ├── val-ability-supplements/{seriesId}.jsonl.zst
   └── meta/*.csv
            │  streamed line by line, never decompressed to disk
            ▼
 ┌──────────────── ingest (Python) ─────────────────────────┐
 │ index.py    pick series by team ID (series.csv + meta)   │
 │ gridio.py   sessions, rollbacks, hardened JSONL reader   │
 │ feed.py     rounds, kills, positions                     │
 │ casts.py    supplement ⨝ ability events, quality rules   │
 │ landing.py  ability-aware landing estimate + confidence  │
 └───────────────────────────┬──────────────────────────────┘
                             ▼
       .cache/utilitylens.duckdb   (gitignored; explored in DataGrip)
                             ▼
 ┌──────────────── analytics (pure, unit-tested) ───────────┐
 │ setups.py  bags → clusters → setups → tells (Wilson CI)  │
 │ stats.py   Wilson intervals, quantiles, round clock      │
 │ silhouette / operator / drift / counters                 │
 └───────────────────────────┬──────────────────────────────┘
                             ▼
   FastAPI on 127.0.0.1:8000  →  web/ (TypeScript + Vite + Canvas) → dossier
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
[docs/METHODOLOGY.md](docs/METHODOLOGY.md) · [docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md)

### Example: setup fingerprints in code

```python
from utilitylens.setups import Cast, build_round, fingerprint

rounds = [
    build_round("g1:4", [Cast("smoke", "Mid", 12), Cast("molly", "B-Site", 31)], won=True, site="B"),
    # ... one RoundBag per opponent round on this map and side
]
fp = fingerprint(rounds)
for s in fp.setups:
    print(s.name, s.n, s.win_rate, s.win_ci)    # e.g. "B · smoke Mid 0:10", 9, 0.67, (0.35, 0.88)
for t in fp.tells:
    print(t.describe())                          # "smoke Mid before 0:20 → B · … 78% (n=9)"
```

## What works today

| Area | State |
|---|---|
| Streaming reader: feed sessions, rollbacks, hardened JSONL | ✅ built + tested |
| Index: team lookup by ID/alias, series by team/date/event, low-rate flag | ✅ built + tested (column names marked `# VERIFY:` until probed) |
| Landing model: projectile / aim-ray / map-targeted / self, quality rules | ✅ built + tested |
| Setup fingerprints + tells with Wilson intervals | ✅ core built + tested |
| Ability catalogue loader (validated) | ✅ built + tested |
| Security controls (guards, hooks, CI, API hardening) | ✅ built + tested |
| Feed parser, casts join, `make ingest` → DuckDB | 🚧 Phase 2 |
| Silhouette, Operator profiler, drift, counter cards | 🚧 Phase 3 |
| API endpoints, web UI, dossier | 🚧 Phase 4 |

All tests use **synthetic fixtures only**. No real data appears anywhere in this repo.

## Run it locally

**Requirements:** Python 3.12+, Node 20+, git, `make` (Git Bash on Windows works), ~3 GB disk.

```bash
# 1. Get the GRID data NEXT TO this repo (never inside it), VALORANT only
git clone --filter=blob:none --sparse https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git
cd stl-hackathon-2026-grid-starter && git sparse-checkout set val val-ability-supplements meta && cd ..

# 2. Get UtilityLens
git clone https://github.com/natrajexplore/Utilitylens_cloudxJet.git
cd Utilitylens_cloudxJet
make setup          # venv, deps, git hooks, .env (STL_DATA_DIR=../stl-hackathon-2026-grid-starter)
make check          # lint + tests + data guard: the same checks as CI

# 3. Build the local cache for one opponent and start the app   (Phases 2–4)
make ingest ARGS="--team <team name or id> --since 2025-06-01"
make api            # http://127.0.0.1:8000  (loopback only, by design)
make web            # http://localhost:5173
```

Expected layout:
```
hackathon/
├── stl-hackathon-2026-grid-starter/   ← data clone ($STL_DATA_DIR)
└── Utilitylens_cloudxJet/             ← this repo
```

**Windows:** the Makefile detects Windows and uses `.venv/Scripts/python.exe`. Without
`make`, run each target's commands in Git Bash or PowerShell, or use WSL.

### Commands

| Command | What it does |
|---|---|
| `make setup` | Create venv, install deps, install git hooks, create `.env` |
| `make test` | Run the test suite (synthetic data only) |
| `make lint` | Ruff over `src`, `tests`, `scripts` |
| `make check` | Lint + tests + full data/secret guard (tracked files and history) |
| `make probe SERIES=<id>` | Value-free schema probe of one series: key paths and types only |
| `make ingest ARGS=...` | Build `.cache/utilitylens.duckdb` for a team |
| `make api` / `make web` | Start the local API / web dev server |
| `make guard` | Check staged files for data or secrets (also runs as pre-commit) |

## Security & data protection

The GRID data is licensed for this hackathon only, so the main risk is the data
leaving the laptop. UtilityLens treats that as a security boundary, enforced in four
places:

| Layer | Control |
|---|---|
| **git** | Pre-commit hook blocks data-like files, GRID-shaped JSON and secrets (AWS, GitHub, Anthropic, Slack, Google keys, PEM keys). Pre-push hook scans every path in history |
| **AI agents** | Claude Code hooks block bulk `git add`, `--no-verify`, hook-path overrides, force pushes, decompressing feeds, and writing data-like files into the repo. They **fail closed** |
| **CI** | Full-history guard → lint → tests → `pip-audit`, with read-only permissions |
| **Runtime** | API refuses non-loopback binds; Host allow-list stops DNS rebinding; strict CORS and security headers; series-ID allow-list stops path traversal; data and cache dirs are checked to be outside the repo (symlink- and case-safe); `yaml.safe_load` + schema validation |

Full threat model with each control mapped to its test: **[SECURITY.md](SECURITY.md)**.

## Project layout

```
src/utilitylens/   config · gridio · index · landing · setups · stats · catalogue · api
scripts/           guard_no_data · claude_bash_guard · claude_write_guard · pyrun.sh · probe_schema
tests/             synthetic-fixture unit tests (security, setups, index, landing, guards)
docs/              product spec, architecture, methodology, build plan, assumptions, compliance
web/               TypeScript + Vite + Canvas UI (Phase 4)
.claude/ .junie/   agent rules and hooks: one rulebook (AGENTS.md) shared by both agents
```

## Built with JetBrains + AI agents

| Tool | Role |
|---|---|
| **PyCharm + JetBrains Air (Claude Agent)** | Ingest pipeline, landing model, analytics |
| **Junie** | Unit tests, refactors, data-leak review passes |
| **WebStorm + Air** | TypeScript/Canvas UI, dossier print view |
| **DataGrip** | Exploring the local DuckDB cache, checking aggregates |
| **AGENTS.md / CLAUDE.md / .junie/guidelines.md** | One rulebook (data licence, Riot policy, engineering rules) shared by every agent |

Both agents work under the same guard hooks. The story of teaching agents a data
licence is in [AI_SHOWCASE.md](AI_SHOWCASE.md).

## Data and licence notes

- Data: official GRID esports data from the hackathon starter repo, used only for this
  hackathon under its licence. **No data is stored in this repository.** The app reads
  your local clone through `STL_DATA_DIR` and caches derived tables in `.cache/`
  (gitignored).
- No hosted demo backed by the data (licence). Judges run it locally in ~10 minutes.
- No Riot art: no agent portraits, ability icons, minimaps, logos or audio. Names
  appear as plain text only.
- No player ratings, rankings, betting or monetisation.

## License

[MIT](LICENSE) © 2026 Nataraj Angappan

## Legal

UtilityLens isn't endorsed by Riot Games and doesn't reflect the views or opinions of
Riot Games or anyone officially involved in producing or managing Riot Games
properties. Riot Games, and all associated properties are trademarks or registered
trademarks of Riot Games, Inc.

Not affiliated with or endorsed by Cloud9, GRID or JetBrains; built as a hackathon entry.
