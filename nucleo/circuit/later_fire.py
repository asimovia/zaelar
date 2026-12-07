"""nucleo/circuit/later_fire.py — a task for later at its TIME: claimed once, run through the door his yes uses, or it
needs him; and the row as the registry of its clock (V2-953 #6). Moved by concern out of `later.py` (the seam and the
park), which re-exports every name; module constants are read as `_l.<name>`.
"""
from __future__ import annotations

import time

from loguru import logger

from nucleo.circuit import later as _l, waits


def _ts():
    return _l._ts()


def _rows(states: tuple = ("waiting",)) -> list[dict]:
    return [r for r in _ts().tasks_where(states=states, modes=("scheduled",), visible_only=False, limit=500)
            if str(r.get("origin") or "") == _l.ORIGIN]


def _job_of(row: dict) -> str:
    return str((row.get("schedule") or {}).get("job") or "")


def claim(ev: dict) -> dict | None:
    """The router's claimant for `cron.due`: the scheduled row whose clock this is, still waiting — or None."""
    key = str((ev or {}).get("key") or "")
    return next((r for r in _rows() if key and _job_of(r) == key and r.get("waiting_for") == _l.TIME), None)


def on_claimed(row: dict, ev: dict, now: float) -> None:
    """Run `fire` on the engine's loop (the router obeys from a sync frame)."""
    import asyncio
    try:
        from nucleo import dispatch
        loop = getattr(dispatch, "_LOOP", None)
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(fire(str(row["id"])), loop)
        else:
            asyncio.get_running_loop().create_task(fire(str(row["id"])))
    except Exception as e:  # noqa: BLE001 — unclaimed, the row still waits: the boot pass finds it
        logger.warning(f"later: the fire of {row.get('id')} could not start ({e!r})")


def record(uid: str):
    """The record a fire runs under, built from the row (the answer door's own stand-in): never None (C1)."""
    from nucleo.cli.worker_api_asks import _record_for
    return _record_for({"task_id": uid, "uid": uid})


async def fire(uid: str, now: float | None = None) -> dict:
    """The row's time came: taken ONCE, its held act through the door his yes uses; anything else needs him."""
    from nucleo import circuit
    ts = _ts()
    if not ts.task_claim(uid, "waiting", "running"):
        return {"ok": False, "error": "taken"}               # a second cron.due, or the boot pass: never twice
    now = time.time() if now is None else now
    row, art = ts.task_get(uid) or {}, ts.artifact_get(uid, _l.SLOT) or {}
    retained = art.get("retained") or {}
    if not retained.get("action"):
        circuit.settle(row=uid, state="failed", why="no_act_held")
        return {"ok": False, "error": "no act"}
    late = now - float(art.get("at") or row.get("due_at") or now)
    if late > _l.LATE_S:
        return needs_you(uid, row, art, _l._say().later_why_late.format(minutes=round(late / 60)))
    from nucleo.cli.worker_api_retained import _run_retained
    entry = {"uid": uid, "task_id": uid, "retained": retained, "answer": "",
             _l.SLOT: {"approved": art.get("approved"), "payload": retained.get("payload")}}
    from contextlib import nullcontext
    from widgets import field_types                         # provenance, read from the task: his hand wrote this call
    with field_types.his_hand() if art.get("approved") == "hand" else nullcontext():
        res = await _run_retained(entry, record(uid))
    if isinstance(res, dict) and res.get("outcome") == "already":     # nothing left to do: it already is so
        circuit.settle(row=uid, state="done", outcome=str(row.get("title") or ""))
        return res
    if isinstance(res, dict) and res.get("outcome") == "asked_again":
        _push(uid, str(row.get("title") or ""))             # the recount asked on the row: ONE question, said
        return res
    if isinstance(res, dict) and res.get("ok"):
        if not entry.get("followed"):                       # a send is followed to its receipt, which ends the row
            circuit.settle(row=uid, state="done", outcome=str(row.get("title") or ""))
        _l._event("✅ a scheduled task ran", str(row.get("title") or ""), uid)
        return res
    why = str((res or {}).get("message") or (res or {}).get("error") or "it did not run")   # his words first
    return needs_you(uid, row, art, why)


