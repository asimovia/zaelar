"""voice/attention_lines.py — every line the attention gate ADMITS, what its judge said, what it may renew and
what it licenses (V2-812 T-03).

Kept apart from `voice/attention.py` (which imports the public names back) because that file was at its size
ceiling; the state it reads — the window anchor — stays there, and this module reaches it through the module, so a
test that resets `attention` resets it too (`attention.reset` calls `reset` here).

Since the conversation manager became the only path (INI-078) nothing registers a line here any more — the old
turn's `open_line` and its judge are gone — so `licence()` reads «unknown» and every reader keeps its default path.
What is left is the seam `nucleo/consent` and `nucleo/dispatch/confirm` read.
"""
from __future__ import annotations

import asyncio
import time

# ── V2-812 T-03 · THE LINE IS STILL JUDGED INSIDE THE WINDOW ───────────────────────────────────────────────
# Measured in a car (session e52cd845, «always», 30 s window): 68 of 68 lines admitted, about half of them talk
# between the passengers, a dozen answered, five side effects started from lines that were not orders — «Eso
# es.» resumed a failed booking from the day before. Two holes, both in this module: inside the window nothing
# was judged (V2-534), and every handled line — and every word of the reply to it — renewed the window, so
# while anybody in the car spoke every 30 s the conversation could not die.
#
# The window still admits WITHOUT waiting for the judge: blocking on it would put ~0.9 s (p50, measured on
# those 51 lines) in front of every reply, and the judge alone is not trusted to DROP a line inside a
# conversation — on the same session it read «estamos viendo la portada de Shakira, pero no suena» as room
# talk. What changes is what a line admitted that way can do. It is judged BESIDE the turn (`open_line`), and:
#   · a line judged NOT addressed does not renew the window — neither its admission nor the agent's reply to
#     it (`note_directed`, `note_bot_speech`); the anchor goes back to where it was before the line;
#   · a side effect started from a line that is not a clear request to the agent asks first — that is
#     `licence()`, read by the one consent rule (`nucleo/consent.decide`) and by the one door a worker starts
#     through (`nucleo/dispatch_confirm.unlicensed_gate`).
# A wake word, a typed line and a push-to-talk line are addressed by construction and license nothing new:
# their licence stays unknown (None), which every reader treats as today's behaviour.

_LINES: dict = {}            # trace id → line record (insertion-ordered, bounded)
_LINES_MAX = 64
_LATEST = {"key": ""}        # the most recent line — what the agent's own mouth is answering


def _current_trace() -> str:
    from voice import trace as _trace
    return _trace.current() or ""


def _line(trace: str = "") -> dict | None:
    key = trace or _current_trace()
    return _LINES.get(key) if key else None


def licence(trace: str = "") -> bool | None:
    """May a side effect start from this line WITHOUT asking? True: judged addressed and a clear request, or
    licensed by his yes (`grant_line`). False: judged and NOT both. None: unknown — no line for this trace, not
    judged (a wake word, a typed line, smart mode) or still being judged — and every reader keeps today's path."""
    line = _line(trace)
    if not line:
        return None
    if line["granted"]:
        return True
    if line["pending"] or line["addressed"] is None:
        return None
    if line["addressed"] is False:
        return False
    return None if line["request"] is None else bool(line["request"])


async def wait_licence(trace: str = "", timeout_s: float = 2.5) -> bool | None:
    """`licence()`, waiting up to `timeout_s` for a verdict still on its way — for an async door (the worker
    gate) that runs seconds after the turn. Polls, so it works from any loop or thread."""
    deadline = time.monotonic() + max(0.0, timeout_s)
    while True:
        line = _line(trace)
        if not line or not line["pending"] or time.monotonic() >= deadline:
            return licence(trace)
        await asyncio.sleep(0.05)


def grant_line(trace: str = "") -> None:
    """His explicit YES to the question an unlicensed line raised licenses that line from now on — the worker
    it starts, and that worker's own later acts, carry the trace of the line that asked."""
    line = _line(trace)
    if line:
        line["granted"] = True


def renewal_refused() -> bool:
    """`note_directed` from a line judged NOT addressed renews nothing (V2-812 T-03). Read from the CALLER's
    trace: a write from another context (a typed turn, a wake-word spot) is not this line's reply."""
    key = _current_trace()
    line = _LINES.get(key) if key else None
    return bool(line) and line["addressed"] is False and not line["granted"]


def latest_unaddressed() -> bool:
    """Is the line the agent's mouth is answering right now one judged NOT addressed? Read by the falling edge of
    its speech, which runs in a task that carries no trace (`attention.note_bot_speech`)."""
    line = _LINES.get(_LATEST["key"]) if _LATEST["key"] else None
    return bool(line) and line["addressed"] is False and not line["granted"]


def reset() -> None:
    _LINES.clear()
    _LATEST["key"] = ""
