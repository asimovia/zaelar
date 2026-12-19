"""Which question he was told — ONE append-only register of PRESENTATIONS; an entry of his is bound to the one it may
answer by a pure reading of it at the entry's ONSET.

A row: question (`ask_id`, "" for any other line), conversation, endpoint ("" = every screen), `start` (its ATTEMPT,
opened before its first effect), `end` (None while open), `outcome`: `whole` (CONFIRMED delivered whole: the only one
that authorises) · `cut` · `unknown` · `none` (a SAFE failure: nothing shown nor heard). Never deleted, CLOSED once (a
late or repeated ack changes nothing); the cap never drops an open row. Written by the mouth and the out-of-turn door.

`bound(iv)`, one rule `[start, end)`: an onset inside any attempt → none, however it closes (the same onset reads the
same before and after; the accepted cost: a yes lost after a safe failure, and the question asked again); else the row
that ended last at or before it, a `none` aside, must be a question delivered `whole`. Another conversation, a restart:
none (V2-979 step 2). No door reads the binding yet.

The answer door still reads `last` (V2-950 P3), derived from the same register and deciding as before: a bare yes or no
decides a held act only while its question is the LAST closed line — on any endpoint, whole or not — AND his words began
after it ended. It FAILS CLOSED after a restart. Nothing here reads his words or ours.
"""
from __future__ import annotations

import itertools
import threading
import time

_LOCK = threading.Lock()
_KEEP = 64
_ROWS: list = []        # the presentations, oldest first: {key, ask_id, conv, endpoint, start, end, outcome}
_ENTRY: dict = {}       # entry (`iv`) → {onset, endpoint, conv}: what `bound` reads; the last `_KEEP`
_BEGAN = [0.0]          # when his latest entry began (wall seconds, the ear's onset)
_SEQ = itertools.count(1)
WHOLE, CUT, UNKNOWN, NONE = "whole", "cut", "unknown", "none"


def _conv() -> str:
    """The conversation a line or an entry belongs to: the account this process serves ("" when unknown)."""
    try:
        from observability import identity
        return str(identity.user_id() or "")
    except Exception as e:  # noqa: BLE001 — unknown on both sides binds nothing new: the old reader never asked
        return __import__("logging").getLogger("zaelar.circuit").debug(f"asked_last: no account ({e!r})") or ""


def _wall(mono: float) -> float:
    return time.time() - max(0.0, time.monotonic() - float(mono))


def deliver(ask_id: str = "", *, endpoint: str = "", start: float | None = None) -> str:
    """An ATTEMPT to present a line: its row opens, from `start` (wall seconds; default now), before its first effect.
    Returns its own key — one per attempt, never shared."""
    row = {"key": f"p{next(_SEQ)}", "ask_id": str(ask_id or ""), "conv": _conv(), "endpoint": str(endpoint or ""),
           "start": time.time() if start is None else float(start), "end": None, "outcome": None}
    with _LOCK:
        _ROWS.append(row)
        closed = [r for r in _ROWS if r["end"] is not None]
        for r in closed[:max(0, len(_ROWS) - _KEEP)]:   # the cap drops the oldest CLOSED rows, never an open one
            _ROWS.remove(r)
    return row["key"]


def close(key: str, outcome: str, *, end: float | None = None) -> None:
    """Its row ends now (or at `end`): `whole` only when all of it was CONFIRMED delivered, `none` when nothing was;
    the first end stands."""
    with _LOCK:
        for r in _ROWS:
            if r["key"] == key and r["end"] is None:
                r.update(end=time.time() if end is None else float(end),
                         outcome=outcome if outcome in (WHOLE, CUT, NONE) else UNKNOWN)


def ours(start: float, end: float, whole: bool, ask_id: str = "", *, endpoint: str = "") -> None:
    """A line delivered and ended at once, from `start` to `end` (monotonic)."""
    close(deliver(ask_id, endpoint=endpoint, start=_wall(start)), WHOLE if whole else CUT, end=_wall(end))


def began(at: float, *, iv: str = "", endpoint: str = "") -> None:
    """His latest entry began at `at` (wall seconds): what `last` compares a question's end with. With its `iv`, its
    onset is kept for `bound`."""
    conv = _conv() if iv else ""
    with _LOCK:
        _BEGAN[0] = float(at or 0)
        if iv:
            _ENTRY[str(iv)] = {"onset": float(at or 0), "endpoint": str(endpoint or ""), "conv": conv}
            while len(_ENTRY) > _KEEP:
                _ENTRY.pop(next(iter(_ENTRY)))


def _bind(rows: list, onset: float, endpoint: str, conv: str) -> dict | None:
    """Pure: the presentation an entry with this onset may answer, or None."""
    if not onset:
        return None
    seen = [r for r in rows if r["conv"] == conv and r["endpoint"] in ("", endpoint)]
    if any(r["start"] <= onset and (r["end"] is None or onset < r["end"]) for r in seen):
        return None                                     # a line of ours was being attempted at his onset
    p = max((r for r in seen if r["end"] is not None and r["end"] <= onset and r["outcome"] != NONE),
            key=lambda r: r["end"], default=None)
    return ({"ask_id": p["ask_id"], "conv": p["conv"], "endpoint": p["endpoint"], "ended": p["end"]}
            if p and p["ask_id"] and p["outcome"] == WHOLE else None)


def bound(iv: str) -> dict | None:
    """The presentation entry `iv` may answer — {ask_id, conv, endpoint, ended} — or None: unknown entry, a restart,
    or abstained."""
    with _LOCK:
        e = _ENTRY.get(str(iv or ""))
        return _bind(list(_ROWS), e["onset"], e["endpoint"], e["conv"]) if e else None


def _told(ask_id: str = "") -> list:
    """The closed rows that presented something (of `ask_id`, when given), what the old readers read. Under `_LOCK`."""
    return [r for r in _ROWS if r["end"] is not None and r["outcome"] != NONE and (not ask_id or r["ask_id"] == ask_id)]


def told_at(ask_id: str) -> float:
    """When `ask_id` was last delivered to him in this process (wall seconds), 0.0 when never: what a reminder counts
    from (`pulse/ask_remind`), so a question told on his return is not reminded seconds later."""
    with _LOCK:
        return max((r["end"] for r in _told(str(ask_id or ""))), default=0.0) if ask_id else 0.0


def last(ask_id: str, *, any_line: bool = True) -> bool:
    """Is `ask_id` the last thing we delivered, and did his words begin after it ended? False when it was never
    delivered in this process (created only, or a restart: fail closed), when any line of ours came after it, or when
    his words were already on their way when it sounded. `any_line=False` (his longer yes the model declared, INI-042
    H2): only another QUESTION of ours after it displaces it."""
    ask_id = str(ask_id or "")
    with _LOCK:
        told = sorted((r for r in _told() if any_line or r["ask_id"]), key=lambda r: r["start"])
        began_at = _BEGAN[0]
    return bool(ask_id) and bool(told) and told[-1]["ask_id"] == ask_id and began_at >= told[-1]["end"]


def told_since_he_began(ask_id: str) -> bool:
    """Was `ask_id` delivered after his latest entry began — said already in the turn now answering him? Then a refused
    answer never has it said a second time (INI-042 H2)."""
    with _LOCK:
        return bool(ask_id) and any(r["end"] >= _BEGAN[0] for r in _told(str(ask_id)))


def reset() -> None:   # tests, and what a restart knows
    with _LOCK:
        _ROWS.clear()
        _ENTRY.clear()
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
