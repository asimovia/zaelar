"""nucleo/request/errand_end.py — the receipts of an errand's acts go back to the worker that drives it (V2-965).

CRIT-T2f 🔒 · The playbook runs start to end in the worker. — nodes 4.845, 2.1932

An errand may take several acts out (three replies, an archive); each act's receipt is followed on its own
(`send_receipt.follow`). None of them is the errand's verdict. Per row this keeps the receipts still followed
(`_live`), what each one said (`_outcomes`) and whether the session that took them out is over (`_closed`).

When the last receipt is in and that session is over, the worker that asked resumes with the receipts as its
re-brief (`_hand_back`): sent, failed or unconfirmed, its playbook decides what follows — go on, retry, ask or report —
and only its own final evaluation, against his request, ends the errand. His yes is a step of that playbook: the act
runs and the asking session always resumes (`resumes_on_receipt`). A session still live when its receipts land reads
them itself, and its own close is judged as any session's. The engine never ends, completes or judges a worker errand
on its behalf: a worker that cannot be resumed is resumed by id once more (CRIT-T1), then the row ends `worker_lost`,
never `met`. Only an act NO worker drives (a timed act the engine fired, `no_session`) ends its row on its receipt.
"""
from __future__ import annotations

import time

_live: dict[str, int] = {}
_closed: dict[str, float] = {}
_outcomes: dict[str, list[str]] = {}
_no_worker: set[str] = set()      # a row no worker drives: its last receipt ends it
_gone: set[str] = set()           # worker rows resumed once after their worker was gone (CRIT-T1)


def _receipts():
    from nucleo.request import send_receipt
    return send_receipt


def began(uid: str, *, already: bool = False) -> None:
    """One more act of the errand is followed to its receipt (`already`: it was counted when it was taken out)."""
    if not already:
        _live[uid] = _live.get(uid, 0) + 1


def let_go(uid: str) -> bool:
    """The act is no longer followed. True when none of the errand's acts is."""
    _live[uid] = _live.get(uid, 1) - 1
    if _live[uid] > 0:
        return False
    _live.pop(uid, None)
    return True


def bound(stamps: dict, keep: int = 64) -> None:
    """Keep only the `keep` newest of a {uid: time} ledger."""
    for old in sorted(stamps, key=stamps.get)[:max(0, len(stamps) - keep)]:
        stamps.pop(old, None)


def close(uid: str) -> None:
    """The session that took the acts out is over: from now on the last receipt hands the errand on. Bounded."""
    _closed[uid] = time.time()
    bound(_closed)


async def receipt(uid: str, fam: str, state: str, why: str = "") -> None:
    """One act's receipt is in: `sent` · `failed` · `other` · `unconfirmed` · `lost`. The last one of a worker's errand
    whose session is over hands it back; on a row no worker drives it is the row's ending."""
    _outcomes.setdefault(uid, []).append(f"{state}: {why}" if why else state)
    last = uid in _closed and _live.get(uid, 0) <= 1
    if uid not in _no_worker:
        if last:
            _hand_back(uid)
        return
    await _ends_alone(uid, fam, state, why, last)


async def _ends_alone(uid: str, fam: str, state: str, why: str, last: bool) -> None:
    """A row no worker drives: its receipt is its ending, said once (a failed part's verdict stands)."""
    from nucleo import circuit, wording
    sr = _receipts()
    if state == "sent":
        if last and all(o == "sent" for o in _outcomes.get(uid, [])):
            _forget(uid)
            circuit.settle(row=uid, verdict="met", why="send_confirmed")
            await sr._say(uid, "sent", wording.line(fam, "done"))
        return
    if state in sr._UNMET:
        await sr._say(uid, state, wording.line(fam, state), why=why)
        circuit.settle(row=uid, verdict="unmet", why=sr._UNMET[state], outcome=str(why or ""))
    elif state == "unconfirmed":
        circuit.settle(row=uid, verdict="unverifiable", why="no_receipt")
    else:
        circuit.settle(row=uid, verdict="unverifiable", why="receipt_lost", outcome=str(why or ""))


def _forget(uid: str) -> list[str]:
    _closed.pop(uid, None)
    _no_worker.discard(uid)
    _receipts()._taken.pop(uid, None)
    return _outcomes.pop(uid, [])


def _hand_back(uid: str) -> None:
    """Every receipt is in and the session is over: the worker that asked resumes with them and carries its playbook
    to its own evaluation. Resumed by id once more if that fails (CRIT-T1); then the row ends `worker_lost` — the
    engine never says it done for the worker."""
    said = "; ".join(_forget(uid))
    try:
        from nucleo.circuit import asker
        from nucleo.cli import worker_api_resume
        entry = {**asker.artefact(uid), "receipt": said}
        if worker_api_resume.resume_soon(uid, entry, src="receipt") or \
                worker_api_resume.resume_soon(uid, entry, src="receipt", fresh=True):
            return
    except Exception as e:  # noqa: BLE001 — not resumed: the row says so below
        _receipts()._note(e)
    from nucleo import circuit
    circuit.settle(row=uid, state="failed", why="worker_lost", outcome=said)


def worker_gone(uid: str, outcome: str) -> bool:
    """A worker row nobody carries any more: its worker is resumed by id once (CRIT-T1) to finish and judge it; gone
    again, the row ends `worker_lost` — never `met` from the engine, whatever its end state reads. False for a row
    that never had a worker session (an inline row): not this function's."""
    try:
        from nucleo.circuit import ledger
        if not str((ledger.store().task_get(uid) or {}).get("session_id") or ""):
            return False
        if uid not in _gone:
            _gone.add(uid)
            from nucleo.cli import worker_api_resume
            if worker_api_resume.resume_soon(uid, {}, src="worker"):
                return True
    except Exception as e:  # noqa: BLE001 — not resumed: the row says so below
        _receipts()._note(e)
    _gone.discard(uid)
    from nucleo import circuit
    circuit.settle(row=uid, state="failed", why="worker_lost", outcome=outcome)
    return True


def no_session(uid: str) -> None:
    """The engine ran an act NO worker drives (a timed act it fired): its last receipt ends the row."""
    if uid:
        _no_worker.add(uid)
        close(uid)


def resumes_on_receipt(uid: str) -> None:
    """His yes ran the act a worker held (a step of its playbook): the session that asked is over, and the worker
    resumes with the receipts once every act is in — now, when they already are."""
    if not uid:
        return
    close(uid)
    if _live.get(uid, 0) <= 0 and _outcomes.get(uid):
        _hand_back(uid)


def after_restart(uid: str) -> None:
    """After a restart its session is over; a row that never had a worker session is one no worker drives."""
    try:
        from nucleo.circuit import ledger
        if not str((ledger.store().task_get(uid) or {}).get("session_id") or ""):
            _no_worker.add(uid)
    except Exception as e:  # noqa: BLE001 — unread: its worker is looked for
        _receipts()._note(e)
    close(uid)


def session_closed(uid: str) -> bool:
    """A worker session that took acts out ended. True while any receipt is still followed: the last one hands the
    errand back to its worker, and the circuit does not judge this close. False otherwise — the circuit judges the
    worker's own close as any session's (its receipts already in, which it could read)."""
    if not _receipts().owns_the_verdict(uid):
        return False
    if _live.get(uid, 0) > 0:
        close(uid)
        return True
    _forget(uid)
    return False
