"""WHERE an event comes from: the engine path of the code that emitted it (`piece_src`).

The engine only CAPTURES. It does not know the architecture map, which is part of the project notes (development only,
read by the web build, the Master and the public-repo gate): the Master turns an event's `piece_src` into its piece
when it reads it, from the map as it stands then. So an event names its source by construction:

- the emitting module is read ONCE from the call stack (the first frame that is engine code and not a relay of the
  stream: the observer, the bus, this module), never tagged by hand at a thousand call sites;
- a module that hosts several pieces may DECLARE its own (`observer.emit(..., piece="w_tools")`): that claim travels as
  `piece`, and the reader checks it against the map; a module that emits for another one's path passes `src=`;
- an event whose source cannot be read says so (`piece_src="?"`) — never a guess.

Cost: one stack walk per event, cached by code file (a dict read after the first event of each file).
"""
from __future__ import annotations

import os
import sys

from loguru import logger

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))

# Relays of the stream: an event passes through them, it is never FROM them; the first frame outside them is the
# emitter. A new relay is one line here (and in the map, which the Master reads).
def relays() -> frozenset:
    """The relays, as a function so the list is data of this module, not a word table."""
    return _RELAYS


_RELAYS = frozenset(r for r in (
    "voice/observer.py", "voice/observer_link.py", "bus/__init__.py", "bus/sse.py", "bus/log.py",
    "observability/pieces.py", "conversation/telemetry.py", "conversation/guard.py",
    "nucleo/conversation_host/telemetry.py", "nucleo/conversation_host/proof.py"))

_rel_cache: dict[str, str | None] = {}   # co_filename → engine-relative path (None = outside the engine)
_code_cache: dict = {}                  # code object → engine-relative path, or "" (a relay / not engine code)


def _classify(filename: str) -> str:
    """A code file → its engine-relative path, or "" when it is a relay of the stream or not engine code."""
    out = _rel_cache.get(filename)
    if filename not in _rel_cache:
        if filename and not filename.startswith("<"):
            real = os.path.realpath(filename)
            if real.startswith(ROOT + os.sep):
                out = real[len(ROOT) + 1:].replace(os.sep, "/")
        _rel_cache[filename] = out
    return "" if (out is None or out in _RELAYS or out.startswith(".venv/")) else out


def emitter() -> str | None:
    """Engine-relative path of the code that emitted, walking up past the stream's relays and non-engine frames.

    Cheap on purpose (it runs on the publishing thread, often the voice one): one dict read per frame, keyed by
    the code object."""
    f = sys._getframe(1)
    cache = _code_cache
    while f is not None:
        code = f.f_code
        r = cache.get(code)
        if r is None:
            r = cache[code] = _classify(code.co_filename)
        if r:
            return r
        f = f.f_back
    return None


def stamp(ev: dict, piece: str | None = None, kind: str | None = None, src: str | None = None) -> dict:
    """Write `piece_src` (and the declared `piece`, when given) on an event dict. Idempotent: what is there stays.

    `src` given explicitly wins over the stack (a module that records another module's traffic). `kind` is accepted
    for the callers that name it; the reading side uses the event's own. Never raises."""
    try:
        if piece and not ev.get("piece"):
            ev["piece"] = piece
        if not ev.get("piece_src"):
            ev["piece_src"] = src or emitter() or "?"
    except Exception as e:  # noqa: BLE001 — the stream never breaks over a stamp
        logger.debug(f"observability.pieces.stamp: no source for this event ({e!r})")
    return ev
