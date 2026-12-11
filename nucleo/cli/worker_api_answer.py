"""nucleo/cli/worker_api_answer.py — his answer to a task's DURABLE question (V2-851 §3/§3a), moved by concern out of
`worker_api_asks` (which records the question). The answer is recorded on the question's artefact; the act it retained
runs only on his yes — the screen's pick, or a reply that IS the row's declared answer while that question is the last
one he was told, inside the row's deadline — never on a reading of his words. Anything else is no answer and the
question stays as it was, unless the manager's verdict says his words CHANGE the act (`changes`): then nothing runs and
the session that asked resumes by id with them (`worker_api_resume`). Every name of the registry is read as `_m.<name>`.
"""
from __future__ import annotations

import concurrent.futures
import time

from nucleo import consequence as _consequence
from nucleo.circuit import waits
from nucleo.cli.worker_api_asks import _artefact, _keep, _note, _record_for, open_ask, open_asks  # noqa: F401


def decision(question: str, text: str, choice: int | None = None, options=None, ask_id: str = "") -> str | None:
    """THE reader of his answer to a durable yes/no question: 'yes' | 'no' | None (not a decision). A pick names its
    question (`consent_ask.yes_no`: #0 yes, #1 no — the screen's button); else a reply that IS one of the row's two
    declared answers (`options`, in his language), and for `ask_id` only while it is the LAST question he was told
    (`asked_last.last`): a bare yes after another question of ours is not this one's. Anything else — a longer yes,
    a question back, a correction — is no decision here: no word table, no model; whoever asked reads the words."""
    if choice is not None:
        return {0: "yes", 1: "no"}.get(int(choice))
    from nucleo.circuit import asked_last
    from nucleo.request import consent_ask as _ca
    return _ca.declared_answer(text, options) if not ask_id or asked_last.last(ask_id) else None


def _says_yes(question: str, text: str, options=None) -> bool:
    """His yes to a retained act (`decision` is 'yes')."""
    return decision(question, text, options=options) == "yes"


def _declined(uid: str, retained: dict) -> None:
    """Record on row `uid` that he said no to its retained act (V2-857): `circuit.close` reads it as the task's
    decision, so the harness never relaunches a worker to do what he refused."""
    if not uid:
        return
    try:
        from nucleo.circuit import DECLINED_SLOT
        from nucleo.circuit import ledger
        inner = (retained.get("payload") or {}) if isinstance(retained.get("payload"), dict) else {}
        ledger.store().artifact_put(uid, DECLINED_SLOT, {"action": str(inner.get("action") or retained.get("action")),
                                                         "writes": str(inner.get("writes") or ""), "at": time.time()})
        from voice.observer import emit
        emit("task", "🙅 he said no to the act — its goal is withdrawn, never retried", text=uid, role="system",
             extra={"cat": "circuit", "task_id": uid, "action": str(retained.get("action") or "")})
    except Exception as ex:  # noqa: BLE001 — the answer itself is recorded either way
        _note(ex)


def says_yes(question: str, text: str, options=None) -> bool:
    """The ONE reader of his yes to a retained act, public for the doors outside this package (the browser click)."""
    return _says_yes(question, text, options)


#: Why an answer to a question is NOT taken (V2-877 #2) — the one reading the bind door and the answer door share, so
#: the turn never says «passed on» for an answer the answer door refuses.
CLOSED, ANSWERED, EXPIRED, UNDECIDED = "closed", "answered", "expired", "undecided"


def _entry(corr_id: str) -> dict | None:
    """The question `corr_id` as the answer door reads it: this process's entry, else its row's artefact. None when no
    open question has that id."""
    e = _m._ACTS.get(corr_id)
    if e is not None:
        return e
    a = next((a for a in open_asks() if a["ask_id"] == corr_id), None)
    if a is None:
        return None
    uid = a["task_id"]
    e = dict(_artefact(uid)) or {"corr_id": corr_id, "ask_id": corr_id, "uid": uid, "question": a["question"], "retained": {},
                "task_id": ""}
    e.setdefault("uid", uid)
    return e


