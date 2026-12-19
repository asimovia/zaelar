"""THE answer door: one claim per durable question, and only one of its declared answers can run a retained act. A reading of his words is never a grant for what the question holds."""
from __future__ import annotations

import concurrent.futures
import time

from nucleo import consequence as _consequence
from nucleo.circuit import waits
from nucleo.cli.worker_api_asks import _answered, _artefact, _keep, _note, _record_for, open_ask, open_asks  # noqa: F401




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
UNRECORDED = "unrecorded"   # the store could not take the answer: not answered, not lost — nothing ran


def _entry(corr_id: str) -> dict | None:
    """The index locates a row. Its durable question alone supplies the act and state."""
    uid = str((_m._ACTS.get(corr_id) or {}).get("uid") or "")
    e = _artefact(uid) if uid else {}
    if e.get("ask_id") != corr_id:
        uid = next((a["task_id"] for a in open_asks() if a["ask_id"] == corr_id), "")
        e = _artefact(uid) if uid else {}
    return {**e, "uid": uid} if e.get("ask_id") == corr_id else None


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


async def answer(corr_id: str, text: str, *, resume: bool = True, choice: int | None = None, changes: bool = False,
                 addressed: bool = False, by: str = "words") -> bool:
    """THE answer door; his yes or no to a CONSENT question leaves its record line (`circuit/ask_trace.answered`). ONE
    answer per question, durable on its row (`answer_claim`): a second answer — the other channel, thread or process —
    reads «already answered» with its holder and never runs the act a second time. `by`: the channel that answers."""
    from nucleo.circuit import answer_claim, ask_trace
    uid = str((_entry(corr_id) or {}).get("uid") or "")
    won, holder = answer_claim.claim(uid, corr_id, channel=by)
    if won is None:                            # the store failed, it waits no more, or no row holds it: nothing taken
        _refused(corr_id, UNRECORDED, say=False)
        return False
    if not won:                                # «already answered» only once that generation's act is reserved or spent
        _refused(corr_id, ANSWERED, holder=holder.get("by"), say=holder.get("state") != answer_claim.ACCEPTED)
        return False
    mine, took = answer_claim.holder(holder), None
    try:
        took = await ask_trace.answered(_answer, _entry(corr_id), decision, corr_id, text,
                                        resume=resume, choice=choice, changes=changes, addressed=addressed, by=mine)
        return took
    finally:
        answer_claim.settle(uid, corr_id, mine, took)


