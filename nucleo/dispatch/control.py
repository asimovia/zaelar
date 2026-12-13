"""What the turn does to a running errand: inject a refinement, cancel, pause, resume, stop all.
Every package name is read through `_d`, so a patch of `dispatch.<name>` reaches the code here."""
from __future__ import annotations

import asyncio

from loguru import logger

from nucleo import dispatch as _d
from nucleo.workers import ended as _ended


def _schedule_auto_resume(rec, req: str, resume: dict) -> None:
    """V2-049: an incomplete web operation goes on by itself after a brief pause (without an operator nudge) — on its
    OWN row, through the one relauncher: the same tab and the same CLI session (`resume`), never a new errand matched
    back by its words. `resume["count"]` caps the chain if something is genuinely broken."""
    async def _later() -> None:
        try:
            await asyncio.sleep(5.0)
            from nucleo.workers.relay import relaunch
            tid = relaunch(rec, "web_resume", request=req, resume=dict(resume))
            from voice.observer import emit
            emit("task", "resume", role="system", text=req[:120],
                 extra={"id": str(tid), "uid": str(getattr(rec, "uid", "") or ""), "nav_task": resume.get("nav_task", ""),
                        "reason": "reanuda gestión web incompleta (no re-lanza de cero)"})
            logger.info(f"dispatch: AUTO-RESUME de gestión web incompleta: {req[:80]}")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"dispatch: auto-resume falló: {e}")
    try:
        asyncio.create_task(_later())
    except Exception:
        pass


# ── inyeccion (↓) ────────────────────────────────────────────────────────────────────────────────────────
async def inject(which: str, message: str, *, his: bool = False) -> list[str]:
    """Inject `message` into the session(s) `which` resolves to; returns the injected tids (V2-029, §v3·G). `which`
    an id that names an open task ROW goes to that row (`to_row`), never through the phrase match over sessions.
    `his`: they are HIS words (`relay_his_words`); our own note is written as the engine's (`system`)."""
    message = str(message or "").strip()     # one spelling for the RAM queue and the row (their dedupe compares it)
    row = _open_row(which)
    if row is not None:
        return await to_row(row, message, his=his)
    source = "operator" if his else "system"
    done = []
    for tid in _d.resolve_sessions(which):
        r = _d._SESSIONS.get(tid)
        if r and await _push(tid, r, message, source, write=True):
            done.append(tid)
    return done


async def _push(tid, r, message: str, source: str, *, write: bool) -> bool:
    """One session record takes the line: on its ROW first (the RAM queue may be served while we yield, and the row must
    know it then), then its process — or, still QUEUED (no process), pending on the record, piggybacked on the worker's
    first contact (§v3·H)."""
    try:
        from nucleo.workers import task_record
        if write:
            task_record.said(str(getattr(r, "uid", "") or ""), message, source)
        if r.session:
            await r.session.inject(message)
        else:
            from nucleo.workers.session import Inject
            r.injects.append(Inject(text=message, ts=_d.time.time(), source=source))
        _d._sheets.recheck_rows(getattr(r, "sheet", ""), message, relayed=True)   # V2-782 T3.3: our words, not his
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning(f"dispatch: inject a {tid} falló: {e}")
        return False


def _open_row(which) -> dict | None:
    """The open task `which` names by its id (a uid, or the `#n` the caller resolved to one) in a lane a session carries
    (`sweep.CARRIED`), or None: an errand or the conversation's own order is not reached by this door."""
    from nucleo import queue
    from nucleo.circuit import ledger
    from nucleo.queue import sweep
    row = ledger.store().task_get(str(which or "").strip()) if which else None
    return row if row and row.get("owner") in sweep.CARRIED and row.get("state") not in queue.ARCHIVED else None


async def to_row(row: dict, message: str, *, his: bool) -> list[str]:
    """Words to a task by its ROW (V2-941 Q4): written on the row first, always (`said_mid_task`, with their author).
    A session of the row takes them as before; none, and nothing else carries it — HIS words bring it back by id
    (`queue/sweep.bring_back`: one rule, here at once and in the sweep for words written inside the carrier's grace),
    and the new worker reads them from the row. A waiting row (its died-worker pause, a time, a reply) only gets them
    written: what it waits for resumes it. Our own note never relaunches a row. Returns the session ids that took them
    (`resumed` when it was brought back)."""
    from nucleo.queue import sweep
    from nucleo.workers import task_record
    uid, source = str(row["id"]), "operator" if his else "system"
    task_record.said(uid, message, source)
    keys = [k for k, r in list(_d._SESSIONS.items()) if str(getattr(r, "uid", "") or "") == uid]
    if keys:
        return [k for k in keys if await _push(k, _d._SESSIONS[k], message, source, write=False)]
    return ["resumed"] if his and sweep.bring_back(row, _d.unclosed_uids()) else []   # the one rule, at once


