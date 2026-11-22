"""Which rows asked him since our last reply — by `ask_id`, never by the words we said (V2-893 L4).

The one asker notes every question it puts to him (`asker.ask`), wherever it is said — the turn's mouth or out of
turn; the «which task?» doubt notes the rows it names (`among`). His turn reads them when its window is built
(`prior_line.snapshot` → `turn_began`), and the identity only ADVANCES when a reply of ours closed a turn since the
last read (a new assistant line in the window): a fragment of his that was dropped («the sentence went on»), a barge-in
before the bind, a resumed sentence — none spends it. What a turn may answer by identity is the row that asked ALONE
among the rows still waiting, or a row our «which?» named. Nothing here reads text.
"""
from __future__ import annotations

import threading
import time

_LOCK = threading.Lock()
_NOTED: list = []                       # (ask_id, among) in order, since the last advance
_AT: dict = {}                          # ask_id → when it was asked (the ear's clock, monotonic), the last `_KEEP`
_KEEP = 64
_OURS: list = []                        # (start, end, whole, asks) of each line of ours said or shown, the last `_KEEP`
_FROZEN: dict = {"asks": [], "among": []}
_SEEN: dict = {"reply": None}


def note(ask_id: str, among=()) -> None:
    with _LOCK:
        _NOTED.append((str(ask_id or ""), tuple(str(t) for t in among or () if t)))
        if ask_id:
            _AT[str(ask_id)] = time.monotonic()
            while len(_AT) > _KEEP:
                _AT.pop(next(iter(_AT)))


def asked_at(ask_id: str) -> float:
    """When this question was asked (monotonic, the ear's clock); 0.0 when it is not known."""
    return float(_AT.get(str(ask_id or ""), 0.0))


def again(ask_id: str) -> None:
    """This question is to be said again: the next line of ours is the one his yes answers (`said_since` from now)."""
    if ask_id:
        with _LOCK:
            _AT[str(ask_id)] = time.monotonic()


def ours(start: float, end: float, whole: bool, asks: bool = False) -> None:
    """A line of ours that SOUNDED (or was shown) from `start` to `end` (monotonic); `whole`: none of it was cut;
    `asks`: it is a question."""
    with _LOCK:
        _OURS.append((float(start), float(end), bool(whole), bool(asks)))
        del _OURS[:-_KEEP]


def said_since(ask_id: str) -> tuple | None:
    """The first line of ours that started after this question was asked — `(start, whole, another_question_after)`:
    when it began to sound, whether it played whole, and whether a QUESTION of ours followed it (a «still on it» does
    not take his yes away) — `()` when nothing of ours sounded since, None when the question's time is not known (a
    restart: the read of his words decides)."""
    at = asked_at(ask_id)
    if not at:
        return None
    with _LOCK:
        after = [x for x in _OURS if x[0] >= at]
    return (after[0][0], after[0][2], any(x[3] for x in after[1:])) if after else ()


def asked(ask: dict, waiting=None) -> bool:
    """This waiting row asked him since our last reply ALONE among the rows still `waiting` (all asked when None)."""
    still = {str(a.get("ask_id") or "") for a in waiting} if waiting is not None else set(_FROZEN["asks"])
    return set(_FROZEN["asks"]) & still == {str(ask.get("ask_id") or "")}


def reset() -> None:   # tests
    with _LOCK:
        _NOTED.clear()
        _AT.clear()
        _OURS.clear()
        _FROZEN.update(asks=[], among=[])
        _SEEN["reply"] = None
