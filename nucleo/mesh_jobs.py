"""Poll network jobs on the initiating row. Questions are data for its worker."""
from __future__ import annotations

import time

from loguru import logger

from nucleo import mesh_calls, mesh_dialog as dialog

WAIT = "remote_job"                      # what a job's row waits for (`ledger.waiting`, named by its writer)
POLL_FIRST_S, POLL_EVERY_S, POLL_MAX_S = 20.0, 30.0, 120.0
GIVE_UP_S = 48 * 3600.0
_TIMEOUT_S = 15.0
_LEAF_MAX, _ITEMS_MAX = 400, 40


def _note(e: BaseException) -> None:
    import sys
    logger.debug(f"mesh_jobs: {sys._getframe(1).f_code.co_name} — {type(e).__name__}")


def deadline(t):
    # A legacy call keeps its original clock. Reading it cannot renew its authority.
    start = t.get("created") or (t.get("job") or {}).get("since") or 0
    return t.get("deadline", start + GIVE_UP_S)


def opened(t: dict, data: dict) -> dict | None:
    """A `202` that names a job: recorded on thread `t` — or, when the agent answered a retry with a job already being
    followed, that thread's. Returns `{id, thread}`, None when the answer names no job."""
    jid = str(data.get("jobId") or data.get("job_id") or data.get("id") or "")
    if not jid:
        return None
    same = next((x for x in dialog.all_threads() if str((x.get("job") or {}).get("id") or "") == jid
                 and all(x.get(k) == t.get(k) for k in ("agent", "endpoint", "skill", "task_id", "row"))
                 and not x["job"].get("done") and x["id"] != t.get("id")), None)
    if same:
        return {"id": jid, "thread": same["id"]}
    now = time.time()
    t["job"] = {"id": jid, "poll": str(data.get("poll") or ""), "token": str(data.get("jobToken") or ""),
                "since": now, "next_at": now + POLL_FIRST_S, "polls": 0, "answers": []}
    dialog.save(t)
    from nucleo import mesh_call
    if t.get("via") == mesh_call.RELAY:
        from nucleo.energy import meter
        meter.report_agent_usage(provider=mesh_call.tariff_key(t["agent"], t["skill"]), ref=jid)
    return {"id": jid, "thread": t["id"]}


# ── his row: the one way a question reaches him ──────────────────────────────────────────────────────────────
def bind(rec, tid: str) -> dict:
    """Bind the subprocess exchange to the authenticated worker's stable row, once."""
    t = dialog.thread(tid)
    if not t or not rec.uid or (t.get("row") != rec.uid if t.get("row") else str(t.get("task_id")) not in (rec.uid, str(rec.task_id))):
        return {"ok": False, "error": "foreign exchange"}
    from nucleo.circuit import ledger
    from nucleo.workers import taint
    arrived = t.get("notify") and (t.get("job") or {}).get("done")
    if (t.get("closed") and not arrived) or not dialog.current({**t, "row": rec.uid}, expired_result=arrived):
        return {"ok": False, "error": "inactive exchange"}
    taint.mark(rec, "mesh_thread")
    if not t.get("row"):
        t["row"] = rec.uid
        dialog.save(t)
    with ledger.store().artifact_edit(rec.uid, "mesh_thread") as (row, slots):
        if row.get("state") not in ledger.store().LIVE_STATES or (row.get("waiting_for") and
                row["waiting_for"] != WAIT and not t.get("pending")):
            return {"ok": False, "error": "closed task"}
        link = slots.get("mesh_thread") or {}
        if link.get("id") != tid:
            if link and (t.get("owner_version") or link.get("remote_id") and not link.get("evaluated")):
                return {"ok": False, "error": "displaced exchange"}
            slots["mesh_thread"] = {"id": tid}
        elif link.get("remote_id") and link["remote_id"] == t.get("remote_id"):
            if t.get("pending"):
                return view(t)
            if arrived:
                return {"ok": True}
    if t.get("pending") and t["pending"][0].get("consent"):
        aid = _ask_handoff(t, rec)
        return {"ok": True, "status": "pending", "corr_id": aid}
    if t.get("pending") and not t.get("notify"):
        return view(t)
    if t.get("job") and (not t["job"].get("done") or arrived):
        if not ledger.waiting(rec.uid, WAIT):
            return {"ok": False, "error": "closed task"}
        rec.waiting_on, rec.parked = WAIT, True
    return {"ok": True}


def _ask_handoff(t: dict, rec) -> str:
    """Only the local rule for sharing data with a site can ask for consent."""
    from nucleo.cli.worker_api_asks import _register_ask
    q = t["pending"][0]
    t["asking"] = _register_ask(rec, q["text"], options=[c["label"] for c in q["choices"]], decides="mesh_handoff")
    dialog.save(t)
    return t["asking"]


