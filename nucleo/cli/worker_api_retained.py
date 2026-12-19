"""nucleo/cli/worker_api_retained.py — his yes runs the act a worker's question retained (V2-851 §3), moved by concern
out of `worker_api_answer` (which reads his answer). The act re-crosses the exit door, runs once, and its artefact lands
on the task; the count his yes authorised is counted again first (`consent_ask.recount`, V2-950 P5). Every name of the
registry is read as `_m.<name>`.
"""
from __future__ import annotations

import time

from nucleo.circuit import later, waits
from nucleo.cli.worker_api_asks import _artefact, _keep, _note, _record_for

_UNKNOWN = dict(ok=False, outcome="unknown", error="Outcome unknown. Verify the effect, do not send again.")


def _declined(uid: str, retained: dict, *, source: dict | None = None) -> bool:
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
        if not source and _artefact(uid).get("gen"):
            return False  # a generation requires its own reservation
        no = {
            "ask_id": (source or {}).get("ask_id"), "act": act_identity(wid, act, call) if wid else "",
            "action": str(act or inner.get("action") or retained.get("action")), "widget": wid,
            "send": send_receipt.family_of(retained) == "send", "writes": str(inner.get("writes") or ""), "at": time.time()}
        if no["send"]:
            no["matches_goal"] = spec_receipt.matches_goal(uid, wid, act, call)
        no.update(ask_trace.retained_decision({"declined": True, "retained": retained}))
        if source:
            from nucleo.circuit import answer_claim
            if not answer_claim.record_veto(uid, source, no):
                return False
        else:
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


def _refused_goal(uid: str, retained: dict, e: dict) -> None:
    """Only the timed act itself or a withdrawn goal ends its task on a refusal."""
    from nucleo.circuit import ledger, spec
    if later.is_timed(uid):
        art = ledger.store().artifact_get(uid, later.SLOT) or {}
        held = art.get("retained") or {}
        e["refused_later"] = (art.get("does") == "goal" and retained["action"] == later.GOAL_RUN) or (
            held.get("action") == retained["action"] and
            later._without_lane(held.get("payload")) == later._without_lane(retained.get("payload")))
    if e.get("refused_later") or spec.withdrawn(uid):
        e["followed"] = e["refused_goal"] = True


def _approve(uid: str, e: dict, by: str) -> bool:
    from nucleo.circuit import answer_claim as claim
    current = _artefact(uid)
    if (current.get("gen") != e["gen"] or claim.holder(current.get("claim") or {}) != by
            or current.get("rev") != e["rev"] + 1):
        return False
    e.update(state=waits.APPROVED, rev=current["rev"], claim=current["claim"])
    return _keep(uid, e, by=by)


def _receipt(uid: str, e: dict, by: str) -> bool:
    from nucleo.circuit import answer_claim as claim
    dispatched = not e.get("inline") and e.get("decision") == "yes" and (e.get("retained") or {}).get("action")
    result = receipt(e) if dispatched else e.get("result")
    uncertain = isinstance(result, dict) and result.get("outcome") == claim.UNKNOWN
    state = claim.UNKNOWN if uncertain else claim.DONE
    if not _keep(uid, e, by=by, finish=state):
        return claim._store().archive_receipt(uid, claim.GENS_SLOT, by, state,
                                              {"state": e["state"], "result": e.get("result")}) and not uncertain
    return not uncertain


def _asked_again(result) -> bool:
    return isinstance(result, dict) and result.get("outcome") == "asked_again" and bool(result.get("ask_id"))


def _moved(uid: str, ask_id: str, e: dict, *, by: str) -> dict | None:
    """Right before the act his answer holds runs: its reservation (`answer_claim.start`) — None, it runs — or why it
    may not: the question is no longer the row's (cancelled, superseded, expired) → stale; the act is not the one it
    asked → nothing runs and the same row asks again with the act as it is now (`consent_ask.ask_again`)."""
    from nucleo.circuit import answer_claim, asker
    if not uid:                                # a question on no row authorises nothing
        return {"ok": False, "stale": answer_claim.GONE}
    why = answer_claim.start(uid, ask_id, e.get("retained") or {}, by=by)
    if not why:
        return None
    if why == answer_claim.CHANGED:
        from nucleo.request import consent_ask
        art = asker.artefact(uid)
        if art.get("gen") != e.get("gen") or answer_claim.holder(art.get("claim") or {}) != by:
            return {"ok": False, "stale": answer_claim.GONE}
        now = e if not consent_ask.same_act(art.get("as_asked") or {}, e.get("retained") or {}) else art
        return consent_ask.ask_again(now, row=uid, rec=None if e.get("inline") else _record_for(e)) or \
            {"ok": False, "stale": answer_claim.CHANGED}
    return {"ok": False, "stale": why}


async def _run_retained(e: dict, rec) -> dict:
    """The held act, run with its PROVENANCE: a call his hand wrote on the screen (`approved: hand`, kept on the task
    by the screen's route only) keeps its screen keys at the model's door (`field_types.his_hand`). Read here, ONCE,
    for every caller: its time (`later_fire.fire`) or his yes at the answer door."""
    from contextlib import nullcontext
    from widgets import field_types
    uid = str(e.get("task_id") or e.get("uid") or getattr(rec, "uid", "") or "")
    hand = uid and (later._ts().artifact_get(uid, later.SLOT) or {}).get("approved") == "hand"
    with field_types.his_hand() if hand else nullcontext():
        return await _run_held(e, rec)


