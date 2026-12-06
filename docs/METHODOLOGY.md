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

## Validation
- Unit tests on synthetic data for every analytics function (___ tests).
- Landing calibration error on damaging projectiles: median ___ m (n = ___).
- Spot-checked ___ setups against VODs: ___ / ___ matched.
- Ingest time for one team's season: ___ min on a laptop.

## Limitations (say them; judges trust honesty)
- Landing points are estimates; bounces and wall collisions are approximated.
- Map-targeted abilities show cast position only.
- Some matches are missing from the dataset; VCT Americas 2025 positions are 1 Hz.

## Why it matters
A coach gets a reproducible, sample-size-aware brief on an opponent's utility and
Operator habits in minutes instead of hours, including Game Changers teams that
existing tools serve poorly.