def view(t: dict) -> dict:
    return {"ok": True, "thread": t["id"], "questions": [{"id": q["id"], "text": q["text"],
            "options": [c["label"] for c in q["choices"]], "input": q.get("input")} for q in t["pending"]],
            "next": "Use his instructions or ask him for missing details. Answer all with hbmesh answer "
                    + t["id"] + ' --json @answers.json (map IDs to zero-based indices or text).'}


def reply(t: dict, answers: dict) -> dict:
    """Validate the entire set before changing anything. A model's choice never becomes a standing rule."""
    current = dialog.thread(t["id"])
    if not current or current.get("updated") != t.get("updated") or current != t or not dialog.current(current):
        return {"ok": False, "reason": "stale exchange"}
    if t.get("row"):
        from nucleo.circuit import ledger
        if (ledger.store().artifact_read(t["row"], "mesh_thread") or {}).get("id") != t["id"]:
            return {"ok": False, "reason": "displaced exchange"}
    pending = t.get("pending") or []
    if not pending or len(answers) != len(pending) or set(answers) != {q["id"] for q in pending}:
        return {"ok": False, "reason": "answer each current question once"}
    body, batch = t["body"], []
    for q in pending:
        val = answers[q["id"]]
        n = val if type(val) is int else None
        updated, item, why = dialog.apply(body, q, n, val if isinstance(val, str) else "")
        if why or q.get("consent"):
            return {"ok": False, "reason": why or "consent is not a worker choice"}
        if t.get("job"):
            batch.append(item or {"id": q["id"], "value": val})
        elif updated is None:
            return {"ok": False, "reason": "no declared request field"}
        else:
            body = updated
    t.update(body=body, pending=[], asking=None, waking="", notify=False)
    if t.get("job"):
        job = t["job"]
        job.update(answers=batch, answered_ids=job.get("answered_ids", []) + [q["id"] for q in pending])
        out = _post_answers(t)
        if not out["ok"] and not out.get("uncertain") and not t["job"].get("unsent"):
            del job["answered_ids"][-len(pending):]
            t.update(pending=pending, asking=True)
            dialog.save(t)
        return out
    from nucleo import mesh_call
    return mesh_call.exchange(t)


def _post_answers(t: dict, cancel: bool = False) -> dict:
    from nucleo import mesh_agents
    url, bearer = _url(t, "/answers")
    body = {"cancel": True} if cancel else {"answers": t["job"].get("answers") or []}
    began = time.monotonic()
    job = t["job"]
    if cancel:
        job["cancel_started"] = True
    else:
        if not dialog.current(t):
            return {"ok": False, "reason": "inactive exchange"}
        job.update(unsent=False, uncertain=True)
    dialog.save(t)
    status, data = mesh_agents._post(url, body, timeout=_TIMEOUT_S, bearer=bearer or None)
    unsent = status == 0 and data is None
    accepted = 200 <= status < 300
    uncertain = not (accepted or unsent or status in (400, 401, 403, 404, 405, 410, 413, 415, 422))
    if not cancel:
        job.update(unsent="refused_before_send" if unsent else False, uncertain=uncertain)
        if not unsent:
            job["answers"] = []
    mesh_calls.receipt(t, "cancel" if cancel else "answer", "retry" if unsent else "uncertain" if uncertain
                       else "ack" if accepted else "refused", began)
    t["job"]["next_at"] = time.time() + POLL_FIRST_S
    dialog.save(t)
    return {"ok": accepted, "thread": t["id"], "status": status, "uncertain": uncertain, "pending": accepted}


# ── the pulse's sweep ───────────────────────────────────────────────────────────────────────────────────────
def sweep(now: float | None = None) -> int:
    """Advance every open job once (blocking network: the pulse runs this in a thread). Returns how many it touched."""
    now = time.time() if now is None else now
    n = 0
    from nucleo import runtime_ids
    for t in dialog.all_threads():
        restart = t.get("waking") and t["waking"] != runtime_ids.process_token()
        if (t.get("job") or {}).get("id") and (not t["job"].get("done") or t.get("notify") or restart):
            try:
                n += _tick(t, now)
            except Exception as e:  # noqa: BLE001 — one job never stops the others
                _note(e)
    return n


