"""Bomb sites inferred from plant positions (A7: the feed has no site field).

Plants on a map cluster tightly around its sites. DBSCAN finds the clusters; each is
named by a coach zone if its centre lies in one, else by its compass direction from the
centre of all plants ("W site", "NE site"), which matches the north-up silhouette.
Every site label is shown as inferred in the UI.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from .setups import Polygon, point_in_polygon

SITE_EPS_CM = 1200.0  # plants within 12 m chain into one site
SITE_MIN_SHARE = 0.05  # a site needs at least 5% of the map's plants (and 3)
ASSIGN_RADIUS_CM = 2500.0
COMPASS = ["E", "NE", "N", "NW", "W", "SW", "S", "SE"]


@dataclass(frozen=True)
class Site:
    name: str
    x: float
    y: float
    n: int
    inferred: bool = True


def compass(dx: float, dy: float) -> str:
    """Direction of (dx, dy) as one of 8 compass labels (y up = north)."""
    if dx == 0 and dy == 0:
        return "C"
    a = math.degrees(math.atan2(dy, dx)) % 360
    return COMPASS[int(((a + 22.5) % 360) // 45)]


def infer_sites(points: Sequence[tuple[float, float]], zones: Mapping[str, Polygon] | None = None,
                eps: float = SITE_EPS_CM) -> list[Site]:
    pts = np.asarray([p for p in points if p is not None], dtype=float).reshape(-1, 2)
    if len(pts) < 3:
        return []
    from sklearn.cluster import DBSCAN

    min_samples = max(3, math.ceil(SITE_MIN_SHARE * len(pts)))
    labels = DBSCAN(eps=eps, min_samples=min_samples).fit(pts).labels_
    centre = pts.mean(axis=0)
    raw = []
    for lab in sorted(set(labels) - {-1}):
        members = pts[labels == lab]
        cx, cy = members.mean(axis=0)
        raw.append((float(cx), float(cy), len(members)))
    sites: list[Site] = []
    used: set[str] = set()
    for cx, cy, n in sorted(raw, key=lambda s: -s[2]):
        zone = next((z for z, poly in (zones or {}).items()
                     if len(poly) >= 3 and point_in_polygon(cx, cy, poly)), None)
        name = zone or f"{compass(cx - centre[0], cy - centre[1])} site"
        base, k = name, 2
        while name in used:  # two clusters in the same direction
            name, k = f"{base} {k}", k + 1
        used.add(name)
        sites.append(Site(name, cx, cy, n, inferred=zone is None))
    return sites


def assign_site(x: float | None, y: float | None, sites: Sequence[Site],
                radius: float = ASSIGN_RADIUS_CM) -> str | None:
    """Nearest site within `radius` of a plant, else None."""
    if x is None or y is None or not sites:
        return None
    best = min(sites, key=lambda s: (s.x - x) ** 2 + (s.y - y) ** 2)
    return best.name if math.hypot(best.x - x, best.y - y) <= radius else None
