"""THE answer door: one claim per durable question, and only one of its declared answers can run a retained act. A reading of his words is never a grant for what the question holds."""
from __future__ import annotations

import concurrent.futures
import threading
import time

from nucleo import consequence as _consequence
from nucleo.circuit import waits
from nucleo.cli.worker_api_asks import _artefact, _keep, _note, _record_for, open_ask, open_asks  # noqa: F401


_lock = threading.Lock()
_claimed: set[str] = set()


def decision(question: str, text: str, choice: int | None = None, options=None, ask_id: str = "") -> str | None:
    """Only a named pick or the last heard question’s declared answer decides."""
    if choice is not None:
        return {0: "yes", 1: "no"}.get(int(choice))
    from nucleo.circuit import asked_last
    from nucleo.request import consent_ask as _ca
    return _ca.declared_answer(text, options) if not ask_id or asked_last.last(ask_id) else None


def _says_yes(question: str, text: str, options=None) -> bool:
    """His yes to a retained act (`decision` is 'yes')."""
    return decision(question, text, options=options) == "yes"


def _declined(uid: str, retained: dict) -> bool:
    """Record on row `uid` that he said no to its retained act (V2-857): `circuit.close` reads it as the task's
    decision, so the harness never relaunches a worker to do what he refused."""
    if not uid:
        return True
    try:
        from nucleo.circuit import DECLINED_SLOT, ask_trace, ledger, spec_receipt
        inner = (retained.get("payload") or {}) if isinstance(retained.get("payload"), dict) else {}
        from nucleo.request import consent_ask, send_receipt
        from nucleo.workers.exit_risk import act_identity
        wid, act, call = consent_ask.act_of(retained)
        no = {
            "ask_id": _artefact(uid).get("ask_id"), "act": act_identity(wid, act, call) if wid else "",
            "action": str(act or inner.get("action") or retained.get("action")), "widget": wid,
            "send": send_receipt.family_of(retained) == "send", "writes": str(inner.get("writes") or ""), "at": time.time()}
        if no["send"]:
            no["matches_goal"] = spec_receipt.matches_goal(uid, wid, act, call)
        no.update(ask_trace.retained_decision({"declined": True, "retained": retained}))
        ledger.store().artifact_put(uid, DECLINED_SLOT, no)
        if ledger.store().artifact_get(uid, DECLINED_SLOT) != no:
            return False
        from voice.observer import emit
        emit("task", "🙅 he said no to the act — its goal is withdrawn, never retried", text=uid, role="system",
             extra={"cat": "circuit", "task_id": uid, "action": str(retained.get("action") or "")})
        return True
    except Exception as ex:  # noqa: BLE001
        _note(ex)
        return False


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


def refusal(corr_id: str, text: str | None = None, choice: int | None = None, changes: bool = False, addressed: bool = False) -> str:
    """Why the answer door would NOT take these words, "" when it would: a stale or spent question and an unaddressed consent probe are refused, so a late or overheard yes authorizes nothing."""
    e = _entry(corr_id)
    if e is None:
        return CLOSED
    if e.get("state") not in (None, "pending"):
        return ANSWERED
    try:
        from nucleo.circuit import asker, ledger
        from nucleo.request import consent_ask as _consent
        row = ledger.store().task_get(str(e.get("uid") or "")) or {}
        if row.get("waiting_for") == ledger.USER_ANSWER and row.get("deadline") and time.time() > float(row["deadline"]):
            return EXPIRED
        if row and (row.get("ask_id") != corr_id or row.get("state") != "waiting"):
            return CLOSED
        declared = e.get("options") or (_consent.yes_no() if (e.get("retained") or {}).get("action") or e.get("decides") or e.get("inline") else [])   # a held act: its yes, its no
        if choice is not None and (type(choice) is not int or not 0 <= choice < len(declared)):
            return UNDECIDED
        holds = e.get("inline") and asker.kind_of(e) == asker.KIND_CONSENT and not (
            changes and (e.get("retained") or {}).get("kind") == "start")
        # Only the screen and task_say address a worker. Passive probes never consume an ambiguous answer.
        if not e.get("inline") and ((e.get("retained") or {}).get("action") or e.get("decides")):
            holds = not addressed and not changes
            if choice is None and text and decision("", text, options=e.get("options")):
                holds = True  # a displaced bare yes is never this row's
        if text is not None and holds and decision(str(e.get("question") or ""), text, choice, e.get("options"),
                                                   corr_id) is None:
            return UNDECIDED
    except Exception as ex:  # noqa: BLE001
        _note(ex)
        return CLOSED
    return ""


async def answer(corr_id: str, text: str, *, resume: bool = True, choice: int | None = None, changes: bool = False, addressed: bool = False) -> bool:
    """THE answer door; his yes or no to a CONSENT question leaves its record line (`circuit/ask_trace.answered`)."""
    from nucleo.circuit import ask_trace
    with _lock:
        if corr_id in _claimed:
            return False
        _claimed.add(corr_id)
    try:
        return await ask_trace.answered(_answer, _entry(corr_id), decision, corr_id, text,
                                        resume=resume, choice=choice, changes=changes, addressed=addressed)
    finally:
        with _lock:
            _claimed.discard(corr_id)


