"""nucleo/cli/worker_api_retained.py — his yes runs the act a worker's question retained (V2-851 §3), moved by concern
out of `worker_api_answer` (which reads his answer). The act re-crosses the exit door, runs once, and its artefact lands
on the task; the count his yes authorised is counted again first (`consent_ask.recount`, V2-950 P5). Every name of the
registry is read as `_m.<name>`.
"""
from __future__ import annotations

import time

from nucleo.cli.worker_api_asks import _artefact, _keep, _note, _record_for


def _asked_again(result) -> bool:
    return isinstance(result, dict) and result.get("outcome") == "asked_again" and bool(result.get("ask_id"))


def _moved(uid: str, ask_id: str, e: dict) -> dict | None:
    """Right before the act his answer holds runs: its reservation (`answer_claim.start`) — None, it runs — or why it
    may not: the question is no longer the row's (cancelled, superseded, expired) → stale; the act is not the one it
    asked → nothing runs and the same row asks again with the act as it is now (`consent_ask.ask_again`)."""
    from nucleo.circuit import answer_claim, asker
    if not uid:                                # a question on no row authorises nothing
        return {"ok": False, "stale": answer_claim.GONE}
    why = answer_claim.start(uid, ask_id, e.get("retained") or {})
    if not why:
        return None
    if why == answer_claim.CHANGED:
        from nucleo.request import consent_ask
        art = asker.artefact(uid) or e
        now = e if not consent_ask.same_act(art.get("as_asked") or {}, e.get("retained") or {}) else art
        return consent_ask.ask_again(now, row=uid, rec=None if e.get("inline") else _record_for(e)) or \
            {"ok": False, "changes": True}
    return {"ok": False, "stale": why}


async def _run_retained(e: dict, rec) -> dict:
    """The held act, run with its PROVENANCE: a call his hand wrote on the screen (`approved: hand`, kept on the task
    by the screen's route only) keeps its screen keys at the model's door (`field_types.his_hand`). Read here, ONCE,
    for every caller: its time (`later_fire.fire`), his yes at the answer door, the worker's `confirm_send`."""
    from contextlib import nullcontext
    from nucleo.circuit import later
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
    if str(retained.get("action")) == "widget_data":
        send_contact.said(rec, retained.get("payload") or {})
    result: dict = {"ok": False, "error": "not run"}
    try:
        payload, refused = retained.get("payload") or {}, ""
        from nucleo.workers import exit_gate
        from nucleo.circuit import later           # cleared by his yes: now, or parked with its time (V2-953 #6)
        if rec is not None and (_ex := exit_gate.leave(rec, str(retained["action"]), payload)) is not None:
            payload = (_ex.on_yes or _ex.payload) if _ex.question else _ex.payload   # the question he answered: its yes
            refused = _ex.refused or later.changed(e, _ex, payload)   # a task for later: only what he approved runs
        _parked, payload = (None, payload) if refused else later.parks(rec, str(retained["action"]), payload,
                                                                       verdict="asked")
        if refused:
            result = {"ok": False, "error": refused}
        elif _parked is not None:
            result = _parked
        else:
            from nucleo import on_his_behalf as _ob
            from nucleo.request import send_receipt
            wid, act, inner = _ob._resolve(payload or {}) if str(retained["action"]) == "widget_data" else ("", "", {})
            sends = bool(wid and act) and exit_gate.leaves(wid, act)
            dw = send_receipt.end_state(wid, act, inner) if sends else None     # its baseline: BEFORE the act
            terms = send_receipt._terms(wid, act, inner) if sends else ""
            with _taint.during(rec, source=str(retained["action"])):
                result = await _m._exec_allow(retained["action"], payload, rec)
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
    return result


async def confirm_retained(rec) -> dict:
    """Bridge act `confirm_send` (V2-931): the worker read his answer to its send question as a confirmation. Runs the
    act THAT question retained — never one the worker writes now — once, and only when he answered it with words the
    engine recorded as his and nothing ran yet."""
    uid = str(getattr(rec, "uid", "") or "")
    e = dict(_artefact(uid)) if uid else {}
    retained = e.get("retained") or {}
    res = e.get("result")
    from nucleo.workers.exit_risk import his_own_words      # the exit door's one reader: words recorded as his
    if not (retained.get("action") and e.get("state") == "answered" and his_own_words(uid, str(e.get("answer") or ""))):
        return {"ok": False, "error": "no answered confirmation of this task waits: ask with the send act first"}
    if isinstance(res, dict) and (res.get("changes") or res.get("undecided") or res.get("stale")):
        return {"ok": False, "error": "No approval for the retained act. Recheck the request through the exit gate."}
    if e.get("declined"):
        return {"ok": False, "error": "he said no to this act: it is not sent — end saying so"}
    if isinstance(res, dict) and (res.get("ok") or e.get("confirmed")):
        return {"ok": False, "error": "this act already ran on his answer: verify it, do not send it again"}
    e["confirmed"] = time.time()
    _keep(uid, e)                              # once: a second confirm finds it spent
    e["result"] = await _run_retained(e, rec)
    if not _asked_again(e["result"]):
        _keep(uid, e)                          # a new question is on the row now: this answered one stays behind it
    return e["result"] if isinstance(e["result"], dict) else {"ok": True, "result": e["result"]}


from nucleo.cli import worker_api as _m  # noqa: E402 — last, so importing this module first still resolves
