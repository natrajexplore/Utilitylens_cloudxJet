"""Static export for the hosted hackathon demo (organiser answers: docs/DISCORD_QUESTIONS.md).

Runs the same `Scout` functions as the local app for a few teams and writes finished
results as static files, so nothing that can query the data ever goes online.

Rules enforced here, not left to review:
- At most MAX_TEAMS teams and MAX_MAPS maps each (the licence allows small excerpts).
- Every field is listed below as kept, renamed or dropped. A field nobody listed stops the
  export, so a new API field cannot reach the demo by accident.
- GRID ids never leave: teams, players and rounds get demo keys, and every exported string
  is checked against the ids in the cache.
- Positions are rounded to POSITION_STEP_CM.
- Output goes to `<cache dir>/demo` only (gitignored; the data guard blocks it as well).

Usage: python -m utilitylens.demo --team "<name or id>" [--team ...] [--web web/dist-demo]
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from . import scout as scout_mod
from .config import REPO_ROOT, cache_dir
from .scout import Scout

MAX_TEAMS, MAX_MAPS = 3, 3
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
POSITION_STEP_CM = 50
MIN_ID_LEN = 5  # shorter ids look like ordinary numbers; they are caught by the name check
MANIFEST = "demo-export.json"  # marks a folder this module wrote and may replace

SIDES = ("attacker", "defender")
ROUND_FILTERS = ("all", "pistol", "gun")
RESULT_FILTERS = ("all", "won", "lost")
DRIFT_WINDOWS = (2, 3, 4, 5, 6)  # the choices in web/src/views/drift.ts

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _\-]{0,63}$")
_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-]*")


class DemoError(RuntimeError):
    """The export was stopped; nothing was published or replaced."""


# --- field lists --------------------------------------------------------------------------
# A spec is KEEP, DROP, a function applied to the value, [spec] for a list, {"*": spec} for
# a mapping with free keys, or {field: spec} for an object.

KEEP, DROP = "keep", "drop"


def _plain(value: Any, where: str) -> Any:
    if isinstance(value, list | tuple):
        return [_plain(v, where) for v in value]
    if value is None or isinstance(value, str | int | float | bool):
        return value
    raise DemoError(f"{where}: expected a plain value, got {type(value).__name__}")


def prune(value: Any, spec: Any, where: str = "$") -> Any:
    """Apply a spec. Unknown fields raise instead of passing through."""
    if value is None:
        return None
    if spec == KEEP:
        return _plain(value, where)
    if callable(spec):
        return spec(value)
    if isinstance(spec, list):
        return [prune(v, spec[0], f"{where}[]") for v in value]
    if not isinstance(value, dict):
        raise DemoError(f"{where}: expected an object, got {type(value).__name__}")
    if set(spec) == {"*"}:
        return {k: prune(v, spec["*"], f"{where}.*") for k, v in value.items()}
    unknown = sorted(set(value) - set(spec))
    if unknown:
        raise DemoError(f"{where}: field(s) not reviewed for the demo: {', '.join(unknown)}")
    return {k: prune(v, spec[k], f"{where}.{k}") for k, v in value.items() if spec[k] != DROP}


def position(value: Any) -> Any:
    """Centimetres rounded to the demo step; nested lists (kill lines) too."""
    if isinstance(value, list | tuple):
        return [position(v) for v in value]
    return None if value is None else int(round(value / POSITION_STEP_CM) * POSITION_STEP_CM)


def slug(name: str) -> str:
    return _SLUG_RE.sub("-", name.lower()).strip("-") or "team"


class Keys:
    """GRID id → short demo key, numbered in order of first use."""

    def __init__(self, prefix: str):
        self.prefix = prefix
        self._map: dict[str, str] = {}

    def __call__(self, value: str) -> str:
        return self._map.setdefault(str(value), f"{self.prefix}{len(self._map) + 1}")


def _keep(*fields: str) -> dict[str, str]:
    return dict.fromkeys(fields, KEEP)


def _drop(*fields: str) -> dict[str, str]:
    return dict.fromkeys(fields, DROP)


class Specs:
    """Field lists for one team; round and player keys stay consistent across its files."""

    def __init__(self, name_check: Callable[[Any], Any]):
        rounds, players = Keys("r"), Keys("p")
        card = _keep("kind", "title", "body", "evidence", "n")
        site = {**_keep("name", "n", "inferred"), "x": position, "y": position}
        setup = {**_keep("id", "name", "n", "share", "win_rate", "win_ci", "wins", "decided",
                         "timing", "signature"),
                 "sites": {"*": KEEP}, "round_keys": [rounds]}
        tell = _keep("setup_id", "setup", "cue", "text", "p", "ci", "support", "hits", "lift",
                     "base_rate")
        video = {**_keep("date", "round_no", "won", "site"), **_drop("event", "game"),
                 "opponent": name_check, "utility": [_keep("clock", "kind", "zone")]}
        found = {**_keep("n_rounds", "n_rare_rounds", "n_no_utility"), "tells": [tell]}
        rate = _keep("k", "n", "rate", "ci")
        hold = {**_keep("n", "median_t"), "x": position, "y": position, "lines": position,
                "sides": {"*": KEEP}}
        player = {"player_id": players, "name": name_check,
                  **_keep("rounds", "op_rounds", "op_share", "op_kills", "first_op_kill"),
                  "by_side": {"*": _keep("rounds", "op_rounds")},
                  "openings": rate, "op_openings": rate, "holds": [hold]}
        change = _keep("setup_id", "name", "recent", "recent_n", "baseline", "baseline_n",
                       "label", "recent_share", "baseline_share")
        token = _keep("token", "recent", "recent_n", "baseline", "baseline_n", "label", "text")
        head = _drop("team", "map", "side")

        self.map = _keep("map", "games", "rounds")
        self.atlas = {
            **head, **_keep("n_rounds", "n_low_rate_rounds", "note"),
            "counts": {"*": KEEP}, "unplaced": {"*": KEEP}, "sites": [site],
            "points": [{**_keep("kind", "t", "halo_cm", "low_rate"),
                        **_drop("ability", "agent", "estimated", "method", "side"),
                        "x": position, "y": position, "cast_x": position, "cast_y": position,
                        "round": rounds}],
        }
        self.setups = {**head, **found, **_keep("n_low_rate_rounds"), **_drop("threshold"),
                       "setups": [{**setup, "rounds": [video]}]}
        self.operator = {**_drop("team", "map"), "players": [player]}
        self.drift = {**head, **_keep("split", "recent_rounds", "baseline_rounds"),
                      **_drop("recent_series"), "setups": [change], "tokens": [token],
                      "mix": {"*": _keep("recent", "baseline")}}
        self.counters = {**head, "cards": [card]}
        self.dossier = {
            **_drop("team"), "team_name": name_check, "note": KEEP,
            "series": [{**_drop("series_id", "event", "stage", "has_supplement", "opponent"),
                        **_keep("date", "low_rate")}],
            "pages": [{**_keep("map", "rounds"), "operator": [player], "operator_cards": [card],
                       "sides": {"*": {**found, "setups": [setup], "cards": [card]}}}],
        }


SILHOUETTE = {**_keep("width", "height"), **_drop("n_points", "orientation"),
              "bounds": _keep("min_x", "min_y", "max_x", "max_y")}


# --- safety checks ------------------------------------------------------------------------

def grid_ids(store) -> set[str]:
    """Every series, game, round, team and player id in the cache."""
    ids: set[str] = set()
    for table, cols in (("series", ["series_id"]), ("games", ["game_id"]),
                        ("rounds", ["series_id", "game_id", "round_id", "team_a_id", "team_b_id"]),
                        ("kills", ["killer_id", "victim_id"]), ("loadouts", ["player_id"]),
                        ("casts", ["player_id"])):
        for col in cols:  # fixed names above, never user input
            ids.update(str(r[0]) for r in store.q(
                f"SELECT DISTINCT {col} FROM {table} WHERE {col} IS NOT NULL"))
    return ids


def strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(value, list | tuple):
        for v in value:
            yield from strings(v)


def find_leak(value: Any, ids: set[str]) -> str | None:
    """First exported string that contains a GRID id, or None."""
    for s in strings(value):
        if any(len(t) >= MIN_ID_LEN and t in ids for t in (s, *_TOKEN_RE.findall(s))):
            return s
    return None


# --- export -------------------------------------------------------------------------------

class Exporter:
    def __init__(self, scout: Scout, out: Path):
        self.scout, self.out = scout, out
        self.ids = grid_ids(scout.store)
        self.names = {n for i, t in scout_mod.team_names().items() if (n := t["name"]) != i}
        self.names |= {n for i, n in scout_mod.player_names().items() if n != i}
        self.files = self.total = self.largest = 0

    def name(self, value: Any) -> str:
        """A display name. An id standing in for a missing name stops the export."""
        if str(value) in self.ids and value not in self.names:
            raise DemoError("a team or player has no name in the data clone's meta files")
        return str(value)

    def write(self, path: str, data: bytes) -> None:
        if len(data) > MAX_FILE_BYTES:
            raise DemoError(f"{path} is {len(data) / 1e6:.1f} MB; the limit is "
                            f"{MAX_FILE_BYTES / 1e6:.1f} MB")
        self.files += 1
        self.total += len(data)
        self.largest = max(self.largest, len(data))
        if self.total > MAX_TOTAL_BYTES:
            raise DemoError(f"export is over {MAX_TOTAL_BYTES / 1e6:.0f} MB; use fewer maps")
        target = self.out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def write_json(self, path: str, value: Any, spec: Any) -> Any:
        clean = prune(value, spec, path)
        if find_leak(clean, self.ids):
            raise DemoError(f"{path}: a GRID id would be exported")
        self.write(path, json.dumps(clean, separators=(",", ":"), ensure_ascii=False,
                                    allow_nan=False).encode())
        return clean

    def silhouette(self, map_name: str) -> None:
        from .silhouette import encode_png, silhouette

        r = silhouette(*self.scout.store.positions(map_name))
        self.write(f"data/maps/{map_name}.png", encode_png(r.rgba))
        self.write_json(f"data/maps/{map_name}.json", r.meta(), SILHOUETTE)
        self.write_json(f"data/maps/{map_name}-zones.json",
                        scout_mod.load_zones().get(map_name, {}), {"*": KEEP})

    def last_met_us(self, team: str) -> dict | None:
        """Latest cached match against a Cloud9 team. By name: display text only."""
        met = [{"team": s["opponent"], "date": s["date"]} for s in self.scout.series(team)
               if s["opponent"].startswith("Cloud9")]
        return max(met, key=lambda m: m["date"]) if met else None

    def team(self, info: dict, key: str, maps: list[dict]) -> dict:
        """All files of one team; returns its start-page entry."""
        sc, tid, spec, base = self.scout, info["team_id"], Specs(self.name), f"data/{key}"
        self.write_json(f"{base}/maps.json", maps, [spec.map])
        names = [m["map"] for m in maps]
        for m in names:
            for side in (None, *SIDES):
                for rounds in ROUND_FILTERS:
                    for result in RESULT_FILTERS:
                        a = sc.atlas(tid, m, side, rounds=rounds, result=result)
                        for p in a["points"]:
                            if p["x"] is not None:  # the caster is only drawn without a landing
                                p["cast_x"] = p["cast_y"] = None
                        self.write_json(f"{base}/{m}/atlas-{side or 'all'}-{rounds}-{result}.json",
                                        a, spec.atlas)
            for side in SIDES:
                self.write_json(f"{base}/{m}/setups-{side}.json", sc.setups(tid, m, side),
                                spec.setups)
                self.write_json(f"{base}/{m}/counters-{side}.json", sc.counters(tid, m, side),
                                spec.counters)
                for n in DRIFT_WINDOWS:
                    self.write_json(f"{base}/{m}/drift-{side}-{n}.json",
                                    sc.drift_json(tid, m, side, n), spec.drift)
                self.write_json(f"{base}/{m}/drift-{side}-patch.json",
                                sc.drift_json(tid, m, side, by_patch=True), spec.drift)
            self.write_json(f"{base}/{m}/operator.json", sc.operator(tid, m), spec.operator)
        self.write_json(f"{base}/dossier.json", sc.dossier(tid, names), spec.dossier)
        cards = prune(sc.counters(tid, names[0], "attacker"), spec.counters)["cards"]
        return {"team": key, "name": info["name"], "map": names[0], "side": "attacker",
                "card": cards[0] if cards else None, "met": self.last_met_us(tid)}

    def run(self, team_ids: Sequence[str], max_maps: int = MAX_MAPS) -> None:
        if not 1 <= len(team_ids) <= MAX_TEAMS or len(set(team_ids)) != len(team_ids):
            raise DemoError(f"choose 1 to {MAX_TEAMS} different teams")
        if not 1 <= max_maps <= MAX_MAPS:
            raise DemoError(f"choose 1 to {MAX_MAPS} maps per team")
        cached = {t["team_id"]: t for t in self.scout.teams()}
        picker, start, used, drawn = [], [], set(), set()
        for tid in team_ids:
            info = cached.get(tid)
            maps = self.scout.maps(tid)[:max_maps] if info else []
            if not maps:
                raise DemoError(f"team {tid} has no rounds in the cache; run make ingest first")
            key = slug(self.name(info["name"]))
            if key in used:
                raise DemoError(f"two teams share the demo key {key!r}")
            used.add(key)
            for m in maps:
                if not _FILE_RE.fullmatch(m["map"]):
                    raise DemoError("a map name is not safe to use as a file name")
            picker.append({**info, "team_id": key})
            start.append(self.team(info, key, maps))
            for name in [m["map"] for m in maps if m["map"] not in drawn]:
                drawn.add(name)
                self.silhouette(name)
        self.write_json("data/teams.json", picker,
                        [_keep("team_id", "name", "series", "rounds", "game_changers")])
        self.write_json("data/start.json", start, [{
            **_keep("team", "name", "map", "side"), "met": _keep("team", "date"),
            "card": _keep("kind", "title", "body", "evidence", "n")}])


def add_web(web: Path, out: Path) -> None:
    """Copy the demo build of the web app next to the data; tell search engines to stay out."""
    from .api import SECURITY_HEADERS, WEB_CSP

    index = web / "index.html"
    if not index.is_file():
        raise DemoError(f"no demo build at {web}: run `npm run build:demo` in web/ first")
    shutil.copytree(web, out, dirs_exist_ok=True)
    html = index.read_text(encoding="utf-8")
    if "<head>" not in html:
        raise DemoError("the demo build's index.html has no <head>")
    (out / "index.html").write_text(html.replace(
        "<head>", '<head>\n    <meta name="robots" content="noindex, nofollow" />', 1),
        encoding="utf-8")
    headers = {**SECURITY_HEADERS, "Content-Security-Policy": WEB_CSP,
               "Cache-Control": "public, max-age=300", "X-Robots-Tag": "noindex, nofollow"}
    (out / "_headers").write_text(
        "/*\n" + "".join(f"  {k}: {v}\n" for k, v in headers.items()), encoding="utf-8")


def _clear(folder: Path) -> None:
    """Delete an earlier export, and only that."""
    if not folder.exists():
        return
    if not (folder / MANIFEST).is_file():
        raise DemoError(f"{folder} was not written by this exporter; move it away first")
    shutil.rmtree(folder)


def export(scout: Scout, team_ids: Sequence[str], max_maps: int = MAX_MAPS,
           web: Path | None = None) -> tuple[Path, Exporter]:
    """Build in a temporary folder and swap it in only when every check has passed."""
    out = cache_dir() / "demo"
    tmp = cache_dir() / "demo.tmp"
    _clear(tmp)
    tmp.mkdir()
    (tmp / MANIFEST).write_text('{"made_by": "utilitylens.demo"}\n', encoding="utf-8")
    ex = Exporter(scout, tmp)
    ex.run(team_ids, max_maps)
    if web is not None:
        add_web(web, tmp)
    _clear(out)
    tmp.rename(out)
    return out, ex


def resolve(query: str) -> str:
    from .index import TEAM_ID, TEAM_NAME, find_team

    found = find_team(query)
    if len(found) != 1:
        options = ", ".join(f"{t.get(TEAM_NAME)} ({t.get(TEAM_ID)})" for t in found[:10])
        raise DemoError(f"{query!r} matches {len(found)} teams: {options or 'none'}")
    return found[0][TEAM_ID]


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m utilitylens.demo",
                                 description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--team", action="append", required=True, help="name or id; repeatable")
    ap.add_argument("--maps", type=int, default=MAX_MAPS, help="maps per team, most played first")
    ap.add_argument("--web", type=Path, help="demo build of the web app, e.g. web/dist-demo")
    args = ap.parse_args(argv)
    scout = Scout()
    try:
        web = None if args.web is None else (REPO_ROOT / args.web).resolve()
        out, ex = export(scout, [resolve(t) for t in args.team], args.maps, web)
    except DemoError as exc:
        print(f"demo export stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        scout.store.close()
    print(f"demo export: {ex.files} data files, {ex.total / 1e6:.1f} MB, "
          f"largest {ex.largest / 1e6:.2f} MB")
    print("checks passed: listed fields only, no GRID ids, within the size limits")
    print(f"folder: {out}  (review it with `make demo-view`; nothing has been uploaded)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
