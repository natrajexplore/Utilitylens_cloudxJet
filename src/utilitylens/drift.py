"""What changed (Phase 3.4, PRODUCT_SPEC S1): recent series vs the team's baseline.

Rounds are split into `recent` (the last N series, or the latest patch) and `baseline`
(everything before). Three lenses, each with its n:
- setups: share of recent vs baseline rounds per setup → new / abandoned / more / less;
- early tells: `kind@zone` tokens before the cutoff that are new in recent rounds
  (e.g. "smoke Mid before 0:20: 4 of the last 6 rounds, 0 of 20 before");
- utility mix: casts per round by kind.
A change is only flagged with at least MIN_RECENT recent rounds behind it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from .setups import Fingerprint, RoundBag, pretty_token

MIN_RECENT = 3  # same n >= 3 rule as setups and tells
NEW_MAX_BASE_SHARE = 0.05
SHIFT_MIN = 0.20  # absolute change in share that counts as "more"/"less"


@dataclass(frozen=True)
class SetupChange:
    setup_id: str
    name: str
    recent: int
    recent_n: int
    baseline: int
    baseline_n: int
    label: str  # new | abandoned | more | less | stable

    @property
    def recent_share(self) -> float:
        return self.recent / self.recent_n if self.recent_n else 0.0

    @property
    def baseline_share(self) -> float:
        return self.baseline / self.baseline_n if self.baseline_n else 0.0


@dataclass(frozen=True)
class TokenChange:
    token: str
    recent: int
    recent_n: int
    baseline: int
    baseline_n: int
    label: str  # new | dropped

    def describe(self, cutoff: str = "0:20") -> str:
        return (f"{pretty_token(self.token)} before {cutoff}: {self.recent} of the last "
                f"{self.recent_n} rounds, {self.baseline} of {self.baseline_n} before")


@dataclass(frozen=True)
class Drift:
    recent_n: int
    baseline_n: int
    recent_series: tuple[str, ...]
    split: str  # "last N series" or "patch X"
    setups: list[SetupChange]
    tokens: list[TokenChange]
    mix: dict[str, tuple[float, float]]  # kind → (recent per round, baseline per round)


def label_setup(recent: int, recent_n: int, base: int, base_n: int) -> str:
    rs = recent / recent_n if recent_n else 0.0
    bs = base / base_n if base_n else 0.0
    if recent >= MIN_RECENT and bs <= NEW_MAX_BASE_SHARE:
        return "new"
    if recent == 0 and base >= MIN_RECENT and recent_n >= MIN_RECENT:
        return "abandoned"
    if recent >= MIN_RECENT and rs - bs >= SHIFT_MIN:
        return "more"
    if base >= MIN_RECENT and recent_n >= MIN_RECENT and bs - rs >= SHIFT_MIN:
        return "less"
    return "stable"


def split_recent(series_order: Sequence[str], last_n: int = 3,
                 patch_of: Mapping[str, str | None] | None = None,
                 by_patch: bool = False) -> tuple[set[str], str]:
    """Pick the recent series: the last N (oldest-first input), or those on the latest patch."""
    if by_patch and patch_of:
        latest = patch_of.get(series_order[-1]) if series_order else None
        if latest:
            return {s for s in series_order if patch_of.get(s) == latest}, f"patch {latest}"
    return set(series_order[-last_n:]), f"last {min(last_n, len(series_order))} series"


def drift(rounds: Sequence[RoundBag], series_of: Mapping[str, str], recent_series: Iterable[str],
          fp: Fingerprint, kinds_by_round: Mapping[str, Counter[str]], split: str = "") -> Drift:
    recent_series = set(recent_series)
    recent_keys = {r.round_key for r in rounds if series_of.get(r.round_key) in recent_series}
    rn = len(recent_keys)
    bn = len(rounds) - rn

    changes = []
    for s in fp.setups:
        rec = sum(1 for k in s.round_keys if k in recent_keys)
        base = len(s.round_keys) - rec
        changes.append(SetupChange(s.setup_id, s.name, rec, rn, base, bn,
                                   label_setup(rec, rn, base, bn)))
    order = {"new": 0, "abandoned": 1, "more": 2, "less": 3, "stable": 4}
    changes.sort(key=lambda c: (order[c.label], -abs(c.recent_share - c.baseline_share)))

    rc = Counter(t for r in rounds if r.round_key in recent_keys for t in r.early_tokens)
    bc = Counter(t for r in rounds if r.round_key not in recent_keys for t in r.early_tokens)
    tokens = []
    for tok in set(rc) | set(bc):
        r, b = rc[tok], bc[tok]
        if rn and r >= MIN_RECENT and (b / bn if bn else 0.0) <= NEW_MAX_BASE_SHARE:
            tokens.append(TokenChange(tok, r, rn, b, bn, "new"))
        elif rn >= MIN_RECENT and r == 0 and bn and b / bn >= 0.3:
            tokens.append(TokenChange(tok, r, rn, b, bn, "dropped"))
    tokens.sort(key=lambda t: (t.label != "new", -(t.recent if t.label == "new" else t.baseline),
                               t.token))

    mix: dict[str, tuple[float, float]] = {}
    kinds = {k for c in kinds_by_round.values() for k in c}
    for kind in sorted(kinds):
        r = sum(kinds_by_round.get(k, Counter())[kind] for k in recent_keys)
        b = sum(c[kind] for key, c in kinds_by_round.items() if key not in recent_keys)
        mix[kind] = (r / rn if rn else 0.0, b / bn if bn else 0.0)
    return Drift(rn, bn, tuple(sorted(recent_series)), split, changes, tokens, mix)
