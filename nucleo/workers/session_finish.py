"""Worker endings, delivery and settlement. One notice per close (task_record.owes_death_notice)."""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nucleo.workers.session import SessionRecord

from loguru import logger

from nucleo import circuit, process_view as _process_view   # module level, like the next: lazily inside an ending it hung
from nucleo.circuit import breadth as _breadth   # module level: imported lazily inside a worker's ending it hung


def retire_after_question(rec):
    """The old provider is local to this session. Never look up a successor by task id."""
    session = rec.session
    backend = getattr(session, "_b", None)
    if backend is None or getattr(session, "_rec", rec) is not rec:
        return
    retired = getattr(session, "_retired", None)

    async def reap():
        exited = False
        try:
            # Providers allow three seconds for TERM and two for KILL. Bound even a broken waiter.
            async with asyncio.timeout(6.0):
                if not getattr(session, "_stopped", False):
                    session._stopped = True
                    await backend.stop(grace=3.0)
                process = getattr(backend, "_proc", None)
                if process is not None and process.returncode is None:
                    await process.wait()
                exited = process.returncode is not None if process is not None else not getattr(backend, "alive", False)
        except Exception as exc:
            logger.warning(f"worker[{rec.task_id}]: question cleanup failed ({type(exc).__name__})")
        finally:
            rec.question_reap_failed = not exited
            if not exited:
                session._stopped = False
                logger.error(f"worker[{rec.task_id}]: no provider exit receipt after question")
            if retired is not None and not retired.done():
                retired.set_result(exited)

    def schedule():
        session._retiring = asyncio.create_task(reap())

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if retired is not None and retired.get_loop() is not loop:
        retired.get_loop().call_soon_threadsafe(schedule)
    elif loop:
        schedule()


def parked(rec) -> bool:
    """Parked sessions resume by id without relay, verdict or delivery."""
    return bool(getattr(rec, "parked", False)) and getattr(rec, "status", "") != "cancelled"


def died(rec) -> bool:
    """Only an unexpected exit with a resumable session can be retried."""
    return (not getattr(rec, "result_seen", False) and getattr(rec, "status", "") == "running"
            and bool(getattr(rec, "native_sid", "")) and not getattr(rec, "error_class", "")
            and not getattr(rec, "provider_down", None) and not getattr(rec, "context_full", None)
            and not getattr(rec, "handoff", "") and not getattr(rec, "perm_denied", ""))


def _left_its_place(rec) -> bool:
    """Keep the partial result for one retry by id. A second death ends the task."""
    from nucleo.circuit import ledger
    try:
        if ledger.worker_died(rec):
            rec.waiting_on, rec.parked = ledger.WORKER, True
            ledger.kept_result(rec)                   # what it produced so far stays on its task
            return True
    except Exception as e:  # noqa: BLE001 — a row that could not wait ends as before
        logger.warning(f"worker[{rec.task_id}]: died, its row could not wait — {e!r}")
    rec.ok, rec.error_class = False, "died"
    rec.result_summary = rec.result_summary or _s._say().worker_died_twice
    return False


def interrupted(rec) -> bool:
    """Keep the worker's place on host shutdown, never on an operator cancellation."""
    from nucleo.workers import ended
    reason = str(getattr(rec, "stop_reason", "") or "")
    return bool(reason) and not ended.his_cancel(reason) and not getattr(rec, "result_seen", False)


def _kept_for_restart(rec) -> bool:
    """Keep the task and outputs without spending a crash retry. A host stop waits for a worker.
    An explicit pause waits for the operator and only their resume can release it."""
    import time
    from nucleo.circuit import ledger
    from nucleo.workers import ended
    uid = str(getattr(rec, "uid", "") or "")
    his = str(getattr(rec, "stop_reason", "") or "") == ended.PAUSED
    try:
        now = time.time()
        if his and (ledger.store().task_get(uid) or {}).get("state") != "waiting":   # he said go on while it ended:
            rec.waiting_on, rec.parked = "", True                                       # it comes back now, by id
            ledger.kept_result(rec)
            __import__("nucleo.cli.worker_api_resume", fromlist=["x"]).resume_soon(uid, {"paused": True}, src="his_go_on")
            return True
        if not uid or not ledger.waiting(uid, ledger.USER_ANSWER if his else ledger.WORKER, now=now, quiet=True):
            return False
        kept = {"deadline": int(now + ledger.WORKER_RESUME_AFTER_S), "phase": str(getattr(rec, "phase", "") or "")[:160]}
        if not his and not __import__("nucleo.queue", fromlist=["x"]).wrote(uid, "progress", **kept):   # a signal
            ledger.store().task_patch(uid, deadline=kept["deadline"], phase=kept["phase"])
        rec.waiting_on, rec.parked = ledger.USER_ANSWER if his else ledger.WORKER, True
        ledger.kept_result(rec)
        return True
    except Exception as e:  # noqa: BLE001 — a row that could not wait ends as before
        logger.warning(f"worker[{rec.task_id}]: stopped by the host, its row could not wait — {e!r}")
        return False


