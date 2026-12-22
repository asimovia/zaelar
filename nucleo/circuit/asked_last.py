"""One attempt per presentation, from before its first effect to its first terminal receipt (V2-979).
At entry onset, any overlapping attempt or missing evidence vetoes binding. Otherwise only a unique latest
whole question on this conversation and screen ("" reaches all screens) can bind. Safe omissions do not displace.
Literal replies use the sealed input of this run. Telemetry may arrive late or describe another turn.
"""
from __future__ import annotations

import itertools
import math
import threading
import time

_LOCK = threading.Lock()
_KEEP = 64
_MAX_OPEN_S = 180.0     # backstop for a producer lost without a terminal receipt
_ROWS: list = []        # the presentations, oldest first: {key, ask_id, conv, endpoint, start, end, outcome}
_HORIZON: dict = {}     # (conversation, endpoint) → latest discarded boundary in milliseconds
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


def _expire() -> None:
    """Under the lock. A lost producer leaves uncertainty through the first observation of its loss."""
    now = time.monotonic()
    for row in _ROWS:
        if row["end"] is None and now >= row["deadline"]:
            row.update(end=time.time(), outcome=UNKNOWN)


def pending(key: str) -> bool:
    """A late callback must not show a line after its attempt was retired."""
    with _LOCK:
        _expire()
        return any(r["key"] == key and r["end"] is None for r in _ROWS)


def snapshot(ask_id: str) -> dict:
    """The public handle can be reused. Snapshot its owner before delivery, outside the presentation lock."""
    if ask_id:
        try:
            from nucleo.cli.worker_api_asks import open_asks
            rows = open_asks(ask_id=ask_id)
            return rows[0] if len(rows) == 1 and rows[0]["ask_id"] == ask_id else {}
        except Exception as exc:  # noqa: BLE001 — no identity, no implicit answer
            __import__("logging").getLogger("zaelar.circuit").debug("Presentation unavailable: %s", type(exc).__name__)
    return {}


def question(ask_id: str) -> dict:
    """Compose the line and its identity from the same authoritative row."""
    e = snapshot(ask_id)
    return {"asked": e.get("question", ""), "ask_id": ask_id, "ask_gen": e.get("gen", "")}


def deliver(ask_id: str = "", *, gen=None, endpoint: str = "", start: float | None = None) -> str:
    """Open before the first effect. Each attempt gets its own key and wall-clock interval."""
    row = {"deadline": time.monotonic() + _MAX_OPEN_S, "key": f"p{next(_SEQ)}", "ask_id": str(ask_id or ""),
           "conv": _conv(), "endpoint": str(endpoint or ""), "gen": snapshot(ask_id).get("gen") if gen is None else gen,
           "start": time.time() if start is None else float(start), "end": None, "outcome": None}
    with _LOCK:
        _expire()
        _ROWS.append(row)
        closed = [r for r in _ROWS if r["end"] is not None]
        for r in closed[:max(0, len(_ROWS) - _KEEP)]:   # the cap drops the oldest CLOSED rows, never an open one
            scope = r["conv"], r["endpoint"]
            _HORIZON[scope] = max(_HORIZON.get(scope, 0), math.ceil(max(r["start"], r["end"]) * 1000))
            _ROWS.remove(r)
    return row["key"]


def close(key: str, outcome: str, *, end: float | None = None) -> float | None:
    """First terminal receipt wins. Return only a confirmed whole interval ending no later than now."""
    with _LOCK:
        _expire()
        for r in _ROWS:
            if r["key"] == key and r["end"] is None:
                now, given = time.time(), end is not None and float(end) >= r["start"]
                r.update(end=float(end) if given else now, outcome=outcome if outcome in (WHOLE, CUT, NONE) else UNKNOWN)
                return r["end"] if r["outcome"] == WHOLE and given and r["end"] <= now else None
    return None


def ours(start: float, end: float, whole: bool, ask_id: str = "", *, endpoint: str = "") -> None:
    """A line delivered and ended at once, from `start` to `end` (monotonic)."""
    close(deliver(ask_id, endpoint=endpoint, start=_wall(start)), WHOLE if whole else CUT, end=_wall(end))


def began(at: float, *, iv: str = "", endpoint: str = "") -> None:
    """Record onset for legacy readers and diagnostic lookups by intervention."""
    conv = _conv() if iv else ""
    with _LOCK:
        _BEGAN[0] = float(at or 0)
        if iv:
            _ENTRY[str(iv)] = {"onset": float(at or 0), "endpoint": str(endpoint or ""), "conv": conv}
            while len(_ENTRY) > _KEEP:
                _ENTRY.pop(next(iter(_ENTRY)))


def entered(state) -> None:
    """Bind only the next turn, even on silent failure. Repeating the question creates a fresh presentation."""
    if state is None or "origin" not in state:
        return
    conv = _conv()
    with _LOCK:
        onset = (state["origin"] or (state.get("first_ms"),))[0]
        token = state.setdefault("turn_token", object())
        for row in _ROWS:
            if row["conv"] == conv and row["ask_id"] and row["end"] is not None and math.ceil(row["end"] * 1000) <= (onset or 0):
                row.setdefault("reply_turn", token)


