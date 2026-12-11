"""Which question he was told LAST — only what the MOUTH delivered, and only for words of his that began after it.

The mouth notes every line of ours that sounded or was shown, with the question it voices (if any) and the moment it
ended (`conversation_host/mouth`); the out-of-turn door notes a QUESTION it shows (`voice/proactive._told`, INI-083
#573) the same way, so a question shown out of band is answerable in words too. A question created on a row but never
delivered was never told. The host notes when each entry of his BEGAN (`began`, the ear's onset of it). The answer door reads `last`: a
bare yes or no decides a held act only while its question is the LAST line we delivered AND his words began after
it ended — a yes already on its way when the question sounded is not its answer, whatever the turn (V2-950 P3: the
same-turn rule goes, the causality stays). Any line of ours after it displaces it (C1). Accepted cost: the question
is asked again. Process state: after a restart nothing is known and an unknown question is never the last — it FAILS
CLOSED. Nothing here reads his words or ours.
"""
from __future__ import annotations

import threading
import time

_LOCK = threading.Lock()
_KEEP = 64
_TOLD: list = []        # (start, ask_id, ended) of each line of ours delivered, the last `_KEEP` ("" = no question)
_BEGAN = [0.0]          # when his latest entry began (wall seconds, the ear's onset)


def ours(start: float, end: float, whole: bool, ask_id: str = "") -> None:
    """A line of ours that SOUNDED (or was shown), from `start` to `end` (monotonic); `ask_id`: the question of the
    one asker it voices or shows ("" for any other line). The mouth's, and the out-of-turn door's for a question."""
    with _LOCK:
        _TOLD.append((float(start), str(ask_id or ""), time.time() - max(0.0, time.monotonic() - float(end))))
        del _TOLD[:-_KEEP]


def told_at(ask_id: str) -> float:
    """When `ask_id` was last delivered to him in this process (wall seconds), 0.0 when never: what a reminder counts
    from (`pulse/ask_remind`), so a question told on his return is not reminded seconds later."""
    ask_id = str(ask_id or "")
    with _LOCK:
        return max((t[2] for t in _TOLD if ask_id and t[1] == ask_id), default=0.0)


def began(at: float) -> None:
    """His latest entry began at `at` (wall seconds): what `last` compares a question's end with."""
    with _LOCK:
        _BEGAN[0] = float(at or 0)


def last(ask_id: str, *, any_line: bool = True) -> bool:
    """Is `ask_id` the last thing we delivered, and did his words begin after it ended? False when it was never
    delivered in this process (created only, or a restart: fail closed), when any line of ours came after it, or when
    his words were already on their way when it sounded. `any_line=False` (his longer yes the model declared, INI-042
    H2): only another QUESTION of ours after it displaces it."""
    ask_id = str(ask_id or "")
    with _LOCK:
        told = sorted((t for t in _TOLD if any_line or t[1]), key=lambda t: t[0])
        began_at = _BEGAN[0]
    return bool(ask_id) and bool(told) and told[-1][1] == ask_id and began_at >= told[-1][2]


def told_since_he_began(ask_id: str) -> bool:
    """Was `ask_id` delivered after his latest entry began — said already in the turn now answering him? Then a refused
    answer never has it said a second time (INI-042 H2)."""
    ask_id = str(ask_id or "")
    with _LOCK:
        return bool(ask_id) and any(t[1] == ask_id and t[2] >= _BEGAN[0] for t in _TOLD)


def reset() -> None:   # tests
    with _LOCK:
        _TOLD.clear()
        _BEGAN[0] = 0.0


def again(p: dict) -> dict:
    """The waiting question of an open process (`board.open_processes`) said AGAIN by its gate, as it was asked and by
    its id — never re-worded (INI-083 H5c): the mouth notes it then, so his yes answers it; never twice in the turn
    that already said it (INI-042 H2). Its answers are the asker's artefact's, read there."""
    from nucleo.circuit.asker import artefact
    ask_id = str(p.get("ask_id") or "")
    return {"asked": str(p.get("question") or ""), "ask_id": ask_id,
            **({"already_asked": True} if told_since_he_began(ask_id) else {"says": "door"}),
            "answers": list(artefact(str(p.get("key") or "")).get("options") or [])}