async def _finish(self) -> None:
    from nucleo.workers import ended
    rec = self._rec
    try:
        # Recovery runs before the final check. A withdrawn goal must not spawn another worker.
        if circuit.goal_withdrawn(rec):
            rec.parked = False
            _done(self, rec)
        elif parked(rec) and getattr(rec, "yielding", False):
            rec.status = "running"  # the queue owns the move back after cleanup, even on provider EOF
            self._bus("worker.yielding", {"id": rec.task_id, "uid": rec.uid})
        elif parked(rec) or (rec.status != "cancelled" and ended.park_reviewed(rec)):
            rec.phase = "waiting"
            event = "worker.park_failed" if getattr(rec, "question_reap_failed", False) else "worker.parked"
            self._bus(event, {"id": rec.task_id, "ask_id": getattr(rec, "parking_question", "") or rec.ask_corr})
        elif interrupted(rec) and _kept_for_restart(rec):
            self._bus("worker.interrupted", {"id": rec.task_id, "uid": str(getattr(rec, "uid", "") or ""),
                                             "reason": str(rec.stop_reason)})
        elif died(rec) and _left_its_place(rec):
            self._bus("worker.died", {"id": rec.task_id, "uid": str(getattr(rec, "uid", "") or "")})
        else:
            await _ending(self, rec)
        if getattr(rec, "parked", False):          # its task goes on: the story the panel showed stays on its row
            _process_view.keep(rec)
    finally:
        await _closing(self, rec)


async def _ending(self, rec) -> None:
    # A SESSION THAT RAN OUT OF FUEL PASSES THE BATON — context blown, provider without quota,
    # or the chain capped. `workers/relay.py` owns the three rules and the incidents behind them.
    _s._relay_out_of_fuel(rec, self._RELAY_CAP)
    # V2-776 D2 — …and one that went SILENT gets one fresh start (the count lives in the durable row).
    _s._restart_stalled(rec)

    # V2-241 — A SILENT ENDING AFTER HITTING THE GATE (three measured cases): no delivery, no handoff, but our gate
    # was hit → THAT is what the operator hears; the route is closed here, not a task failure.
    if (not rec.ok and not rec.handoff and rec.perm_denied and rec.status != "cancelled"
            and not rec.result_summary.strip()):
        rec.result_summary = _s._say().worker_command_denied.format(cmd=rec.perm_denied)

    # V2-840 H2 — did it LOOK enough against its brief's own target? One model question, read by the harness below.
    await _breadth.judge(rec)
    # V2-707 F2 — THE HARNESS: a task does not end because the worker SAYS it ended.
    _s._harness(rec, self._RELAY_CAP)
    # Downstream consumers (including the session history) see only the checked public outcome.
    if rec.ok and getattr(rec, "verdict", "") == "unverifiable":
        from nucleo.circuit import ending
        rec.unverified_report, rec.result_summary = rec.result_summary, ending.outcome(rec)

    if rec.status not in ("cancelled",):
        rec.status = "done" if rec.ok else ("relevada" if rec.handoff else "error")
    if rec.ok:
        rec.phase = "terminado"
    else:
        rec.phase = "relevada" if rec.handoff else "sin completar"
    # DELIVERY through voice+UI + [SYSTEM] + memory, except on cancellation (the operator already knows they stopped it).
    if rec.status != "cancelled" and rec.result_summary.strip():
        await _s._deliver(rec)
    _done(self, rec)


def _done(self, rec) -> None:
    self._bus("worker.done", {"id": rec.task_id, "ok": rec.ok, "status": rec.status,
                               "occurrence": f"{rec.uid}:{rec.started}"})


async def _closing(self, rec) -> None:
    from nucleo.workers.task_files import finish_local
    # Cancellation must not discard a charge queued behind other work in the executor.
    _, cancelled = await finish_local(_settle(self, rec))
    if cancelled:
        raise cancelled


async def _settle(self, rec) -> None:
    try:
        await _account(self, rec)
    finally:
        if not self._stopped and not getattr(rec, "question_reap_failed", False):
            try:
                await self._b.stop()
            except Exception:
                pass