def _bind(rows: list, onset: float, endpoints: set | None, conv: str, horizon: int, questions=False) -> dict | None:
    """Compare at the ear's millisecond precision. Round intervals outwards, preserving raw times for legacy readers."""
    at = round(onset * 1000)
    if at <= horizon:
        return None
    latest, winner = horizon, None
    for row in rows:
        if row["conv"] != conv or (endpoints is not None and row["endpoint"] not in endpoints) or math.floor(row["start"] * 1000) > at:
            continue
        end = math.ceil(row["end"] * 1000) if row["end"] is not None else None
        if end is None or end > at:
            return None
        # Only a statement already over when speech began can be skipped.
        if row["outcome"] != NONE and end >= latest and not (questions and not row["ask_id"] and row["outcome"] == WHOLE):
            winner = row if end > latest else None
            latest = end
    if winner and winner["ask_id"] and winner["outcome"] == WHOLE:
        from conversation.manager.before_model import observation
        state = observation.get()
        if "reply_turn" in winner and winner["reply_turn"] is not (state or {}).get("turn_token"):
            return None
        return dict(ask_id=winner["ask_id"], gen=winner.get("gen"), conv=conv, endpoint=winner["endpoint"], ended=winner["end"])
    return None


def bound(iv: str = "", *, origin=None, typed=False, questions=False) -> dict | None:
    """Use the sealed input for decisions. Only diagnostic lookups by intervention use the event cache."""
    if typed and origin:
        return _typed(*origin)
    entry = dict(onset=origin[0] / 1000, endpoint=origin[1] or "", conv=_conv()) if origin else None
    with _LOCK:
        _expire()
        e = entry or (_ENTRY.get(str(iv)) if iv else None)
        if not e:
            return None
        horizon = max(_HORIZON.get((e["conv"], ep), 0) for ep in ("", e["endpoint"]))
        return _bind(_ROWS, e["onset"], {"", e["endpoint"]}, e["conv"], horizon, questions)


def _typed(ms, endpoint):
    """Client labels cannot choose between tasks. Require one open question before crossing from voice."""
    from nucleo.circuit import ledger
    from nucleo.conversation_host.voice_session import ENDPOINT
    try:
        waiting = ledger.store().tasks_where(states=("waiting",), visible_only=False, limit=2,
                                             waiting_for=ledger.USER_ANSWER, strict=True)
    except Exception as exc:  # noqa: BLE001 — no unique owner can be established
        __import__("logging").getLogger("zaelar.circuit").debug("Question lookup failed: %s", type(exc).__name__)
        return None
    if len(waiting) != 1 or not waiting[0].get("ask_id"):
        return None
    conv, endpoints = _conv(), {"", endpoint or "", ENDPOINT}
    with _LOCK:
        _expire()
        # A client label cannot hide an intervening line on a different screen.
        horizon = max((value for (account, _), value in _HORIZON.items() if account == conv), default=0)
        seen = _bind(_ROWS, ms / 1000, None, conv, horizon)
    return seen if seen and seen["endpoint"] in endpoints and seen["ask_id"] == waiting[0]["ask_id"] else None


def _told(ask_id: str = "") -> list:
    """Closed attempts with possible delivery, optionally for one question. Caller holds the lock."""
    return [r for r in _ROWS if r["end"] is not None and r["outcome"] != NONE and (not ask_id or r["ask_id"] == ask_id)]


def told_at(ask_id: str, *, since: float = 0) -> float:
    """Only presentations begun since this question existed count, even if a previous one ended later."""
    with _LOCK:
        return max((r["end"] for r in _told(str(ask_id)) if r["start"] >= since), default=0.0) if ask_id else 0.0


def last(ask_id: str, *, any_line: bool = True, gen=None) -> bool:
    """Require the same generation and next turn. Longer answers may skip statements. Restart clears evidence."""
    from conversation.manager.before_model import observation
    ask_id = str(ask_id or "")
    run = observation.get()
    if run is not None and "origin" in run:
        seen = bound(origin=run["origin"], typed=run.get("typed"), questions=not any_line) or {}
        return bool(gen) and seen.get("ask_id") == ask_id and seen.get("gen") == gen
    with _LOCK:
        told = sorted((r for r in _told() if any_line or r["ask_id"]), key=lambda r: r["start"])
        began_at = _BEGAN[0]
    return bool(ask_id and told) and "reply_turn" not in told[-1] and told[-1]["ask_id"] == ask_id and began_at >= told[-1]["end"]


def told_since_he_began(ask_id: str) -> bool:
    """Avoid repeating a question already delivered in the current turn."""
    with _LOCK:
        return bool(ask_id) and any(r["end"] >= _BEGAN[0] for r in _told(str(ask_id)))


def reset() -> None:   # tests, and what a restart knows
    with _LOCK:
        _ROWS.clear()
        _HORIZON.clear()
        _ENTRY.clear()
        _BEGAN[0] = 0.0


def again(p: dict) -> dict:
    """Repeat the gate's own question and options once per turn, preserving presentation identity."""
    from nucleo.circuit.asker import artefact
    ask_id, art = str(p.get("ask_id") or ""), artefact(str(p.get("key") or ""))
    if art.get("ask_id") == ask_id and ((art.get("claim") or {}).get("state") in ("accepted", "started")
                                        or art.get("state") == "answered"):
        return {"answer_taken": True}     # his answer to it is taken and carried: never said again (INI-103-T2)
    return {"asked": str(p.get("question") or ""), "ask_id": ask_id, "ask_gen": p.get("gen"),
            **({"already_asked": True} if told_since_he_began(ask_id) else {"says": "door"}),
            "answers": list(art.get("options") or [])}
