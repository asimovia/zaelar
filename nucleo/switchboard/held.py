"""A process that has NOT started is listed as what it is (V2-935).

Measured on his engine (2026-11-18, 12:59–13:21): with the host saturated, a worker was held at the gate for twenty
minutes (`workers/envelope`). The board listed it as running, four of his turns were delivered to it and each got «got
it, I'm on it»; asked why it took so long, the assistant said it would relaunch it and relaunched nothing.

The gate's hold is right — a worker started on a starved host is what starves the voice — but it has to be SEEN: the
record says it is held and why (`mark`), the board lists such a process as `HELD` («NOT STARTED yet») so the model
reads its true state, and its row on his screen says it waits. Nothing is spoken for it.
"""
from __future__ import annotations


def mark(rec, why: str) -> None:
    """The gate holds `rec`'s worker for `why`: the record says so, and since when (the board, the turn's facts and the
    pulse read it). The session clears it when it is admitted."""
    import time
    if not getattr(rec, "held", ""):
        rec.held_since = time.time()
    rec.held = why
