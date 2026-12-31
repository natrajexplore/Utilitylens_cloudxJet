# UtilityLens — product spec

> **See the opponent's utility before they throw it.**
> A VALORANT scouting tool for pro and Game Changers coaching staff.
> Category 1 (VAL/GC), Cloud9 x JetBrains: Sky's The Limit 2026.

## 1. Problem and user
**User:** the analyst or assistant coach who prepares the opponent brief before a
match: VCT and Game Changers teams, including Cloud9's own staff.

**Problem:** knowing *where and when* an opponent throws utility, and how their
Operator player holds angles, takes hours of VOD review per map. Box scores tell you
who won a duel, not "their controller smokes this spot 20 seconds in, and when that
happens they hit B 3 times out of 4".

**Promise:** pick an opponent and a map and get their recurring utility setups, the
early "tells" that go with them, their Operator habits and a one-page dossier, in
minutes. Every number shows its sample size.

## 2. Why this is novel (for the "Quality of the Idea" criterion)
1. **Uses the new ability-position supplement properly.** Cast position, aim and
   velocity are turned into *estimated landing points* through an ability-aware
   throw model, labelled as estimates, instead of plotting where the player stood.
2. **Setup fingerprints + tells.** Rounds are clustered by their utility "bag" (what,
   where, when) into named setups. For each setup we find the early casts
   that go with it, e.g. "when zone X is smoked before 0:15 they execute B 78% (n=9)".
3. **IP-safe maps drawn from the data.** No Riot minimap images: each map's outline is
   rebuilt from the density of player positions, so the art is our own.
4. **What changed.** Recent series are compared with the baseline (patch-aware) to
   flag new or abandoned setups, which is what coaches ask about first.
5. **Game Changers treated as first class.** Same pipeline, a GC region filter and GC
   teams in the picker, since GC scouting has fewer existing tools.

## 3. Features (MoSCoW)
### Must
- **M1 Opponent picker:** team (by ID; GC + VCT), map, side, date range, event filter.
- **M2 Data-drawn map:** silhouette raster per map from position density, plus
  coach-defined zones (polygons named by the coach, stored locally).
- **M3 Utility Atlas:** cast points → estimated landing points on the map; filter by
  ability category (smoke/flash/molly/recon/wall/other), round-time window, side,
  pistol vs gun rounds, round won/lost. Uncertainty shown as halo size.
- **M4 Setup fingerprints:** cluster rounds into setups; per setup show frequency,
  round win %, timing band, sites hit, and the best early tell with conditional
  probability and n.
- **M5 Operator profiler:** per player: Operator rounds, opening-duel attempts/wins,
  hold-spot clusters with kill-angle lines, timing of first shot, side split.
- **M6 Dossier export:** printable one-page-per-map brief (HTML → browser "Save as PDF").
- **M7 Data honesty:** sample sizes everywhere, low-rate (1 Hz) series flagged, invalid
  sessions excluded, replayed maps dropped.

### Should
- **S1 What changed:** recent N series vs baseline; patch boundary aware.
- **S2 Counter-plan cards:** rule-based prompts from the stats, e.g. "their B smokes
  land 0:20–0:30 → have info utility ready by 0:18". Deterministic, no LLM.
- **S3 Round scrubber:** replay one round's utility in time order on the map.

### Could
- **C1** Compare two teams side by side on one map.
- **C2** Our team mirror: run the same lens on Cloud9 to see what opponents see.

### Won't (on purpose)
- **No LLM calls on the data.** Sending derived GRID data to an external API could
  break the data licence ("don't upload… derived datasets"). The insights are
  computed, not generated, which also makes them reproducible for judges.
- No player ratings or rankings (Riot policy), no betting angles, no Riot art.
- No hosted API or database. Judges get a small static demo of finished results, or run the
  full app locally.

## 4. Core user journey (this is also the video)
1. Coach opens UtilityLens → picks opponent "Team X", map "Y", attack side.
2. Utility Atlas: their smokes and mollies light up the data-drawn map, and the time
   slider shows when each lands.
3. Setups tab: "Setup B-Split (n=11, 64% win)" with its tell, "Zone Mid smoked before
   0:15 → B execute 78%".
4. Operator tab: their AWPer's three favourite hold spots with angle lines and opening
   duel stats per side.
5. What changed: "New since patch: A-main molly + double flash (4 of the last 6 rounds)".
6. Export dossier → printed one-pager.

## 5. Success measures (to state in the pitch)
- Time to a usable brief for one map: target < 5 minutes vs hours of VOD review
  (time yourself and say so honestly in the video).
- Every insight traceable to n rounds in named series.
- Full ingest of one team's season on a laptop in minutes (measure and report).

## 6. Non-functional
- Runs on a laptop with 16 GB RAM; streams files, never loads a whole match.
- One-command setup for judges; works with a sparse checkout (`val` + supplements).
- Clear labelling of estimates. Riot disclaimer in the footer.
