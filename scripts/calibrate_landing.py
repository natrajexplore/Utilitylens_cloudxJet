#!/usr/bin/env python3
"""Calibrate landing estimates of damaging projectiles against damage events (Phase 2.4).

Fits two models: a ballistic launch speed (kept for comparison) and the adopted model,
heading + a fitted distance with a holdout score. Prints ONE aggregate row per ability and
never a position or event, so the output is safe to share with an agent. Low-rate
(~1 Hz) series are skipped by default: their cast positions are too imprecise.

  python scripts/calibrate_landing.py [--series 60] [--include-low-rate]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from utilitylens.calibrate import MIN_PAIRS, fit_all, fit_all_rays, match_damage
from utilitylens.casts import load_casts, load_rosters
from utilitylens.catalogue import load_catalogue
from utilitylens.config import val_feed_path
from utilitylens.feed import Damage, Round, parse_feed
from utilitylens.index import SERIES_EVENT, SERIES_ID, SERIES_START, is_low_rate_event, val_series


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", type=int, default=60, help="how many series to use (spread evenly)")
    ap.add_argument("--include-low-rate", action="store_true")
    args = ap.parse_args()

    catalogue = load_catalogue()
    projectiles = {a for a, ab in catalogue.items() if ab.category == "projectile"}
    guesses = {a: catalogue[a].launch_speed for a in projectiles}
    roster = load_rosters()

    rows = val_series()
    if not args.include_low_rate:
        rows = [r for r in rows if not is_low_rate_event(r.get(SERIES_EVENT, ""), r.get(SERIES_START, ""))]
    ids = [r[SERIES_ID] for r in rows]
    step = max(1, len(ids) // max(1, args.series))
    ids = ids[::step][: args.series]

    t0 = time.time()
    pairs = []
    for sid in ids:
        feed = val_feed_path(sid)
        if not feed.is_file():
            continue
        rounds, damages = [], []
        for rec in parse_feed(feed, sid, include_damage=True):
            if isinstance(rec, Round):
                rounds.append(rec)
            elif isinstance(rec, Damage):
                damages.append(rec)
        casts = list(load_casts(sid, rounds, roster))
        pairs += match_damage(casts, damages, projectiles)
    print(f"# {len(ids)} series, {len(pairs)} cast->damage pairs, {time.time() - t0:.0f}s")
    print(f"{'ability':<18}{'pairs':>6}{'guess':>8}{'best':>7}{'err@guess':>11}{'err@best':>10}{'better':>8}  trusted")
    for r in fit_all(pairs, guesses):
        g = f"{r.guess_speed:.0f}" if r.guess_speed else "-"
        eg = f"{r.median_err_guess_cm / 100:.1f} m" if r.median_err_guess_cm else "-"
        imp = f"{r.improvement:.0%}" if r.improvement is not None else "-"
        print(f"{r.ability:<18}{r.n:>6}{g:>8}{r.best_speed:>7.0f}{eg:>11}"
              f"{r.median_err_best_cm / 100:>8.1f} m{imp:>8}  {'yes' if r.trusted else f'no (<{MIN_PAIRS})'}")

    print("\n# adopted model: heading + fitted distance (holdout = fit on half the series, score on the rest)")
    print(f"{'ability':<18}{'pairs':>6}{'series':>7}{'dist':>7}{'err':>8}{'holdout':>9}{'caster':>8}  trusted")
    for r in fit_all_rays(pairs):
        ho = f"{r.holdout_err_cm / 100:.1f} m" if r.holdout_err_cm is not None else "-"
        print(f"{r.ability:<18}{r.n:>6}{r.n_series:>7}{r.distance_cm / 100:>5.0f} m{r.median_err_cm / 100:>6.1f} m"
              f"{ho:>9}{r.median_err_caster_cm / 100:>6.1f} m  {'yes' if r.trusted else 'no'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
