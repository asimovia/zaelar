"""nucleo/circuit/later.py — a task with a TIME: the acts it holds run then, approved now (V2-953 #6).

A scheduled task is the same task row as any other: `mode=scheduled`, `due_at`, the act it holds on its artefact (as a
question holds the act it asks about), and its clock — ONE keyed scheduler job derived from the row. Whatever the act is
(a message, a mail, a file, an agenda change), no widget and no connector knows about time: «later» is only the row's.

  · the SEAM (`parks`): where an act is cleared to run — it crossed the exit door with no question, or with his yes —
    a call that carries `run_at` (an envelope key of `widget_data`, never inside the card's payload) is parked instead
    of run. Every precondition is resolved by then: the words written, the recipient named, his yes given;
  · the PARK (`park`): one door writes the row, its held act and its clock in one step; a clock that cannot be written
    fails the row, never leaves it waiting for nothing;
  · the FIRE (`claim` / `fire`): the job's `cron.due` is claimed here through the router's claimants; the row is taken
    waiting → running ONCE (a second `cron.due` or the boot pass finds it taken) and its act crosses the same door his
    yes uses (`_run_retained`), under a record built from the row — the exit door is never skipped;
  · NEEDS YOU: an act that would not run as he approved it (refused, recounted, a lane held, too late) is NOT run and
    asks nothing that can expire: the row waits for his answer with the reason, outside every ask-window sweep (its
    mode is not `now`), and one notice says what was not done and why; his later yes runs it through the normal door;
  · the RECONCILE (`reconcile`, at boot): the row is the registry — a waiting row without its clock gets it again, a
    clock without a live row is dropped, a row a crash left running is never run again: it needs him.
"""
from __future__ import annotations

import time

from loguru import logger

#: The envelope key a `widget_data` call carries when he wants it LATER: an ISO local date-time («2026-11-29 10:12»)
#: or the scheduler's relative form («30m», «2h»). Read here and nowhere else; the card never sees it.
RUN_AT = "run_at"
#: The artefact slot that holds a scheduled row's act and what approved it.
SLOT = "later"
#: The scheduler origin of a scheduled task's clock: never mirrored as a reminder, never a notice of its own.
ORIGIN = "task"
#: What a parked row waits for (`waits.py`): its time.
TIME = "time"
#: The row ids this door writes: what the ending's follower recognises.
PREFIX = "later-"
#: The furthest ahead a task may be parked: an order parked for months is a forgotten order.
MAX_AHEAD_S = 30 * 86400
#: Past its time by more than this, a held act no longer runs by itself: an engine that slept through it (a Machine
#: that never woke) would deliver «see you at 10» at noon. It needs him instead, saying how late it is.
LATE_S = 3600.0


def _ts():
    return __import__("nucleo.circuit.ledger", fromlist=["x"]).store()


def _say():
    from i18n import langs
    return langs.current_language()


def when(payload: dict | None, now: float | None = None) -> tuple[float, str, str]:
    """`(epoch, display, "")` for a call asked for later, `(0.0, "", "")` for now, `(0.0, "", error)` when its time
    cannot be read or is too far. Read as data: the model turns his words into `run_at`; nothing here reads words."""
    raw = str((payload or {}).get(RUN_AT) or "").strip()
    if not raw:
        return 0.0, "", ""
    now = time.time() if now is None else now
    from nucleo.pulse import scheduler
    sch = scheduler.parse_schedule(raw.replace("T", " ") if raw[:4].isdigit() else raw, now=now)
    if not sch or sch.get("type") != "once" or not isinstance(sch.get("next_run"), (int, float)):
        return 0.0, "", "bad_time"
    at = float(sch["next_run"])
    if at <= now + 5:
        return 0.0, "", ""                  # a time already here is «now»
    if at - now > MAX_AHEAD_S:
        return 0.0, "", "too_far"
    return at, str(sch.get("display") or raw), ""