def take_pending_injects(tid) -> list[dict]:
    """Piggyback: worker_api the calls al responder a a bridge → entrega the inyecciones pending (§v3·H).
    Lee the RECORD (no the session): also entrega it inyectado mientras the task esperaba in the cola of the pool."""
    r = _d._SESSIONS.get(str(tid))
    if not r:
        return []
    out = []
    for inj in r.injects:
        if inj.state == "pending":
            inj.state = "delivered"
            out.append({"text": inj.text, "source": getattr(inj, "source", "operator")})   # its author (V2-886 fila 9)
    from nucleo.workers import task_record       # …and his lines that outlived the RAM queue (a restart, a resume)
    return out + task_record.take(str(getattr(r, "uid", "") or ""), out)


# ── MATAR (with cortesia) ─────────────────────────────────────────────────────────────────────────────────
def cancel_session(tid, *, reason: str = "operator") -> bool:
    """Mata a session: cancela su asyncio.Task (→ the backend mata the grupo of procesos) and purge record +
    chip + state of inmediato (reflejo instantaneo). Idempotente."""
    key = str(tid)
    r = _d._SESSIONS.get(key)
    if not r:
        return False
    if r.session:
        try:
            asyncio.ensure_future(r.session.stop(reason=reason))
        except Exception:
            pass
    if r.task and not r.task.done():
        try:
            r.task.cancel()
        except Exception:
            pass
    _d._SESSIONS.pop(key, None)
    try:
        from nucleo.cli import worker_api
        worker_api.purge_task(key)   # §v3·L: el loop no debe relatar la pregunta de un muerto
    except Exception:
        pass
    met = str(getattr(r, "settled", "") or "")      # V2-831 T-29: his decision met its goal — an end, not a kill
    if met:
        _d.record_phase(r, _settled_phase(met))
    try:
        from voice.observer import emit
        _tx = {"trace": r.trace_id, "span": f"worker:{key}"} if r.trace_id else {}   # V2-044
        if met:
            emit("task", "settled", text=met[:120], role="system", extra={"id": key, "goal": (r.goal or "")[:120], **_tx})
        else:
            emit("task", "cancel", text=(r.label or r.goal or "")[:120], role="system",
                 extra={"id": key, "goal": (r.goal or "")[:120], **_tx})
        emit("task", "end", extra={"id": key, "ok": bool(met), **_tx})
    except Exception:
        pass
    _d.sync_state()
    return True


def _settled_phase(words: str) -> str:
    """The process line of a settled errand, in his language."""
    line = __import__("i18n.langs", fromlist=["langs"]).current_language().errand_settled_phase or "{words}"
    return line.format(words=words[:160])


def row_of(key: str) -> str:
    """The `tasks` row `key` names: a row id, or a live worker's session id (the phone's chip). "" for neither."""
    from nucleo.circuit import ledger
    k = str(key or "").strip()
    return k if k and ledger.store().task_get(k) is not None else str(getattr(_d._SESSIONS.get(k), "uid", "") or "")


def cancel_row(uid: str, *, why: str = "stopped", by: str = "him", outcome: str = "") -> str:
    """HIS stop from the screen (V2-852 T07, R2): the row's live workers are told to stop and the row ends `cancelled`
    through `circuit.settle`, a wait with no worker too. Returns the row's state now; "" when there is no such row."""
    from nucleo import circuit
    from nucleo.circuit import ledger
    row = ledger.store().task_get(str(uid or ""))
    if row is None or str(row.get("state") or "") in ledger.ENDINGS:
        return str((row or {}).get("state") or "")
    from nucleo.circuit import later
    if later.mine(row):                 # a timed row: the row and its clock, its state read back (INI-090 S1)
        return str(later.stop(str(uid)).get("state") or "")
    recs = [(k, r) for k, r in _d._SESSIONS.items() if str(getattr(r, "uid", "") or "") == str(uid)]
    # V2-968 C8: a stop that finds it never started (still pending, or every worker of it still held by the gate) ends
    # it «withdrawn before it ran» — never read as a stop of work in course, whose part done stands
    if why == "stopped" and (row.get("state") == "pending" or (recs and all(getattr(r, "held", "") for _k, r in recs))):
        why = "withdrawn"
    for k, r in recs:
        r.status = "cancelled"          # its finish path closes the row as the cancel it is, never a failure
        _d.cancel_session(k, reason="operator")
    circuit.settle(row=str(uid), state="cancelled", why=why, by=by, outcome=outcome)
    return "cancelled"


