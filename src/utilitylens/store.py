"""Read-only queries over the local DuckDB cache (built by `make ingest`).

All SQL lives here; analytics modules stay pure. Every query takes values as bound
parameters. Games with `session_valid = false` are excluded everywhere (AGENTS.md §2).
The connection is opened read-only, so the API can never modify the cache.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .config import duckdb_path

PISTOL_ROUNDS = (1, 13)  # MR12: first round of each half
# VERIFY: overtime pistol rules do not apply (overtime rounds start with full credits).


class CacheMissing(RuntimeError):
    pass


@dataclass(frozen=True)
class RoundRow:
    series_id: str
    game_id: str
    round_id: str
    round_no: int | None
    side: str | None
    won: bool | None
    scheduled_start: str | None
    patch: str | None
    low_rate: bool

    @property
    def key(self) -> str:
        return f"{self.game_id}:{self.round_id}"

    @property
    def pistol(self) -> bool:
        return self.round_no in PISTOL_ROUNDS


# Team rounds on a map: the team's side and result per round, valid games only.
_TEAM_ROUNDS = """
SELECT r.series_id, r.game_id, r.round_id, r.round_no,
       CASE WHEN r.team_a_id = $team THEN r.team_a_side ELSE r.team_b_side END AS side,
       CASE WHEN r.winner_team_id IS NULL THEN NULL ELSE r.winner_team_id = $team END AS won,
       s.scheduled_start, g.patch, coalesce(s.low_rate, false) AS low_rate
FROM rounds r
JOIN series s USING (series_id)
LEFT JOIN games g ON g.game_id = r.game_id
WHERE (r.team_a_id = $team OR r.team_b_id = $team)
  AND r.map = $map
  AND coalesce(g.session_valid, true)
