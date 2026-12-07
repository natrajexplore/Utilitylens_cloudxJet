#!/usr/bin/env python3
"""Tune the setup-clustering parameters on the local cache (Phase 3.2, assumption A13).

For every (team, map, side) with enough rounds, series are split in two halves (by a
hash of the series id). Setups are found on one half; each held-out round is "explained"
if its token bag is within the threshold of a setup's medoid. A good setting finds a few
setups (2-6), covers most rounds, and still explains held-out rounds.

Prints ONE aggregate row per parameter setting (means over map-sides): no team, player,
round or position, so the output is safe to share with an agent.

  python scripts/tune_setups.py [--min-rounds 20]
"""

from __future__ import annotations

import argparse
import sys
import zlib
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from utilitylens.scout import Scout
from utilitylens.setups import fingerprint, jaccard_distance

THRESHOLDS = [0.7, 0.8, 0.85, 0.9]
CELLS = [1500.0, 2500.0]
BUCKETS = [10.0]
HORIZONS = [None, 60.0, 45.0]


def half(series_id: str) -> int:
    return zlib.crc32(series_id.encode()) % 2


def evaluate(bags, rows, threshold):
    series_of = {r.key: r.series_id for r in rows}
    train = [b for b in bags if half(series_of[b.round_key]) == 0]
    test = [b for b in bags if half(series_of[b.round_key]) == 1]
    fp = fingerprint(bags, threshold=threshold)
    covered = sum(s.n for s in fp.setups) / len(bags) if bags else 0.0
    held = None
    if len(train) >= 6 and test:
        ft = fingerprint(train, threshold=threshold)
        by_key = {b.round_key: b for b in train}
        medoids = []
        for s in ft.setups:
            members = [by_key[k] for k in s.round_keys]
            medoids.append(min(members, key=lambda m: sum(jaccard_distance(m.tokens, o.tokens)
                                                          for o in members)))
        held = (sum(1 for b in test if any(jaccard_distance(b.tokens, m.tokens) <= threshold
                                           for m in medoids)) / len(test)) if medoids else 0.0
    return len(fp.setups), covered, held, len(fp.tells)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-rounds", type=int, default=20)
    args = ap.parse_args()
    sc = Scout()
    groups = []
    for t in sc.teams():
        for m in sc.maps(t["team_id"]):
            for side in ("attacker", "defender"):
                rows = sc._rounds(t["team_id"], m["map"], side)
                if len(rows) >= args.min_rounds:
                    groups.append((t["team_id"], m["map"], side))
    print(f"# {len(groups)} team-map-sides with >= {args.min_rounds} rounds")
    print(f"{'horizon':>8}{'cell':>6}{'bucket':>7}{'thresh':>7}{'setups':>8}{'covered':>9}{'held-out':>9}{'tells':>7}")
    for horizon, cell, bucket in [(h, c, b) for h in HORIZONS for c in CELLS for b in BUCKETS]:
            cache = [sc.bags(t, m, s, cell_cm=cell, bucket_s=bucket, horizon_s=horizon)[:2]
                     for t, m, s in groups]
            hz = "all" if horizon is None else f"{horizon:.0f}s"
            for th in THRESHOLDS:
                res = [evaluate(b, r, th) for b, r in cache]
                held = [h for _, _, h, _ in res if h is not None]
                print(f"{hz:>8}{cell / 100:>5.0f}m{bucket:>6.0f}s{th:>7.2f}{mean(r[0] for r in res):>8.1f}"
                      f"{mean(r[1] for r in res):>9.0%}{(mean(held) if held else 0):>9.0%}"
                      f"{mean(r[3] for r in res):>7.1f}")
    sc.store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
