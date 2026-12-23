"""THE answer door: one claim per durable question, and only one of its declared answers can run a retained act. A reading of his words is never a grant for what the question holds."""
from __future__ import annotations

import concurrent.futures
import time

from nucleo import consequence as _consequence
from nucleo.circuit import waits
from nucleo.cli.worker_api_asks import _answered, _artefact, _keep, _note, _record_for, open_ask, open_asks  # noqa: F401


def decision(question: str, text: str, choice: int | None = None, options=None, ask_id: str = "", gen=None) -> str | None:
    """Only a named pick or the last heard question’s declared answer decides."""
    if choice is not None:
        return {0: "yes", 1: "no"}.get(int(choice))
    from nucleo.circuit import asked_last
    from nucleo.request import consent_ask as _ca
    return _ca.declared_answer(text, options) if not ask_id or asked_last.last(ask_id, gen=gen) else None


def says_yes(question: str, text: str, options=None) -> bool:
    return decision(question, text, options=options) == "yes"


_says_yes = says_yes


#: Why an answer to a question is NOT taken (V2-877 #2) — the one reading the bind door and the answer door share, so
#: the turn never says «passed on» for an answer the answer door refuses.
CLOSED, ANSWERED, EXPIRED, UNDECIDED = "closed", "answered", "expired", "undecided"
UNRECORDED = "unrecorded"   # the store could not take the answer: not answered, not lost — nothing ran


def _entry(corr_id: str) -> dict | None:
    """The index locates a row. Its durable question alone supplies the act and state."""
    uid = str((_m._ACTS.get(corr_id) or {}).get("uid") or "")
    e = _artefact(uid) if uid else {}
    if e.get("ask_id") != corr_id:
        uid = next((a["task_id"] for a in open_asks(ask_id=corr_id) if a["ask_id"] == corr_id), "")
        e = _artefact(uid) if uid else {}
    return {**e, "uid": uid} if e.get("ask_id") == corr_id else None


def refusal(corr_id: str, text: str | None = None, choice: int | None = None, changes: bool = False, addressed: bool = False) -> str:
    """Why the answer door would NOT take these words, "" when it would: a stale or spent question and an unaddressed consent probe are refused, so a late or overheard yes authorizes nothing."""
    return _refusal(_entry(corr_id), corr_id, text, choice, changes, addressed)


def _refusal(e, corr_id, text, choice, changes, addressed, reading=None):
    if e is None:
        return CLOSED
    if e.get("state") not in (None, "pending"):
        return ANSWERED
    try:
        from nucleo.circuit import asker, ledger
        from nucleo.request import consent_ask as _consent
        row = ledger.store().task_get(str(e.get("uid") or "")) or {}
        now = time.time()
        if row.get("waiting_for") == ledger.USER_ANSWER and now >= (waits.answer_until(row, e, now) or float("inf")):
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
        if text is not None and holds:
            said = reading[1] if reading else decision(str(e.get("question") or ""), text, choice, e.get("options"), corr_id, gen=e.get("gen"))
            if said is None:
                return UNDECIDED
    except Exception as ex:  # noqa: BLE001
        _note(ex)
        return CLOSED
    return ""


async def answer(corr_id: str, text: str, *, resume: bool = True, choice: int | None = None, changes: bool = False,
                 addressed: bool = False, by: str = "words", observed=None, heard: bool | None = None) -> bool:
    """One durable answer per question. Another channel sees the holder and cannot repeat its act."""
    from nucleo.circuit import answer_claim
    uid = str((_entry(corr_id) or {}).get("uid") or "")
    if observed and uid != observed[0]:
        return False
    won, holder = answer_claim.claim(uid, corr_id, channel=by, **({"observed": observed[1]} if observed else {}))
    if won is None:                            # the store failed, it waits no more, or no row holds it: nothing taken
        _refused(corr_id, UNRECORDED, say=False)
        return False
    if not won:                                # «already answered» only once that generation's act is reserved or spent
        _refused(corr_id, ANSWERED, holder=holder.get("by"), say=holder.get("state") != answer_claim.ACCEPTED)
        return False
    return await claimed(uid, corr_id, text, answer_claim.holder(holder), resume=resume, choice=choice, changes=changes, addressed=addressed, heard=heard)


