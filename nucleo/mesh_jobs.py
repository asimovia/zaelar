"""Poll network jobs on the initiating row. Questions are data for its worker."""
from __future__ import annotations

import json
import time

from loguru import logger

from nucleo import mesh_dialog as dialog

WAIT = "remote_job"                      # what a job's row waits for (`ledger.waiting`, named by its writer)
POLL_FIRST_S, POLL_EVERY_S, POLL_MAX_S = 20.0, 30.0, 120.0
GIVE_UP_S = 48 * 3600.0
_TIMEOUT_S = 15.0
_LEAF_MAX, _ITEMS_MAX = 400, 40


def _note(e: BaseException) -> None:
    import sys
    logger.debug(f"mesh_jobs: {sys._getframe(1).f_code.co_name} — {type(e).__name__}: {e}")


def opened(t: dict, data: dict) -> dict | None:
    """A `202` that names a job: recorded on thread `t` — or, when the agent answered a retry with a job already being
    followed, that thread's. Returns `{id, thread}`, None when the answer names no job."""
    jid = str(data.get("jobId") or data.get("job_id") or data.get("id") or "")
    if not jid:
        return None
    same = next((x for x in dialog.all_threads() if str((x.get("job") or {}).get("id") or "") == jid
                 and x.get("agent") == t.get("agent") and x.get("task_id") == t.get("task_id")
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
    taint.mark(rec, "mesh_thread")
    if not t.get("row"):
        t["row"] = rec.uid
        dialog.save(t)
    ledger.store().artifact_put(rec.uid, "mesh_thread", {"id": tid})
    if t.get("pending") and t["pending"][0].get("consent"):
        aid = _ask_handoff(t, rec)
        return {"ok": True, "status": "pending", "corr_id": aid}
    if t.get("pending"):
        return view(t)
    if t.get("job") and not t["job"].get("done"):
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
    if not current or current.get("updated") != t.get("updated") or _row_ended(t.get("row")):
        return {"ok": False, "reason": "stale exchange"}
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
    t.update(body=body, pending=[], asking=None)
    if t.get("job"):
        t["job"]["answers"] = batch
        out = _post_answers(t)
        if not out["ok"] and not t["job"].get("unsent"):
            t.update(pending=pending, asking=True)
            dialog.save(t)
        return out
    from nucleo import mesh_call
    return mesh_call.exchange(t)


def _post_answers(t: dict, cancel: bool = False) -> dict:
    from nucleo import mesh_agents
    url, bearer = _url(t, "/answers")
    body = {"cancel": True} if cancel else {"answers": t["job"].get("answers") or []}
    status, _data = mesh_agents._post(url, body, timeout=_TIMEOUT_S, bearer=bearer or None)
    if not cancel and not 200 <= status < 300:                     # never reached it: kept, sent again at the next beat
        t["job"]["unsent"] = status == 0
    else:
        t["job"].update(answers=[], unsent=False)
    t["job"]["next_at"] = time.time() + POLL_FIRST_S
    dialog.save(t)
    return {"ok": 200 <= status < 300, "thread": t["id"], "status": status}


# ── the pulse's sweep ───────────────────────────────────────────────────────────────────────────────────────
def sweep(now: float | None = None) -> int:
    """Advance every open job once (blocking network: the pulse runs this in a thread). Returns how many it touched."""
    now = time.time() if now is None else now
    n = 0
    for t in dialog.all_threads():
        if (t.get("job") or {}).get("id") and not t["job"].get("done"):
            try:
                n += _tick(t, now)
            except Exception as e:  # noqa: BLE001 — one job never stops the others
                _note(e)
    return n


def _tick(t: dict, now: float) -> int:
    job = t["job"]
    if not t.get("row"):
        return 0
    if not job.get("orphan") and _row_ended(t.get("row") or ""):   # he ended it: release what it held, keep following
        if t.get("asking"):
            _post_answers(t, cancel=True)
        job["orphan"], t["asking"], t["pending"] = True, None, []
        dialog.save(t)
    if job.get("unsent") and not job.get("orphan") and now >= float(job.get("next_at") or 0):
        _post_answers(t)
        return 1
    if now < float(job.get("next_at") or 0):
        return 0
    data = _get(t)
    if (dialog.thread(t["id"]) or {}).get("updated") != t["updated"]:
        return 0
    if isinstance(data, dict) and data.get("final") is True:     # the END first; any question still open is history
        return _end(t, data)
    if now - float(job.get("since") or now) > GIVE_UP_S:
        return _end(t, {}, gave_up=True)
    if not t.get("asking") and not job.get("orphan") and (questions := dialog.questions_in(data)):
        t["pending"], job["answers"] = questions, []
        t["asking"] = True
        job["next_at"] = now + POLL_EVERY_S
        dialog.save(t)
        _tell(t, {"questions": view(t)["questions"]}, rules=view(t)["next"])
        return 1
    job["polls"] = int(job.get("polls") or 0) + 1
    job["next_at"] = now + (POLL_MAX_S if t.get("asking") else min(POLL_MAX_S, POLL_EVERY_S * (1 + job["polls"] // 4)))
    dialog.save(t)
    return 1


def _row_ended(uid: str) -> bool:
    from nucleo.circuit import ledger
    row = ledger.store().task_get(uid) if uid else None
    return bool(row) and str(row.get("state") or "") in ledger.ENDINGS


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
    t.update(asking=None, pending=[], closed=True)
    from nucleo import mesh_handoff
    if mesh_handoff.of(data) is not None:              # a job that ends by handing the step back keeps its guard
        mesh_handoff.keep(t, data)
        t["closed"] = False
        if q := mesh_handoff.open_question(t["handoff"]["view"]):
            t["pending"] = [q]
            dialog.save(t)
            if not t["job"].get("orphan"):
                from nucleo.cli.worker_api_asks import _record_for
                _ask_handoff(t, _record_for({"uid": t["row"], "task_id": t["row"]}))
            return 1
    dialog.save(t)
    if not t["job"].get("orphan"):
        _tell(t, data, gave_up=gave_up)
    return 1


def _tell(t: dict, data, *, gave_up: bool = False, rules: str = "") -> None:
    """The worker session that started it is resumed with the outcome, fenced (our rules beside it, outside the fence);
    without one the row ends FAILED with the outcome on it — it was never told to him, and that is not a success."""
    from nucleo import untrusted
    from nucleo.circuit import ledger
    uid = t.get("row") or ""
    row = (ledger.store().task_get(uid) if uid else None) or {}
    result = untrusted.inline(json.dumps(_clip(data or {}), ensure_ascii=False, default=str))
    entry = {"remote_result": result, "remote_agent": t["agent"], "remote_skill": t["skill"], "gave_up": gave_up,
             "remote_rules": rules}
    if row and row.get("waiting_for") == WAIT:
        from nucleo.cli import worker_api_resume as _res
        ledger.resumed(uid)
        if _res.resume_soon(uid, entry, src="remote_job"):
            return
    if uid and row.get("waiting_for") == WAIT:
        from nucleo import circuit
        circuit.settle(row=uid, state="failed", why="not_told", outcome=str(result))
