"""Which question he was told LAST — by `ask_id`, and our free questions too, never by the words we said.

The one asker notes every question it puts on his screen (`asker.ask`), with the turn that asked it; the mouth notes
each line of ours that sounded with the question it voices (`conversation_host/mouth`), and a line of ours that IS a
question with none (a free question of the manager: «shall I put it on?», read by its closing mark, `langs.QUESTION_END`)
with its turn. The answer door reads `last`: a bare yes or no decides a held act only while its question is the last
one he was told — a question of the asker said after it, or a free question of ANOTHER turn, displaces it (V2-950
C1: a yes to «shall I put it on?» ran a pending delete). Process state: after a restart nothing is known, and an
unknown question is never the last — it FAILS CLOSED: his bare yes runs nothing, and the question is said again.
Nothing here reads his words.
"""
from __future__ import annotations

import threading

_LOCK = threading.Lock()
_KEEP = 64
_TOLD: list = []        # (start, ask_id, turn) of each question of ours said or shown, the last `_KEEP` ("" = a free one)


def ours(start: float, end: float, whole: bool, ask_id: str = "", *, turn: str = "", asks: bool = False) -> None:
    """A line of ours that SOUNDED (or was shown) from `start` (monotonic); `ask_id`: the question of the one asker it
    voices or shows; `asks`: it is a question with none (a free one), of `turn`. Any other line tells no question."""
    if ask_id or asks:
        with _LOCK:
            _TOLD.append((float(start), str(ask_id or ""), str(turn or "")))
            del _TOLD[:-_KEEP]


def last(ask_id: str) -> bool:
    """Is `ask_id` the last question he was told? False when it was never noted in this process (a restart: fail
    closed), when a question of the asker came after it, or a free question of another turn than the one that asked."""
    ask_id = str(ask_id or "")
    with _LOCK:
        told = sorted(_TOLD, key=lambda t: t[0])
    mine = [i for i, t in enumerate(told) if t[1] == ask_id]
    if not ask_id or not mine:
        return False
    turn = told[mine[-1]][2]            # the turn that told it last: its own reply voices it again
    return not any((t[1] and t[1] != ask_id) or (not t[1] and (not turn or t[2] != turn)) for t in told[mine[-1] + 1:])


def reset() -> None:   # tests
    with _LOCK:
        _TOLD.clear()