"""


class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or duckdb_path())
        self._con: Any = None
        self._lock = threading.Lock()

    def _cursor(self) -> Any:
        with self._lock:
            if self._con is None:
                if not self.path.is_file():
                    raise CacheMissing(
                        f"no cache at {self.path}: run `make ingest ARGS=\"--team <name>\"` first")
                import duckdb

                self._con = duckdb.connect(str(self.path), read_only=True)
            return self._con.cursor()

    def close(self) -> None:
        with self._lock:
            if self._con is not None:
                self._con.close()
                self._con = None

    def q(self, sql: str, params: Any = None) -> list[tuple]:
        cur = self._cursor()
        try:
            return cur.execute(sql, params or []).fetchall()
        finally:
            cur.close()

    # --- picker ---------------------------------------------------------------------------
    def teams(self) -> list[tuple[str, int, int]]:
        """(team_id, series, rounds) for every team with rounds in the cache."""
        return self.q("""
            SELECT team_id, count(DISTINCT series_id), count(*) FROM (
                SELECT team_a_id AS team_id, series_id FROM rounds
                UNION ALL SELECT team_b_id, series_id FROM rounds) t
            WHERE team_id IS NOT NULL GROUP BY 1 ORDER BY 3 DESC, 1""")

    def maps(self, team: str) -> list[tuple[str, int, int]]:
        """(map, games, rounds) the team played, most played first."""
        return self.q("""
            SELECT r.map, count(DISTINCT r.game_id), count(*) FROM rounds r
            LEFT JOIN games g ON g.game_id = r.game_id
            WHERE (r.team_a_id = $team OR r.team_b_id = $team) AND r.map IS NOT NULL
              AND coalesce(g.session_valid, true)
            GROUP BY 1 ORDER BY 3 DESC, 1""", {"team": team})

    def series(self, team: str) -> list[tuple]:
        """(series_id, event, stage, scheduled_start, low_rate, has_supplement, opponent)."""
        return self.q("""
            SELECT DISTINCT s.series_id, s.event, s.stage, s.scheduled_start, s.low_rate,
                   s.has_supplement,
                   CASE WHEN g.team1_id = $team THEN g.team2_id ELSE g.team1_id END
            FROM series s JOIN games g USING (series_id)
            WHERE g.team1_id = $team OR g.team2_id = $team
            ORDER BY s.scheduled_start, s.series_id""", {"team": team})

    def map_names(self) -> list[str]:
        return [r[0] for r in self.q(
            "SELECT DISTINCT map FROM pos_samples WHERE map IS NOT NULL ORDER BY 1")]

    # --- per team + map ---------------------------------------------------------------------
    def rounds(self, team: str, map_name: str) -> list[RoundRow]:
        rows = self.q(_TEAM_ROUNDS + " ORDER BY s.scheduled_start, r.game_id, r.round_no",
                      {"team": team, "map": map_name})
        return [RoundRow(*r) for r in rows]

    def casts(self, team: str, map_name: str) -> list[dict]:
        cols = ["game_id", "round_id", "t_round_s", "player_id", "agent", "ability", "category",
                "kind", "x", "y", "land_x", "land_y", "land_method", "land_conf", "low_rate",
                "weight", "side"]
        rows = self.q(f"""
            SELECT {', '.join('c.' + c for c in cols)} FROM casts c
            JOIN ({_TEAM_ROUNDS}) tr ON tr.game_id = c.game_id AND tr.round_id = c.round_id
            WHERE c.team_id = $team ORDER BY c.game_id, c.round_no, c.t_round_s""",
                      {"team": team, "map": map_name})
        return [dict(zip(cols, r, strict=True)) for r in rows]

    def kills(self, team: str, map_name: str) -> list[dict]:
        cols = ["game_id", "round_id", "t_round_s", "killer_id", "killer_team_id", "victim_id",
                "victim_team_id", "weapon", "killer_x", "killer_y", "victim_x", "victim_y",
                "is_opening"]
        rows = self.q(f"""
            SELECT {', '.join('k.' + c for c in cols)} FROM kills k
            JOIN ({_TEAM_ROUNDS}) tr ON tr.game_id = k.game_id AND tr.round_id = k.round_id
            WHERE (k.killer_team_id = $team OR k.victim_team_id = $team)
              AND NOT coalesce(k.is_teamkill, false)""", {"team": team, "map": map_name})
        return [dict(zip(cols, r, strict=True)) for r in rows]

    def loadouts(self, team: str, map_name: str) -> list[tuple[str, str, str, str | None]]:
        """(game_id, round_id, player_id, primary_weapon) for the team's players."""
        return self.q(f"""
            SELECT l.game_id, l.round_id, l.player_id, l.primary_weapon FROM loadouts l
            JOIN ({_TEAM_ROUNDS}) tr ON tr.game_id = l.game_id AND tr.round_id = l.round_id
            WHERE l.team_id = $team""", {"team": team, "map": map_name})

    def plants(self, map_name: str) -> list[tuple]:
        """(game_id, round_id, team_id, x, y) of every plant on the map (all teams)."""
        return self.q("""
            SELECT p.game_id, p.round_id, p.team_id, p.x, p.y FROM plants p
            JOIN rounds r ON r.game_id = p.game_id AND r.round_id = p.round_id
            WHERE r.map = ? AND p.x IS NOT NULL""", [map_name])

    def positions(self, map_name: str, limit: int = 600_000) -> tuple[np.ndarray, np.ndarray]:
        """x, y of position samples on a map (all teams), for the silhouette."""
        cur = self._cursor()
        try:
            res = cur.execute(
                "SELECT x, y FROM pos_samples WHERE map = ? AND x IS NOT NULL LIMIT ?",
                [map_name, limit]).fetchnumpy()
        finally:
            cur.close()
        return np.asarray(res["x"], float), np.asarray(res["y"], float)

    def summary(self) -> dict[str, int]:
        out = {}
        for t in ("series", "rounds", "kills", "casts", "pos_samples", "plants", "loadouts"):
            try:
                out[t] = self.q(f"SELECT count(*) FROM {t}")[0][0]
            except Exception:  # noqa: BLE001 - table missing in an older cache
                out[t] = 0
        return out
