# Assumptions log

Every `# VERIFY:` in code gets a row here. Update the Status after probing real data
with `make probe SERIES=<id>` (or `/probe-data`). Never paste real data values here;
describe shapes and field paths only.

**Probe run 2026-12-07** on three series: one VCT Americas 2025 (low-rate), one
VALORANT Masters 2025, one Game Changers 2026. Also `2890336` (the README's two-session
file) for session splitting, and `probe_schema.py --csv` for the index tables.
The corpus holds 857 VALORANT series: 2025 = VCT + GC, 2026 = Game Changers only.

| # | Assumption | Where | Status | Finding |
|---|---|---|---|---|
| A1 | Player positions live at `seriesState.games[].teams[].players[].position {x,y}` | feed.py | **verified** | Exact path. 2D only (`x`,`y`), no `z`. Also on event actors/targets at `actor.state.game.position` |
| A2 | `player-killed-player` events carry the weapon somewhere in actor/target state or the event | feed.py | **verified (indirect)** | No explicit weapon field. The weapon is the key that increments in `actor.stateDelta.round.weaponKills.<weapon>`. Opening kill: `actor.stateDelta.round.firstKill` |
| A3 | Round number and per-team side can be read from `game-started-round` + state | feed.py | **verified** | Rounds are segments: `seriesState.games[].segments[]` with `type`, `sequenceNumber`, `teams[].side`, `teams[].won`, `teams[].winType`. `game-started-round` actor = the game. Freeze time: `round-started-freezetime` / `round-ended-freezetime` events |
| A4 | Session boundaries are marked by a `grid-started-feed` event type | gridio.py | **verified** | One per session. `2890336` splits into sessions 0 and 1 as the README describes. `grid-ended-feed` closes each session |
| A5 | Rolled-back game IDs come from `series-!started-game` events (target.id) | gridio.py | **verified (docs)** | Starter README confirms the event and that it targets the game ID. Not present in the three probed series (rare by design) |
| A6 | Operator purchases/holds are visible via inventory/loadout in player state | operator.py | **verified** | `state.game.inventory.items[]` with `name`, `equipped`, `stashed`, `quantity`; also `loadoutValue` |
| A7 | Spike plant site is visible on plant events or state | feed.py | **wrong** | `player-completed-plantBomb` targets an objective (`target.state.type`, `completionCount`) with no site field. **Infer the site from the planter's position** (`actor.state.game.position`) against coach zones / site clusters, and label it inferred |
| A8 | Launch speeds / max ranges per ability (initial guesses, to calibrate) | abilities.yaml | open | Calibrate in Phase 2.4 against `player-damaged-player` (damage sources: `state.round.damageDealtSources[].source.name`) |
| A9 | Map bounds at `seriesState.games[].map.bounds` | silhouette.py | **verified** | `games[].map.bounds.{min,max}.{x,y}`, plus `map.id`, `map.name` |
| A10 | `val/series.csv` has columns `series_id`, `event`, `scheduled_start` (ISO-8601, date first) | index.py | **verified** | Columns: `series_id, event, stage, scheduled_start, teams, file, ability_supplement`. `scheduled_start` shape `YYYY-MM-DDTHH:MM:SSZ` |
| A11 | `meta/games.csv` has `series_id`, `team1_id`, `team2_id`, `session_valid` (+ `title`) | index.py | **verified** | All present, plus `game_id, map, patch, winner_team_id, team{1,2}_side, session`. `session_valid` vocabulary is `True`/`False`. File mixes titles (`val`, `lol`), so the title filter is needed |
| A12 | `meta/teams.csv` has `team_id`, `name`, `other_names` (separator `\|`), `title` | index.py | **corrected** | Columns verified. Separator is `"; "`, not `\|` (fixed in code). Most teams have no other names |
| A13 | 5 s token buckets, 0:20 tell cutoff and Jaccard threshold 0.6 give interpretable setups (n ≥ 3) | setups.py | open | Tune on held-out series (Phase 3.2) |
| A14 | `includesFullState: true` ⇒ the event carries a complete `seriesState` | gridio.py | **wrong** | Feed start/end events are full-flagged but carry **no** `seriesState`. They used to overwrite the last real snapshot. `last_full_state()` and the probe now skip them (regression test added) |
| A15 | Low-rate series are VCT Americas 2025 | index.py | **verified** | Supplement README: VCT Americas 2025 (Kickoff, Stage 1, Stage 2) sample at 1 Hz, and their quality window widens to 1200 ms. No per-record flag exists, so the event heuristic matches exactly the 106 Americas series |
| A16 | Supplement fields match `landing.py` | landing.py | **verified** | `interpolated`/`frame_before`/`frame_after` each with `position`, `view`, `velocity` (x,y,z); `offset_ms` on frames; `quality`; `in_grid`; `grid_event_id`; `ability`; `slot`; `charges_consumed`. Velocity components may be int or float. The landing code casts to float |
| A17 | Round lifecycle: `game-started-round` (actor = game, target = round, `target.state.sequenceNumber`, `target.state.teams[].{id,side}`) → `round-ended-freezetime` (actor = round) → `team-won-round` (actor = team, `actor.state.round.winType`) → `game-ended-round` (target = round) | feed.py | **verified** | Probe 2026-12-07 (Phase 2.1). Same order in every series probed. `t_in_round` is measured from freeze end |
| A18 | Kill events say which game/round they belong to | feed.py | **wrong** | `actor.state.game.id` and `actor.stateDelta.round.id` on `player-killed-player` hold the **player** id. The parser takes game/round from the open round instead. Killer/victim team: `actor/target.state.teamId`; positions: `actor/target.state.game.position`; opening: `actor.stateDelta.round.firstKill` (exactly one per round, always the first kill) |
| A19 | Positions are available often enough to sample every 2 s | feed.py | **verified** | Almost every event carries a `seriesState` listing all 10 players with `position` and `alive`; samples are taken from it for the current game id |
| A20 | Round ids are unique within a series | feed.py | **wrong** | Round ids repeat across games. Always key a round by `(game_id, round_id)` |
| A21 | `meta/rosters.csv` gives team and agent per (game, player) | casts.py | **verified** | Columns include `game_id, team_id, side, player_id, character_name` (+ `title`, `session`). Every kept cast in 4 probed series found its team and agent |
| A22 | The supplement frame gap identifies 1 Hz series | casts.py | **verified** | On `ok` records, a gap > 600 ms flags low-rate. That matched every cast of the VCT Americas series and none in the others. Non-`ok` records fall back to the series flag, because a large gap there usually means the caster died |
| A23 | Every `in_grid` cast falls inside a round of its game | casts.py | **mostly** | 16–26 % of kept casts are in the buy phase (negative `t_in_round`): kept, since pre-placed utility is part of a setup. In one game of the two-session file, about 2 % of casts fall in ~1 s gaps between `game-ended-round` and the next `game-started-round`. They are dropped and counted (`drop_no_round`) rather than guessed |
