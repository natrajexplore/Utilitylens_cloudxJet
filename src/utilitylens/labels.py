"""Coach-readable names for grid zones (display only).

Setups are clustered on fine 15 m grid cells (A13); "cell5_3" means nothing to a coach.
For display, a cell is named after the nearest inferred site ("S site"), the middle of
the map ("mid"), or its compass direction from the map centre ("NW"). Coach zones keep
their own names, and map-targeted casts (no landing point) read "map-placed".
Clustering itself is untouched: only finished results are relabelled.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import replace

from .drift import Drift
from .setups import UNKNOWN_ZONE, Fingerprint, Setup, Tell, pretty_token
from .sites import Site, compass

NEAR_SITE_CM = 2000.0
MID_CM = 1800.0
MAP_PLACED = "map-placed"
_CELL_RE = re.compile(r"^cell(-?\d+)_(-?\d+)$")


class ZoneLabeler:
    def __init__(self, sites: Sequence[Site], cell_cm: float,
                 centre: tuple[float, float] | None = None):
        self.sites = list(sites)
        self.cell_cm = cell_cm
        if centre is None and self.sites:
            centre = (sum(s.x for s in self.sites) / len(self.sites),
                      sum(s.y for s in self.sites) / len(self.sites))
        self.centre = centre

    def zone(self, zone: str) -> str:
        if zone == UNKNOWN_ZONE:
            return MAP_PLACED
        m = _CELL_RE.match(zone)
        if not m:
            return zone  # a coach zone
        x = (int(m.group(1)) + 0.5) * self.cell_cm
        y = (int(m.group(2)) + 0.5) * self.cell_cm
        if self.sites:
            near = min(self.sites, key=lambda s: math.hypot(s.x - x, s.y - y))
            if math.hypot(near.x - x, near.y - y) <= NEAR_SITE_CM:
                return near.name
        if self.centre is None:
            return zone
        dx, dy = x - self.centre[0], y - self.centre[1]
        return "mid" if math.hypot(dx, dy) <= MID_CM else compass(dx, dy)

    def token(self, tok: str) -> str:
        parts = tok.split("@")
        if len(parts) >= 2:
            parts[1] = self.zone(parts[1])
        return "@".join(parts)


def _dedupe(tokens) -> tuple[str, ...]:
    return tuple(dict.fromkeys(tokens))


def relabel_setup(s: Setup, lab: ZoneLabeler) -> Setup:
    sig = _dedupe(lab.token(t) for t in s.signature)
    top_site = next(iter(s.sites), None)
    # Lead with the most telling token: a named kind with a known landing zone.
    telling = [t for t in sig if not t.startswith("other@") and f"@{MAP_PLACED}" not in t]
    lead = pretty_token((telling or list(sig))[0]) if sig else "mixed utility"
    return replace(s, signature=sig, name=f"{top_site + ' · ' if top_site else ''}{lead}")


def relabel_fingerprint(fp: Fingerprint, lab: ZoneLabeler) -> Fingerprint:
    setups = [relabel_setup(s, lab) for s in fp.setups]
    names = {s.setup_id: s.name for s in setups}
    tells: list[Tell] = []
    seen: set[tuple[str, str]] = set()
    for t in fp.tells:
        nt = replace(t, token=lab.token(t.token), setup_name=names.get(t.setup_id, t.setup_name))
        if (nt.setup_id, nt.token) not in seen:  # two cells can share a display name
            seen.add((nt.setup_id, nt.token))
            tells.append(nt)
    return replace(fp, setups=setups, tells=tells)


def relabel_drift(d: Drift, lab: ZoneLabeler, fp_named: Fingerprint | None = None) -> Drift:
    names = {s.setup_id: s.name for s in fp_named.setups} if fp_named else {}
    return replace(
        d,
        setups=[replace(c, name=names.get(c.setup_id, c.name)) for c in d.setups],
        tokens=[replace(t, token=lab.token(t.token)) for t in d.tokens],
    )
