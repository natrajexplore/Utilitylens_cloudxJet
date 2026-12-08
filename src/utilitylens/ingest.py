"""`python -m utilitylens.ingest` — build the local DuckDB cache (Phase 2.5).

    python -m utilitylens.ingest --team "<name or id>" --since 2025-06-01
    python -m utilitylens.ingest --series 2890336 2890337 --force
    python -m utilitylens.ingest --cached     # refresh what is cached (e.g. after a schema bump)

Writes ONLY to `config.duckdb_path()` (inside `.cache/` or $UTILITYLENS_CACHE_DIR, both
checked to be outside the repo's tracked tree; there is deliberately no --db flag).
Incremental by series id: a series already in the cache is skipped unless --force.
Each series is written in one transaction, so a crash never leaves half a series.
Errors are reported per series without echoing data.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .casts import Cast, land_cast, load_casts, load_rosters
from .catalogue import load_catalogue
from .config import (
    REPO_ROOT,
    data_dir,
    duckdb_path,
    is_within,
    val_feed_path,
    val_supplement_path,
    validate_series_id,
)
from .feed import Kill, Loadout, Plant, PositionSample, Round, parse_feed
from .gridio import FeedFormatError
from .index import (
    GAME_SERIES,
    GAME_TEAM1,
    GAME_TEAM2,
    GAME_VALID,
    SERIES_EVENT,
    SERIES_ID,
    SERIES_START,
    TEAM_ID,
    TEAM_NAME,
    find_team,
    is_low_rate_event,
    meta_table,
    series_for_team,
    val_series,
)

# 2: + plants, loadouts. A series ingested under an older schema is re-ingested
# automatically (no --force needed), so the cache never mixes table shapes.
SCHEMA_VERSION = 2

# Every column a table holds, in insert order. One source of truth for DDL and inserts.
TABLES: dict[str, list[tuple[str, str]]] = {
    "series": [
        ("series_id", "VARCHAR PRIMARY KEY"), ("event", "VARCHAR"), ("stage", "VARCHAR"),
        ("scheduled_start", "VARCHAR"), ("has_supplement", "BOOLEAN"), ("low_rate", "BOOLEAN"),
        ("ingested_at", "TIMESTAMP"),
    ],
    "games": [
        ("game_id", "VARCHAR"), ("series_id", "VARCHAR"), ("map", "VARCHAR"), ("patch", "VARCHAR"),
        ("session", "VARCHAR"), ("session_valid", "BOOLEAN"), ("team1_id", "VARCHAR"),
        ("team2_id", "VARCHAR"), ("winner_team_id", "VARCHAR"),
    ],
    "rounds": [
        ("series_id", "VARCHAR"), ("session", "INTEGER"), ("game_id", "VARCHAR"),
        ("round_id", "VARCHAR"), ("round_no", "INTEGER"), ("map", "VARCHAR"),
        ("start_ts", "VARCHAR"), ("freeze_end_ts", "VARCHAR"), ("end_ts", "VARCHAR"),
        ("winner_team_id", "VARCHAR"), ("win_type", "VARCHAR"),
        ("team_a_id", "VARCHAR"), ("team_a_side", "VARCHAR"),
        ("team_b_id", "VARCHAR"), ("team_b_side", "VARCHAR"), ("complete", "BOOLEAN"),
    ],
    "kills": [
        ("series_id", "VARCHAR"), ("game_id", "VARCHAR"), ("round_id", "VARCHAR"),
        ("round_no", "INTEGER"), ("t_round_s", "DOUBLE"), ("killer_id", "VARCHAR"),
        ("killer_team_id", "VARCHAR"), ("victim_id", "VARCHAR"), ("victim_team_id", "VARCHAR"),
        ("weapon", "VARCHAR"), ("killer_x", "DOUBLE"), ("killer_y", "DOUBLE"),
        ("victim_x", "DOUBLE"), ("victim_y", "DOUBLE"), ("is_opening", "BOOLEAN"),
        ("is_teamkill", "BOOLEAN"),
    ],
    "casts": [
        ("cast_id", "VARCHAR"), ("series_id", "VARCHAR"), ("game_id", "VARCHAR"),
        ("round_id", "VARCHAR"), ("round_no", "INTEGER"), ("t_round_s", "DOUBLE"),
        ("occurred_at", "VARCHAR"), ("player_id", "VARCHAR"), ("team_id", "VARCHAR"),
        ("agent", "VARCHAR"), ("side", "VARCHAR"), ("ability", "VARCHAR"), ("slot", "VARCHAR"),
        ("category", "VARCHAR"), ("kind", "VARCHAR"),
        ("x", "DOUBLE"), ("y", "DOUBLE"), ("z", "DOUBLE"),
        ("vx", "DOUBLE"), ("vy", "DOUBLE"), ("vz", "DOUBLE"),
        ("view_x", "DOUBLE"), ("view_y", "DOUBLE"), ("view_z", "DOUBLE"),
        ("quality", "VARCHAR"), ("source", "VARCHAR"), ("low_rate", "BOOLEAN"),
        ("weight", "DOUBLE"), ("land_x", "DOUBLE"), ("land_y", "DOUBLE"),
        ("land_method", "VARCHAR"), ("land_conf", "DOUBLE"),
    ],
    "pos_samples": [
        ("series_id", "VARCHAR"), ("game_id", "VARCHAR"), ("round_id", "VARCHAR"),
        ("round_no", "INTEGER"), ("map", "VARCHAR"), ("t_round_s", "DOUBLE"),
        ("player_id", "VARCHAR"), ("team_id", "VARCHAR"), ("x", "DOUBLE"), ("y", "DOUBLE"),
        ("alive", "BOOLEAN"),
    ],
    "plants": [
        ("series_id", "VARCHAR"), ("game_id", "VARCHAR"), ("round_id", "VARCHAR"),
        ("round_no", "INTEGER"), ("t_round_s", "DOUBLE"), ("planter_id", "VARCHAR"),
        ("team_id", "VARCHAR"), ("x", "DOUBLE"), ("y", "DOUBLE"),
    ],
    "loadouts": [
        ("series_id", "VARCHAR"), ("game_id", "VARCHAR"), ("round_id", "VARCHAR"),
        ("round_no", "INTEGER"), ("player_id", "VARCHAR"), ("team_id", "VARCHAR"),
        ("primary_weapon", "VARCHAR"),
    ],
    "ingest_log": [
        ("series_id", "VARCHAR"), ("ingested_at", "TIMESTAMP"), ("seconds", "DOUBLE"),
        ("rounds", "INTEGER"), ("kills", "INTEGER"), ("casts", "INTEGER"),
        ("pos_samples", "INTEGER"), ("casts_dropped", "INTEGER"), ("schema_version", "INTEGER"),
    ],
}
PER_SERIES_TABLES = ["games", "rounds", "kills", "casts", "pos_samples", "plants", "loadouts",
                     "series"]
FALSE_VALUES = {"false", "0", "no", "f"}


# --- schema ---------------------------------------------------------------------------------

def connect(path: Path | None = None) -> Any:
    import duckdb

    db_path = duckdb_path() if path is None else Path(path).expanduser().resolve()
    if path is not None:
        if is_within(db_path, REPO_ROOT) and not is_within(db_path, REPO_ROOT / ".cache"):
            raise ValueError("DuckDB path inside the repo must be under .cache/")
        if is_within(db_path, data_dir()):
            raise ValueError("DuckDB path must not be inside the GRID data folder")
    con = duckdb.connect(str(db_path))
    ensure_schema(con)
    return con


def ensure_schema(con: Any) -> None:
    for table, cols in TABLES.items():
        con.execute(f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(f'{c} {t}' for c, t in cols)})")


def ingested_series(con: Any) -> set[str]:
    """Series cached under the current schema (older ones get re-ingested)."""
    return {r[0] for r in con.execute(
        "SELECT s.series_id FROM series s JOIN (SELECT series_id, max(schema_version) AS v"
        " FROM ingest_log GROUP BY series_id) l USING (series_id) WHERE l.v = ?",
        [SCHEMA_VERSION]).fetchall()}


def _insert(con: Any, table: str, rows: Sequence[tuple]) -> None:
    """Column-wise insert through DuckDB's NumPy scan (no pandas/pyarrow needed).

    ~100x faster than executemany. Values travel as data, never as SQL text, and each
    column is CAST to the type declared in TABLES, so a column that is entirely NULL in
    one batch still lands with the right type.
    """
    if not rows:
        return
    import numpy as np

    cols = TABLES[table]
    if any(len(r) != len(cols) for r in rows):
        raise ValueError(f"{table}: row width does not match {len(cols)} columns")
    data = {f"c{i}": np.array(col, dtype=object) for i, col in enumerate(zip(*rows, strict=True))}
    select = ", ".join(
        f"CAST(c{i} AS {ctype.split()[0]})" for i, (_, ctype) in enumerate(cols))
    view = f"_ingest_{table}"
    con.register(view, data)
    try:
        con.execute(f"INSERT INTO {table} SELECT {select} FROM {view}")
    finally:
        con.unregister(view)


# --- row builders (pure; unit-tested) ------------------------------------------------------

def _bool(v: str | None) -> bool | None:
    if v is None or v.strip() == "":
        return None
    return v.strip().lower() not in FALSE_VALUES


def series_row(meta: dict[str, str], has_supplement: bool, now: Any) -> tuple:
    return (meta.get(SERIES_ID), meta.get(SERIES_EVENT), meta.get("stage"),
            meta.get(SERIES_START), has_supplement,
            is_low_rate_event(meta.get(SERIES_EVENT, ""), meta.get(SERIES_START, "")), now)


def game_rows(games: Iterable[dict[str, str]]) -> list[tuple]:
    return [(g.get("game_id"), g.get(GAME_SERIES), g.get("map"), g.get("patch"),
             g.get("session"), _bool(g.get(GAME_VALID)), g.get(GAME_TEAM1), g.get(GAME_TEAM2),
             g.get("winner_team_id") or None) for g in games if g.get("game_id")]


def round_row(r: Round) -> tuple:
    sides = list(r.sides) + [(None, None)] * (2 - len(r.sides))
    (a_id, a_side), (b_id, b_side) = sides[0], sides[1]
    return (r.series_id, r.session, r.game_id, r.round_id, r.number, r.map_name,
            r.started_at, r.freeze_end_at, r.ended_at, r.winner_team_id, r.win_type,
            a_id, a_side, b_id, b_side, r.complete)


def kill_row(k: Kill) -> tuple:
    kx, ky = k.killer_xy or (None, None)
    vx, vy = k.victim_xy or (None, None)
    return (k.series_id, k.game_id, k.round_id, k.round_number, k.t_in_round, k.killer_id,
            k.killer_team_id, k.victim_id, k.victim_team_id, k.weapon, kx, ky, vx, vy,
            k.opening, k.teamkill)


def cast_row(c: Cast, index: int) -> tuple:
    cast_id = c.grid_event_id or f"{c.series_id}:{index}"
    return (cast_id, c.series_id, c.game_id, c.round_id, c.round_number, c.t_in_round,
            c.occurred_at, c.player_id, c.team_id, c.agent, c.side, c.ability, c.slot,
            c.category, c.kind, *c.position, *c.velocity, *c.view, c.quality, c.source,
            c.low_rate, c.weight, c.land_x, c.land_y, c.land_method, c.land_conf)


def plant_row(p: Plant) -> tuple:
    x, y = p.xy or (None, None)
    return (p.series_id, p.game_id, p.round_id, p.round_number, p.t_in_round, p.planter_id,
            p.team_id, x, y)


def loadout_row(lo: Loadout) -> tuple:
    return (lo.series_id, lo.game_id, lo.round_id, lo.round_number, lo.player_id, lo.team_id,
            lo.primary)


def sample_row(s: PositionSample, map_name: str | None) -> tuple:
    return (s.series_id, s.game_id, s.round_id, s.round_number, map_name, s.t_in_round,
            s.player_id, s.team_id, s.x, s.y, s.alive)


# --- one series -----------------------------------------------------------------------------

@dataclass
class SeriesResult:
    series_id: str
    status: str  # ingested | skipped | failed | missing
    seconds: float = 0.0
    counts: Counter[str] = field(default_factory=Counter)
    error: str | None = None


@dataclass
class Context:
    """Lookups loaded once per run."""

    series_meta: dict[str, dict[str, str]]
    games_by_series: dict[str, list[dict[str, str]]]
    roster: dict
    catalogue: dict
    sample_every: float = 2.0


def load_context(sample_every: float = 2.0) -> Context:
    games: dict[str, list[dict[str, str]]] = {}
    for g in meta_table("games"):
        games.setdefault(g.get(GAME_SERIES, ""), []).append(g)
    return Context(
        series_meta={s[SERIES_ID]: s for s in val_series() if s.get(SERIES_ID)},
        games_by_series=games, roster=load_rosters(), catalogue=load_catalogue(),
        sample_every=sample_every,
    )


def ingest_series(con: Any, series_id: str, ctx: Context, force: bool = False) -> SeriesResult:
    """Parse one series and write it atomically. Never raises for data problems."""
    import datetime as dt

    validate_series_id(series_id)
    if not force and series_id in ingested_series(con):
        return SeriesResult(series_id, "skipped")
    feed = val_feed_path(series_id)
    if not feed.is_file():
        return SeriesResult(series_id, "missing", error="feed file not found")

    t0 = time.perf_counter()
    counts: Counter[str] = Counter()
    try:
        rounds: list[Round] = []
        kills: list[tuple] = []
        samples: list[PositionSample] = []
        plants: list[tuple] = []
        loadouts: list[tuple] = []
        for rec in parse_feed(feed, series_id, sample_every=ctx.sample_every):
            if isinstance(rec, Round):
                rounds.append(rec)
            elif isinstance(rec, Kill):
                kills.append(kill_row(rec))
            elif isinstance(rec, PositionSample):
                samples.append(rec)
            elif isinstance(rec, Plant):
                plants.append(plant_row(rec))
            elif isinstance(rec, Loadout):
                loadouts.append(loadout_row(rec))
        maps = {r.game_id: r.map_name for r in rounds}
        meta = ctx.series_meta.get(series_id, {SERIES_ID: series_id})
        cast_stats: Counter[str] = Counter()
        casts = [cast_row(land_cast(c, ctx.catalogue), i) for i, c in enumerate(load_casts(
            series_id, rounds, ctx.roster,
            series_low_rate=is_low_rate_event(meta.get(SERIES_EVENT, ""), meta.get(SERIES_START, "")),
            stats=cast_stats))]
        now = dt.datetime.now(dt.UTC).replace(tzinfo=None)

        con.execute("BEGIN TRANSACTION")
        for table in PER_SERIES_TABLES:
            con.execute(f"DELETE FROM {table} WHERE series_id = ?", [series_id]).fetchall()
        _insert(con, "games", game_rows(ctx.games_by_series.get(series_id, [])))
        _insert(con, "rounds", [round_row(r) for r in rounds])
        _insert(con, "kills", kills)
        _insert(con, "casts", casts)
        _insert(con, "pos_samples", [sample_row(s, maps.get(s.game_id)) for s in samples])
        _insert(con, "plants", plants)
        _insert(con, "loadouts", loadouts)
        _insert(con, "series", [series_row(meta, val_supplement_path(series_id).is_file(), now)])
        counts.update(rounds=len(rounds), kills=len(kills), casts=len(casts),
                      pos_samples=len(samples), plants=len(plants), loadouts=len(loadouts))
        dropped = cast_stats["records"] - cast_stats["kept"]
        seconds = time.perf_counter() - t0
        _insert(con, "ingest_log", [(series_id, now, seconds, counts["rounds"], counts["kills"],
                                     counts["casts"], counts["pos_samples"], dropped,
                                     SCHEMA_VERSION)])
        con.execute("COMMIT")
        return SeriesResult(series_id, "ingested", seconds, counts)
    except Exception as exc:  # noqa: BLE001 - one bad series must not stop a season ingest
        try:
            con.execute("ROLLBACK")
        except Exception:  # noqa: BLE001, S110 - no transaction was open
            pass
        error = (f"FeedFormatError: {exc}"[:200] if isinstance(exc, FeedFormatError)
                 else type(exc).__name__)
        return SeriesResult(series_id, "failed", time.perf_counter() - t0,
                            error=error)


# --- many series ----------------------------------------------------------------------------

def _progress(i: int, n: int, res: SeriesResult, out: Any) -> None:
    width = 24
    filled = int(width * i / max(1, n))
    bar = "#" * filled + "-" * (width - filled)
    c = res.counts
    detail = (f"{c['rounds']} rounds, {c['kills']} kills, {c['casts']} casts"
              if res.status == "ingested" else (res.error or ""))
    out.write(f"\r[{bar}] {i}/{n} {res.series_id} {res.status:<8} {detail:<48} {res.seconds:5.1f}s")
    if i == n or res.status == "failed":
        out.write("\n")
    out.flush()


def run(
    con: Any,
    series_ids: Sequence[str],
    ctx: Context,
    force: bool = False,
    progress: Callable[[int, int, SeriesResult], None] | None = None,
) -> list[SeriesResult]:
    results = []
    for i, sid in enumerate(series_ids, start=1):
        res = ingest_series(con, sid, ctx, force=force)
        results.append(res)
        if progress:
            progress(i, len(series_ids), res)
    return results


def summarize(results: Sequence[SeriesResult], seconds: float) -> str:
    by = Counter(r.status for r in results)
    tot: Counter[str] = Counter()
    for r in results:
        tot.update(r.counts)
    done = [r for r in results if r.status == "ingested"]
    per = sum(r.seconds for r in done) / len(done) if done else 0.0
    lines = [
        (f"series: {by['ingested']} ingested, {by['skipped']} skipped (already cached), "
         f"{by['failed']} failed, {by['missing']} missing"),
        (f"rows:   {tot['rounds']} rounds, {tot['kills']} kills, {tot['casts']} casts, "
         f"{tot['pos_samples']} position samples, {tot['plants']} plants, "
         f"{tot['loadouts']} loadouts"),
        f"time:   {seconds:.1f}s total, {per:.1f}s per ingested series",
    ]
    lines += [f"failed: {r.series_id}: {r.error}" for r in results if r.status == "failed"]
    return "\n".join(lines)


def cached_series() -> list[str]:
    """Series ids already in the cache (empty if there is no cache yet)."""
    path = duckdb_path()
    if not path.is_file():
        return []
    con = connect(path)
    try:
        return [r[0] for r in con.execute(
            "SELECT series_id FROM series ORDER BY scheduled_start, series_id").fetchall()]
    finally:
        con.close()


def resolve_series(args: argparse.Namespace) -> list[str]:
    if getattr(args, "cached", False):
        return cached_series()
    if args.series:
        return list(dict.fromkeys(validate_series_id(s) for s in args.series))
    matches = find_team(args.team)
    if not matches:
        raise SystemExit(f"no team matches {args.team!r} (try a team id from meta/teams.csv)")
    if len(matches) > 1:
        options = "\n".join(f"  {t.get(TEAM_ID)}  {t.get(TEAM_NAME)}" for t in matches[:20])
        raise SystemExit(f"{len(matches)} teams match {args.team!r}; pass an id:\n{options}")
    team = matches[0]
    ids = series_for_team(team[TEAM_ID], since=args.since, events=args.event or None)
    print(f"team {team.get(TEAM_NAME)} ({team[TEAM_ID]}): {len(ids)} series", file=sys.stderr)
    return ids


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m utilitylens.ingest", description=__doc__.split("\n")[0])
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--team", help="team name, alias or id (ambiguous names list the options)")
    who.add_argument("--series", nargs="+", metavar="ID", help="explicit series ids")
    who.add_argument("--cached", action="store_true",
                     help="every series already cached (re-ingests those from an older schema)")
    ap.add_argument("--since", help="only series scheduled on/after YYYY-MM-DD (with --team)")
    ap.add_argument("--event", action="append", help="event name filter, repeatable (with --team)")
    ap.add_argument("--force", action="store_true", help="re-ingest series already in the cache")
    ap.add_argument("--sample-every", type=float, default=2.0, help="position sample spacing, s")
    ap.add_argument("--quiet", action="store_true", help="no progress bar")
    args = ap.parse_args(argv)

    ids = resolve_series(args)
    if not ids:
        print("nothing to ingest", file=sys.stderr)
        return 0
    t0 = time.perf_counter()
    ctx = load_context(args.sample_every)
    con = connect()
    try:
        out = sys.stderr
        results = run(con, ids, ctx, force=args.force,
                      progress=None if args.quiet else (lambda i, n, r: _progress(i, n, r, out)))
    finally:
        con.close()
    print(summarize(results, time.perf_counter() - t0))
    print(f"cache: {duckdb_path()}  (open it in DataGrip)")
    return 1 if any(r.status == "failed" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
