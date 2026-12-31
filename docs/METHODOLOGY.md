# Methodology (submission field: "Methodology Write-up")

> Fill the blanks once the numbers are real. Target ~300–400 words for the form.

## Problem
Pro and Game Changers analysts spend hours of VOD review per map to learn an
opponent's utility habits and Operator positions. Box scores don't capture *where* and
*when* utility lands, or what tends to come next.

## Approach
1. **Index-first data access.** Series are chosen from `series.csv` and `meta/` by team
   ID; feeds are streamed line by line and never decompressed in bulk.
2. **Clean timeline.** Each feed session is handled separately, replayed maps are
   dropped, invalid sessions excluded, and rounds, kills and positions are rebuilt
   from partial state updates.
3. **Ability positions → landing estimates.** Casts from the ability supplement are
   joined to GRID events by `grid_event_id`. A per-ability model (projectile, aim-ray,
   map-targeted, self) estimates landing points; projectile speeds are calibrated
   against damage events. Map-targeted abilities are never given a fake point.
   Confidence drops for low-rate (1 Hz) series and poor-quality frames.
4. **Setup fingerprints.** Each round becomes a bag of `type@zone@time` tokens; rounds
   are clustered by Jaccard distance into setups. Tells are early tokens with high
   P(setup | token), reported with n and a Wilson interval; n < 3 is hidden.
5. **Operator profiler.** Opening duels, hold-spot clusters (DBSCAN on killer
   positions) and angle lines per player and side.
6. **What changed.** Setup frequencies in recent series vs baseline, patch-aware.
7. **IP-safe maps.** Map outlines are rebuilt from player-position density.

## Tuning the setup clustering (Phase 3.2)
The first guess (5 s buckets, 10 m cells, Jaccard threshold 0.6) found **no** setups on
real rounds: a team's whole-round utility is too varied for two rounds to share 40% of
their `kind@cell@time` tokens. `scripts/tune_setups.py` grid-searched horizon × cell ×
bucket × threshold over 25 team-map-sides with ≥ 20 rounds each, splitting series in
two halves by a hash of the id. Each setting reports how many setups it finds, the
share of rounds they cover, and the share of held-out rounds that fall within the
threshold of a setup's medoid found on the other half.

| setting | setups / map-side | rounds covered | held-out explained | tells |
|---|---|---|---|---|
| first guess (all casts, 10 m, 5 s, 0.6) | 0.0 | 0% | 0% | 0 |
| all casts, 15 m, 10 s, 0.85 | 5.2 | 58% | 33% | 15.2 |
| **casts ≤ 0:45, 15 m, 10 s, 0.85 (adopted)** | **4.5** | **78%** | **60%** | **12.6** |
| casts ≤ 0:45, 25 m, 10 s, 0.90 | 2.1 | 95% | 76% | 4.5 |

Ignoring utility after 0:45 (post-plant and retake reactions) helped most. Looser
thresholds cover more rounds but merge everything into one or two "setups" that tell a
coach nothing, so the adopted setting keeps about 4–5 distinct setups per map-side.

**What this does not prove.** The same split chose the setting, so 60% is optimistic; there
is no random baseline yet; and the cache behind it holds one team's season, so most
map-sides are that team or its opponents.

## Validation
- Unit tests on synthetic data for every analytics function (396 tests in all).
- Landing calibration error on damaging projectiles: 6.6–10.3 m median per ability
  on held-out series, vs 15–25 m when plotting the caster (1,722 cast→damage pairs, 80 series).
- Spot-check against VODs: **not done yet** (TODO, human): ___ / ___ setups matched.
  Rules fixed before checking: take the 5 largest setups of one team and map, and the 2
  newest rounds of each that have a public video. A round matches if the listed smokes and
  mollies are seen within 3 s of the listed clock, in the named part of the map. A setup
  matches if both rounds do. Misses are counted, not swapped for other rounds.
- Ingest time for one team's season: 1.5 min on a laptop (19 series).
- Operator rounds: 107 of 118 Operator kills (91%) match an Operator in the round loadout.

## Limitations (say them; judges trust honesty)
- Landing points are estimates; bounces and wall collisions are approximated.
- Map-targeted abilities show cast position only.
- Tells are descriptive: the early cue is part of the utility that defines the setup, so
  P(setup | cue) is in-sample and partly circular, not a tested forecast.
- Utility used in the buy phase is grouped into the first (0:00) time bucket.
- Sites are inferred from plants and named by compass direction, not A/B/C.
- Some matches are missing from the dataset; VCT Americas 2025 positions are 1 Hz.

## Why it matters
A coach gets a reproducible, sample-size-aware brief on an opponent's utility and
Operator habits in minutes instead of hours, including Game Changers teams that
existing tools serve poorly.
