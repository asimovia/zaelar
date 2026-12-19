"""Which question he was told — every line the MOUTH delivered is a PRESENTATION, and each entry of his is bound to
the one it may answer, as of the moment it BEGAN.

The mouth notes every line of ours that sounded or was shown (`conversation_host/mouth`): the question it voices (if
any), the conversation, the endpoint it was addressed to ("" = every screen of the conversation: the out-of-turn door,
a screen's drain), whether it was delivered whole, when it started and when it ended — and, from the moment a voiced line STARTS until
any end, its active interval (`sounding` → `over`). The out-of-turn door notes a
QUESTION it shows the same way (`voice/proactive._told`, INI-083 #573). A question created on a row but never
delivered was never told. The host notes when each entry of his BEGAN (`began`, the ear's onset of it) and binds that
entry (`bound(iv)`) to the presentation it may answer: the newest line addressed to its endpoint that ended, WHOLE,
before he began — a question — with no line of ours sounding over his onset (ended or still active). No delivery, a cut line, an overlap,
another line in between, another conversation, or a restart (process state: nothing is known): NO binding, never a
guessed one (V2-979 step 2). The binding is recorded, not yet read by any door.

The answer door still reads `last` (V2-950 P3), unchanged: a bare yes or no decides a held act only while its
question is the LAST line we delivered — on any endpoint — AND his words began after it ended. Any line of ours after
it displaces it (C1). It FAILS CLOSED after a restart. Nothing here reads his words or ours.
"""
from __future__ import annotations

import threading
import time

_LOCK = threading.Lock()
_KEEP = 64
_TOLD: list = []        # the presentations, the last `_KEEP`: {start, ask_id, ended, began, conv, endpoint, whole}
_BEGAN = [0.0]          # when his latest entry began (wall seconds, the ear's onset)
_BOUND: dict = {}       # entry (`iv`) → the presentation it may answer, or None (abstained); the last `_KEEP`
_LIVE: dict = {}        # a line of ours sounding NOW, from its start to any end: say_id → {conv, endpoint, began}


def _conv() -> str:
    """The conversation a line or an entry belongs to: the account this process serves ("" when unknown)."""
    try:
        from observability import identity
        return str(identity.user_id() or "")
    except Exception as e:  # noqa: BLE001 — unknown on both sides binds nothing new: the old reader never asked
        return __import__("logging").getLogger("zaelar.circuit").debug(f"asked_last: no account ({e!r})") or ""


def _wall(mono: float) -> float:
    return time.time() - max(0.0, time.monotonic() - float(mono))


def ours(start: float, end: float, whole: bool, ask_id: str = "", *, endpoint: str = "", key: str = "") -> None:
    """A line of ours that SOUNDED (or was shown), from `start` to `end` (monotonic); `ask_id`: the question of the
    one asker it voices or shows ("" for any other line); `whole`: all of it was delivered — never a line whose end is
    unknown; `endpoint`: the device it was addressed to ("" = every screen). With its `key`, its active interval
    (`sounding`) is closed in the SAME step it is recorded: there is no instant when it is neither sounding nor
    presented. The mouth's, and the out-of-turn door's for a question."""
    p = {"start": float(start), "ask_id": str(ask_id or ""), "ended": _wall(end), "began": _wall(start),
         "conv": _conv(), "endpoint": str(endpoint or ""), "whole": bool(whole)}
    with _LOCK:
        _TOLD.append(p)
        del _TOLD[:-_KEEP]
        if key:
            _LIVE.pop(str(key), None)


def sounding(key: str, *, endpoint: str = "") -> None:
    """A line of ours began to sound (or to be shown) now: its ACTIVE interval is open from its start, so an entry
    that begins while it sounds is bound to nothing — not to the question before it — until it is recorded (`ours`
    with its `key`, under the same lock) or, recorded or not, `over` closes it at any end (played, cut, cleared,
    unknown, an error, the mouth stopped)."""
    live = {"conv": _conv(), "endpoint": str(endpoint or ""), "began": time.time()}
    with _LOCK:
        _LIVE.setdefault(str(key or ""), live)          # handed over, then started: the earliest start stands
        while len(_LIVE) > _KEEP:
            _LIVE.pop(next(iter(_LIVE)))


