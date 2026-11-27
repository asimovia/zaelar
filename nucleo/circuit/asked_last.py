"""Which question he was told LAST — by `ask_id` and by the turn of each line of ours, never by the words we said.

The one asker notes every question it puts on his screen (`asker.ask`), with the turn that asked it; the mouth notes
EVERY line of ours that sounded or was shown, with the question it voices (if any) and its turn
(`conversation_host/mouth`). The answer door reads `last`: a bare yes or no decides a held act only while its question
is the last thing he was told — a question of the asker said after it, or ANY line of ours of another turn, displaces
it (V2-950 C1: a yes to «shall I put it on?» ran a pending delete). No line is read for whether it asks: a mark misses
an offer («if you like, I'll put it on») and fails open. Accepted cost: anything else we said in another turn between
the question and his yes makes the yes not count, and the question is asked again. Process state: after a restart nothing is known, and an
unknown question is never the last — it FAILS CLOSED: his bare yes runs nothing, and the question is said again.
Nothing here reads his words.
"""
from __future__ import annotations

import threading

_LOCK = threading.Lock()
_KEEP = 64
_TOLD: list = []        # (start, ask_id, turn) of each line of ours said or shown, the last `_KEEP` ("" = no question)


def ours(start: float, end: float, whole: bool, ask_id: str = "", *, turn: str = "") -> None:
    """A line of ours that SOUNDED (or was shown) from `start` (monotonic), of `turn`; `ask_id`: the question of the
    one asker it voices or shows ("" for any other line)."""
    with _LOCK:
        _TOLD.append((float(start), str(ask_id or ""), str(turn or "")))
        del _TOLD[:-_KEEP]


def said_now(ask_id: str) -> None:
    """A question said again in THIS turn — reused for the same act, or handed back still open: its last telling."""
    import time
    now = time.monotonic()
    ours(now, now, True, ask_id, turn=_current() or "")


def last(ask_id: str) -> bool:
    """Is `ask_id` the last thing he was told? False when it was never noted in this process (a restart: fail closed),
    when a question of the asker came after it, any line of ours of another turn than the one that told it last, or
    when that turn is the one now answering — a question handed back or reused in this batch was said AFTER his words
    (V2-950 C2: a «yes» said before it, chained by the model, ran the delete)."""
    ask_id = str(ask_id or "")
    with _LOCK:
        told = sorted(_TOLD, key=lambda t: t[0])
    mine = [i for i, t in enumerate(told) if t[1] == ask_id]
    if not ask_id or not mine:
        return False
    turn = told[mine[-1]][2]            # the turn that told it last: its own reply voices it again
    now = _current()
    if now is None or (turn and turn == now):   # told in the very turn now answering — his words came BEFORE it (C2) —
        return False                            # or that turn unknown: closed
    return not any((t[1] and t[1] != ask_id) or (not t[1] and (not turn or t[2] != turn)) for t in told[mine[-1] + 1:])


def _current() -> str | None:
    """The turn now running ("" when none): a question said in it cannot have been heard before his words of it.
    None when it could not be read — and `last` then FAILS CLOSED: his bare yes runs nothing, the question is asked again."""
    try:
        from nucleo.conversation_host import turns
        return str(turns.current() or "")
    except Exception as e:  # noqa: BLE001
        from loguru import logger
        logger.warning(f"asked_last: the turn now running is unreadable, no question is the last one ({e!r})")
        return None


def reset() -> None:   # tests
    with _LOCK:
        _TOLD.clear()