async def claimed(uid, corr_id, text, mine, **options):
    from nucleo.circuit import answer_claim, ask_trace
    took = None
    try:
        took = await ask_trace.answered(_answer, _entry(corr_id), decision, corr_id, text, by=mine, **options)
        return took
    finally:
        answer_claim.settle(uid, corr_id, mine, took)


async def _answer(corr_id: str, text: str, *, by: str = "", reading: tuple | None = None, resume: bool = True, choice: int | None = None, changes: bool = False, addressed: bool = False, heard: bool | None = None) -> bool:
    """Only the holder may resume the row or run its inline act with the bound answer."""
    if not by:
        return await answer(corr_id, text, resume=resume, choice=choice, changes=changes, addressed=addressed)
    e = _entry(corr_id)
    if reading and (not e or e.get("gen") != reading[0]):
        return False
    if e is None or (why := _refusal(e, corr_id, text or "", choice, changes, addressed, reading)):
        return bool(e and _refused(corr_id, why, say=False))   # never a silent drop: its event (the bind door says it)
    uid = str(e.get("uid") or "")
    from nucleo.circuit import answer_claim as claim
    if claim.holder(e.get("claim") or {}) != by:
        return False
    e.update(answer=text or "", aside="", state="answered", answered_at=time.time())   # an old side message goes
    e["changes"] = bool(changes)               # what the manager's verdict took them as: kept on the row's record
    retained = e.get("retained") or {}
    said = reading[1] if reading else decision(str(e.get("question") or ""), text, choice, e.get("options"), corr_id, gen=e.get("gen")) if (
        retained.get("action") or e.get("decides") or e.get("inline")) else None
    if e.get("inline"):
        return await _inline(uid, claim.Reserved(e, by), text, choice, said)
    e["decision"] = said
    if uid and retained.get("action") and said != "no":
        from nucleo.circuit import declined
        if declined(uid).get("ask_id") == corr_id:
            return False  # a partially filed refusal can only be completed with the same decision
    e["declined"] = bool(e.get("declined") or (e.get("decides") and said == "no"))   # a requirement he said no to
    if retained.get("action") and said == "no":
        e["declined"] = True
        if not _declined(uid, retained, source=e):
            return False  # keep the wait: never resume or settle on an older decision
        _refused_goal(uid, retained, e)
    elif retained.get("action") and said is None:      # his words, not a decision: the worker reads them
        e["result"] = {"ok": False, "changes": True} if changes else {"ok": False, "undecided": True}   # nothing runs: the worker decides
        e["heard"] = bool(heard) or __import__("nucleo.circuit.asked_last", fromlist=["x"]).last(corr_id, any_line=True, gen=e.get("gen"))   # (C13c): read where his words entered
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
        e = claim.Reserved(e, by)
        e["result"] = await _run_retained(e, _record_for(e))
        e["state"] = "answered"
        if _asked_again(e["result"]):
            return _answered(corr_id, e)               # the same row waits on its new question (P5): nothing resumes
    known = _receipt(uid, e, by)
    # A committed UNKNOWN consumes the answer. Resume for verification only on that exact revision.
    if not known and (e.get("claim") or {}).get("state") != claim.UNKNOWN:
        completed = e if retained.get("action") else None
        if not claim.unknown(uid, corr_id, by=by, answered=completed) or not completed:
            return False
        saved = _artefact(uid)
        if saved.get("gen") != e["gen"] or claim.holder(saved.get("claim") or {}) != by:
            return False
        e = saved
    if (_artefact(uid) or {}).get("gen") != e["gen"]:
        return known
    _answered(corr_id, e)
    from nucleo.circuit import ledger
    if uid and ledger.resumed(uid, followed=bool(e.get("followed")), receipt=e) is False:
        return known
    if known and e.get("decides") == "mesh_handoff" and said:
        from nucleo import mesh_handoff
        mesh_handoff.decided(uid, corr_id, said)
    if known and not retained.get("action") and choice is not None and 0 <= choice < len(e.get("options") or []):
        from nucleo.request import send_contact    # his pick among the people a deduction offered (INI-084 A3)
        send_contact.chose(uid, str(e["options"][choice]))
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
    return known


