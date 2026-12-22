"""Per-task authenticated worker bridge. Apply policy before acting, return pending injections on success."""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from nucleo.runtime_ids import next_seq as _next_seq
from nucleo.workers import exit_claim

router = APIRouter()


# ── per-action policy (§v3·J): pure logic in worker_policy.py, re-exported (`worker_api.classify_act(...)`) ─────
from nucleo.cli.worker_policy import (  # noqa: F401,E402 — re-export
    ALLOW, CONFIRM, DENY, _PRESTABLE_TOOLS, _KNOWN_ACTS, deny_reason, classify_act,
    _confirm_question,
)


# ── in-flight request registry (corr_id → state) ────────────────────────────────────────────────────────────
_ACTS: dict[str, dict] = {}
_ANSWERED_TTL_S = 600.0

#: How many reminders ONE task may schedule — the capability's filter: a looping worker cannot fill the agenda.
_SCHEDULE_CAP = 3

#: The forms the parser REALLY accepts, said once for all three errors (examples that don't parse send it to retry).
_CUANDO_VALE = ('Vale «mañana a las 9», «el miércoles a las 18:00», un día del mes («el 3 a las 10»), '
                '«every 30m» para algo que se repite, o un cron de 5 campos «0 9 * * 3».')


#: What `read_widget` adds to «no such card» (V2-883): measured, a worker holding an order over a periodic job asked
#: `read_widget` four times for it and was refused with nothing to offer — the jobs have their own reader and door.
_NOT_A_CARD = ("His reminders and periodic jobs are not widgets: `act schedules` lists them ({id, label}) and "
               "`act unschedule @cancel.json` with {\"job\": \"<id>\"} in the file cancels one.")


def _new_corr(task_id: str, action: str) -> str:
    """UNPREDICTABLE corr_id: a screen answer carries no token, so the corr IS the capability (§v2·D)."""
    return f"{task_id}:{action}:{_next_seq('worker_api.corr')}:{secrets.token_urlsafe(8)}"


def _piggyback(task_id: str) -> list[str]:
    """Pending FlashBrain injections for this worker (§v3·H) — served in ANY bridge response."""
    try:
        from nucleo import dispatch
        return dispatch.take_pending_injects(task_id)
    except Exception:
        return []


def _verify(task_id: str, token: str):
    """Return the SessionRecord if the token matches; None otherwise (per-task auth, §v2·D)."""
    try:
        from nucleo import dispatch
        rec = dispatch.get_record(task_id)
        if rec is None:
            return None
        # constant-time: the per-task token is the bridge's only credential, and `!=` leaks its prefix by timing
        if not secrets.compare_digest(dispatch.rec_token(rec).encode(), str(token or "").encode()):
            return None
        return rec
    except Exception:
        return None


# ── endpoints ────────────────────────────────────────────────────────────────────────────────────────────
@router.post("/api/worker/act")
async def worker_act(task_id: str = Body(..., embed=True), token: str = Body("", embed=True),
                     action: str = Body(..., embed=True), payload: dict = Body(default={}, embed=True),
                     request: Request = None):
    """The worker requests an action. Verify token → policy → execute (immediate ALLOW), park (ask/CONFIRM), or
    deny. Always carries the injection piggyback."""
    rec = _verify(task_id, token)
    if rec is None:
        return JSONResponse({"ok": False, "error": "task/token no válido", "injections": []}, status_code=403)

    from nucleo.queue import handoff
    from nucleo.workers import task_files
    if not handoff.enter(rec):
        return JSONResponse({"ok": False, "error": "worker yielding", "injections": []}, status_code=409)
    sending = False
    try:
        res = await _one_act(rec, action, payload)
        while await exit_claim.routed_after(res):      # held by his words not routed yet: their decision, then again
            res = await _one_act(rec, action, payload)
        await task_files.write(rec, action, payload, res)
        # A retiring process cannot consume another instruction. The row carries it to its successor.
        deliver = (res.get("ok") is not False and not res.get("denied") and not getattr(rec, "parking_question", "")
                   and _verify(task_id, token) is rec)
        res["injections"] = _piggyback(task_id) if deliver else []
        if request is None:
            return JSONResponse(res)
        reply = _BridgeReply(res)
        reply.carrier = rec
        sending = True
        return reply
    finally:
        if not sending:
            handoff.leave(rec)