def _tick(t: dict, now: float) -> int:
    job = t["job"]
    if not t.get("row"):
        return 0
    if not job.get("orphan") and _row_ended(t["row"]):
        if not job.get("done") and not job.get("cancel_started"):
            _post_answers(t, cancel=True)
        job["orphan"], t["asking"], t["pending"], t["notify"], t["waking"] = True, None, [], False, ""
        dialog.save(t)
    if not job.get("done") and now >= deadline(t):
        return _end(t, {}, gave_up=True)
    from nucleo import runtime_ids
    if not job.get("orphan") and (t.get("notify") or (t.get("waking") and t["waking"] != runtime_ids.process_token())):
        dialog.deliver(t)
        if job.get("done") or not t.get("notify"):
            return 1
    if job.get("done"):
        return 0
    if job.get("unsent") and job["unsent"] != "refused_before_send":
        # Old timeouts shared the pre-dispatch flag. Poll for proof instead of posting again.
        job.update(unsent=False, uncertain=True, answered_ids=job.get("answered_ids") or
                   [a.get("id") for a in job.get("answers", [])], answers=[])
    if job.get("unsent") and not job.get("orphan") and now >= float(job.get("next_at") or 0) and dialog.current(t):
        _post_answers(t)
        return 1
    if now < float(job.get("next_at") or 0):
        return 0
    began = time.monotonic()
    data = _get(t)
    verdict = "retry" if data is None else "received"
    if data is not None and (not isinstance(data, dict) or any(str(data[k]) != job["id"] for k in ("jobId", "job_id", "id") if k in data)):
        data, verdict = None, "foreign"
    mesh_calls.receipt(t, "poll", verdict, began)
    if (dialog.thread(t["id"]) or {}).get("updated") != t["updated"]:
        return 0
    if isinstance(data, dict) and data.get("final") is True:     # the END first; any question still open is history
        return _end(t, data)
    if (not t.get("asking") and not job.get("orphan") and not job.get("unsent")
            and (questions := [q for q in dialog.questions_in(data) if q["id"] not in job.get("answered_ids", ())])
            and dialog.current(t)):
        t["pending"], job["answers"] = questions, []
        t["asking"] = True
        job["next_at"] = now + POLL_EVERY_S
        dialog.publish(t)
        return 1
    job["polls"] = int(job.get("polls") or 0) + 1
    job["next_at"] = now + (POLL_MAX_S if t.get("asking") else min(POLL_MAX_S, POLL_EVERY_S * (1 + job["polls"] // 4)))
    dialog.save(t)
    return 1


def _row_ended(uid: str) -> bool:
    from nucleo.circuit import ledger
    row = ledger.store().task_get(uid, strict=True) if uid else None
    return not row or str(row.get("state") or "") in ledger.ENDINGS


def _url(t: dict, tail: str = "") -> tuple[str, str]:
    """Where this job is reached: `(url, bearer)` — through the relay when it was bought there, with the account's own
    credential (the relay checks the job is this account's); direct, with the job's own token."""
    from nucleo import mesh_call
    poll = t["job"].get("poll") or f"/v1/jobs/{t['job']['id']}"
    path = (poll if poll.startswith("/") else "/" + poll.split("/", 3)[-1]) + tail
    if t.get("via") == mesh_call.RELAY:
        return mesh_call.relay_url(t["endpoint"], path)
    return t["endpoint"].rstrip("/") + path, t["job"].get("token") or ""


def _get(t: dict) -> dict | None:
    from nucleo import mesh_agents
    url, bearer = _url(t)
    return mesh_agents._get(url, timeout=_TIMEOUT_S, bearer=bearer or None)


def _clip(v):
    """A stranger's answer bounded LEAF by leaf — never cut as text, which drops the facts at its tail."""
    if isinstance(v, str):
        return v[:_LEAF_MAX]
    if isinstance(v, list):
        return [_clip(x) for x in v[:_ITEMS_MAX]]
    if isinstance(v, dict):
        return {str(k)[:80]: _clip(x) for k, x in list(v.items())[:_ITEMS_MAX] if k not in ("jobToken", "token")}
    return v


def _end(t: dict, data: dict, *, gave_up: bool = False) -> int:
    t["job"].update(done=True, gave_up=gave_up, ended_at=time.time(), result=_clip(data or {}))
    t.update(asking=None, pending=[], closed=True, waking="", notify=False)
    from nucleo import mesh_handoff
    if not t["job"].get("orphan") and mesh_handoff.of(data) is not None and dialog.current(t):              # a job that ends by handing the step back keeps its guard
        mesh_handoff.keep(t, data)
        t["closed"] = False
        if q := mesh_handoff.open_question(t["handoff"]["view"]):
            t["pending"] = [q]
            dialog.save(t)
            if not t["job"].get("orphan"):
                from nucleo.cli.worker_api_asks import _record_for
                _ask_handoff(t, _record_for({"uid": t["row"], "task_id": t["row"]}))
            return 1
    if t["job"].get("orphan"):
        dialog.save(t)
    else:
        dialog.publish(t)
    return 1
