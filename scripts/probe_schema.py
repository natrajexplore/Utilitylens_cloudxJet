#!/usr/bin/env python3
"""Cheap, value-free schema probe of one VALORANT series (feed + supplement).

Prints key paths and value TYPES only — never values — so the output is safe to share
with an agent or paste into docs/ASSUMPTIONS.md.

  python scripts/probe_schema.py <series_id> [--max-paths 80] [--types player-killed-player,...]
  python scripts/probe_schema.py --csv      # column names + row counts of the index CSVs
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from utilitylens.config import data_dir, val_feed_path, val_supplement_path
from utilitylens.gridio import iter_sessions, read_jsonl_zst

DEFAULT_TYPES = [
    "player-killed-player",
    "player-used-ability",
    "game-started-round",
    "team-won-round",
    "player-completed-plantBomb",
    "series-!started-game",
    "grid-started-feed",
]


def key_paths(obj: Any, prefix: str = "", depth: int = 0, max_depth: int = 7) -> set[str]:
    paths: set[str] = set()
    if depth > max_depth:
        return {f"{prefix} …"}
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else k
            paths.add(f"{p}: {type(v).__name__}")
            paths |= key_paths(v, p, depth + 1, max_depth)
    elif isinstance(obj, list) and obj:
        paths |= key_paths(obj[0], f"{prefix}[]", depth + 1, max_depth)
    return paths


def show(title: str, paths: set[str], limit: int) -> None:
    print(f"\n## {title}")
    for p in sorted(paths)[:limit]:
        print("  " + p)
    if len(paths) > limit:
        print(f"  … {len(paths) - limit} more")


CSV_TABLES = ["val/series.csv", "meta/teams.csv", "meta/games.csv", "meta/rosters.csv",
              "meta/players.csv", "meta/tournaments.csv", "meta/characters.csv"]


def probe_csv() -> int:
    """Header names and row counts only. Never prints a cell value."""
    import csv

    root = data_dir()
    for rel in CSV_TABLES:
        p = root / rel
        if not p.is_file():
            print(f"\n## {rel}: not present")
            continue
        with p.open(newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            n = sum(1 for _ in reader)
        print(f"\n## {rel}: {n} rows")
        print("  columns: " + ", ".join(header))
    return 0


def main() -> int:
    if "--csv" in sys.argv[1:]:
        return probe_csv()
    ap = argparse.ArgumentParser()
    ap.add_argument("series_id")
    ap.add_argument("--max-paths", type=int, default=80)
    ap.add_argument("--types", default=",".join(DEFAULT_TYPES))
    args = ap.parse_args()
    wanted = [t for t in args.types.split(",") if t]

    feed = val_feed_path(args.series_id)
    if not feed.is_file():
        print(f"feed not found: {feed} (check STL_DATA_DIR)", file=sys.stderr)
        return 1

    type_counts: Counter[str] = Counter()
    first_by_type: dict[str, dict] = {}
    sessions = set()
    envelope_paths: set[str] = set()
    n_env = 0
    last_full: dict | None = None
    for session, env in iter_sessions(read_jsonl_zst(feed)):
        n_env += 1
        sessions.add(session)
        if n_env <= 3:
            envelope_paths |= {f"{k}: {type(v).__name__}" for k, v in env.items()}
        for e in env.get("events", []):
            t = e.get("type", "?")
            type_counts[t] += 1
            if t in wanted and t not in first_by_type:
                first_by_type[t] = {k: v for k, v in e.items() if k not in ("seriesState",)}
            if e.get("includesFullState") and e.get("seriesState"):
                last_full = e.get("seriesState")
    print(f"# Probe series {args.series_id}: {n_env} envelopes, sessions={sorted(sessions)}")
    show("Envelope keys", envelope_paths, args.max_paths)
    print("\n## Event type counts (top 40)")
    for t, c in type_counts.most_common(40):
        print(f"  {c:>8}  {t}")
    for t in wanted:
        if t in first_by_type:
            show(f"First '{t}' event (seriesState omitted)", key_paths(first_by_type[t]), args.max_paths)
        else:
            print(f"\n## '{t}': not present")
    if last_full:
        show("Last full seriesState (paths only)", key_paths(last_full), args.max_paths * 2)

    sup = val_supplement_path(args.series_id)
    if sup.is_file():
        q: Counter[str] = Counter()
        sample_paths: set[str] = set()
        for i, rec in enumerate(read_jsonl_zst(sup)):
            q[rec.get("quality", "?")] += 1
            if i < 2:
                sample_paths |= key_paths(rec)
        show("Supplement record", sample_paths, args.max_paths)
        print("\n## Supplement quality counts")
        for k, v in q.most_common():
            print(f"  {v:>8}  {k}")
    else:
        print("\n## No ability supplement for this series")
    return 0


if __name__ == "__main__":
    sys.exit(main())
