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


def _rows(states: tuple = ("waiting",), *, strict=False) -> list[dict]:
    return [r for r in _ts().tasks_where(states=states, modes=("scheduled", "recurring"), visible_only=False, limit=500, strict=strict)
            if str(r.get("origin") or "") == _l.ORIGIN]


def _job_of(row: dict) -> str:
    return str((row.get("schedule") or {}).get("job") or "")


def claim(ev: dict) -> dict | None:
    """The router's claimant for `cron.due`: the scheduled row whose clock this is, still waiting — or None."""
    key = str((ev or {}).get("key") or "")
    return next((r for r in _rows(strict=True) if key and _job_of(r) == key and r.get("waiting_for") == _l.TIME), None)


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
    """The row's time came: taken ONCE (a second `cron.due` or the boot pass finds it taken). A one-shot reached more
    than `LATE_S` after its time (the agent was off) follows its `if_late` (`late`); a repetition past its life ends;
    else what it DOES runs — a `say` row's sentence, a `goal` row's fire, an `act` row's held act."""
    from nucleo import circuit
    ts = _ts()
    if not ts.task_claim(uid, "waiting", "running"):
        return {"ok": False, "error": "taken"}               # a second cron.due, or the boot pass: never twice
    now = time.time() if now is None else now
    row, art = ts.task_get(uid) or {}, ts.artifact_get(uid, _l.SLOT) or {}
    late = now - float(art.get("at") or row.get("due_at") or now)
    late = late if row.get("mode") != "recurring" and late > _l.LATE_S else 0.0    # a one-shot missed while off
    if late and (was := _l.missed(uid, row, art, late)) is not None:
        return was
    if row.get("lives_until") and now > float(row["lives_until"]):
        return _lived_out(uid, row)
    if art.get("does") in ("say", "goal"):
        return await (_fire_say(uid, row, art, now, late) if art["does"] == "say" else _fire_goal(uid, row, art, now))
    retained = art.get("retained") or {}
    if not retained.get("action"):
        circuit.settle(row=uid, state="failed", why="no_act_held")
        return {"ok": False, "error": "no act"}
    from nucleo.cli.worker_api_retained import _run_retained
    entry = {"uid": uid, "task_id": uid, "retained": retained, "answer": "",
             _l.SLOT: {"approved": art.get("approved"), "payload": retained.get("payload")}}
    res = await _run_retained(entry, record(uid))            # its provenance is read there, for every caller
    if isinstance(res, dict) and res.get("outcome") == "already":     # nothing left to do: it already is so
        circuit.settle(row=uid, state="done", outcome=str(row.get("title") or ""))
        return res
    if isinstance(res, dict) and res.get("outcome") == "asked_again":
        _push(uid, str(row.get("title") or ""))             # the recount asked on the row: ONE question, said
        return res
    if isinstance(res, dict) and res.get("ok"):
        if not entry.get("followed"):                       # a send is followed to its receipt, which ends the row
            circuit.settle(row=uid, state="done", outcome=str(row.get("title") or ""))
        else:                                               # no session: its last receipt is the row's end
            __import__("nucleo.request.errand_end", fromlist=["x"]).no_session(uid)
        _l._event("✅ a scheduled task ran", str(row.get("title") or ""), uid)
        return res
    why = str((res or {}).get("message") or (res or {}).get("error") or "it did not run")   # his words first
    return needs_you(uid, row, art, why)


async def _fire_say(uid: str, row: dict, art: dict, now: float, late: float = 0.0) -> dict:
    """A fixed sentence for him, through the one notice door with no model, keyed `(row, revision, instant)`: the same
    fire never reaches him twice, and a fire of an old revision is never said as the new one's."""
    from nucleo.pulse import notices
    rev, text = int((art.get("runs") or {}).get("rev") or 1), str(art.get("say") or "")
    if late:                                                    # missed while off: told late, saying how late
        text = _l._say().later_said_late.format(minutes=round(late / 60), say=text)
    got = await notices.notify(str(row.get("title") or "zaelar"), text, kind="reminder",
                               key=f"{_l.ORIGIN}:{uid}:{rev}:{int(now // 60)}",
                               detail={"task_id": uid, "origin": _l.ORIGIN, "interrupts": "rule"})
    return rest(uid, row, art, now, ok=bool(got.get("id") or got.get("channel")), result=str(art.get("say") or ""))


async def _fire_goal(uid: str, row: dict, art: dict, now: float) -> dict:
    """A `goal` row's fire is fresh work (`run_goal`): its goal is an order to the agent, never spoken as a notice."""
    from nucleo.circuit import later_goal
    if (art.get("form") or {}).get("kind") == later_goal.RECIPE:      # F3: its first run chose a recipe
        return await later_goal.run_recipe(uid, row, art, now)
    return later_goal.run_goal(uid, row, art, now)