async def _account(self, rec) -> None:
    from nucleo.workers import missing_datum, task_record   # its transcript on the row; a hold ends with its session
    task_record.flush(rec)
    missing_datum.clear(rec)
    # Charge even cancelled workers. Cached input is separate. Prefer the actual model over the alias.
    u = self._usage or self._usage_partial or {}
    pt, ct, cached = u.get("input_tokens"), u.get("output_tokens"), u.get("cache_read_input_tokens")
    if pt or ct or cached:
        from nucleo.energy import meter as _energy
        usage = dict(base_url=self._base_url, model=rec.real_model or self._model,
                     prompt_tokens=pt, completion_tokens=ct, cached_tokens=cached)
        # Without the server bridge, the usage POST and renewal need this loop.
        if _energy._loop is not None and _energy._loop.is_running():
            await asyncio.to_thread(_energy.report_worker_usage, **usage)
        else:
            _energy.report_worker_usage(**usage)
    if rec.status != "cancelled":  # dispatch already emitted a cancelled session's end chip
        extra = {k: v for k, v in (("prompt_tokens", pt), ("completion_tokens", ct)) if v is not None}
        if self._model or rec.real_model:
            # Keep the requested alias alongside the actual model for routing diagnostics.
            extra["model"] = rec.real_model or self._model
            if rec.real_model and self._model and rec.real_model != self._model:
                extra["model_requested"] = self._model
        if getattr(self, "_provider", ""):
            extra["provider"] = self._provider      # WHO served it: after a relay, the tier of THIS session
        if rec.ctx_tokens:
            extra["ctx_tokens"] = rec.ctx_tokens
        lbl = ""
        try:
            if self._cost:
                lbl = f"${float(self._cost):.4f}"
        except (TypeError, ValueError):
            pass
        # Keep the raw failure here. Only speech uses operator_safe_summary.
        extra["status"] = "waiting" if parked(rec) else str(rec.status or "")
        if parked(rec) and getattr(rec, "yielding", False):
            extra["status"] = "yielding"
        elif parked(rec):
            lbl = f"{lbl} · " + ("died, resumed by id" if rec.waiting_on == "worker" else "waiting for his answer")
            lbl = lbl.strip(" ·")
        elif rec.handoff:
            # A relay deliberately leaves the summary empty.
            extra["handoff"] = rec.handoff
            lbl = f"{lbl} · relevada: {rec.handoff}".strip(" ·")
        elif not rec.ok:
            why = " ".join(str(rec.result_summary or "").split())[:200]
            lbl = f"{lbl} · {why}".strip(" ·") if why else (lbl or str(rec.status or "sin completar"))
        self._emit_chip("end", label=lbl, ok=rec.ok or parked(rec), extra=extra)


async def _deliver(rec: "SessionRecord") -> None:
    """Delivers the result: at most one line of the out-of-turn mouth on the task's row (voice when he is there, his phone
    when not, once) + memory (sole writer). V2-851 F2: the brain note beside it said the same news twice."""
    summary = _s.operator_safe_summary(rec.result_summary)
    if not summary:
        return
    # MEMORY: written once, through the one gate (`writer.admits`) — by the row's close (`ledger.remembered`), or HERE
    # for a session that has no row to close (its close has nothing to write it on): never both, never a failure.
    if rec.ok and not str(getattr(rec, "uid", "") or ""):
        from nucleo.memory_agent import writer as _mw
        await _mw.result_of_a_rowless_session(rec, summary)
    verdict = str(getattr(rec, "verdict", "") or "")
    if rec.ok and verdict == "met":
        try:
            import rules
            if rules.value(rules.path(surface="voice"), "notify_on_task_success") is False:
                return
        except Exception as exc:  # noqa: BLE001 — only an explicit preference can silence the notice
            logger.warning(f"worker[{rec.task_id}]: could not read completion preference: {exc}")
    try:
        from nucleo.pulse import notices as _notices     # V2-796: voice when he is there, his phone when not, once
        from nucleo.workers import spoken_delivery as _sd
        _row = str(getattr(rec, "uid", "") or rec.task_id)     # the ROW, never the boot-local number (V2-852 I1)
        _line = await _sd.line(rec.goal, summary, ok=rec.ok, verdict=verdict,
                               row=str(getattr(rec, "uid", "") or "")) or summary
        # one notice per CLOSE, not per row: a row parked for a quota and then delivered by its next worker has two —
        # keyed by the session's start instant (the boot-local worker number repeats after a restart)
        _close = int(float(getattr(rec, "started", 0) or 0) * 1000) or rec.task_id
        # …but a task of the queue ends ONCE, whatever relaunched it: its line is keyed by its row alone (INI-078 Q-8)
        _key = f"notice:{_row}:done" if getattr(rec, "queued", False) else f"notice:{_row}:{_close}"
        if circuit.goal_withdrawn(rec):  # His decision can arrive while the voice line is composed.
            return
        await _notices.notify("zaelar", _line, kind="done", key=_key, task_id=_row)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"worker[{rec.task_id}]: entrega proactiva falló: {e}")


# Last, so importing this part on its own finds its own names defined when `session` imports it back (a cycle).
from nucleo.workers import session as _s  # noqa: E402