async def _answer(corr_id: str, text: str, *, by: str = "", resume: bool = True, choice: int | None = None, changes: bool = False, addressed: bool = False) -> bool:
    """Resolve question `corr_id` with his `text`: recorded on the artefact, a retained act runs only on his yes, the row stops
    waiting and its session resumes with it; an INLINE row re-runs its act with the answer bound. True if it was open."""
    if not by:
        return await answer(corr_id, text, resume=resume, choice=choice, changes=changes, addressed=addressed)
    e = _entry(corr_id)
    if e is None or (why := refusal(corr_id, text, choice, changes, addressed)):
        return bool(e and _refused(corr_id, why, say=False))   # never a silent drop: its event (the bind door says it)
    uid = str(e.get("uid") or "")
    from nucleo.circuit import answer_claim as claim
    if claim.holder(e.get("claim") or {}) != by:
        return False
    e["answer"] = text or ""
    e["state"] = "answered"
    e["answered_at"] = time.time()
    e["changes"] = bool(changes)               # what the manager's verdict took them as: kept on the row's record
    retained = e.get("retained") or {}
    said = decision(str(e.get("question") or ""), text, choice, e.get("options"), corr_id) if (
        retained.get("action") or e.get("decides") or e.get("inline")) else None
    e["decision"] = said
    if e.get("inline"):
        if (moved := _moved(uid, corr_id, e, by=by)):   # refused: nothing consumed; moved: asked again, nothing runs
            return not moved.get("stale") and _answered(corr_id, {**e, "result": moved})
        if not _approve(uid, e, by):
            claim.release(uid, corr_id, by=by, ran_nothing=True)
            return False
        try:
            from nucleo.request import inline_ask
            e = claim.Reserved(e, by)
            e["result"] = await inline_ask.rerun(uid, e, text, choice)
        except Exception as ex:  # noqa: BLE001 — reserved and cut: its claim says unknown, never answered
            _note(ex)
            return None
        if isinstance(e.get("result"), dict) and e["result"].get("unclear"):
            e.update(state="pending", answer="", answered_at=None)   # not a decision: the question stays open
            if _keep(uid, e, by=by):
                claim.release(uid, corr_id, by=by, ran_nothing=True)
            return False
        e["state"] = "answered"
        if not _receipt(uid, e, by):
            claim.unknown(uid, corr_id, by=by)
            return False
        _answered(corr_id, e)
        if (owed := waits.ended(str(e.get("ask_id") or corr_id))):
            await owed()                         # said «under way»: its receipt, once, in the owed ledger (P4)
        return True
    e["declined"] = bool(e.get("declined") or (e.get("decides") and said == "no"))   # a requirement he said no to
    if retained.get("action") and said == "no":
        e["declined"] = True
        from nucleo.request import send_receipt
        if send_receipt.is_send(retained):      # a send he refused is over: the row ends, no session is resumed for it
            e["followed"] = e["refused_send"] = True
    elif retained.get("action") and said is None:      # the manager's verdict: his words change the act (`changes`)
        e["result"] = {"ok": False, "changes": True} if changes else {"ok": False, "undecided": True}   # nothing runs; the worker that drives it redoes it with them
    elif retained.get("action") and (moved := _moved(uid, corr_id, e, by=by)):
        if moved.get("stale"):                         # refused: nothing consumed, nothing resumed
            return False
        e["result"] = moved                            # the act moved under his yes: nothing runs
        if _asked_again(moved):
            return _answered(corr_id, e)
    elif retained.get("action"):
        if not _approve(uid, e, by):
            claim.release(uid, corr_id, by=by, ran_nothing=True)
            return False
        e["result"] = await _run_retained(e, _record_for(e))
        e["state"] = "answered"
        if _asked_again(e["result"]):
            return _answered(corr_id, e)               # the same row waits on its new question (P5): nothing resumes
    if not _receipt(uid, e, by):
        claim.unknown(uid, corr_id, by=by)
        return False
    if (_artefact(uid) or {}).get("gen") != e["gen"]:
        return True
    _answered(corr_id, e)
    if uid:                                    # `ledger.resumed` owns the row's end of the wait (V2-851 F1a)
        from nucleo.circuit import ledger
        if ledger.resumed(uid, followed=bool(e.get("followed")), receipt=e) is False:
            return True
    if e.get("decides") == "mesh_handoff" and said:
        from nucleo import mesh_handoff
        mesh_handoff.decided(uid, corr_id, said)
    if e.get("declined") and retained.get("action"):
        _declined(uid, retained)               # his no ends the act's goal: never a shortfall the circuit retries
        from nucleo.circuit import later_rows  # a timed row has no worker to end it: his no is its end (any other: no-op)
        later_rows.stop(uid, why="said_no")
    elif not retained.get("action") and choice is not None and 0 <= choice < len(e.get("options") or []):
        from nucleo.request import send_contact    # his pick among the people a deduction offered (INI-084 A3)
        send_contact.chose(uid, str(e["options"][choice]))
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
    return await _m.answer(a["ask_id"], text, choice=choice, addressed=True, by="screen")


@_consequence.door("worker.answer", neutral=False)
def answer_soon(ask_id: str, text: str, choice: int | None = None, *, wait: float = 0.0, changes: bool = False) -> bool:
    """Queue an addressed reply on the sessions loop after reading the row as the answer door will (`refusal`): words it would refuse are never reported bound, a spent question is said so (V2-877).
    True says the answer was ACCEPTED, never that its act ran: how far it went — accepted, started, done — is its
    claim's own receipt (`answer_claim.stage`), and only `done` may be said as done."""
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


def _refused(ask_id: str, why: str, *, say: bool = True, holder: dict | None = None) -> None:
    """An answer the answer door would not take: recorded, and — when its question was already answered — said to him
    once through the out-of-turn mouth, in his language (`answer_already_given`). A closed question says nothing: his
    words were not an answer to anything open. Never raises."""
    try:
        from voice.observer import emit
        emit("task", "🚫 answer not taken — its question is " + why, text=str(ask_id), role="system",
             extra={"cat": "worker_api", "ask_id": str(ask_id), "why": why, **({"holder": holder} if holder else {})})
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
from nucleo.cli.worker_api_retained import _approve, _asked_again, _moved, _receipt, _run_retained, confirm_retained  # noqa: E402,F401
