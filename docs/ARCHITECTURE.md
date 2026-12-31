# UtilityLens — architecture

```
 ../stl-hackathon-2026-grid-starter   (outside repo, $STL_DATA_DIR, never committed)
   ├── val/series.csv, val/events_*_grid.jsonl.zst
   ├── val-ability-supplements/{seriesId}.jsonl.zst
   └── meta/*.csv
            │  streamed line by line (utilitylens.gridio)
            ▼
 ┌──────────────── ingest (Python, PyCharm) ────────────────┐
 │ index.py   choose series from series.csv + meta           │
 │ feed.py    sessions, rollbacks, rounds, kills, positions  │
 │ casts.py   supplement ⨝ player-used-ability (grid_event_id)│
 │ landing.py ability-aware landing estimate + confidence    │
 └───────────────────────────┬──────────────────────────────┘
                             ▼
       .cache/utilitylens.duckdb  (gitignored; explore in DataGrip)
                             ▼
 ┌──────────────── analytics (pure functions) ──────────────┐
 │ silhouette.py  map raster from position density           │
 │ setups.py      round utility bags → clusters → tells      │
 │ sites.py       bomb sites inferred from plants            │
 │ labels.py      coach-readable zone names (display)        │
 │ operator_profile.py  OP rounds, duels, hold spots         │
 │ drift.py       recent vs baseline ("what changed")        │
 │ counters.py    rule-based counter-plan cards              │
 └───────────────────────────┬──────────────────────────────┘
                             ▼
      store.py (read-only SQL) → scout.py (one function per screen)
                             ▼
      FastAPI (localhost:8000)  →  web/ (TypeScript + Vite + Canvas)
                                     └── /dossier print view
```

## Tables (DuckDB, built by `make ingest`)
Schema lives in one place: `ingest.TABLES` (DDL and inserts are generated from it).
Rounds are keyed by `(game_id, round_id)`: round ids repeat across games (A20).

| Table | Key columns |
|---|---|
| `series` | series_id, event, stage, scheduled_start, has_supplement, low_rate, ingested_at |
| `games` | game_id, series_id, map, patch, session, session_valid, team1_id, team2_id, winner_team_id |
| `rounds` | series_id, session, game_id, round_id, round_no, map, start/freeze_end/end ts, winner_team_id, win_type, team_a/b id + side, complete |
| `kills` | game_id, round_id, round_no, t_round_s, killer/victim id + team, weapon, killer_x/y, victim_x/y, is_opening, is_teamkill |
| `casts` | cast_id, game_id, round_id, t_round_s, player_id, team_id, agent, side, ability, slot, category, kind, x/y/z, vx/vy/vz, view_x/y/z, quality, source, low_rate, weight, land_x, land_y, land_method, land_conf |
| `pos_samples` | game_id, round_id, map, t_round_s, player_id, team_id, x, y, alive (every 2 s of the action phase) |
| `plants` | game_id, round_id, t_round_s, planter_id, team_id, x, y |
| `loadouts` | game_id, round_id, player_id, team_id, primary_weapon (at freeze end) |
| `ingest_log` | series_id, ingested_at, seconds, row counts, casts_dropped, schema_version |

`t_round_s` is seconds since freeze end (negative = buy phase). Coach zones live in `.cache/zones.json`, not in DuckDB. Ingest is incremental by
series id and writes each series in one transaction; `--force` replaces a series.

All `# VERIFY:` field paths in code must be confirmed with `scripts/probe_schema.py`
before the ingest is trusted. Record findings in `docs/ASSUMPTIONS.md`.

## Landing model (landing.py)
Abilities fall into categories, kept in `src/utilitylens/abilities.yaml`
(filled in Phase 2 from the ability IDs found in the data):
- `projectile`: thrown/launched. Ballistic estimate from interpolated position, view
  × launch speed + caster velocity, gravity, ground ≈ cast z. Launch speed per ability
  is a parameter, then **calibrated** against GRID damage events for damaging
  abilities (mollies), as the supplement README suggests.
- `aim_ray`: placed along the aim line up to a max range → point at range or the
  first density-wall hit on the silhouette.
- `map_targeted`: placed from a map view, so aim says nothing. Show cast position
  and an "unknown landing" marker; never fake a point.
- `self`/`other`: plotted at the caster.
Each estimate carries `land_method` and `land_conf` (0–1). The UI shows the
uncertainty as halo size and says "estimated" in the legend.

## Setup fingerprints (setups.py)
1. Per (team, game, round): bag of tokens `category@zone@timebucket`
   (zones = coach zones, else 15 m cells; 10 s buckets; casts up to 0:45; A13).
2. Jaccard distance between bags → agglomerative clustering (threshold tuned on a
   held-out set of series; aim for interpretable clusters with n ≥ 3).
3. A setup = cluster → frequency, win %, timing band, site (from plant data if present).
4. Tells: for each token seen before t=20 s, P(setup | token) and lift; report the best
   tells with n and a Wilson interval. Hide anything with n < 3.

## Security / licence controls
Full threat model, with each control mapped to its test: [`SECURITY.md`](../SECURITY.md).
- `scripts/guard_no_data.py`: data + secret guard. Runs in pre-commit (staged content),
  pre-push (full history), Claude hooks and CI.
- Claude PreToolUse hooks (`.claude/settings.json`, launched via `scripts/pyrun.sh`):
  Bash guard (bulk adds, hook bypass, force push, decompression) and Write/Edit guard.
  Both fail closed.
- `.gitignore` carries the starter repo's recommended lines plus `.cache/`, `.env`.
- The API refuses non-loopback binds and checks the Host header (DNS rebinding).
- Hosted demo: `make demo-export` runs the same `Scout` functions for a few teams and writes
  static JSON and map images to `.cache/demo/`. No server or cache goes online.

## If data gets committed
Stop. Don't push. If not pushed: `git reset HEAD~1` and remove the file. If pushed:
tell the human immediately, rewrite history with `git filter-repo --path <file>
--invert-paths`, force-push, and check that GitHub no longer shows it.
