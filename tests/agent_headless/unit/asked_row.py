"""A question ON ITS ROW, as production leaves it (V2-979 step 5): the row exists, `asker.ask` wrote the question's
artefact (its generation) and the row waits on it. An answer door taken without them runs nothing, so a test that
calls a door seeds its question here first, through the same writers — never a dict only in memory.
"""
from __future__ import annotations

from nucleo.circuit import asker, ledger

#: The real writers, held before any fixture swaps them for recorders (import this module at the top of a test).
_ASK, _WAIT, _STORE = asker.ask, ledger.waiting, ledger.store()
assert _ASK.__module__ == asker.__name__, "asked_row imported after `asker.ask` was swapped: import it at module top"


def fresh(uid: str, goal: str = "") -> str:
    """Row `uid`, new and running: what an earlier test left on that id is not it."""
    _STORE.task_forget(uid)
    _STORE.task_put({"id": uid, "goal": goal or uid, "state": "running"})
    return uid


def seed(uid: str, entry: dict, *, goal: str = "") -> dict:
    """Question `entry` (its `ask_id`, question, retained act…) asked on a fresh row `uid`; returns it as kept."""
    fresh(uid, goal or str(entry.get("question") or ""))
    recorder, ledger.waiting = ledger.waiting, _WAIT    # the seeding's own wait is not one a fixture records
    try:
        _ASK(uid, entry)
    finally:
        ledger.waiting = recorder
    return entry