def over(key: str) -> None:
    """The line `key` stopped sounding, however it ended: its active interval closes (what it delivered, if anything,
    is noted by `ours`)."""
    with _LOCK:
        _LIVE.pop(str(key or ""), None)


def told_at(ask_id: str) -> float:
    """When `ask_id` was last delivered to him in this process (wall seconds), 0.0 when never: what a reminder counts
    from (`pulse/ask_remind`), so a question told on his return is not reminded seconds later."""
    ask_id = str(ask_id or "")
    with _LOCK:
        return max((t["ended"] for t in _TOLD if ask_id and t["ask_id"] == ask_id), default=0.0)


def began(at: float, *, iv: str = "", endpoint: str = "") -> None:
    """His latest entry began at `at` (wall seconds): what `last` compares a question's end with. With its `iv`, the
    entry is bound now to the presentation it may answer from `endpoint` (`bound`)."""
    conv = _conv() if iv else ""
    with _LOCK:
        _BEGAN[0] = float(at or 0)
        if iv:
            _BOUND[str(iv)] = _bind(float(at or 0), str(endpoint or ""), conv)
            while len(_BOUND) > _KEEP:
                _BOUND.pop(next(iter(_BOUND)))


def _bind(at: float, endpoint: str, conv: str) -> dict | None:
    """The presentation an entry that began at `at` on `endpoint` may answer, or None. Under `_LOCK`."""
    if not at:
        return None
    seen = [t for t in _TOLD if t["conv"] == conv and t["endpoint"] in ("", endpoint)]   # what reached him there
    if any(t["began"] < at < t["ended"] for t in seen):
        return None                                     # he began while a line of ours was still being delivered
    if any(v["conv"] == conv and v["endpoint"] in ("", endpoint) and v["began"] <= at for v in _LIVE.values()):
        return None                                     # a line of ours is sounding over his onset, not yet ended
    before = [t for t in seen if t["ended"] <= at]
    p = max(before, key=lambda t: t["ended"], default=None)
    return {k: p[k] for k in ("ask_id", "conv", "endpoint", "ended")} if p and p["ask_id"] and p["whole"] else None


def bound(iv: str) -> dict | None:
    """The presentation entry `iv` may answer — {ask_id, conv, endpoint, ended} — or None: never bound (unknown entry,
    a restart) or abstained."""
    with _LOCK:
        got = _BOUND.get(str(iv or ""))
    return dict(got) if got else None


def last(ask_id: str, *, any_line: bool = True) -> bool:
    """Is `ask_id` the last thing we delivered, and did his words begin after it ended? False when it was never
    delivered in this process (created only, or a restart: fail closed), when any line of ours came after it, or when
    his words were already on their way when it sounded. `any_line=False` (his longer yes the model declared, INI-042
    H2): only another QUESTION of ours after it displaces it."""
    ask_id = str(ask_id or "")
    with _LOCK:
        told = sorted((t for t in _TOLD if any_line or t["ask_id"]), key=lambda t: t["start"])
        began_at = _BEGAN[0]
    return bool(ask_id) and bool(told) and told[-1]["ask_id"] == ask_id and began_at >= told[-1]["ended"]


def told_since_he_began(ask_id: str) -> bool:
    """Was `ask_id` delivered after his latest entry began — said already in the turn now answering him? Then a refused
    answer never has it said a second time (INI-042 H2)."""
    ask_id = str(ask_id or "")
    with _LOCK:
        return bool(ask_id) and any(t["ask_id"] == ask_id and t["ended"] >= _BEGAN[0] for t in _TOLD)


def reset() -> None:   # tests, and what a restart knows
    with _LOCK:
        _TOLD.clear()
        _BOUND.clear()
        _LIVE.clear()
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