def refusal(corr_id: str, text: str | None = None, choice: int | None = None, changes: bool = False) -> str:
    """"" when an answer to `corr_id` would be taken; else why not: `closed` (no open question has that id), `answered`
    (a spent id the row still lists), `expired` (past the deadline of the row's wait: what the question held never
    runs late — the pulse closes the row and says so) or, for this `text`, `undecided`: a question that holds an act
    (inline consent, or a worker's with a retained act) takes one of its two declared answers (`decision`) and nothing
    else — save words the manager's verdict says change its act (`changes`): a worker's reads them, a START takes them."""
    e = _entry(corr_id)
    if e is None:
        return CLOSED
    if e.get("state") not in (None, "pending"):
        return ANSWERED
    try:
        from nucleo.circuit import asker, ledger
        row = ledger.store().task_get(str(e.get("uid") or "")) or {}
        if row.get("waiting_for") == ledger.USER_ANSWER and row.get("deadline") and time.time() > float(row["deadline"]):
            return EXPIRED
        holds = (e.get("inline") and asker.kind_of(e) == asker.KIND_CONSENT   # a start's act IS its order: a change is
                 and not (changes and (e.get("retained") or {}).get("kind") == "start")) or (   # its new one
            (e.get("retained") or {}).get("action") and not changes) or e.get("decides")
        if text is not None and holds and decision(str(e.get("question") or ""), text, choice, e.get("options"),
                                                   corr_id) is None:
            return UNDECIDED
    except Exception as ex:  # noqa: BLE001 — unread: the door takes the answer as before
        _note(ex)
    return ""


async def answer(corr_id: str, text: str, *, resume: bool = True, choice: int | None = None, changes: bool = False) -> bool:
    """THE answer door; his yes or no to a CONSENT question leaves its record line (`circuit/ask_trace.answered`)."""
    return await __import__("nucleo.circuit.ask_trace", fromlist=["x"]).answered(_answer, _entry(corr_id), decision, corr_id, text, resume=resume, choice=choice, changes=changes)


async def _answer(corr_id: str, text: str, *, resume: bool = True, choice: int | None = None, changes: bool = False) -> bool:
    """Resolve question `corr_id` with his `text`: recorded on the artefact, a retained act runs only on his yes, the row stops
    waiting and its session resumes with it; an INLINE row re-runs its act with the answer bound. True if it was open."""
    e = _entry(corr_id)
    if e is None or (why := refusal(corr_id, text, choice, changes)):
        return bool(e and _refused(corr_id, why, say=False))   # never a silent drop: its event (the bind door says it)
    uid = str(e.get("uid") or "")
    e["answer"] = text or ""
    e["state"] = "answered"
    e["answered_at"] = time.time()
    e["changes"] = bool(changes)               # what the manager's verdict took them as: kept on the row's record
    retained = e.get("retained") or {}
    if e.get("inline"):
        waits.mark(uid, e, waits.APPROVED)       # V2-950 E1: on the row BEFORE its act runs
        try:
            from nucleo.request import inline_ask
            e["result"] = await inline_ask.rerun(uid, e, text, choice)
        except Exception as ex:  # noqa: BLE001
            _note(ex)
        if isinstance(e.get("result"), dict) and e["result"].get("unclear"):
            e.update(state="pending", answer="", answered_at=None)   # not a decision: the question stays open
            _keep(uid, e)
            return False
        waits.mark(uid, e, "answered")
        if (owed := waits.ended(str(e.get("ask_id") or corr_id))):
            await owed()                         # said «under way»: its receipt, once, in the owed ledger (P4)
        return True
    if e.get("remote"):                        # a network agent's job asked it: his answer goes back to THAT job
        import asyncio

        from nucleo import mesh_jobs
        _keep(uid, e)                          # recorded as answered; what follows may put the NEXT question there
        e["result"] = await asyncio.to_thread(mesh_jobs.answered, uid, e, text, choice)   # it may call the agent
        return True
    said = decision(str(e.get("question") or ""), text, choice, e.get("options"), corr_id) if (
        retained.get("action") or e.get("decides")) else None
    e["declined"] = bool(e.get("declined") or (e.get("decides") and said == "no"))   # a requirement he said no to
    if retained.get("action") and said == "no":
        e["declined"] = True
        _declined(uid, retained)               # his no ends the act's goal: never a shortfall the circuit retries
        from nucleo.circuit import later_rows  # a timed row has no worker to end it: his no is its end (any other: no-op)
        later_rows.stop(uid, why="said_no")
        from nucleo.request import send_receipt
        if send_receipt.is_send(retained):      # a send he refused is over: the row ends, no session is resumed for it
            e["followed"] = e["refused_send"] = True
    elif not retained.get("action") and choice is not None and 0 <= choice < len(e.get("options") or []):
        from nucleo.request import send_contact    # his pick among the people a deduction offered (INI-084 A3)
        send_contact.chose(uid, str(e["options"][choice]))
    elif retained.get("action") and said is None:      # the manager's verdict: his words change the act (`changes`)
        e["result"] = {"ok": False, "changes": True}   # nothing runs; the worker that drives it redoes it with them
    elif retained.get("action"):
        waits.mark(uid, e, waits.APPROVED)             # V2-950 E1: on the row BEFORE its act runs
        e["result"] = await _run_retained(e, _record_for(e))
        e["state"] = "answered"
        if _asked_again(e["result"]):
            return True                                # the same row waits on its new question (P5): nothing resumes
    if corr_id in _m._ACTS:
        _m._ACTS[corr_id] = e
    _keep(uid, e)
    if uid:                                    # `ledger.resumed` owns the row's end of the wait (V2-851 F1a)
        from nucleo.circuit import ledger
        ledger.resumed(uid, followed=bool(e.get("followed")))
    _m._clear_waiting(str(e.get("task_id") or ""), corr_id)
    if uid and e.get("followed") and not e.get("refused_send"):   # the worker resumes when its receipts are in
        from nucleo.request import errand_end
        errand_end.resumes_on_receipt(uid)
    if uid and e.get("refused_send"):
        from nucleo import circuit
        circuit.settle(row=uid, state="cancelled", by="him", why="send_refused")
    if resume and uid and not e.get("followed"):
        try:
            from nucleo.cli import worker_api_resume as _res
            _res.resume_soon(uid, e)
        except Exception as ex:  # noqa: BLE001
            _note(ex)
    return True