def parks(rec, action: str, payload: dict | None, *, verdict: str = "pass") -> tuple[dict | None, dict]:
    """THE seam (V2-953 #6): `(result, payload)` — `result` is the park (or its refusal) when the call carries a
    `run_at` ahead, else None and the call runs now; `payload` is the call without `run_at`, as it runs."""
    p = dict(payload or {})
    if RUN_AT not in p:
        return None, p
    raw = p.pop(RUN_AT)
    at, display, bad = when({RUN_AT: raw})
    if bad:
        return {"ok": False, "error": f"`{RUN_AT}` «{raw}» is not a time I can keep ({bad}): an ISO local date-time "
                                      "(«2026-11-29 10:12») or «30m» / «2h», within 30 days — call again with one."}, p
    if not at:
        return None, p
    return park(rec, action, p, at, display, verdict=verdict), p


def park(rec, action: str, payload: dict, at: float, display: str, *, verdict: str = "pass") -> dict:
    """The one door that parks: the row, its held act and its clock, in one step."""
    import secrets
    from nucleo import circuit
    from nucleo.pulse import scheduler
    ts, now = _ts(), time.time()
    parent = str(getattr(rec, "uid", "") or "")
    prow = (ts.task_get(parent) or {}) if parent else {}
    title = str(getattr(rec, "title", "") or prow.get("title") or getattr(rec, "goal", "") or action)[:120]
    uid = f"{PREFIX}{secrets.token_hex(5)}"
    ts.task_put({"id": uid, "title": title, "goal": str(getattr(rec, "goal", "") or prow.get("goal") or title),
                 "kind": str(getattr(rec, "kind", "") or "generic"), "mode": "scheduled", "state": "waiting",
                 "visible": True, "origin": ORIGIN, "surface": str(getattr(rec, "surface", "") or ""),
                 "parent_id": parent, "trace_id": str(getattr(rec, "trace_id", "") or ""), "due_at": int(at),
                 "schedule": {"type": "once", "display": display, "next_run": int(at)}})
    ts.task_patch(uid, waiting_for=TIME, waiting_since=int(now))
    ts.artifact_put(uid, SLOT, {"retained": {"action": action, "payload": payload}, "at": at, "display": display,
                                "from": parent, "approved": verdict, "parked_at": now})
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
    job = scheduler.once("", stamp, name=title, key=f"{ORIGIN}:{uid}", origin=ORIGIN)
    if not (job or {}).get("ok"):
        circuit.settle(row=uid, state="failed", outcome=f"its clock could not be written: {(job or {}).get('error')}")
        return {"ok": False, "error": "I could not keep it for later (its clock was not written): nothing is scheduled."}
    ts.task_patch(uid, schedule={"type": "once", "display": display, "next_run": int(at), "job": int(job["id"])})
    _event("⏰ a task is kept for later", f"{title} — {display}", uid, job=job["id"], at=int(at), parent=parent)
    return {"ok": True, "scheduled": True, "result": {"task": uid, "when": display, "at": int(at)},
            "say": _say().later_parked.format(what=title, when=display)}


def _event(label: str, text: str, uid: str, **extra) -> None:
    try:
        from voice.observer import emit
        emit("task", label, text=text[:200], role="system", extra={"id": uid, "cat": "later", **extra})
    except Exception as e:  # noqa: BLE001 — the row is the truth; its event only reports it
        logger.debug(f"later: event not emitted ({e!r})")


def _rows(states: tuple = ("waiting",)) -> list[dict]:
    return [r for r in _ts().tasks_where(states=states, modes=("scheduled",), visible_only=False, limit=500)
            if str(r.get("origin") or "") == ORIGIN]


def _job_of(row: dict) -> str:
    return str((row.get("schedule") or {}).get("job") or "")


def claim(ev: dict) -> dict | None:
    """The router's claimant for `cron.due`: the scheduled row whose clock this is, still waiting — or None."""
    key = str((ev or {}).get("key") or "")
    return next((r for r in _rows() if key and _job_of(r) == key and r.get("waiting_for") == TIME), None)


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
    row, art = ts.task_get(uid) or {}, ts.artifact_get(uid, SLOT) or {}
    retained = art.get("retained") or {}
    if not retained.get("action"):
        circuit.settle(row=uid, state="failed", outcome="it held no act")
        return {"ok": False, "error": "no act"}
    late = now - float(art.get("at") or row.get("due_at") or now)
    if late > LATE_S:
        return needs_you(uid, row, art, _say().later_why_late.format(minutes=round(late / 60)))
    from nucleo.cli.worker_api_retained import _run_retained
    entry = {"uid": uid, "task_id": uid, "retained": retained, "answer": "", "later": True}
    res = await _run_retained(entry, record(uid))
    if isinstance(res, dict) and res.get("ok"):
        if not entry.get("followed"):                       # a send is followed to its receipt, which ends the row
            circuit.settle(row=uid, state="done", outcome=str(row.get("title") or "")[:200])
        _event("✅ a scheduled task ran", str(row.get("title") or ""), uid)
        return res
    why = str((res or {}).get("error") or (res or {}).get("message") or "it did not run")
    return needs_you(uid, row, art, why)


