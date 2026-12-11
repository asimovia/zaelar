"""nucleo/request/errand_end.py — an errand is done with its LAST act, never its first (V2-965, CRIT-E9f).

An errand may take several acts out (three replies, an archive). Each act's receipt is followed on its own
(`send_receipt.follow`); none of them is the errand's verdict. Per row this keeps the receipts still followed
(`_live`), the acts that landed (`_landed_n`), whether its session closed (`_closed`: it takes no more acts) and
whether one act failed (`_failed`: that verdict stands). The row is `met` only when its session closed and every act
it took out landed — whichever of the two comes last writes the verdict and says the one final line.
"""
from __future__ import annotations

import asyncio
import time

_live: dict[str, int] = {}
_landed_n: dict[str, int] = {}
_closed: dict[str, float] = {}
_failed: set[str] = set()
_unresumed: set[str] = set()      # closed by a followed yes, not by its session: its end reads the errand's goal
_resumed_for: set[str] = set()    # resumed for what was left: its goal judges the resumed session's close too


def _receipts():
    from nucleo.request import send_receipt
    return send_receipt


def began(uid: str, *, already: bool = False) -> None:
    """One more act of the errand is followed to its receipt (`already`: it was counted when it was taken out)."""
    if not already:
        _live[uid] = _live.get(uid, 0) + 1


def landed(uid: str) -> bool:
    """An act's receipt landed. True when it is the errand's last: its session closed and no other act is followed."""
    _landed_n[uid] = _landed_n.get(uid, 0) + 1
    return uid in _closed and _live.get(uid, 0) <= 1


def failed(uid: str) -> None:
    _failed.add(uid)


def let_go(uid: str) -> bool:
    """The act is no longer followed. True when none of the errand's acts is."""
    _live[uid] = _live.get(uid, 1) - 1
    if _live[uid] > 0:
        return False
    _live.pop(uid, None)
    return True


def _settle_end(uid: str) -> bool:
    """Every act landed and the session closed: the row's `met` verdict, once. False when it is not this errand's end
    (an act failed — that verdict stands — or nothing landed)."""
    from nucleo import circuit
    if uid in _failed or not (_landed_n.pop(uid, 0) or uid in _resumed_for):
        return False
    _closed.pop(uid, None)
    if uid in _unresumed and (_unresumed.discard(uid) or _resumed(uid)):
        return False                 # the errand has steps left: its session goes on, the receipts in its re-brief
    if uid in _resumed_for and (_resumed_for.discard(uid) or (missing := _missing(uid))):
        circuit.settle(row=uid, verdict="unmet", outcome=missing)   # it closed with what he asked for still owed
        return False
    circuit.settle(row=uid, verdict="met", why="send_confirmed")
    return True


def _missing(uid: str) -> str:
    """What the errand's goal still lacks («» when met, unread or absent): the resumed session's close is judged by
    it, as the session's own close judges a goal (CRIT-E9f: never `met` over what he asked for still owed)."""
    from nucleo.circuit import spec, verify
    goal = (spec.of_task(uid) or {}).get("goal")
    try:
        if not goal or verify.check(goal) is not False:
            return ""
        return "; ".join(verify.missing(goal)) or "the declared end state does not hold"
    except Exception as e:  # noqa: BLE001 — unread: not claimed missing
        _receipts()._note(e)
        return ""


async def end(uid: str, fam: str) -> None:
    """The errand's end, said: the verdict on the row and the ONE final line."""
    from nucleo import wording
    if _settle_end(uid):
        await _receipts()._say(uid, "sent", wording.line(fam, "done"))


def bound(stamps: dict, keep: int = 64) -> None:
    """Keep only the `keep` newest of a {uid: time} ledger."""
    for old in sorted(stamps, key=stamps.get)[:max(0, len(stamps) - keep)]:
        stamps.pop(old, None)


def close(uid: str) -> None:
    """The session is over (a restart counts): from now on the last receipt ends the row. Bounded."""
    _closed[uid] = time.time()
    bound(_closed)


def no_session(uid: str) -> None:
    """His yes ran the act and NO session is resumed for it (the engine follows the receipt, `followed`): the errand
    takes no more acts, so its last receipt ends the row — and one that already landed ends it now (V2-965)."""
    if uid:
        _unresumed.add(uid)
    if uid and not session_closed(uid):
        close(uid)


def _resumed(uid: str) -> bool:
    """The followed act landed, but the errand's own end state (its goal, kept beside the act's) is not met: the
    session that asked resumes with the act's result and its receipt, and does what is left (V2-965, CRIT-E9f: met
    only when the row ends in what he asked for). False when the goal is met, unread or absent: the receipt ends it."""
    from nucleo.circuit import spec, verify
    goal = (spec.of_task(uid) or {}).get("goal")
    try:
        if not goal or verify.check(goal) is not False:
            return False
        from nucleo.circuit import asker
        from nucleo.cli import worker_api_resume
        entry = {**asker.artefact(uid), "receipt": "sent"}
        if not worker_api_resume.resume_soon(uid, entry, src="receipt"):
            return False
        _resumed_for.add(uid)
        return True
    except Exception as e:  # noqa: BLE001 — unread: the receipt ends the row, as before
        _receipts()._note(e)
        return False


def session_closed(uid: str) -> bool:
    """The errand's session ended: it takes no more acts. True when the engine took one of its acts to its receipt —
    the receipt is then the verdict, and the circuit's own close stands aside. When every act already landed, the
    `met` verdict is written now and the final line is said; else the last receipt does both."""
    sr = _receipts()
    if not sr.owns_the_verdict(uid):
        return False
    close(uid)
    if _live.get(uid, 0) > 0 or not (_landed_n.get(uid) or uid in _resumed_for):
        return True
    try:
        from nucleo import wording
        from nucleo.circuit import spec
        e = spec.of_task(uid) or {}
        fam = sr.family(str(e.get("widget") or ""), str(e.get("action") or ""), dict(e.get("call") or {})) \
            if e.get("widget") and e.get("action") else "send"
        if _settle_end(uid):
            task = asyncio.get_running_loop().create_task(sr._say(uid, "sent", wording.line(fam, "done")))
            sr._tasks.add(task)
            task.add_done_callback(sr._tasks.discard)
    except RuntimeError as e:          # no loop running (a sync caller): the verdict landed, the line is not said
        sr._note(e)
    except Exception as e:  # noqa: BLE001 — the verdict path is logged; the row's pulse still ends it
        sr._note(e)
    return True
