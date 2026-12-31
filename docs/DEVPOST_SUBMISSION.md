# Devpost submission draft (copy into the form; update the blanks)

**Project name:** UtilityLens
**Tagline:** See the opponent's utility before they throw it. VALORANT scouting for VCT and Game Changers coaches.
**Category:** Category 1 (VAL/GC): VALORANT Tactical Scouting, Utility Placement & Operator Profiler
**Bonus:** Best AI-Powered Workflow Story → `https://github.com/natrajexplore/Utilitylens_cloudxJet/blob/main/AI_SHOWCASE.md`
**Repo:** `https://github.com/natrajexplore/Utilitylens_cloudxJet` (MIT)
**Video:** `https://youtu.be/<id>`
**Demo:** `https://<demo link>` (add once live) · **Full app:** repo README → "Run it locally"

## Inspiration
Analysts lose hours to VOD review learning an opponent's utility habits. The new ability-
position data in this year's GRID set made it possible to answer "where does it land,
and what comes next?" directly.

## What it does
- **Utility Atlas:** estimated landing points of smokes, flashes and mollies on a
  data-drawn map with a round-time slider and confidence halos.
- **Setup fingerprints and tells:** recurring setups with frequency, win % and the early
  casts that go with them.
- **Operator profiler:** hold spots, angle lines, opening duels, Operator rounds by side.
- **What changed:** new or abandoned setups since a patch.
- **Dossier:** printable one-page brief per map.
Works for VCT and Game Changers teams alike.

## How we built it (JetBrains tools)
- **PyCharm** with **Junie** for the feed-session, rollback and property tests, and for a
  data-safety review that found and fixed real gaps.
- **DataGrip** to check row counts and joins in the local DuckDB cache.
- **Claude Code** for most of the implementation: ingest, analytics, API and web app.
- One rulebook (`AGENTS.md`, `CLAUDE.md`, `.junie/guidelines.md`) plus hooks that block
  data from entering git. `.idea/` and `.junie/` are committed as evidence.
- GRID data: VALORANT feeds + ability supplement + meta tables.

## Challenges
Partial state updates, replayed maps, 1 Hz vs 5 Hz position data, and abilities whose
landing point can't be inferred from aim (map-targeted), which we show as unknown
rather than faking.

## Accomplishments
- Landing estimates for calibrated abilities: 6.6–10.3 m median error on held-out series,
  vs 15–25 m when plotting where the caster stood.
- One team's season (19 series) ingests in 90 s; the first screen loads in about 1.4 s.
- The whole coach workflow runs locally, for VCT and Game Changers teams alike.

## What we learned
Test guesses against the data before building on them: 7 of 30 logged assumptions were
wrong, including the ballistic throw model and our first clustering settings, which found
no setups at all. (Add your own lesson here.)

## What's next
Live mode during a series, team-shared zone libraries, and a mirror view of your own team.

## Note on the demo
The demo link opens the real screens for three teams on finished results, with nothing to
install. It holds no GRID files and no database, and it is read-only. The full app, with any
team and your own map zones, runs locally in ~10 minutes (README).
(Remove the demo sentences if the link is not live at submission.)