async def _inline(uid: str, e: dict, text: str, choice: int | None, said: str | None):
    """The holder reserves, dispatches and records the result for both inline entry points."""
    from nucleo.circuit import answer_claim as claim
    corr_id, by = e["ask_id"], e.by
    if (moved := _moved(uid, corr_id, e, by=by)):   # refused: nothing consumed; moved: asked again, nothing runs
        return not moved.get("stale") and _answered(corr_id, {**e, "result": moved})
    if not _approve(uid, e, by):
        claim.release(uid, corr_id, by=by, ran_nothing=True)
        return False
    try:
        from nucleo.request import inline_ask
        e["decision"] = said
        e["result"] = await inline_ask.rerun(uid, e, text, choice)
    except Exception as ex:  # noqa: BLE001 — a reserved call can have crossed the boundary
        _note(ex)
        recorded = False
    else:
        if isinstance(e.get("result"), dict) and e["result"].get("unclear"):
            e.update(state="pending", answer="", decision=None, answered_at=None)   # not a decision: the question stays open
            if _keep(uid, e, by=by):
                claim.release(uid, corr_id, by=by, ran_nothing=True)
            return False
        e["state"] = "answered"
        recorded = _receipt(uid, e, by)
    if not recorded:
        claim.unknown(uid, corr_id, by=by)
    owed = waits.ended((corr_id, e["gen"]))
    if _artefact(uid).get("gen") == e["gen"]:
        if recorded:
            _answered(corr_id, e)
        if owed:
            await owed(unknown=not recorded)
    return recorded


async def answer_task(uid: str, ask_id: str, text: str) -> bool:
    """Reject stale screen answers (409). A declared option selects its index without interpreting the text."""
    from nucleo.cli.worker_api_asks import screen_pick
    if not (pick := screen_pick(uid, ask_id, text)):
        return False
    entry, choice = pick
    return await _m.answer(ask_id, text, choice=choice, addressed=True, by="screen", observed=(uid, entry))


@_consequence.door("worker.answer", neutral=False)
def answer_soon(ask_id: str, text: str, choice: int | None = None, *, wait: float = 0.0, changes: bool = False, observed=None, heard=None) -> bool:
    """Queue an addressed answer. Acceptance alone never proves that its act ran."""
    why = refusal(ask_id, text, choice, changes, addressed=True)
    if why:
        _refused(ask_id, why)
        return False
    try:
        import asyncio

        from nucleo import dispatch
        loop = getattr(dispatch, "_LOOP", None)
        reply = _m.answer(ask_id, text, choice=choice, changes=changes, addressed=True, **({"heard": True} if heard else {}), **({"observed": observed} if observed else {}))
        if loop is not None:                   # `wait`: the turn that answers waits for what ran (P4), from its thread
            fut = asyncio.run_coroutine_threadsafe(reply, loop)
            late = bool(wait) and not concurrent.futures.wait([fut], wait).done
            return True if not wait or late else bool(fut.result())   # past `wait` it still runs: under way, never lost
        asyncio.ensure_future(reply)
        return True
    except Exception as e:  # noqa: BLE001
        _note(e)
        return False


def _refused(ask_id: str, why: str, *, say: bool = True, holder: dict | None = None) -> None:
    """Trace every refusal. Only repeat answers warrant a spoken notice."""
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
from nucleo.cli.worker_api_retained import _approve, _asked_again, _declined, _moved, _receipt, _refused_goal, _run_retained, confirm_retained  # noqa: E402,F401