async def _run_held(e: dict, rec) -> dict:
    """His yes runs the act the question retained: it crosses the exit door again for the act's own refusal (the
    question it would ask is the one he answered), runs, and its artefact lands on the task. A send that was queued is
    FOLLOWED to the connector's receipt (`send_receipt.follow`): the engine says the one final line and ends the row."""
    retained = e.get("retained") or {}
    from nucleo.request import consent_ask       # the count his yes authorised, counted again before it runs (P5)
    if (moved := consent_ask.recount(e, rec=rec)):
        return moved
    from nucleo.workers import taint as _taint
    _taint.cleared(rec)        # his yes: what the session read before is behind his confirmation (§4a)
    from nucleo.request import send_contact      # his yes named them: `said` by him on the task (INI-084 E1)
    owner = {}
    if str(retained.get("action")) == "widget_data":
        if e.get("state") == waits.APPROVED and e.get("ask_id"):
            owner["answering"] = getattr(e, "by", "")
        send_contact.said(rec, retained.get("payload") or {})
    dispatched = False
    try:
        payload, refused = retained.get("payload") or {}, ""
        from nucleo.workers import exit_gate, exit_claim
        expected, _ex = exit_claim.version(getattr(rec, "uid", "")), None
        if e.get("ask_id"):
            expected = (expected[0], e.get("plan", 0))
        if rec is not None and (_ex := exit_gate.leave(rec, str(retained["action"]), payload, **owner)) is not None:
            payload = (_ex.on_yes or _ex.payload) if _ex.question else _ex.payload   # the question he answered: its yes
            refused = _ex.refused or later.changed(e, _ex, payload)
        dispatched = not refused  # parking can already have written the clock
        if not refused:
            review = getattr(_ex, "review", None)
            if retained.get("effective"):
                review = {**(review or {}), "held_effective": retained["effective"]}
            if owner.get("answering") and e.get("origin_ask"):
                review = {**(review or {}), "answered": e["origin_ask"]}
            _parked, payload, claim = _m._prepare(rec, str(retained["action"]), payload, expected if _ex else None,
                                                  "asked", e.get("requested", ""), review)
        if refused:
            result = {"ok": False, "error": refused, "outcome": "not_run"}
        elif _parked is not None:
            result = _parked
        else:
            dispatched = False
            from nucleo import on_his_behalf as _ob
            from nucleo.request import send_receipt
            wid, act, inner = _ob._resolve(payload or {}) if str(retained["action"]) == "widget_data" else ("", "", {})
            sends = bool(wid and act) and exit_gate.leaves(wid, act)
            dw = send_receipt.end_state(wid, act, inner) if sends else None     # its baseline: BEFORE the act
            terms = send_receipt._terms(wid, act, inner) if sends else ""
            with _taint.during(rec, source=str(retained["action"])):
                dispatched = True
                result = await _m._dispatch(retained["action"], payload, rec, claim)
            from nucleo.workers import missing_datum     # his yes ran it: the hold reads it as the bridge does
            result = missing_datum.after(rec, str(retained["action"]), payload, result)
            if sends and isinstance(result, dict) and result.get("ok"):
                uid = str(e.get("uid") or getattr(rec, "uid", "") or "")
                send_receipt.record_end_state(uid, wid, act, inner, e.get("answer") or "", done_when=dw, result=result)
                send_receipt.follow_soon(uid, wid, act, inner, result, dw, terms)
                e["followed"] = True               # followed to its receipt; the worker resumes with it (`errand_end`)
        from nucleo.workers import task_files      # his yes ran it: its artefact on the task, at the door
        task_files.record(rec, str(retained["action"]), payload, result)
        task_files.said(rec, str(retained["action"]), payload, result)
    except Exception as ex:  # noqa: BLE001
        _note(ex)
        return _UNKNOWN.copy() if dispatched else {"ok": False, "error": "not run", "outcome": "not_run"}
    return result


def receipt(entry: dict) -> dict:
    """An incomplete dispatch or a legacy failure without a dispatch boundary requires verification."""
    res = entry.get("result")
    if entry.get("state") == waits.APPROVED or not isinstance(res, dict) or res == {"ok": False, "error": "not run"}:
        return _UNKNOWN.copy()
    return res


async def confirm_retained(rec) -> dict:
    """Bridge act `confirm_send` reads the receipt. Only the answer door executes the held act."""
    e = _artefact(str(getattr(rec, "uid", "") or ""))
    if not (e.get("retained") or {}).get("action") or e.get("state") not in ("answered", waits.APPROVED):
        return {"ok": False, "error": "No answered confirmation on this task. Check its current question."}
    if e.get("declined"):
        return {"ok": False, "error": "he said no to this act: it is not sent — end saying so"}
    res = receipt(e)
    if res.get("changes") or res.get("undecided"):
        return {"ok": False, "outcome": "ask_again", "error": "No approval. Ask again through the exit gate."}
    return res


from nucleo.cli import worker_api as _m  # noqa: E402 — last, so importing this module first still resolves
