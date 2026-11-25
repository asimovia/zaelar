"""Which question of the one asker he was told LAST — by `ask_id`, never by the words we said.

The one asker notes every question it puts on his screen (`asker.ask`) and the mouth notes each line of ours that
sounded with the question it voices (`conversation_host/mouth`). The answer door reads `last`: a bare yes or no
decides a held act only while its question is the last one he was told (`cli/worker_api_answer`). Process state: after
a restart nothing is known, and nothing is refused for it. Nothing here reads text.
"""
from __future__ import annotations

import threading

_LOCK = threading.Lock()
_KEEP = 64
_TOLD: list = []                        # (start, ask_id) of each question of ours said or shown, the last `_KEEP`


def ours(start: float, end: float, whole: bool, ask_id: str = "") -> None:
    """A line of ours that SOUNDED (or was shown) from `start` (monotonic); `ask_id`: the question of the one asker it
    voices or shows ("" for any other line, which tells no question)."""
    if ask_id:
        with _LOCK:
            _TOLD.append((float(start), str(ask_id)))
            del _TOLD[:-_KEEP]


def last(ask_id: str) -> bool:
    """Is `ask_id` the last question he was told — no other question of ours said or shown after it? True too when
    nothing was noted in this process (a restart)."""
    with _LOCK:
        told = max(_TOLD, default=None)
    return told is None or told[1] == str(ask_id or "")


def reset() -> None:   # tests
    with _LOCK:
        _TOLD.clear()
