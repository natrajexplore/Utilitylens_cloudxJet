"""Streaming readers for GRID `.jsonl.zst` feeds and ability supplements.

Rules (AGENTS.md §1-2): stream line by line, never decompress the corpus, treat each
feed session separately, and drop games rolled back by `series-!started-game`.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

SESSION_START_TYPE = "grid-started-feed"  # verified A4 (docs/ASSUMPTIONS.md)
ROLLBACK_GAME_TYPE = "series-!started-game"  # verified A5 (starter README)


def open_zst_text(path: str | Path) -> TextIO:
    """Open a zstd file as UTF-8 text. Python 3.14+ uses the stdlib."""
    try:
        from compression import zstd  # type: ignore[import-not-found]

        return zstd.open(path, "rt", encoding="utf-8")
    except ImportError:
        import zstandard

        return zstandard.open(path, "rt", encoding="utf-8")


# A full seriesState can be several MB; anything far beyond this is corrupt or hostile.
MAX_LINE_CHARS = 64 * 1024 * 1024


class FeedFormatError(ValueError):
    """A line in a feed could not be used. Carries the 1-based line number, never the line."""

    def __init__(self, path: str | Path, line_no: int, reason: str):
        super().__init__(f"{Path(path).name}: line {line_no}: {reason}")
        self.line_no = line_no


def read_jsonl_zst(
    path: str | Path, *, max_line_chars: int = MAX_LINE_CHARS, skip_bad: bool = False
) -> Iterator[dict[str, Any]]:
    """Yield one parsed JSON object per line.

    Oversized, malformed or non-object lines raise FeedFormatError (or are skipped with
    `skip_bad=True`). Error messages never include line content, so a bad line can't
    leak data into logs or agent transcripts.
    """
    with open_zst_text(path) as f:
        for line_no, line in enumerate(f, start=1):
            if len(line) > max_line_chars:
                if skip_bad:
                    continue
                raise FeedFormatError(path, line_no, f"line longer than {max_line_chars} chars")
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                if skip_bad:
                    continue
                raise FeedFormatError(path, line_no, f"invalid JSON at column {exc.colno}") from None
            if not isinstance(obj, dict):
                if skip_bad:
                    continue
                raise FeedFormatError(path, line_no, "line is not a JSON object")
            yield obj


def event_types(envelope: dict[str, Any]) -> list[str]:
    return [e.get("type", "") for e in envelope.get("events", [])]


@dataclass(frozen=True)
class EventRef:
    session: int
    sequence_number: int | None
    occurred_at: str
    envelope_id: str | None
    event: dict[str, Any]


def iter_sessions(envelopes: Iterable[dict[str, Any]]) -> Iterator[tuple[int, dict[str, Any]]]:
    """Tag each envelope with a session index (0-based).

    A new session starts at an envelope containing a `grid-started-feed` event, except
    for the very first envelope of the file.
    """
    session = 0
    seen_any = False
    for env in envelopes:
        if seen_any and SESSION_START_TYPE in event_types(env):
            session += 1
        seen_any = True
        yield session, env


def rolled_back_game_ids(envelopes: Iterable[dict[str, Any]]) -> dict[int, set[str]]:
    """First pass: per session, the game IDs reverted by `series-!started-game`."""
    out: dict[int, set[str]] = {}
    for session, env in iter_sessions(envelopes):
        for e in env.get("events", []):
            if e.get("type") == ROLLBACK_GAME_TYPE:
                gid = (e.get("target") or {}).get("id")  # target = the game (A5)
                if gid is not None:
                    out.setdefault(session, set()).add(str(gid))
    return out


def rolled_back_game_ids_in_file(path: str | Path) -> dict[int, set[str]]:
    """Same as `rolled_back_game_ids(read_jsonl_zst(path))`, about 3x faster.

    Only lines that mention a session start or a rollback are JSON-parsed; every other
    line can't change the result. A false-positive mention just costs one parse.
    """
    markers = (SESSION_START_TYPE, ROLLBACK_GAME_TYPE)

    def relevant() -> Iterator[dict[str, Any]]:
        with open_zst_text(path) as f:
            seen_envelope = False
            for line_no, line in enumerate(f, start=1):
                if len(line) > MAX_LINE_CHARS:
                    raise FeedFormatError(path, line_no, f"line longer than {MAX_LINE_CHARS} chars")
                if not line.strip():
                    continue
                if not seen_envelope or any(m in line for m in markers):
                    seen_envelope = True
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise FeedFormatError(path, line_no, f"invalid JSON at column {exc.colno}") from None
                    if isinstance(obj, dict):
                        yield obj

    return rolled_back_game_ids(relevant())


def iter_events(path: str | Path) -> Iterator[EventRef]:
    """Stream every event with its session index and envelope metadata."""
    for session, env in iter_sessions(read_jsonl_zst(path)):
        for e in env.get("events", []):
            yield EventRef(
                session=session,
                sequence_number=env.get("sequenceNumber"),
                occurred_at=env.get("occurredAt", ""),
                envelope_id=env.get("id"),
                event=e,
            )


def last_full_state(path: str | Path) -> dict[int, dict[str, Any]]:
    """Per session, the seriesState of the last event with includesFullState=true.

    Verified (docs/ASSUMPTIONS.md A14): some full-flagged events carry no seriesState at
    all (e.g. grid-started-feed / grid-ended-feed). They must not overwrite the last real
    snapshot, so only events that actually carry a seriesState count.
    """
    out: dict[int, dict[str, Any]] = {}
    for ref in iter_events(path):
        ss = ref.event.get("seriesState")
        if ref.event.get("includesFullState") and ss:
            out[ref.session] = ss
    return out
