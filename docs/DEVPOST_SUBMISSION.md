# Devpost submission (text as saved on Devpost, 2027-01-01)

**Status:** saved as a draft, not submitted. Left for the human: choose the country, accept
the terms, press **Submit project**. Editable on Devpost until Jan 13 2027, 00:30 IST.
Match numbers used on Devpost are left out here, as in `DEMO_VIDEO_SCRIPT.md`.

| Field | Value |
|---|---|
| Project name | UtilityLens |
| Elevator pitch | See the opponent's utility before they throw it. VALORANT scouting for VCT and Game Changers coaches. |
| Category | Category 1 (VAL/GC) |
| Submitter type | Individual |
| New or existing | New (repository created December 6, 2026) |
| Repo | https://github.com/natrajexplore/Utilitylens_cloudxJet (MIT) |
| Video | https://youtu.be/20tBG9YYzhk |
| Working demo or build | https://github.com/natrajexplore/Utilitylens_cloudxJet#run-it-locally (replace with the hosted demo once it is live) |
| JetBrains tools | Junie, PyCharm, DataGrip |
| Junie used? | Yes, briefly (three logged tasks) |
| JetBrains Air used? | Left blank (optional question) |
| AI tools | JetBrains Junie (in PyCharm) and Claude Code (Claude Opus 5.5 and 5.6, in a terminal) |
| Bonus prize | Yes: https://github.com/natrajexplore/Utilitylens_cloudxJet/blob/main/AI_SHOWCASE.md |
| Built with | python, typescript, fastapi, duckdb, scikit-learn, vite, pycharm, junie, datagrip, claude-code, grid |
| Images | Title card as thumbnail; Utility Atlas, Setups, What changed and Operator, all cut from the public video |

## Project story

### Inspiration
Analysts lose hours to video review learning an opponent's utility habits. This year's GRID
set includes ability-position data, which made it possible to ask two questions of the data
directly: where does their utility land, and what usually goes with it?

### What it does
UtilityLens is a scouting tool for VALORANT coaches and analysts, for VCT and Game Changers
teams alike. Pick an opponent, a map and a side:
- **Utility Atlas:** estimated landing points of smokes, flashes, mollies and other utility on
  a map drawn from the data, with a round-time slider and halos that show uncertainty.
- **Setups and early tells:** recurring setups with how often they happen, round win % with a
  confidence interval, the early casts that go with them, and the exact rounds to check on video.
- **Operator profiler:** who buys the Operator and on which side, hold spots, kill-angle lines
  and opening duels.
- **What changed:** setups that are new or gone in the last few series, or since a patch.
- **Counter plan:** rule-based prompts built from these patterns, each with its evidence.
- **Dossier:** a printable brief, one page per map.

**Example:** the "What changed" finding from the demo video, with the numbers spoken there.

### How it was built
- **PyCharm with Junie:** Junie wrote the feed-session, rollback and property tests, fixed a
  parser bug it found on the way, and ran a data-safety review (8 findings, 5 fixed).
- **DataGrip:** SQL checks on the local DuckDB cache: row counts, and that every kill joins to
  a round.
- **Claude Code**, in a terminal, for most of the implementation: ingest, landing model,
  analytics, API and web app.
- **One rulebook for every agent** (`AGENTS.md`, `CLAUDE.md`, `.junie/guidelines.md`), plus git
  hooks that block licensed data from being committed.
- **Data:** GRID VALORANT event feeds, the ability-position supplement and the meta tables.
- **Stack:** Python, FastAPI, DuckDB and scikit-learn; TypeScript, Vite and Canvas.

### Challenges
Partial state updates, replayed maps, position data at 1 Hz in some events and 5 Hz in others,
and abilities whose landing point can't be worked out from aim because the player targets them
on the map. Those are shown as "landing unknown" instead of guessed.

### Accomplishments
- Landing estimates for calibrated abilities: 6.6–10.3 m median error on held-out series,
  against 15–25 m when plotting where the caster stood.
- One team's season (19 series) loads in about 90 seconds, and the first screen opens in about
  1.4 seconds.
- 396 automated tests, all on synthetic data. No match data is stored in the repo.

### What we learned
Test guesses against the data before building on them. 7 of 30 logged assumptions turned out
wrong, including the ballistic throw model and the first clustering settings, which found no
setups at all.

### Limits
Landing points are estimates, and sites are inferred from where the spike is planted. Early
tells describe past rounds; they are not forecasts. The setups have not been checked against
match video yet.

### What's next
Live mode during a series, team-shared zone libraries, and a mirror view of your own team.

The story ends with a "Run it locally" link, the source-data line and the Riot disclaimer.

## JetBrains tools explanation (required field)
- **PyCharm:** the IDE the Junie work was done in. Shareable project files are in `.idea/`.
- **Junie** did three tasks: (1) synthetic tests for feed sessions and rolled-back games, where
  it found and fixed a parser failure on files that start with a blank line; (2) a data-safety
  review with 8 findings, 5 fixed with regression tests and 3 left on purpose with reasons;
  (3) property-style tests (50 generated cases) for setup fingerprints and "what changed".
- **DataGrip:** SQL checks on the local DuckDB cache (row counts, kills join to rounds).
- **Outside JetBrains:** Claude Code in a terminal wrote most of the implementation.

## Testing instructions
The steps in README → "Run it locally", with the team from the video:
`make ingest ARGS="--team 53638 --since 2026-01-01"`, then **Game Changers only**,
Made In Brazil, haven, Attack.

## Methodology write-up
A short version of `METHODOLOGY.md`, with a link to the full file.

## Change on Devpost before the deadline
- [ ] Hosted demo live: put its link in the "working demo" field and in "Try it out".
- [ ] VOD spot-check done: replace the "not been checked against match video yet" sentences
      (project story and methodology).
