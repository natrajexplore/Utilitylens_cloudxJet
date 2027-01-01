# UtilityLens

**See the opponent's utility before they throw it.**

[![ci](https://github.com/natrajexplore/Utilitylens_cloudxJet/actions/workflows/ci.yml/badge.svg)](https://github.com/natrajexplore/Utilitylens_cloudxJet/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)
![Built with JetBrains](https://img.shields.io/badge/built%20with-PyCharm%20%C2%B7%20Junie%20%C2%B7%20DataGrip-black.svg)
![Data stays local](https://img.shields.io/badge/data-stays%20on%20your%20laptop-orange.svg)

UtilityLens is a VALORANT scouting tool for **pro and Game Changers coaching staff**.
It turns GRID event feeds and the ability-position supplement into an opponent's
recurring utility setups, the early "tells" that go with them, Operator tendencies and
a printable one-page dossier per map.

Built for **Cloud9 x JetBrains: Sky's The Limit 2026**, Category 1 (VALORANT / Game
Changers), with PyCharm, Junie, DataGrip and Claude Code.
How the AI workflow was used: [AI_SHOWCASE.md](AI_SHOWCASE.md).

> **Status: feature-complete, hardening.** The full coach workflow runs locally on real
> data: ingest → DuckDB cache → analytics → API → web app → printable dossier
> (396 tests, all synthetic). [Watch the 2-minute demo video](https://youtu.be/20tBG9YYzhk). See
> [What works today](#what-works-today) and the [roadmap](#roadmap).

**Contents:**
[Problem](#the-problem) ·
[Features](#what-the-coach-gets) ·
[What's different](#what-makes-it-different) ·
[How it works](#how-it-works) ·
[Verified against real data](#verified-against-real-data) ·
[What works today](#what-works-today) ·
[Run it](#run-it-locally) ·
[Security](#security--data-protection) ·
[JetBrains + AI](#built-with-jetbrains--ai-agents) ·
[Roadmap](#roadmap) ·
[FAQ](#faq)

### For judges: a 60-second tour

| If you want to see… | Open |
|---|---|
| How agents were taught a data licence | [AGENTS.md](AGENTS.md) → [scripts/claude_bash_guard.py](scripts/claude_bash_guard.py) → [AI_SHOWCASE.md](AI_SHOWCASE.md) |
| The "probe before you code" discipline | [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md): 30 assumptions, 7 proven **wrong** by probing or held-out tests before any result relied on them |
| The analytics idea | [src/utilitylens/setups.py](src/utilitylens/setups.py) (fingerprints + tells) and [src/utilitylens/landing.py](src/utilitylens/landing.py) (throw model) |
| Real-data parsing | [src/utilitylens/feed.py](src/utilitylens/feed.py) + [tests/test_feed.py](tests/test_feed.py) |
| Tuning on real data, and its limits | [docs/METHODOLOGY.md](docs/METHODOLOGY.md) → "Tuning the setup clustering" + [scripts/tune_setups.py](scripts/tune_setups.py) |
| The app | `make app` → http://127.0.0.1:8000 ([src/utilitylens/scout.py](src/utilitylens/scout.py) serves every screen; UI in [web/src](web/src)) |
| Security posture | [SECURITY.md](SECURITY.md): threats T1–T14, each mapped to a control and a test |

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
| **Setup fingerprints** | Named recurring setups: frequency, round win % with a confidence interval, timing band, sites hit, and the exact rounds to check on video |
| **Early tells** | The early casts that go with each setup, with how often and the sample size. They describe past rounds; they are not a forecast |
| **Operator profiler** | Hold-spot clusters, kill-angle lines, opening-duel record per player, Operator rounds by side |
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
   by how closely they go with a setup: P(setup | token), lift over the base rate, and a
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

### Example: parsing a feed

```python
from utilitylens.config import val_feed_path
from utilitylens.feed import Kill, PositionSample, Round, parse_feed

for rec in parse_feed(val_feed_path(series_id), series_id):   # streams; never decompresses to disk
    if isinstance(rec, Round):           # game, number, map, sides, winner, win type, timings
        ...
    elif isinstance(rec, Kill):          # t_in_round, killer/victim + teams, weapon, positions, opening
        ...
    elif isinstance(rec, PositionSample):  # one per player per 2 s of the action phase
        ...
```

Rolled-back games are dropped per feed session; a round cut off by a session break is
yielded with `complete=False`, so it never counts as a result by accident.

## Verified against real data

Every field the code reads was first checked with a **value-free probe**
(`make probe`): it prints key paths and types, never values, so it's safe in agent
transcripts. Guesses stay marked `# VERIFY:` until a probe confirms them. The full log
is [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md); these five guesses turned out to be
**wrong**, and each would have quietly corrupted results:

| # | The plausible guess | What the data actually does | How UtilityLens handles it |
|---|---|---|---|
| A14 | `includesFullState: true` means the event has a full snapshot | Feed start/end events are flagged full but carry **no** state | Skipped. They had been silently wiping the last real snapshot (regression test added) |
| A18 | A kill's `game.id` / `round.id` say which game and round it belongs to | Those fields hold the **player's** id | Kills are attached to the round currently open in the stream |
| A20 | Round ids are unique within a series | Round ids **repeat** across games | Rounds are always keyed by `(game_id, round_id)` |
| A8 | A ballistic arc from launch speed predicts where thrown utility lands | On held-out series, a plain **heading + fitted distance** beat the arc for every damaging projectile | Calibrated distances adopted for 8 abilities: 6.6–10.3 m median error vs 15–25 m for “at the caster” |
| A7 | Spike plants record the site | There is **no** site field | The site is inferred from the planter's position and labelled "inferred" |

Also verified: 2D positions in centimetres, the round lifecycle and freeze-time
markers, the weapon (the single changed key in the killer's per-round `weaponKills`),
exactly one opening kill per round, Operator detection via inventory, and the
supplement fields the landing model uses. One limit worth knowing for the demo: the
2026 data is Game Changers only, and VCT/Masters series are from 2025.

## What works today

| Area | State |
|---|---|
| Streaming reader: feed sessions, rollbacks, hardened JSONL | ✅ built + tested |
| Index: team lookup by ID/alias, series by team/date/event, low-rate flag | ✅ built + tested, columns verified |
| **Feed parser:** rounds, kills, 2 s position samples | ✅ built + tested, smoke-tested on real series |
| **Casts join:** supplement ⨝ rounds ⨝ rosters, quality rules, low-rate weighting | ✅ built + tested, smoke-tested on real series |
| **Landing model:** wired to the catalogue; damaging projectiles **calibrated against damage events** (holdout median error 6.6–10.3 m vs 15–25 m baseline) | ✅ built + tested |
| **Setup fingerprints + tells** on real rounds, clustering **tuned with a split-half check** (A13: 4.5 setups per map-side, 78 % of rounds covered, 60 % of the other half's rounds explained) | ✅ built + tested |
| **Data-drawn maps:** silhouette from position density (adaptive grid, blur, cleanup) → PNG; **bomb sites inferred** from plant positions | ✅ built + tested |
| **Operator profiler:** Operator rounds from round loadouts (91 % of Operator kills match an Operator loadout), opening duels, hold spots + kill angles | ✅ built + tested |
| **What changed** (last N series or latest patch) and **counter-plan cards** (deterministic, with evidence) | ✅ built + tested |
| **API + web app:** FastAPI on loopback; Utility Atlas (time window, kind toggles, halos), Setups, Operator, What changed, Counter plan; **zone editor**; printable **dossier** (one page per map, tested with Chrome print-to-PDF) | ✅ built + tested |
| **Ability catalogue:** 111 abilities (100 % of ids in the data), throw method + utility kind, validated loader | ✅ built + tested (throw speeds await calibration) |
| Security controls (guards, hooks, CI, API hardening) | ✅ built + tested |
| **`make ingest` → DuckDB:** incremental, one transaction per series, progress + summary | ✅ built + tested (one team's season: 19 series in 90 s) |
| Junie tasks: feed tests (1.3), data-safety review (2.6), property tests (3.6) | ✅ done |
| DataGrip sanity check of the cache | 🚧 in progress |

**396 tests, all on synthetic fixtures.** No real data appears anywhere in this repo.
On real feeds the parser takes about 1–5 s per series. Smoke-test checks (counts only):
every round has a winner and both sides, 100% of kills have positions, and 94–98% have
a weapon (the rest are ability kills).

## Run it locally

**Requirements:** Python 3.12+, Node 20+, git, ~3 GB disk. `make` is optional (see "Without make").

```bash
# 1. Get the GRID data NEXT TO this repo (never inside it), VALORANT only
git clone --filter=blob:none --sparse https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git
cd stl-hackathon-2026-grid-starter && git sparse-checkout set val val-ability-supplements meta && cd ..

# 2. Get UtilityLens
git clone https://github.com/natrajexplore/Utilitylens_cloudxJet.git
cd Utilitylens_cloudxJet
make setup          # venv, deps, git hooks, .env (STL_DATA_DIR=../stl-hackathon-2026-grid-starter)
make check          # lint + tests + data guard: the same checks as CI

# 3. Build the local cache for one opponent (~5 s per series), then start the app
make ingest ARGS="--team <team name or id> --since 2025-06-01"
make app            # builds the web UI once, then serves everything at http://127.0.0.1:8000
```

Open **http://127.0.0.1:8000**, pick the opponent and a map. For UI development, run
`make api` and `make web` (Vite dev server on http://127.0.0.1:5173) instead of `make app`.

#### Without make (e.g. plain Windows)
`make` isn't installed by default on Windows. Run the same steps by hand in **Git Bash**
(it comes with Git for Windows; Windows PowerShell 5.1 doesn't accept `&&`). On
macOS/Linux use `.venv/bin/python`. Do step 1 and the clone above first, then:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
cp .env.example .env                         # edit STL_DATA_DIR if the data is elsewhere
sh scripts/install_git_hooks.sh              # optional for judges: data-leak guard hooks
.venv/Scripts/python -m pytest -q            # 396 synthetic tests
.venv/Scripts/python -m utilitylens.ingest --team "<team name or id>" --since 2025-06-01
cd web && npm ci && npm run build && cd ..
.venv/Scripts/python -m utilitylens.api      # http://127.0.0.1:8000
```

#### Timings (measured Dec 7 2026 on a Windows laptop, fresh folder; a fresh GitHub clone gave similar times)
| Step | Time |
|---|---|
| venv + `pip install -e ".[dev]"` | 2 min 40 s |
| Tests (382 at the time; now 396) | 30 s |
| Ingest, 7 series (364 rounds) | 42 s (5.8 s per series); a full season of 19 series: 90 s |
| Web build (`npm ci` + build) | 15 s |
| First screen (Utility Atlas) | 1.4 s; other screens < 0.1 s; 4-map dossier 1.0 s |
| Dossier → PDF (Chrome print) | 4 pages in ~4 s |

Expected layout:
```
hackathon/
├── stl-hackathon-2026-grid-starter/   ← data clone ($STL_DATA_DIR)
└── Utilitylens_cloudxJet/             ← this repo
```

**Windows:** the Makefile detects Windows and uses `.venv/Scripts/python.exe`. Without
`make`, use the Git Bash steps above, or WSL.

### Commands

| Command | What it does |
|---|---|
| `make setup` | Create venv, install deps, install git hooks, create `.env` |
| `make test` | Run the test suite (synthetic data only) |
| `make lint` | Ruff over `src`, `tests`, `scripts` |
| `make check` | Lint + tests + full data/secret guard (tracked files and history) |
| `make probe SERIES=<id>` | Value-free schema probe of one series: key paths and types only |
| `make ingest ARGS=...` | Build `.cache/utilitylens.duckdb` for a team (`--team`, `--since`, `--event`, `--series`, `--force`, `--cached`); incremental, re-runs skip cached series, older-schema series are rebuilt |
| `make app` | Build the web UI and serve app + API at http://127.0.0.1:8000 |
| `make api` / `make web` | Start the local API / Vite dev server (UI development) |
| `make demo-export` / `make demo-view` | Write the static demo (3 teams, finished results only) to `.cache/demo/` / open it at http://127.0.0.1:8080. Uploads nothing |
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
src/utilitylens/   ingest: config · gridio · index · feed · casts · catalogue · landing · calibrate · ingest
                   analytics: silhouette · setups · sites · labels · operator_profile · drift · counters · stats
                   serving: store (read-only DuckDB) · scout (one function per screen) · api
scripts/           guard_no_data · claude_bash_guard · claude_write_guard · pyrun.sh · probe_schema · calibrate_landing · tune_setups
tests/             synthetic-fixture unit tests, incl. a synthetic DuckDB cache for the API and edge cases
docs/              product spec, architecture, methodology, build plan, assumptions, compliance
web/               TypeScript + Vite + Canvas UI: atlas, setups, Operator, what changed, counter plan, dossier
.claude/ .junie/   agent rules and hooks: one rulebook (AGENTS.md) shared by both agents
```

## Built with JetBrains + AI agents

| Tool | Role |
|---|---|
| **PyCharm + Junie** | Feed-session, rollback and property tests; data-safety review and fixes |
| **DataGrip** | Checking row counts and joins in the local DuckDB cache |
| **Claude Code** | Ingest pipeline, landing model, analytics, API, web app |
| **AGENTS.md / CLAUDE.md / .junie/guidelines.md** | One rulebook (data licence, Riot policy, engineering rules) shared by every agent |

Both agents work under the same guard hooks. The story of teaching agents a data
licence is in [AI_SHOWCASE.md](AI_SHOWCASE.md).

## Roadmap

| Phase | Dates (2026–27) | Scope | State |
|---|---|---|---|
| S · Security | Dec 6 | Fail-closed guards, hooks, CI, API hardening | ✅ |
| 1 · Learn the data | Dec 6–10 | Value-free probe, assumptions log, index | ✅ |
| 2 · Ingest | Dec 10–15 | Feed parser ✅ · casts join ✅ · catalogue ✅ · landing v1 ✅ · `make ingest` ✅ | ✅ (DataGrip check in progress) |
| 3 · Analytics | Dec 15–21 | Silhouette ✅ · setups + tells tuned ✅ · Operator ✅ · drift ✅ · counters ✅ | ✅ |
| 4 · API + UI | Dec 21–29 | FastAPI endpoints ✅ · Canvas atlas ✅ · zone editor ✅ · dossier ✅ | ✅ |
| 5 · Hardening | Dec 29–Jan 4 | Fresh-folder test ✅ · timings ✅ · compliance audit ✅ · edge cases ✅ | ✅ (IDE evidence + screenshots: human) |
| 6–7 · Story + submit | Jan 4–11 | Demo video ✅ · methodology · Devpost | ⏳ |

Task-level detail: [docs/BUILD_PLAN.md](docs/BUILD_PLAN.md).

## FAQ

**Is there a hosted demo?** Not live yet. It will be a small read-only site with finished
results for three teams, which the organisers allow; no GRID files or database go online. The
full app runs on your machine, and setup takes about 10 minutes.

**Are the landing points real?** They are **estimates**. The data has cast position,
aim and velocity, not where the utility lands. Every estimate shows its method and
confidence, and the UI labels it "estimated".

**Why not ask an LLM to summarise the opponent?** Results have to be reproducible and
traceable to rounds, and the licensed data must not go to a third-party API. Every
insight is computed and shows its sample size.

**Does it work for Game Changers teams?** Yes. It is the same pipeline and the same
picker, and all of the 2026 data is Game Changers.

**Why do some numbers show "n < 3: hidden"?** A pattern seen twice is an anecdote, not
a tendency. We'd rather show nothing than mislead a coach.

## Data and licence notes

- Data: official GRID esports data from the hackathon starter repo, used only for this
  hackathon under its licence. **No data is stored in this repository.** The app reads
  your local clone through `STL_DATA_DIR` and caches derived tables in `.cache/`
  (gitignored).
- No hosted API or database. The planned hosted demo contains finished results only, for three
  teams. The full app runs locally in ~10 minutes.
- No Riot art: no agent portraits, ability icons, minimaps, logos or audio. Names
  appear as plain text only.
- No player ratings, rankings, betting or monetisation.

## License

[MIT](LICENSE) © 2026 Nataraj Angappan

MIT covers this project's original code and documentation only, not the GRID data. Values
fitted to or computed from the data are **not covered by MIT; provided for hackathon
demonstration only under Section 4(b)** of the data licence. [NOTICE.md](NOTICE.md) lists them.

## Legal

UtilityLens isn't endorsed by Riot Games and doesn't reflect the views or opinions of
Riot Games or anyone officially involved in producing or managing Riot Games
properties. Riot Games, and all associated properties are trademarks or registered
trademarks of Riot Games, Inc.

Not affiliated with or endorsed by Cloud9, GRID or JetBrains; built as a hackathon entry.