def rest(uid: str, row: dict, art: dict, now: float, *, ok: bool, result: str, why: str = "", first: bool = False,
         runs: dict | None = None, pending: bool = False, form: str = "", fallback: str | None = None,
         energy: float | None = None) -> dict:
    """After a fire: what it did written on the row (`runs`); one instant ends, a repetition waits for its next time.
    `first` (a `goal` row's run at creation): written and told, its state untouched — the clock has not rung.
    `pending` (a run whose worker started, or one skipped): no result yet — the last one stays, and its worker's end
    writes the new one (`later_goal.ended`), which is also when a one-off `goal` row closes."""
    from nucleo import circuit
    runs = {**(art.get("runs") or {}), "fire_count": int((art.get("runs") or {}).get("fire_count") or 0) + 1,
            "last_fired": int(now), **({} if pending else {"last_ok": ok, "last_result": result[:240]}),
            **({"last_why": why} if why else {}), **(runs or {})}
    _ts().artifact_put(uid, _l.SLOT, {**art, "runs": runs})
    if not first and row.get("mode") == "recurring":
        _ts().task_claim(uid, "running", "waiting")
    elif not first and not (pending and ok):
        circuit.settle(row=uid, state="done" if ok else "failed", outcome=result[:240])
    form = form or ("worker" if art.get("does") == "goal" else "")
    _l._event("⏰ a scheduled task fired", f"{row.get('title') or ''} · {result[:120] or why}", uid, ok=ok,
              does=art.get("does"), rev=int(runs.get("rev") or 1), instant=int(now), fire=runs["fire_count"],
              outcome=("started" if pending else "ok") if ok else (why or "failed"), form=form, fallback=fallback,
              energy=energy, first=first,
              worker=runs.get("worker") if art.get("does") == "goal" and form != "recipe" or fallback else None,
              skipped=runs.get("skipped", 0))
    return {"ok": ok, "task": uid, "fire": runs["fire_count"], **({"error": why} if why else {})}


def _lived_out(uid: str, row: dict) -> dict:
    """Past its life: the row ends as done (it lived what it was given) and takes its clock."""
    from nucleo import circuit
    from nucleo.pulse import scheduler
    circuit.settle(row=uid, state="done", why="lived_out", outcome=str(row.get("title") or ""))
    if (job := _job_of(row)) and scheduler.is_pending(job):
        scheduler.cancel(job, key=f"{_l.ORIGIN}:{uid}")                     # the row is the registry: its clock goes with it, read back
    _l._event("⌛ a scheduled task lived out", str(row.get("title") or ""), uid, lives_until=row.get("lives_until"))
    return {"ok": False, "error": "lived_out", "task": uid}


def needs_you(uid: str, row: dict, art: dict, why: str) -> dict:
    """The act is not run and asks nothing that expires: the row waits for his answer, with the reason, and one notice
    says what was not done and why. His later yes runs the held act through the normal answer door."""
    from nucleo.request import consent_ask
    retained = art.get("retained") or ({"action": _l.GOAL_RUN, "payload": {}} if art.get("does") == "goal" else {})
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
        said = notices.notify("zaelar", text, task_id=uid, carry=False)
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(said, loop)
        else:                                         # no engine loop: this thread's, or one of its own
            asyncio.get_running_loop().create_task(said) if _running() else asyncio.run(said)
    except Exception as e:  # noqa: BLE001 — the question is on the row and on screen; only the push failed
        logger.warning(f"later: the notice of {uid} was not pushed ({e!r})")


def _running() -> bool:
    import asyncio
    return asyncio._get_running_loop() is not None       # the documented no-raise read of the running loop


def job_moved(entry: dict) -> None:
    """The scheduler moved a task's clock (`scheduler._board`): a clock cancelled from outside (his «cancel that» on
    the job) cancels its row — the row is the registry, never left waiting for a clock that will not ring."""
    d = (entry or {}).get("detail") or {}
    key = str(d.get("key") or "")
    if str(entry.get("status") or "pending") == "pending" or not key.startswith(f"{_l.ORIGIN}:"):
        return
    if d.get("last_fired") and (d.get("schedule") or {}).get("type") == "once":
        return                                    # one instant closed by its own ring: its fire ends the row
    uid = key.split(":", 1)[1]
    row = _ts().task_get(uid) or {}
    if _job_of(row) != str(entry.get("id") or "") and _job_of(row):
        return                                    # an OLD clock of the row (`task_change` wrote the new one first)
    if str(row.get("state") or "") in ("waiting", "running"):      # a row mid-fire too: it never comes back to rest
        from nucleo import circuit
        circuit.settle(row=uid, state="cancelled", why="withdrawn")


