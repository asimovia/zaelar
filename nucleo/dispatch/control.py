"""What the turn does to a running errand: inject a refinement, cancel, pause, resume, stop all.
Every package name is read through `_d`, so a patch of `dispatch.<name>` reaches the code here."""
from __future__ import annotations

import asyncio

from loguru import logger

from nucleo import dispatch as _d
from nucleo.workers import ended as _ended, task_record


def _schedule_auto_resume(rec, req: str, resume: dict) -> None:
    """Continue the failed web session only while its timer still owns the row."""
    from nucleo import queue
    from nucleo.circuit import ledger
    from nucleo.request import send_receipt
    from nucleo.workers import relay
    from voice.observer import emit
    uid = rec.uid

    async def _later() -> None:
        try:
            await asyncio.sleep(5.0)
            # Even a reopen followed by another failure retires this timer. Keep the
            # check and publication together, never hold the queue while sleeping.
            with queue._lock:
                row = ledger.get(uid) or {}
                reason = ""
                if queue.deferred.get(uid) is not asyncio.current_task() or row.get("state") != "failed":
                    reason = "superseded"
                elif rec.native_sid and row.get("session_id") not in (None, "", rec.native_sid):
                    reason = "session_changed"
                elif send_receipt.owns_the_verdict(uid):
                    reason = "receipt"
                elif not relay.tries_left(rec):
                    reason = "limit"
                if reason:
                    emit("task", "resume_skipped", role="system", extra={"uid": uid, "reason": reason})
                    return
                tid = relay.relaunch(rec, "web_resume", request=req, counts=False, resume=dict(resume),
                                     caller_reports_refusal=False)
            emit("task", "resume", role="system", extra={"id": str(tid), "uid": uid, "nav_task": resume.get("nav_task", "")})
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"dispatch: web resume failed: {type(exc).__name__}")

    with queue._lock:
        if uid and uid not in queue.deferred:
            queue.deferred[uid] = asyncio.get_running_loop().create_task(_later())


# ── inyeccion (↓) ────────────────────────────────────────────────────────────────────────────────────────
async def inject(which: str, message: str, *, his: bool = False) -> list[str]:
    """Route an explicit row by id before matching sessions. Keep operator and system authorship distinct."""
    message = str(message or "").strip()     # one spelling for the RAM queue and the row (their dedupe compares it)
    row = _open_row(which)
    if row is not None:
        return await to_row(row, message, his=his)
    source = "operator" if his else "system"
    done, written = [], {}
    for tid in _d.resolve_sessions(which):
        if r := _d._SESSIONS.get(tid):
            uid = str(getattr(r, "uid", "") or "")
            if uid not in written:
                written[uid] = task_record.said(uid, message, source)
            if await _push(tid, r, message, source, written[uid]):
                done.append(tid)
    return done


async def _push(tid, r, message: str, source: str, line) -> bool:
    """Record the line before yielding. Queue it on the record until the worker makes contact."""
    try:
        if source == "operator" and getattr(r, "uid", "") and not line:
            return False
        options = {"intervention": line} if line and line.get("id") else {}
        if r.session:
            await r.session.inject(message, source=source, **options)
        else:
            from nucleo.workers.session import Inject
            r.injects.append(Inject(text=message, ts=_d.time.time(), source=source, **options))
        _d._sheets.recheck_rows(getattr(r, "sheet", ""), message, relayed=True)   # V2-782 T3.3: our words, not his
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning(f"dispatch: inject a {tid} falló: {e}")
        return False


def _open_row(which) -> dict | None:
    """Resolve an open row by id only in a lane carried by a session."""
    from nucleo import queue
    from nucleo.circuit import ledger
    from nucleo.queue import sweep
    row = ledger.store().task_get(str(which or "").strip()) if which else None
    return row if row and row.get("owner") in sweep.CARRIED and row.get("state") not in queue.ARCHIVED else None


async def to_row(row: dict, message: str, *, his: bool) -> list[str]:
    """Write first. Only operator input can revive an unattended row. Waiting rows keep their own trigger."""
    from nucleo.queue import sweep
    uid, source = str(row["id"]), "operator" if his else "system"
    line = task_record.said(uid, message, source)
    if his and not line:
        return []
    keys = [k for k, r in list(_d._SESSIONS.items()) if str(getattr(r, "uid", "") or "") == uid]
    if keys:
        return [k for k in keys if await _push(k, _d._SESSIONS[k], message, source, line)]
    return ["resumed"] if his and sweep.bring_back(row, _d.unclosed_uids()) else []   # the one rule, at once


def take_pending_injects(tid) -> list[dict]:
    """Include input received while the worker was queued."""
    r = _d._SESSIONS.get(str(tid))
    if not r:
        return []
    return task_record.pending(r)


# ── MATAR (with cortesia) ─────────────────────────────────────────────────────────────────────────────────
def cancel_session(tid, *, reason: str = "operator") -> bool:
    """Cancel the backend and clear the session and its chip immediately. Safe to repeat."""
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
    r.status = "cancelled"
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
    """Pause a carried task without losing its work. Resume by id only from a manual pause.
    Return an empty string on success or the reason the row refused the transition."""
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
        reviewed = ended.pause_evidence(row, resume=True)
        if not queue.signal(uid, "back", by="him", **reviewed):
            return "not_paused"
        if reviewed or not recs or any(getattr(r, "parked", False) and r.waiting_on == waits.USER_ANSWER for r in recs):
            from nucleo.dispatch import registry
            _on_loop(lambda: registry.resume_paused(uid))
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
    """Run on the registry loop when available, otherwise locally."""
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
