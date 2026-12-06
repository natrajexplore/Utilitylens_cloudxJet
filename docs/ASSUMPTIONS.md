# Assumptions log

Every `# VERIFY:` in code gets a row here. Update the Status after probing real data
with `make probe SERIES=<id>` (or `/probe-data`). Never paste real data values here;
describe shapes and field paths only.

| # | Assumption | Where | Status | Finding |
|---|---|---|---|---|
| A1 | Player positions live at `seriesState.games[].teams[].players[].position {x,y}` | feed.py | open | |
| A2 | `player-killed-player` events carry the weapon somewhere in actor/target state or the event | feed.py | open | |
| A3 | Round number and per-team side can be read from `game-started-round` + state | feed.py | open | |
| A4 | Session boundaries are marked by a `grid-started-feed` event type | gridio.py | open | |
| A5 | Rolled-back game IDs come from `series-!started-game` events (target.id) | gridio.py | open | |
| A6 | Operator purchases/holds are visible via inventory/loadout in player state | operator.py | open | |
| A7 | Spike plant site is visible on plant events or state | feed.py | open | |
| A8 | Launch speeds / max ranges per ability (initial guesses, to calibrate) | abilities.yaml | open | |
| A9 | Map bounds at `seriesState.games[].map.bounds` | silhouette.py | open | |
| A10 | `val/series.csv` has columns `series_id`, `event`, `scheduled_start` (ISO-8601, date first) | index.py | open | |
| A11 | `meta/games.csv` has `series_id`, `team1_id`, `team2_id`, `session_valid` (+ `title`) | index.py | open | |
| A12 | `meta/teams.csv` has `team_id`, `name`, `other_names` (separator `\|`), `title` | index.py | open | |
| A13 | 5 s token buckets, 0:20 tell cutoff and Jaccard threshold 0.6 give interpretable setups (n ≥ 3) | setups.py | open | tune on held-out series (Phase 3.2) |
