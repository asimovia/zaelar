"""The look-now question (INI-042 H5 step 2): an urgent message said over a pause asks whether he looks at it now — the
pack's yes/no, on its own row through the notice door, read by the one reader of a yes/no. Yes: what it stopped stays
stopped. No, his other words, or no answer `ASK_WAIT_S` after the line SOUNDED: it comes back (`owed._back`) — after
his turn, never over our reply. State is process memory: a restart forgets it, as it forgets the pause.
"""
from __future__ import annotations

import threading

from nucleo.conversation_host import owed


#: how long a look-now question waits for his answer once its line has SOUNDED; then what it stopped comes back
ASK_WAIT_S = 20.0
#: the look-now questions in course, by the key of the line that asked: {ask_id, row, timer}
_asking: dict[str, dict] = {}
#: lines whose pause ends when the turn in course is over (he spoke after the question, or said «no»)
_after_turn: set[str] = set()


def question(r: dict) -> tuple[str, str]:
    """An urgent message said over a pause asks whether he looks at it now (`media_look_now`, the pack's yes/no)."""
    from i18n import langs
    from nucleo.pulse import notice_ask
    key, body = r["dedupe_key"], str(r.get("body") or "")
    q = str(getattr(langs.current_language(), "media_look_now", "") or "")
    ask_id, uid = notice_ask.open_resume_question(q, key) if q else ("", "")
    if not ask_id:
        return body, ""
    _asking[key] = {"ask_id": ask_id, "row": uid, "timer": None}
    return f"{body} {q}", ask_id


def close(key: str, why: str) -> None:
    from nucleo.pulse import notice_ask
    a = _asking.pop(key, None)
    if a:
        if a.get("timer") is not None:
            a["timer"].cancel()
        notice_ask.close_quietly(a["ask_id"], a["row"], why)


def _lapse(key: str) -> None:
    """Unanswered `ASK_WAIT_S` after it sounded: closed unsaid, what it stopped back."""
    if key in _asking and key not in _after_turn:
        close(key, "unanswered: what sounded came back")
        owed._back(key)


def clock(key: str) -> None:   # its line has SOUNDED: the look-now question's clock starts
    if key in _asking:
        t = threading.Timer(ASK_WAIT_S, _lapse, args=(key,))
        t.daemon = True
        _asking[key]["timer"] = t
        t.start()


def heard_him() -> None:
    """His words arrived: no look-now clock any more — what it stopped comes back when the turn is over, unless he looks."""
    for key, a in list(_asking.items()):
        if a.get("timer") is not None:
            a["timer"].cancel()
            a["timer"] = None
        _after_turn.add(key)


def look_answered(key: str, look: bool) -> None:
    """His declared answer: yes — what it stopped stays stopped; no — it comes back once this turn is over."""
    a = _asking.pop(key, None)
    if a and a.get("timer") is not None:
        a["timer"].cancel()
    if look:
        _after_turn.discard(key)
        owed._paused.pop(key, None)
    else:
        _after_turn.add(key)


def turn_over() -> None:
    """The manager is free again: what waited for the turn to end comes back."""
    for key in list(_after_turn):
        _after_turn.discard(key)
        close(key, "the turn ended: what sounded came back")
        owed._back(key)