def pause_row(uid: str, *, go_on: bool = False) -> str:
    """HIS pause of one task and his «go on» (V2-941 Q5): signals of his on its ROW, the process following the row. A
    pause is the wait for HIM — the wait for his answer, with no question (its period, its closing line, its sweep) —
    and a live session of the row ends the way the host's stop ends one (`ended.PAUSED`: nothing of an ending runs,
    what it produced is kept). «Go on» is `back`, and with no session of the row it is resumed by id (`resume_soon`), as
    an answer resumes it. Only a task of a lane a session carries; a row that waits for something else is refused.
    Returns "" when done, else why not (`not_open` · `not_paused` · `waits_for:<what>`)."""
    from nucleo import queue
    from nucleo.circuit import ledger, waits
    from nucleo.queue import sweep
    from nucleo.workers import ended
    row = ledger.store().task_get(str(uid or ""))
    if not row or row.get("owner") not in sweep.CARRIED or row.get("state") in queue.ARCHIVED:
        return "not_open"
    uid = str(row["id"])
    recs = [r for r in list(_d._SESSIONS.values()) if str(getattr(r, "uid", "") or "") == uid]
    paused = ended.paused(row)
    if go_on:
        if not paused:
            return "not_paused"
        queue.signal(uid, "back", by="him")
        if not recs:
            _on_loop(lambda: __import__("nucleo.cli.worker_api_resume", fromlist=["x"]).resume_soon(
                uid, {"paused": True}, src="his_go_on"))
        return ""
    if row.get("state") == queue.WAITING:
        return f"waits_for:{row.get('waiting_for') or 'something'}"
    queue.signal(uid, "wait", by="him", waiting_for=waits.USER_ANSWER,   # until when: the answer's own period
                 deadline=int(_d.time.time() + waits.answer_wait_s()))
    for r in recs:
        if r.session:                       # its process ends the way the host's stop ends one; the row waits for him
            _on_loop(lambda s=r.session: s.stop(reason=ended.PAUSED))
    return ""


def _on_loop(fn) -> None:
    """Run `fn` on the registry's loop (a session stops there; a resume is born there), from whatever thread asks; a
    coroutine it returns is run there too. With no loop running (a test, the boot), here and now."""
    loop = getattr(_d, "_LOOP", None)

    def run():
        out = fn()
        if asyncio.iscoroutine(out):
            asyncio.ensure_future(out)
    if loop is not None and loop.is_running():
        loop.call_soon_threadsafe(run)
    elif asyncio.iscoroutine(out := fn()):
        asyncio.run(out)


def cancel_all(*, reason: str = "reset") -> int:
    n = 0
    for k in list(_d._SESSIONS.keys()):
        if _d.cancel_session(k, reason=reason):
            n += 1
    return n


# ── V2-065 (2026-07-23): PAUSE ≠ kill — the operator's ⏻. Unlike `cancel_all` (irreversible, Reset), this freezes
# live workers (SIGSTOP, `workers/base.py::pause`); `resume_all()` continues them. A backend that cannot pause
# returns False and nothing breaks. Best-effort, synchronous.
def pause_all() -> int:
    n = 0
    for r in _d._SESSIONS.values():
        if r.status not in _d.LIVE_SESSION_STATES or not r.session:
            continue
        try:
            if r.session.pause():
                n += 1
        except Exception as e:  # noqa: BLE001
            logger.warning(f"pause_all: worker {r.task_id} falló al pausar: {e}")
    if n:
        _d.sync_state()
    return n


def resume_all() -> int:
    n = 0
    for r in _d._SESSIONS.values():
        if not r.paused or not r.session:
            continue
        try:
            if r.session.resume():
                n += 1
        except Exception as e:  # noqa: BLE001
            logger.warning(f"resume_all: worker {r.task_id} falló al reanudar: {e}")
    if n:
        _d.sync_state()
    return n


async def stop_all_async(*, grace: float = 2.0) -> int:
    """Apagado ORDENADO of the lifespan (§v3·L): for the backends waiting su cierre (killpg) ANTES of tumbar the
    loop. Devuelve how many sessions habia."""
    recs = list(_d._SESSIONS.values())
    for r in recs:
        if r.session:
            try:
                await r.session.stop(grace=grace, reason=_ended.SHUTDOWN)   # not his cancel (V2-877 #2)
            except Exception:
                pass
        if r.task and not r.task.done():
            r.task.cancel()
    n = len(recs)
    _d._SESSIONS.clear()
    return n
