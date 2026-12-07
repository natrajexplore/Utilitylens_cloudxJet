"""Load and validate the ability catalogue (abilities.yaml).

`yaml.safe_load` only (no arbitrary object construction), and every row is checked
before the landing model sees it: unknown keys, categories or out-of-range physics are
errors, not silent defaults.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

CATALOGUE_PATH = Path(__file__).with_name("abilities.yaml")
CATEGORIES = {"projectile", "aim_ray", "map_targeted", "self", "other"}
KINDS = {"smoke", "flash", "molly", "recon", "wall", "heal", "trap", "other"}
ALLOWED_KEYS = {"character", "slot", "category", "kind", "launch_speed", "max_range",
                "gravity", "inherit_velocity", "verify"}
MAX_SPEED_CM_S = 20_000.0   # 200 m/s: far above any thrown utility
MAX_RANGE_CM = 20_000.0     # 200 m: larger than any map


class CatalogueError(ValueError):
    pass


@dataclass(frozen=True)
class Ability:
    ability_id: str
    character: str
    slot: str
    category: str
    kind: str
    launch_speed: float | None = None
    max_range: float | None = None
    gravity: float | None = None
    inherit_velocity: bool = True
    verify: bool = True

    def landing_params(self) -> dict[str, float]:
        out: dict[str, float] = {"inherit_velocity": float(self.inherit_velocity)}
        for k in ("launch_speed", "max_range", "gravity"):
            v = getattr(self, k)
            if v is not None:
                out[k] = v
        return out


def _num(aid: str, key: str, value: Any, hi: float) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CatalogueError(f"{aid}.{key}: expected a number")
    v = float(value)
    if not math.isfinite(v) or v <= 0 or v > hi:
        raise CatalogueError(f"{aid}.{key}: {v} outside (0, {hi}]")
    return v


def parse_catalogue(raw: Any) -> dict[str, Ability]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise CatalogueError("catalogue must be a mapping of ability id → fields")
    out: dict[str, Ability] = {}
    for aid, row in raw.items():
        aid = str(aid)
        if not isinstance(row, dict):
            raise CatalogueError(f"{aid}: expected a mapping")
        extra = set(row) - ALLOWED_KEYS
        if extra:
            raise CatalogueError(f"{aid}: unknown keys {sorted(extra)}")
        cat, kind = row.get("category"), row.get("kind", "other")
        if cat not in CATEGORIES:
            raise CatalogueError(f"{aid}.category: {cat!r} not in {sorted(CATEGORIES)}")
        if kind not in KINDS:
            raise CatalogueError(f"{aid}.kind: {kind!r} not in {sorted(KINDS)}")
        speed = _num(aid, "launch_speed", row.get("launch_speed"), MAX_SPEED_CM_S)
        if cat == "projectile" and speed is None:
            raise CatalogueError(f"{aid}: projectile needs launch_speed")
        out[aid] = Ability(
            ability_id=aid,
            character=str(row.get("character", "")),
            slot=str(row.get("slot", "")),
            category=cat,
            kind=kind,
            launch_speed=speed,
            max_range=_num(aid, "max_range", row.get("max_range"), MAX_RANGE_CM),
            gravity=_num(aid, "gravity", row.get("gravity"), 10_000.0),
            inherit_velocity=bool(row.get("inherit_velocity", True)),
            verify=bool(row.get("verify", True)),
        )
    return out


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate keys (plain safe_load keeps the last one silently)."""


def _no_duplicates(loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    seen: set[Any] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise CatalogueError(f"duplicate key {key!r} (line {key_node.start_mark.line + 1})")
        seen.add(key)
    return loader.construct_mapping(node, deep=deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)


def load_catalogue(path: Path = CATALOGUE_PATH) -> dict[str, Ability]:
    with path.open(encoding="utf-8") as f:
        return parse_catalogue(yaml.load(f, Loader=_UniqueKeyLoader))  # a SafeLoader subclass: no object tags


def missing_abilities(catalogue: dict[str, Ability], ability_ids: Iterable[str | None]) -> set[str]:
    """Ability ids seen in the data that have no catalogue row (casts fall back to 'other')."""
    return {a for a in ability_ids if a and a not in catalogue}