def needs_you(uid: str, row: dict, art: dict, why: str) -> dict:
    """The act is not run and asks nothing that expires: the row waits for his answer, with the reason, and one notice
    says what was not done and why. His later yes runs the held act through the normal answer door."""
    from nucleo.request import consent_ask
    retained = art.get("retained") or {}
    title = str(row.get("title") or "")
    q = _say().later_needs_you.format(what=title, when=str(art.get("display") or ""), why=why[:200])
    _row, corr = consent_ask.ask_consent("", str(retained.get("action") or ""), retained.get("payload") or {}, q,
                                         rec=record(uid))
    _event("🙋 a scheduled task needs him", f"{title} · {why}", uid, ask_id=corr)
    try:
        import asyncio
        from nucleo.pulse import notices
        asyncio.get_running_loop().create_task(notices.notify("zaelar", q, task_id=uid, carry=False))
    except Exception as e:  # noqa: BLE001 — the question is on the row and on screen; only the push failed
        logger.debug(f"later: needs-you notice not pushed ({e!r})")
    return {"ok": False, "needs_you": True, "error": why, "ask_id": corr}


def job_moved(entry: dict) -> None:
    """The scheduler moved a task's clock (`scheduler._board`): a clock cancelled from outside (his «cancel that» on
    the job) cancels its row — the row is the registry, never left waiting for a clock that will not ring."""
    d = (entry or {}).get("detail") or {}
    key = str(d.get("key") or "")
    if str(entry.get("status") or "pending") == "pending" or d.get("last_fired") or not key.startswith(f"{ORIGIN}:"):
        return
    uid = key.split(":", 1)[1]
    if str((_ts().task_get(uid) or {}).get("state") or "") == "waiting":
        from nucleo import circuit
        circuit.settle(row=uid, state="cancelled", outcome="cancelled")


def on_ended(ev: dict) -> None:
    """`task.ended`: a scheduled row that ended (cancelled on the board, failed) takes its clock with it."""
    uid = str((ev or {}).get("task_id") or "")
    if not uid.startswith(PREFIX):
        return
    job = _job_of(_ts().task_get(uid) or {})
    from nucleo.pulse import scheduler
    if job and scheduler.is_pending(job):
        scheduler.cancel(job)


def reconcile(now: float | None = None) -> dict:
    """At boot (C3/C4): every waiting row has its clock, every task clock has its live row, and a row a crash left
    running is never run again — it needs him."""
    from nucleo.pulse import scheduler
    now = time.time() if now is None else now
    out = {"clock": 0, "dropped": 0, "needs_you": 0}
    live = set()
    for r in _rows():
        if r.get("waiting_for") != TIME:
            live.add(str(r["id"]))                # it waits for his answer: alive, with no clock
            continue
        live.add(str(r["id"]))
        if scheduler.is_pending(_job_of(r)) is not True:
            art = _ts().artifact_get(str(r["id"]), SLOT) or {}
            at = max(float(art.get("at") or r.get("due_at") or now), now + 60)
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
            job = scheduler.once("", stamp, name=str(r.get("title") or ""), key=f"{ORIGIN}:{r['id']}", origin=ORIGIN)
            if (job or {}).get("ok"):
                _ts().task_patch(str(r["id"]), schedule={**(r.get("schedule") or {}), "job": int(job["id"])})
                out["clock"] += 1
    for j in scheduler.list_jobs(active_only=True):
        if str(j.get("origin") or "") == ORIGIN and str(j.get("key") or "").split(":", 1)[-1] not in live:
            out["dropped"] += int(bool(scheduler.cancel(str(j["id"]))))
    for r in _rows(("running",)):
        needs_you(str(r["id"]), r, _ts().artifact_get(str(r["id"]), SLOT) or {}, _say().later_why_interrupted)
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