async def answer_task(uid: str, ask_id: str, text: str) -> bool:
    """The screen's answer: it names its task and its question. False (→ 409) when that question is not open. A
    screen option IS a declared candidate: picking it is its index, never a reading of words."""
    a = open_ask(uid)
    if a is None or a["ask_id"] != str(ask_id or ""):
        return False
    opts = [str(o) for o in (_artefact(uid).get("options") or [])]
    choice = opts.index(str(text)) if str(text) in opts else None
    return await _m.answer(a["ask_id"], text, choice=choice)


@_consequence.door("worker.answer", neutral=False)
def answer_soon(ask_id: str, text: str, choice: int | None = None, *, wait: float = 0.0, changes: bool = False) -> bool:
    """Fire-and-forget onto the server loop, from the FlashBrain's job thread: answer the question the turn's verdict
    ROUTED here (`nucleo/switchboard`). True if the question was open AND its answer will be taken — the same reading the
    answer door makes (`refusal`): an answer it would refuse is never reported bound, and a spent question is said
    so (`_refused`), never «passed on» (V2-877 #2)."""
    why = refusal(ask_id, text, choice, changes)
    if why:
        _refused(ask_id, why)
        return False
    try:
        import asyncio

        from nucleo import dispatch
        loop = getattr(dispatch, "_LOOP", None)
        if loop is not None:                   # `wait`: the turn that answers waits for what ran (P4), from its thread
            fut = asyncio.run_coroutine_threadsafe(_m.answer(ask_id, text, choice=choice, changes=changes), loop)
            late = bool(wait) and not concurrent.futures.wait([fut], wait).done
            return True if not wait or late else bool(fut.result())   # past `wait` it still runs: under way, never lost
        asyncio.ensure_future(_m.answer(ask_id, text, choice=choice, changes=changes))
        return True
    except Exception as e:  # noqa: BLE001
        _note(e)
        return False


def _refused(ask_id: str, why: str, *, say: bool = True) -> None:
    """An answer the answer door would not take: recorded, and — when its question was already answered — said to him
    once through the out-of-turn mouth, in his language (`answer_already_given`). A closed question says nothing: his
    words were not an answer to anything open. Never raises."""
    try:
        from voice.observer import emit
        emit("task", "🚫 answer not taken — its question is " + why, text=str(ask_id), role="system",
             extra={"cat": "worker_api", "ask_id": str(ask_id), "why": why})
    except Exception as e:  # noqa: BLE001
        _note(e)
    if why != ANSWERED or not say:
        return
    try:
        import asyncio

        from i18n import langs as _l
        from nucleo import dispatch
        from nucleo.pulse import notices
        line = str(getattr(_l.current_language(), "answer_already_given", "") or "")
        if not line:
            return
        coro = notices.notify("zaelar", line, key=f"answer_refused:{ask_id}", kind="info", push_=False)
        loop = getattr(dispatch, "_LOOP", None)
        if loop is not None:
            asyncio.run_coroutine_threadsafe(coro, loop)
        else:
            asyncio.ensure_future(coro)
    except Exception as e:  # noqa: BLE001
        _note(e)


from nucleo.cli import worker_api as _m  # noqa: E402 — last, so importing this module first still resolves
from nucleo.cli.worker_api_retained import _asked_again, _run_retained, confirm_retained  # noqa: E402,F401