def on_ended(ev: dict) -> None:
    """`task.ended`: a scheduled row that ended (cancelled on the board, failed) takes its clock with it."""
    uid = str((ev or {}).get("task_id") or "")
    if not _l.is_timed(uid):
        from nucleo.circuit import later_goal       # a run's worker that ended: its outcome on its row
        return later_goal.ended(uid)
    job = _job_of(_ts().task_get(uid) or {})
    from nucleo.pulse import scheduler
    if job and scheduler.is_pending(job):
        scheduler.cancel(job, key=f"{_l.ORIGIN}:{uid}")
    ret = (_ts().artifact_get(uid, _l.SLOT) or {}).get("retained") or {}
    _l.tell_card(str(ret.get("action") or ""), ret.get("payload"))   # its card's strip no longer shows it


def reconcile(now: float | None = None) -> dict:
    """At boot (C3/C4): the row is the registry. Every row waiting for its time has its clock (rebuilt from the row's
    own spec), every task clock has its live row (an orphan is dropped), and a row a crash left running is never run
    twice: a held act needs him; a `say`/`goal` fire waits for its next time (its delivery key says none twice)."""
    from nucleo.pulse import scheduler
    now = time.time() if now is None else now
    out = {"clock": 0, "dropped": 0, "needs_you": 0}
    rebuilt, dropped = [], []
    cut = []
    for r in _rows(("running",)):
        if (_ts().artifact_get(str(r["id"]), _l.SLOT) or {}).get("does") in ("say", "goal"):
            _ts().task_claim(str(r["id"]), "running", "waiting")
        else:
            cut.append(r)
    live = {str(r["id"]) for r in _rows(("waiting", "running"))}   # waiting for his answer or cut mid-act: alive too
    for r in _rows():
        if r.get("waiting_for") == _l.TIME:
            if _rebuilt(r, now):
                out["clock"] += 1
                rebuilt.append(str(r["id"]))
    for j in scheduler.list_jobs(active_only=True):
        if str(j.get("origin") or "") == _l.ORIGIN and str(j.get("key") or "").split(":", 1)[-1] not in live:
            if scheduler.cancel(str(j["id"]), key=j.get("key") or ""):
                out["dropped"] += 1
                dropped.append(str(j["id"]))
    for r in cut:
        needs_you(str(r["id"]), r, _ts().artifact_get(str(r["id"]), _l.SLOT) or {}, _l._say().later_why_interrupted)
        out["needs_you"] += 1
    for r in _rows():                             # a one-shot missed while the agent was off: its `if_late`, now —
        art = _ts().artifact_get(str(r["id"]), _l.SLOT) or {}      # through `fire`, so never twice
        if r.get("mode") != "recurring" and r.get("waiting_for") == _l.TIME and \
                float(art.get("at") or r.get("due_at") or now) + _l.LATE_S < now:
            on_claimed(r, {}, now)
            out["late"] = out.get("late", 0) + 1
    if rebuilt or dropped or cut:                 # what the boot found and did — nothing to say when all agreed
        _l._event("🔧 scheduled clocks reconciled", f"rebuilt {len(rebuilt)} · dropped {len(dropped)} · cut {len(cut)}",
                  "", rebuilt=rebuilt, dropped_jobs=dropped, needs_you=[str(r["id"]) for r in cut])
    return out


def _rebuilt(row: dict, now: float) -> int:
    """The row's clock, written again if it is missing — from the row: a repetition from its spec, one instant at its
    time (or a minute from now when that passed). 1 when a clock was written."""
    from nucleo.pulse import scheduler
    if scheduler.is_pending(_job_of(row)) is True:
        return 0
    art = _ts().artifact_get(str(row["id"]), _l.SLOT) or {}
    src = (art.get("runs") or {}).get("migrated_from")
    if src and scheduler.is_pending(int(src)) is True:
        return 0       # a migration cut before re-keying: its source clock still rings it; the next migration adopts it
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(max(float(art.get("at") or row.get("due_at") or now), now + 60)))
    spec = str(art.get("when") or "") if row.get("mode") == "recurring" else stamp
    job = scheduler.once("", spec or stamp, name=str(row.get("title") or ""), key=f"{_l.ORIGIN}:{row['id']}", origin=_l.ORIGIN)
    if (job or {}).get("ok"):
        waits.parked(str(row["id"]), {**(row.get("schedule") or {}), "job": int(job["id"])})
        return 1
    return 0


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
