"""nucleo/request/errand_end.py — an errand is done with its LAST act, never its first (V2-965, CRIT-E9f).

An errand may take several acts out (three replies, an archive). Each act's receipt is followed on its own
(`send_receipt.follow`); none of them is the errand's verdict. Per row this keeps the receipts still followed
(`_live`), the acts that landed (`_landed_n`), whether its session closed (`_closed`: it takes no more acts) and
whether one act failed (`_failed`: that verdict stands). The row is `met` only when its session closed and every act
it took out landed — whichever of the two comes last writes the verdict and says the one final line.

One circuit: a worker drives its errand end to end, its playbook's last checkpoints evaluating it against his request.
When his yes ran an act the worker held (`resumes_on_receipt`), the engine does not end that errand: once every act
landed, the worker that asked resumes with the receipts and finishes it; its close is judged as any session's. Only an
act no worker drives (a timed act the engine fired, `no_session`) ends its row on its last receipt.
"""
from __future__ import annotations

import asyncio
import time

_live: dict[str, int] = {}
_landed_n: dict[str, int] = {}
_closed: dict[str, float] = {}
_failed: set[str] = set()
_resumes: set[str] = set()        # his yes ran a worker's held act: that worker resumes when the receipts are in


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
    """Every act landed and the session closed. A worker's errand goes back to its worker, which evaluates it against
    his request and iterates (its playbook's last checkpoints): the engine never ends it for the worker. An errand
    with no worker ends here, `met`, once. False when it is not this errand's end (an act failed, nothing landed, or
    its worker resumed)."""
    from nucleo import circuit
    if uid in _failed or not _landed_n.pop(uid, 0):
        return False
    _closed.pop(uid, None)
    if uid in _resumes and (_resumes.discard(uid) or _worker_resumes(uid)):
        return False                 # its worker goes on from the receipts; a worker that cannot be resumed, the receipt ends
    circuit.settle(row=uid, verdict="met", why="send_confirmed")
    return True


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
    """The engine ran an act NO worker drives (a timed act it fired): the errand takes no more acts, so its last
    receipt ends the row — and one that already landed ends it now (V2-965)."""
    if uid and not session_closed(uid):
        close(uid)


def resumes_on_receipt(uid: str) -> None:
    """His yes ran the act a worker held: the worker that asked resumes with the receipts as its re-brief, once every
    act landed, and carries its playbook to its own evaluation against his request (V2-965: one circuit)."""
    if uid:
        _resumes.add(uid)
    if uid and not session_closed(uid):
        close(uid)


def _worker_resumes(uid: str) -> bool:
    """Resume the worker that asked, its receipts in the re-brief; the engine lets the row go, so the resumed
    session's close is judged as any session's. False when no session could be resumed."""
    try:
        from nucleo.circuit import asker
        from nucleo.cli import worker_api_resume
        if not worker_api_resume.resume_soon(uid, {**asker.artefact(uid), "receipt": "sent"}, src="receipt"):
            return False
        _receipts()._taken.pop(uid, None)      # its verdict is the worker's again, judged by the errand's goal:
        from nucleo.circuit import spec          # the act's end state on the row gives way to it (kept beside it)
        if (b := spec.of_task(uid) or {}).get("source") == "send" and b.get("goal"):
            spec.persist(uid, {"done_when": b["goal"], "source": "worker", "text": b.get("text"), "born": b.get("born")})
        return True
    except Exception as e:  # noqa: BLE001 — not resumed: the receipt ends the row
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
    if _live.get(uid, 0) > 0 or not _landed_n.get(uid):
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