async def _answer(corr_id: str, text: str, *, resume: bool = True, choice: int | None = None, changes: bool = False, addressed: bool = False) -> bool:
    """Resolve question `corr_id` with his `text`: recorded on the artefact, a retained act runs only on his yes, the row stops
    waiting and its session resumes with it; an INLINE row re-runs its act with the answer bound. True if it was open."""
    e = _entry(corr_id)
    if e is None or (why := refusal(corr_id, text, choice, changes, addressed)):
        return bool(e and _refused(corr_id, why, say=False))   # never a silent drop: its event (the bind door says it)
    uid = str(e.get("uid") or "")
    if not e.get("inline"):
        e = dict(e)  # publish only after the decision is durable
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
    said = decision(str(e.get("question") or ""), text, choice, e.get("options"), corr_id) if (
        retained.get("action") or e.get("decides")) else None
    if uid and retained.get("action") and said != "no":
        from nucleo.circuit import declined
        if declined(uid).get("ask_id") == corr_id:
            return False  # a partially filed refusal can only be completed with the same decision
    if e.get("decides") == "mesh_handoff" and said:
        from nucleo import mesh_handoff
        mesh_handoff.decided(uid, corr_id, said)
    e["declined"] = bool(e.get("declined") or (e.get("decides") and said == "no"))   # a requirement he said no to
    if retained.get("action") and said == "no":
        e["declined"] = True
        if not _declined(uid, retained):
            return False  # keep the wait: never resume or settle on an older decision
        from nucleo.circuit import later, ledger, spec
        if later.is_timed(uid):
            art = ledger.store().artifact_get(uid, later.SLOT) or {}
            held = art.get("retained") or {}
            e["refused_later"] = (art.get("does") == "goal" and retained["action"] == later.GOAL_RUN) or (
                held.get("action") == retained["action"] and
                later._without_lane(held.get("payload")) == later._without_lane(retained.get("payload")))
        if e.get("refused_later") or spec.withdrawn(uid):
            e["followed"] = e["refused_goal"] = True
    elif not retained.get("action") and choice is not None and 0 <= choice < len(e.get("options") or []):
        from nucleo.request import send_contact    # his pick among the people a deduction offered (INI-084 A3)
        send_contact.chose(uid, str(e["options"][choice]))
    elif retained.get("action") and said is None:      # the manager's verdict: his words change the act (`changes`)
        e["result"] = {"ok": False, "changes": True} if changes else {"ok": False, "undecided": True}   # nothing runs; the worker that drives it redoes it with them
    elif retained.get("action"):
        waits.mark(uid, e, waits.APPROVED)             # V2-950 E1: on the row BEFORE its act runs
        e["result"] = await _run_retained(e, _record_for(e))
        e["state"] = "answered"
        if _asked_again(e["result"]):
            return True                                # the same row waits on its new question (P5): nothing resumes
    filed = _keep(uid, e)
    if uid and retained.get("action") and e.get("declined") and not filed:
        return False  # the veto stands, but no worker may run on a partial answer
    if corr_id in _m._ACTS:
        _m._ACTS[corr_id] = e
    if uid:                                    # `ledger.resumed` owns the row's end of the wait (V2-851 F1a)
        from nucleo.circuit import ledger
        ledger.resumed(uid, followed=bool(e.get("followed")))
    _m._clear_waiting(str(e.get("task_id") or ""), corr_id)
    if uid and e.get("followed") and not e.get("refused_goal"):   # the worker resumes when its receipts are in
        from nucleo.request import errand_end
        errand_end.resumes_on_receipt(uid)
    if uid and e.get("refused_later"):
        from nucleo.circuit import later_rows
        later_rows.stop(uid, why="said_no")
    elif uid and e.get("refused_goal"):
        from nucleo import circuit
        circuit.settle(row=uid, state="cancelled", by="him", why="said_no")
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
    return await _m.answer(a["ask_id"], text, choice=choice, addressed=True)


@_consequence.door("worker.answer", neutral=False)
def answer_soon(ask_id: str, text: str, choice: int | None = None, *, wait: float = 0.0, changes: bool = False) -> bool:
    """Queue an addressed reply on the sessions loop after reading the row as the answer door will (`refusal`): words it would refuse are never reported bound, a spent question is said so (V2-877)."""
    why = refusal(ask_id, text, choice, changes, addressed=True)
    if why:
        _refused(ask_id, why)
        return False
    try:
        import asyncio

        from nucleo import dispatch
        loop = getattr(dispatch, "_LOOP", None)
        if loop is not None:                   # `wait`: the turn that answers waits for what ran (P4), from its thread
            fut = asyncio.run_coroutine_threadsafe(_m.answer(ask_id, text, choice=choice, changes=changes, addressed=True), loop)
            late = bool(wait) and not concurrent.futures.wait([fut], wait).done
            return True if not wait or late else bool(fut.result())   # past `wait` it still runs: under way, never lost
        asyncio.ensure_future(_m.answer(ask_id, text, choice=choice, changes=changes, addressed=True))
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
        coro = notices.notify("zaelar", line, key=f"answer_refused:{ask_id}", kind="info", push_=False,
                              ephemeral=True)   # about the answer he is giving now: worth nothing later, never owed
        loop = getattr(dispatch, "_LOOP", None)
        if loop is not None:
            asyncio.run_coroutine_threadsafe(coro, loop)
        else:
            asyncio.ensure_future(coro)
    except Exception as e:  # noqa: BLE001
        _note(e)


from nucleo.cli import worker_api as _m  # noqa: E402 — last, so importing this module first still resolves
from nucleo.cli.worker_api_retained import _asked_again, _run_retained, confirm_retained  # noqa: E402,F401