def needs_you(uid: str, row: dict, art: dict, why: str) -> dict:
    """The act is not run and asks nothing that expires: the row waits for his answer, with the reason, and one notice
    says what was not done and why. His later yes runs the held act through the normal answer door."""
    from nucleo.request import consent_ask
    retained = art.get("retained") or {}
    title = str(row.get("title") or "")
    q = _l._say().later_needs_you.format(what=title, when=str(art.get("display") or ""), why=why[:200])
    _row, corr = consent_ask.ask_consent("", str(retained.get("action") or ""), retained.get("payload") or {}, q,
                                         rec=record(uid))
    _ts().artifact_put(uid, _l.SLOT, {**art, "why": why[:200]})      # what the card says under its row (`of_card`)
    _l._event("🙋 a scheduled task needs him", f"{title} · {why}", uid, ask_id=corr)
    _push(uid, q)
    _l.tell_card(str(retained.get("action") or ""), retained.get("payload"))   # its strip says it needs him
    return {"ok": False, "needs_you": True, "error": why, "ask_id": corr}


def _push(uid: str, text: str) -> None:
    """One notice — painted and pushed, never spoken over a stopped agent (`notices.notify`) — on the engine's loop,
    so the boot pass's needs-you is pushed too."""
    import asyncio
    try:
        from nucleo import dispatch
        from nucleo.pulse import notices
        loop = getattr(dispatch, "_LOOP", None)
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(notices.notify("zaelar", text, task_id=uid, carry=False), loop)
        else:
            asyncio.get_running_loop().create_task(notices.notify("zaelar", text, task_id=uid, carry=False))
    except Exception as e:  # noqa: BLE001 — the question is on the row and on screen; only the push failed
        logger.warning(f"later: the notice of {uid} was not pushed ({e!r})")


def job_moved(entry: dict) -> None:
    """The scheduler moved a task's clock (`scheduler._board`): a clock cancelled from outside (his «cancel that» on
    the job) cancels its row — the row is the registry, never left waiting for a clock that will not ring."""
    d = (entry or {}).get("detail") or {}
    key = str(d.get("key") or "")
    if str(entry.get("status") or "pending") == "pending" or d.get("last_fired") or not key.startswith(f"{_l.ORIGIN}:"):
        return
    uid = key.split(":", 1)[1]
    if str((_ts().task_get(uid) or {}).get("state") or "") == "waiting":
        from nucleo import circuit
        circuit.settle(row=uid, state="cancelled", why="withdrawn")


def on_ended(ev: dict) -> None:
    """`task.ended`: a scheduled row that ended (cancelled on the board, failed) takes its clock with it."""
    uid = str((ev or {}).get("task_id") or "")
    if not uid.startswith(_l.PREFIX):
        return
    job = _job_of(_ts().task_get(uid) or {})
    from nucleo.pulse import scheduler
    if job and scheduler.is_pending(job):
        scheduler.cancel(job)
    ret = (_ts().artifact_get(uid, _l.SLOT) or {}).get("retained") or {}
    _l.tell_card(str(ret.get("action") or ""), ret.get("payload"))   # its card's strip no longer shows it


def reconcile(now: float | None = None) -> dict:
    """At boot (C3/C4): every waiting row has its clock, every task clock has its live row, and a row a crash left
    running is never run again — it needs him."""
    from nucleo.pulse import scheduler
    now = time.time() if now is None else now
    out = {"clock": 0, "dropped": 0, "needs_you": 0}
    live = set()
    for r in _rows():
        if r.get("waiting_for") != _l.TIME:
            live.add(str(r["id"]))                # it waits for his answer: alive, with no clock
            continue
        live.add(str(r["id"]))
        if scheduler.is_pending(_job_of(r)) is not True:
            art = _ts().artifact_get(str(r["id"]), _l.SLOT) or {}
            at = max(float(art.get("at") or r.get("due_at") or now), now + 60)
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
            job = scheduler.once("", stamp, name=str(r.get("title") or ""), key=f"{_l.ORIGIN}:{r['id']}", origin=_l.ORIGIN)
            if (job or {}).get("ok"):
                waits.parked(str(r["id"]), {**(r.get("schedule") or {}), "job": int(job["id"])})
                out["clock"] += 1
    for j in scheduler.list_jobs(active_only=True):
        if str(j.get("origin") or "") == _l.ORIGIN and str(j.get("key") or "").split(":", 1)[-1] not in live:
            out["dropped"] += int(bool(scheduler.cancel(str(j["id"]))))
    for r in _rows(("running",)):
        needs_you(str(r["id"]), r, _ts().artifact_get(str(r["id"]), _l.SLOT) or {}, _l._say().later_why_interrupted)
        out["needs_you"] += 1
    return out


def subscribe() -> None:
    """Claim the clocks and follow the endings — once, where the pulse's event beat starts."""
    from nucleo import events
    from nucleo.events import pump, route
    route.claimant(events.CRON_DUE, "later", claim)
    pump.obeys("later", on_claimed)
    try:
        import bus
        bus.subscribe("task.ended", on_ended)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"later: task.ended not followed ({e!r})")