async def _one_act(rec, action: str, payload: dict) -> dict:
    """Policy → exit gate → ask, refuse or execute: the outcome of ONE act, before the door records it."""
    from nucleo.circuit import later               # a time written in the card's payload is the call's (V2-953 #6)
    original = exit_claim.requested(action, payload or {})
    payload, _bad_time = later.lift(action, payload)
    if _bad_time:
        return _bad_time
    pol = classify_act(action, payload, rec)
    if pol == DENY:
        return {"ok": False, "denied": True, "error": deny_reason(action, payload)}

    if action == "reviewed":
        if "remote_id" in payload:
            from nucleo.cli.worker_api_resume import review_remote
            return review_remote(rec.uid, payload)
        from nucleo.workers import task_record
        return task_record.review(rec, payload or {})
    if action == "state":           # the brief's state block, fresh, and his screens as the manager reads them
        from nucleo.cli.worker_api_resume import worker_state
        return worker_state(rec)
    from nucleo.workers import missing_datum
    if (_held := missing_datum.held(rec, action)):
        return {"ok": False, "denied": True, "error": _held}
    if action == "card":            # a widget's declared actions and fields, without its data
        from nucleo.workers import widget_card
        return widget_card.card(str((payload or {}).get("id") or (payload or {}).get("widget_id") or ""))
    if action == "find_contact":    # V2-931: a send's first step — whom his word names, with their channels
        from nucleo.request import send_contact, send_errand
        got = send_errand.find_contact(str((payload or {}).get("name") or (payload or {}).get("query") or ""))
        send_contact.keep(rec, got)                # how each person was resolved, on the task: the exit door reads it
        return got
    if action == "confirm_send":    # V2-931: the worker read his answer as a yes to ITS retained send
        from nucleo.cli import worker_api_answer as _ans
        return await _ans.confirm_retained(rec)
    if action == "mesh_thread":
        from nucleo import mesh_jobs
        return mesh_jobs.bind(rec, str(payload.get("thread") or ""))
    if action == "ask_user":
        if "remote" in (payload or {}):
            return {"ok": False, "error": "Use hbmesh answer for network questions."}
        q = (payload or {}).get("question") or (payload or {}).get("text") or ""
        if not str(q).strip():
            return {"ok": False, "error": "an empty question asks nothing: write the question"}   # no ask, no park
        opts = (payload or {}).get("options")
        act_for = None
        if (kind := str((payload or {}).get("for") or "").strip()):   # the act this question asks him for
            from widgets.navegador import click_gate
            act_for, why = click_gate.asked_for(rec, kind)
            if act_for is None:
                return {"ok": False, "error": why}
            from nucleo.request import consent_ask
            opts = consent_ask.yes_no()                    # a question for an act: its two answers declared
        if (decides := str((payload or {}).get("decides") or "").strip()):   # a requirement his yes or no decides
            opts = __import__("nucleo.request.consent_ask", fromlist=["x"]).yes_no()
        corr = _register_ask(rec, str(q), options=opts if isinstance(opts, list) else None, act_for=act_for,
                             decides=decides)
        if not corr:
            return {"ok": False, "error": "Repeated question. Use the recorded answers or report what remains unresolved."}
        missing_datum.clear(rec)                   # asked HIM, and the ask is on the row: the hold is answered
        return {"ok": True, "status": "pending", "corr_id": corr}

    _released, _q_exit, _why = False, "", ""
    # An act that LEAVES crosses THE exit door (V2-851 F2, V2-857 phase 5: `exit_gate.leave`, the acts that leave
    # declared there) EVERY time — before any question, so checkpoint 1, the act's own refusal and his recipient hold
    # whichever question follows (V2-852); the retained act his yes runs crosses it again (`worker_api_answer.answer`).
    from nucleo.workers import exit_gate
    expected = exit_claim.version(getattr(rec, "uid", ""))
    from nucleo.request import send_receipt
    if (_ex := exit_gate.leave(rec, action, payload or {})) is not None:
        if _ex.refused:
            return {"ok": False, "error": _ex.refused, **_ex.asks}
        payload, _q_exit, _released, _why = _ex.payload, _ex.question, _ex.released, _ex.why
        if _released and pol == CONFIRM:
            pol = ALLOW                                 # his order over the row he saw is the yes (CRIT-C9)
    if pol == CONFIRM or _q_exit:             # ONE question: the exit door's, else the act's declared confirmation
        held, claim = {"requested": original}, None
        if _ex is not None:
            claim, denied = exit_claim.reserve(rec, action, payload, expected, stage="question", original=original,
                                                review=getattr(_ex, "review", None))
            if denied:
                return denied
            if claim and claim.effective:
                held["effective"] = claim.effective
        if _q_exit and _why != exit_gate.BEHALF:  # worded for his ear, never a fixed sentence (V2-933)
            from nucleo import wording
            _fact = wording.ready(send_receipt.family_of({"action": action, "payload": payload}))
            _plain = _q_exit
            _q_exit = await wording.word_soon(_fact.format(plain=_q_exit), examples=(_q_exit,), fallback=_q_exit)
            _q_exit = _plain if not wording.keeps_quoted(_plain, _q_exit) else _q_exit   # a message's text is read as is
            if claim and (denied := claim.check("question")):
                return denied
        # §v3·K: an irreversible act becomes an auto-generated ask_user with the RETAINED action.
        _card = None if _q_exit else exit_gate.card_ask(action, payload)   # the turn's own gate verdict (H5c)
        if _card and _card.get("refused"):     # no such row, nothing matches, or «which?»: nothing is asked
            return {"ok": False, "error": _card["refused"], **_card["asks"]}
        q = _q_exit or (_card or {}).get("question") or _confirm_question(action, payload, rec)
        from nucleo.request import consent_ask       # the one consent entry: its two answers DECLARED (C13, V2-950 P1)
        _row, corr = consent_ask.ask_consent("", action, payload, q, rec=rec, retained=held)
        return {"ok": True, "status": "pending", "corr_id": corr}

    from nucleo import network_rows_gate as _net     # a network agent's rows never open a sheet for a report
    if (_skip := _net.refused(rec, action, payload)):
        return {"ok": True, "skipped": _skip}
    from nucleo import circuit as _deliv    # an errand opens only its deliverable (V2-822)
    if (_why := _deliv.refused(rec, action, payload)):
        return {"ok": False, "error": _why}
    guarded = _ex is not None or action == "schedule" or (action != "widget_data" and (payload or {}).get(later.RUN_AT))
    _parked, payload, claim = _prepare(rec, action, payload or {}, expected if guarded else None,
                                       "released" if _released else "pass", original, getattr(_ex, "review", None))
    if _parked is not None:
        return _parked
    from nucleo.workers import taint as _taint      # a stranger's text this act renders marks THIS session (§4a)
    with _taint.during(rec, source=str((payload or {}).get("tool") or action)):
        res = await send_receipt.run_followed(     # followed to its receipt like a yes (V2-965: an errand ends with it)
            rec, action, payload or {}, lambda: _dispatch(action, payload or {}, rec, claim), released=bool(_released))
    return missing_datum.after(rec, action, payload or {}, res)


