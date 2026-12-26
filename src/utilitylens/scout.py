"""The scouting service: cache rows → analytics → JSON-ready dicts for the API.

One function per screen (atlas, setups, operator, drift, counters, dossier). Pure
analytics live in their own modules; this file only selects rows and converts types.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, replace
from functools import lru_cache
from typing import Any

from . import drift as drift_mod
from .config import zones_path
from .counters import counter_cards
from .labels import ZoneLabeler, relabel_drift, relabel_fingerprint
from .operator_profile import KillEvent, LoadoutEvent, PlayerProfile, profile
from .setups import (
    DEFAULT_BUCKET_S,
    DEFAULT_CELL_CM,
    DEFAULT_HORIZON_S,
    DEFAULT_THRESHOLD,
    UNKNOWN_ZONE,
    Cast,
    Fingerprint,
    RoundBag,
    build_round,
    fingerprint,
    pretty_token,
    zone_for,
)
from .sites import Site, assign_site, infer_sites
from .stats import fmt_broadcast_clock, fmt_clock
from .store import RoundRow, Store

ESTIMATE_NOTE = "Landing points are estimates (ability-aware model); halo size = uncertainty."
HALO_MIN_CM, HALO_MAX_CM = 250.0, 1800.0
KINDS = ("smoke", "flash", "molly", "recon", "wall", "trap", "heal", "other")


# --- names and zones (local files only) ----------------------------------------------------

@lru_cache(maxsize=1)
def team_names() -> dict[str, dict[str, str]]:
    """team_id → {name, events} from meta/teams.csv; empty if the data clone is absent."""
    try:
        from .index import meta_table

        return {t["team_id"]: {"name": t.get("name") or t["team_id"], "events": t.get("events", "")}
                for t in meta_table("teams") if t.get("team_id")}
    except (OSError, RuntimeError):
        return {}


@lru_cache(maxsize=1)
def player_names() -> dict[str, str]:
    try:
        from .index import meta_table

        return {p["player_id"]: p.get("name") or p["player_id"]
                for p in meta_table("players") if p.get("player_id")}
    except (OSError, RuntimeError):
        return {}


def is_game_changers(events: str) -> bool:
    return "game changers" in (events or "").lower()


def load_zones() -> dict[str, dict[str, list[list[float]]]]:
    p = zones_path()
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def zones_for(map_name: str) -> dict[str, list[tuple[float, float]]]:
    raw = load_zones().get(map_name, {})
    return {name: [(float(x), float(y)) for x, y in poly] for name, poly in raw.items()
            if isinstance(poly, list) and len(poly) >= 3}


# --- shared selection ---------------------------------------------------------------------

def _point(c: dict) -> tuple[float | None, float | None, bool]:
    """Display point of a cast: estimated landing if any, else None (map-targeted)."""
    if c["land_x"] is not None and c["land_y"] is not None:
        return c["land_x"], c["land_y"], c["land_method"] not in ("caster_position", "self")
    return None, None, False


def halo_cm(conf: float | None) -> float:
    conf = 0.0 if conf is None or math.isnan(conf) else max(0.0, min(1.0, conf))
    return HALO_MIN_CM + (1.0 - conf) * (HALO_MAX_CM - HALO_MIN_CM)


class Scout:
    def __init__(self, store: Store | None = None):
        self.store = store or Store()

    # --- picker ---------------------------------------------------------------------------
    def teams(self) -> list[dict]:
        names = team_names()
        out = []
        for tid, n_series, n_rounds in self.store.teams():
            meta = names.get(tid, {})
            out.append({"team_id": tid, "name": meta.get("name", tid), "series": n_series,
                        "rounds": n_rounds,
                        "game_changers": is_game_changers(meta.get("events", ""))})
        return out

    def maps(self, team: str) -> list[dict]:
        return [{"map": m, "games": g, "rounds": r} for m, g, r in self.store.maps(team)]

    def series(self, team: str) -> list[dict]:
        names = team_names()
        return [{"series_id": s, "event": e, "stage": st, "date": (d or "")[:10],
                 "low_rate": bool(lr), "has_supplement": bool(hs),
                 "opponent": names.get(o, {}).get("name", o)}
                for s, e, st, d, lr, hs, o in self.store.series(team)]

    # --- building blocks ------------------------------------------------------------------
    def _rounds(self, team: str, map_name: str, side: str | None = None,
                series_ids: Iterable[str] | None = None) -> list[RoundRow]:
        rows = self.store.rounds(team, map_name)
        if side:
            rows = [r for r in rows if r.side == side]
        if series_ids is not None:
            keep = set(series_ids)
            rows = [r for r in rows if r.series_id in keep]
        return rows

    def sites(self, map_name: str) -> list[Site]:
        return infer_sites([(x, y) for *_, x, y in self.store.plants(map_name)],
                           zones_for(map_name))

    def _team_plant_sites(self, team: str, map_name: str, sites: list[Site]) -> dict[str, str]:
        out = {}
        for game_id, round_id, team_id, x, y in self.store.plants(map_name):
            if team_id == team:
                s = assign_site(x, y, sites)
                if s:
                    out[f"{game_id}:{round_id}"] = s
        return out

    def bags(self, team: str, map_name: str, side: str | None = None,
             cell_cm: float = DEFAULT_CELL_CM, bucket_s: float = DEFAULT_BUCKET_S,
             horizon_s: float | None = DEFAULT_HORIZON_S) -> tuple[list[RoundBag], list[RoundRow], dict]:
        rows = self._rounds(team, map_name, side)
        keys = {r.key for r in rows}
        zones = zones_for(map_name)
        by_round: dict[str, list[Cast]] = {k: [] for k in keys}
        kinds: dict[str, Counter[str]] = {k: Counter() for k in keys}
        for c in self.store.casts(team, map_name):
            key = f"{c['game_id']}:{c['round_id']}"
            if key not in by_round or c["t_round_s"] is None:
                continue
            if horizon_s is not None and c["t_round_s"] > horizon_s:
                continue  # post-plant / retake utility is a reaction, not the setup
            x, y, _ = _point(c)
            zone = zone_for(x, y, zones, cell_cm) if x is not None else UNKNOWN_ZONE
            by_round[key].append(Cast(c["kind"] or "other", zone, float(c["t_round_s"])))
            kinds[key][c["kind"] or "other"] += 1
        sites = self.sites(map_name)
        plant_site = self._team_plant_sites(team, map_name, sites)
        bags = [build_round(r.key, by_round[r.key], r.won, plant_site.get(r.key), bucket_s)
                for r in rows]
        # Cues are counted per DISPLAY zone: "molly NW: 0 of 28 before" must be true of the
        # whole area the coach reads, not of one 15 m cell in it. Clustering keeps the cells.
        lab = ZoneLabeler(sites, cell_cm)
        bags = [replace(b, early_tokens=frozenset(lab.token(t) for t in b.early_tokens))
                for b in bags]
        return bags, rows, kinds

    # --- screens --------------------------------------------------------------------------
    def atlas(self, team: str, map_name: str, side: str | None = None,
              kinds: Iterable[str] | None = None, t_min: float | None = None,
              t_max: float | None = None, rounds: str = "all", result: str = "all") -> dict:
        rows = {r.key: r for r in self._rounds(team, map_name, side)}
        if rounds in ("pistol", "gun"):
            rows = {k: r for k, r in rows.items() if r.pistol == (rounds == "pistol")}
        if result in ("won", "lost"):
            rows = {k: r for k, r in rows.items() if r.won is (result == "won")}
        want = set(kinds) if kinds else None
        points, counts, unplaced = [], Counter(), Counter()
        for c in self.store.casts(team, map_name):
            key = f"{c['game_id']}:{c['round_id']}"
            t = c["t_round_s"]
            if key not in rows or t is None:
                continue
            kind = c["kind"] or "other"
            if (want and kind not in want) or (t_min is not None and t < t_min) or \
                    (t_max is not None and t > t_max):
                continue
            x, y, estimated = _point(c)
            if x is None:
                unplaced[kind] += 1
            counts[kind] += 1
            points.append({
                "kind": kind, "ability": c["ability"], "agent": c["agent"], "t": round(t, 1),
                "x": x, "y": y, "cast_x": c["x"], "cast_y": c["y"], "estimated": estimated,
                "method": c["land_method"], "halo_cm": round(halo_cm(c["land_conf"])),
                "low_rate": bool(c["low_rate"]), "round": key, "side": rows[key].side,
            })
        return {"team": team, "map": map_name, "side": side, "n_rounds": len(rows),
                "n_low_rate_rounds": sum(1 for r in rows.values() if r.low_rate),
                "points": points, "counts": dict(counts), "unplaced": dict(unplaced),
                "note": ESTIMATE_NOTE,
                "sites": [asdict(s) for s in self.sites(map_name)]}

    def fingerprint(self, team: str, map_name: str, side: str | None,
                    threshold: float = DEFAULT_THRESHOLD) -> tuple[Fingerprint, list[RoundBag],
                                                                   list[RoundRow], dict]:
        bags, rows, kinds = self.bags(team, map_name, side)
        return fingerprint(bags, threshold=threshold), bags, rows, kinds

    def labeler(self, map_name: str) -> ZoneLabeler:
        return ZoneLabeler(self.sites(map_name), DEFAULT_CELL_CM)

    def named_fingerprint(self, team: str, map_name: str, side: str | None,
                          threshold: float = DEFAULT_THRESHOLD):
        """Fingerprint with coach-readable zone names (display only)."""
        fp, bags, rows, kinds = self.fingerprint(team, map_name, side, threshold)
        return relabel_fingerprint(fp, self.labeler(map_name)), bags, rows, kinds

    def setups(self, team: str, map_name: str, side: str | None = None,
               threshold: float = DEFAULT_THRESHOLD) -> dict:
        fp, bags, rows, _ = self.named_fingerprint(team, map_name, side, threshold)
        out = fingerprint_json(fp)
        for s in out["setups"]:
            s["rounds"] = self.video_rounds(team, map_name, s["round_keys"], bags, rows)
        return {"team": team, "map": map_name, "side": side, **out,
                "n_low_rate_rounds": sum(1 for r in rows if r.low_rate),
                "threshold": threshold}

    def video_rounds(self, team: str, map_name: str, keys: Iterable[str],
                     bags: list[RoundBag], rows: list[RoundRow]) -> list[dict]:
        """Where to find these rounds on video, newest match first, with what to look for."""
        lab = self.labeler(map_name)
        meta = {s["series_id"]: s for s in self.series(team)}
        by_key = {b.round_key: (b, r) for b, r in zip(bags, rows, strict=True)}
        out = []
        for b, r in (by_key[k] for k in keys):
            m = meta.get(r.series_id, {})
            out.append({
                "date": (r.scheduled_start or "")[:10], "event": m.get("event"),
                "opponent": m.get("opponent"), "game": r.game_id, "round_no": r.round_no,
                "won": r.won, "site": b.site,
                "utility": [{"clock": fmt_broadcast_clock(c.t_round_s), "kind": c.kind,
                             "zone": lab.zone(c.zone)} for c in b.casts]})
        out.sort(key=lambda x: x["round_no"] or 0)
        out.sort(key=lambda x: (x["date"], x["game"]), reverse=True)
        return out

    def profiles(self, team: str, map_name: str) -> list[PlayerProfile]:
        rows = {r.key: r for r in self._rounds(team, map_name)}
        kills = []
        for k in self.store.kills(team, map_name):
            key = f"{k['game_id']}:{k['round_id']}"
            if key not in rows:
                continue
            kxy = (k["killer_x"], k["killer_y"]) if k["killer_x"] is not None else None
            vxy = (k["victim_x"], k["victim_y"]) if k["victim_x"] is not None else None
            kills.append(KillEvent(key, rows[key].side, k["t_round_s"], k["killer_id"],
                                   k["victim_id"], k["killer_team_id"], k["weapon"], kxy, vxy,
                                   bool(k["is_opening"])))
        loadouts = [LoadoutEvent(f"{g}:{r}", rows[f"{g}:{r}"].side, p, w)
                    for g, r, p, w in self.store.loadouts(team, map_name) if f"{g}:{r}" in rows]
        return profile(team, kills, loadouts)

    def operator(self, team: str, map_name: str) -> dict:
        names = player_names()
        return {"team": team, "map": map_name,
                "players": [profile_json(p, names) for p in self.profiles(team, map_name)]}

    def drift(self, team: str, map_name: str, side: str | None = None, last_n: int = 3,
              by_patch: bool = False) -> tuple[drift_mod.Drift, Fingerprint]:
        fp, bags, rows, kinds = self.fingerprint(team, map_name, side)
        order = list(dict.fromkeys(r.series_id for r in rows))
        patch_of = {r.series_id: r.patch for r in rows}
        recent, split = drift_mod.split_recent(order, last_n, patch_of, by_patch)
        if len(recent) >= len(order):  # nothing left for a baseline
            recent, split = set(), "not enough series for a baseline"
        series_of = {r.key: r.series_id for r in rows}
        lab = self.labeler(map_name)
        named = relabel_fingerprint(fp, lab)
        d = drift_mod.drift(bags, series_of, recent, fp, kinds, split)
        return relabel_drift(d, lab, named), named

    def drift_json(self, team: str, map_name: str, side: str | None = None, last_n: int = 3,
                   by_patch: bool = False) -> dict:
        d, _ = self.drift(team, map_name, side, last_n, by_patch)
        return {"team": team, "map": map_name, "side": side, **drift_json(d)}

    def counters(self, team: str, map_name: str, side: str | None = None) -> dict:
        d, fp = self.drift(team, map_name, side)
        cards = counter_cards(fp, self.profiles(team, map_name), d, player_names())
        return {"team": team, "map": map_name, "side": side,
                "cards": [c.as_dict() for c in cards]}

    def dossier(self, team: str, maps: Iterable[str] | None = None, top_maps: int = 4) -> dict:
        names = team_names()
        played = self.maps(team)
        chosen = list(maps) if maps else [m["map"] for m in played[:top_maps]]
        pages = []
        for m in chosen:
            sides = {}
            for side in ("attacker", "defender"):
                d, fp = self.drift(team, m, side)
                sides[side] = {**fingerprint_json(fp, setups=3, tells=3),
                               "cards": [c.as_dict() for c in counter_cards(fp, (), d)][:4]}
            profs = self.profiles(team, m)
            pages.append({
                "map": m, "rounds": next((p["rounds"] for p in played if p["map"] == m), 0),
                "sides": sides, "operator": [profile_json(p, player_names()) for p in profs[:2]],
                "operator_cards": [c.as_dict() for c in counter_cards(
                    Fingerprint([], [], 0, 0), profs, None, player_names())],
            })
        return {"team": team, "team_name": names.get(team, {}).get("name", team),
                "series": self.series(team), "pages": pages, "note": ESTIMATE_NOTE}


# --- JSON shapes ----------------------------------------------------------------------------

def fingerprint_json(fp: Fingerprint, setups: int | None = None, tells: int | None = None) -> dict:
    return {
        "n_rounds": fp.n_rounds, "n_rare_rounds": fp.n_rare_rounds,
        "n_no_utility": fp.n_no_utility,
        "setups": [{
            "id": s.setup_id, "name": s.name, "n": s.n, "share": s.share,
            "win_rate": s.win_rate, "win_ci": s.win_ci, "wins": s.wins, "decided": s.decided,
            "timing": ([fmt_clock(s.timing_band_s[0]), fmt_clock(s.timing_band_s[1])]
                       if s.timing_band_s else None),
            "sites": s.sites, "signature": [pretty_token(t) for t in s.signature[:8]],
            "round_keys": list(s.round_keys),
        } for s in fp.setups[:setups]],
        "tells": [{
            "setup_id": t.setup_id, "setup": t.setup_name, "cue": pretty_token(t.token),
            "text": t.describe(), "p": t.p, "ci": t.ci, "support": t.support, "hits": t.hits,
            "lift": t.lift, "base_rate": t.base_rate,
        } for t in fp.tells[:tells]],
    }


def profile_json(p: PlayerProfile, names: dict[str, str]) -> dict:
    return {
        "player_id": p.player_id, "name": names.get(p.player_id, p.player_id),
        "rounds": p.rounds, "op_rounds": p.op_rounds, "op_share": p.op_share,
        "by_side": p.by_side, "openings": p.openings.as_dict(),
        "op_openings": p.op_openings.as_dict(), "op_kills": p.op_kills,
        "first_op_kill": fmt_clock(p.first_op_kill_median_s)
        if p.first_op_kill_median_s is not None else None,
        "holds": [{"x": h.x, "y": h.y, "n": h.n, "sides": h.sides,
                   "median_t": fmt_clock(h.median_t_s) if h.median_t_s is not None else None,
                   "lines": [list(seg) for seg in h.lines]} for h in p.holds],
    }


def drift_json(d: drift_mod.Drift) -> dict[str, Any]:
    return {
        "split": d.split, "recent_rounds": d.recent_n, "baseline_rounds": d.baseline_n,
        "recent_series": list(d.recent_series),
        "setups": [{**asdict(c), "recent_share": c.recent_share,
                    "baseline_share": c.baseline_share} for c in d.setups],
        "tokens": [{**asdict(t), "text": t.describe()} for t in d.tokens[:12]],
        "mix": {k: {"recent": round(r, 2), "baseline": round(b, 2)} for k, (r, b) in d.mix.items()},
    }
