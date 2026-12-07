"""Counter-plan cards (Phase 3.5, PRODUCT_SPEC S2): deterministic templates, no LLM.

Each card turns one measured pattern into a prompt for the coach, and carries the
evidence (n) it rests on so it can be judged. Cards are only produced from patterns
that already passed the n >= 3 rule upstream.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

from .drift import Drift
from .operator_profile import PlayerProfile
from .setups import Fingerprint, pretty_token
from .stats import fmt_clock

INFO_LEAD_S = 3.0  # have info utility ready this many seconds before the band opens
MAX_CARDS = 8


@dataclass(frozen=True)
class Card:
    kind: str  # setup | tell | operator | change
    title: str
    body: str
    evidence: str
    n: int

    def as_dict(self) -> dict:
        return asdict(self)


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{round(x * 100)}%"


def setup_cards(fp: Fingerprint, top: int = 3) -> list[Card]:
    cards = []
    for s in fp.setups[:top]:
        if s.timing_band_s is None:
            continue
        lo, hi = s.timing_band_s
        ready = lo - INFO_LEAD_S
        prep = (f"Have info utility out by {fmt_clock(ready)}" if ready > 0
                else "It starts with the round, so place info utility in the buy phase")
        plants = ", ".join(f"{site} {k}" for site, k in s.sites.items())
        where = f" Plants in these rounds (inferred site): {plants} of {s.n}." if plants else ""
        cards.append(Card(
            "setup", f"Expect {s.name}",
            f"Half of this setup's casts come {fmt_clock(lo)}–{fmt_clock(hi)}.{where} "
            f"{prep}, and hold your retake utility until it commits.",
            f"{s.n} of {fp.n_rounds} rounds ({_pct(s.share)}), round win {_pct(s.win_rate)} "
            f"of {s.decided}", s.n))
    return cards


def tell_cards(fp: Fingerprint, top: int = 3) -> list[Card]:
    cards = []
    for t in fp.tells[:top]:
        cards.append(Card(
            "tell", f"Read: {pretty_token(t.token)} early",
            f"Rounds with {pretty_token(t.token)} before {fmt_clock(t.cutoff_s)} belonged to "
            f"{t.setup_name} {_pct(t.p)} of the time (base rate {_pct(t.base_rate)}). The cue is "
            f"part of the setup, so check it on VOD before you rotate on it.",
            f"{t.hits} of {t.support} rounds, 95% CI {_pct(t.ci[0])}–{_pct(t.ci[1])}", t.support))
    return cards


def operator_cards(profiles: Sequence[PlayerProfile], names: dict[str, str] | None = None,
                   top: int = 2) -> list[Card]:
    cards = []
    for p in profiles[:top]:
        if p.op_rounds < 3:
            continue
        who = (names or {}).get(p.player_id, p.player_id)
        body = f"{who} holds the Operator in {p.op_rounds} of {p.rounds} rounds."
        if p.holds:
            h = p.holds[0]
            when = f" around {fmt_clock(h.median_t_s)}" if h.median_t_s is not None else ""
            body += (f" Main hold: {h.n} Operator kills from one spot{when}; clear it with a "
                     f"flash or smoke before you peek.")
        if p.op_openings.n:
            body += (f" On Operator rounds they take the opening duel "
                     f"{p.op_openings.k} of {p.op_openings.n} times they are in it.")
        cards.append(Card("operator", f"Operator: {who}", body,
                          f"{p.op_rounds} Operator rounds, {p.op_kills} Operator kills",
                          p.op_rounds))
    return cards


def change_cards(d: Drift | None, top: int = 2) -> list[Card]:
    if d is None or d.recent_n == 0:
        return []
    cards = []
    for c in [c for c in d.setups if c.label in ("new", "abandoned")][:top]:
        verb = "New" if c.label == "new" else "Dropped"
        cards.append(Card(
            "change", f"{verb}: {c.name}",
            (f"Seen in {c.recent} of their last {c.recent_n} rounds ({d.split}) but only "
             f"{c.baseline} of {c.baseline_n} before. Prepare for it first."
             if c.label == "new" else
             f"Used {c.baseline} times before, never in the last {c.recent_n} rounds. "
             f"Don't over-prepare for it."),
            f"recent {c.recent}/{c.recent_n}, baseline {c.baseline}/{c.baseline_n}",
            c.recent + c.baseline))
    for t in [t for t in d.tokens if t.label == "new"][:top]:
        cards.append(Card("change", f"New early cue: {pretty_token(t.token)}", t.describe(),
                          f"recent {t.recent}/{t.recent_n}, baseline {t.baseline}/{t.baseline_n}",
                          t.recent))
    return cards


def counter_cards(fp: Fingerprint, profiles: Sequence[PlayerProfile] = (),
                  d: Drift | None = None, names: dict[str, str] | None = None,
                  limit: int = MAX_CARDS) -> list[Card]:
    """Change cards first (what coaches ask first), then setups, tells, Operator."""
    cards = (change_cards(d) + setup_cards(fp) + tell_cards(fp)
             + operator_cards(profiles, names))
    return cards[:limit]