def _prepare(rec, action, payload, expected, verdict, original="", review=None):
    from nucleo.circuit import later
    claim, denied = exit_claim.reserve(rec, action, payload, expected, original=original, review=review) if expected is not None else (None, None)
    if denied:
        return denied, payload, None
    if not payload.get(later.RUN_AT):
        return None, payload, claim
    if claim and (denied := claim.check("start")):
        return denied, payload, None
    try:
        result, payload = later.parks(rec, action, payload, verdict=verdict, origin=claim.origin() if claim else None)
    except BaseException:
        if claim:
            claim.finish(None)
        raise
    if claim and result is None:  # the time became now; no clock was written
        claim.finish({"outcome": "not_run"})
        # The provider sees no clock. Its reservation still checks the exact time and late policy he approved.
        timed = {**payload, **{k: claim.payload[k] for k in (later.RUN_AT, later.IF_LATE) if k in claim.payload}}
        immediate, denied = exit_claim.reserve(rec, action, timed, expected, original=claim.original,
                                               review={**claim.review, "held_effective": claim.effective}, immediate=True)
        return denied, payload, immediate
    if claim:
        claim.finish(result)
    return result, payload, None


async def _dispatch(action, payload, rec, claim):
    if claim and (denied := claim.check("start")):
        return denied
    result = None
    try:
        result = await _exec_allow(action, payload, rec)
        return result
    finally:
        if claim:
            claim.finish(result)


@router.post("/api/worker/say")
async def worker_say(task_id: str = Body(..., embed=True), token: str = Body("", embed=True),
                     text: str = Body("", embed=True)):
    """The worker SAYS something to the user (EXPLICIT say, §v2·E·Q3) — recounted by voice+UI with attribution. Piggyback."""
    rec = _verify(task_id, token)
    if getattr(rec, "parking_question", ""):
        return JSONResponse({"ok": False, "error": "worker yielding", "injections": []}, status_code=409)
    inj = _piggyback(task_id) if rec is not None else []
    if rec is None:
        return JSONResponse({"ok": False, "error": "task/token no válido", "injections": inj}, status_code=403)
    msg = (text or "").strip()
    if msg:
        try:
            import bus
            bus.emit_sync("worker.say", {"id": task_id, "text": msg[:400]})
        except Exception:
            pass
        try:
            from nucleo.pulse import notices
            # an INTERIM word, by the out-of-turn mouth with its task (V2-851 §2c): said if there is a quiet moment,
            # otherwise it stays on screen and never rides his next answer (questions go through `ask`)
            # keyed by the ROW, never the boot-local worker number (V2-852 I1)
            await notices.notify("zaelar", msg, task_id=str(getattr(rec, "uid", "") or task_id), carry=False)
        except Exception:
            pass
    return JSONResponse({"ok": True, "injections": inj})


from nucleo.cli.worker_api_exec import (  # noqa: E402,F401 — moved by concern (refactor2710-10b)
    _own_sheet, _decide_deadline, _exec_allow,
)
from nucleo.cli.worker_api_asks import (  # noqa: E402,F401 — moved by concern (refactor2710-10b)
    _BridgeReply, purge_task, _prune, _register_ask, has_pending_ask, pending_asks, open_asks, emit_ask,
    _clear_waiting, ask_said,
)
from nucleo.cli.worker_api_answer import (  # noqa: E402,F401 — V2-851: the answer, moved by concern
    answer, answer_task, answer_soon, _says_yes,
)
