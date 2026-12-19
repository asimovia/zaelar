"""How a worker session ENDS: relay, restart, the harness verdict, the delivery through voice and UI (ONE
notice per close: a failure with nothing to say is the death's question, `task_record.owes_death_notice`). Part of nucleo.workers.session (names through _s)."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nucleo.workers.session import SessionRecord

from loguru import logger

from nucleo import process_view as _process_view   # module level, like the next: lazily inside an ending it hung
from nucleo.circuit import breadth as _breadth   # module level: imported lazily inside a worker's ending it hung


def parked(rec) -> bool:
    """Did this session end because it ASKED (V2-851 §3)? Its task waits on its row for his answer and resumes this
    session by id — so nothing of an ending runs: no relay, no harness verdict, no delivery."""
    return bool(getattr(rec, "parked", False)) and getattr(rec, "status", "") != "cancelled"


def died(rec) -> bool:
    """Did the process end WITHOUT finishing — no result, nothing of ours stopped it (cancel, stall, spin, relay, the
    permission gate) — while it had a resumable session (V2-851 §3)? Then it is resumed, not failed."""
    return (not getattr(rec, "result_seen", False) and getattr(rec, "status", "") == "running"
            and bool(getattr(rec, "native_sid", "")) and not getattr(rec, "error_class", "")
            and not getattr(rec, "provider_down", None) and not getattr(rec, "context_full", None)
            and not getattr(rec, "handoff", "") and not getattr(rec, "perm_denied", ""))


def _left_its_place(rec) -> bool:
    """A died worker's row waits for the pulse to resume it by id, its phase and what it produced kept. False when
    it already died once (`attempts`): the ending fails it, saying why."""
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
    """Was this session stopped by the HOST stopping (`ended.SHUTDOWN`), not by him, before it finished (V2-877 #2)?
    Then it is not cancelled: it leaves its place the way a crash does (`_kept_for_restart`)."""
    from nucleo.workers import ended
    reason = str(getattr(rec, "stop_reason", "") or "")
    return bool(reason) and not ended.his_cancel(reason) and not getattr(rec, "result_seen", False)


def _kept_for_restart(rec) -> bool:
    """A worker the host stopped mid-task: its row WAITS on the worker with a deadline, its phase and what it produced
    kept — the state a died worker leaves (`ledger.worker_died`), so the pulse resumes it BY ID when the engine is
    back. Not a death: no `attempts` is spent and no session id is required (a build resumes from its row's goal).
    False when the row cannot wait (gone, or already ended): the ending then runs as before. HIS pause (`ended.PAUSED`,
    V2-941 Q5) leaves it the same way, but waiting for HIM — the wait for his answer, with no question: its period,
    its closing line and its sweep; his «go on» resumes it by id, as an answer does."""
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
    rec = self._rec
    if parked(rec):
        rec.phase = "waiting"
        self._bus("worker.parked", {"id": rec.task_id, "ask_id": str(getattr(rec, "ask_corr", "") or "")})
    elif interrupted(rec) and _kept_for_restart(rec):
        self._bus("worker.interrupted", {"id": rec.task_id, "uid": str(getattr(rec, "uid", "") or ""),
                                         "reason": str(rec.stop_reason)})
    elif died(rec) and _left_its_place(rec):
        self._bus("worker.died", {"id": rec.task_id, "uid": str(getattr(rec, "uid", "") or "")})
    else:
        await _ending(self, rec)
    if getattr(rec, "parked", False):          # its task goes on: the story the panel showed stays on its row
        _process_view.keep(rec)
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
    # `workers/goal.py` carries the rule, the incident and the relay.
    _s._harness(rec, self._RELAY_CAP)

    if rec.status not in ("cancelled",):
        rec.status = "done" if rec.ok else ("relevada" if rec.handoff else "error")
    if rec.ok:
        rec.phase = "terminado"
    else:
        rec.phase = "relevada" if rec.handoff else "sin completar"
    # DELIVERY through voice+UI + [SYSTEM] + memory, except on cancellation (the operator already knows they stopped it).
    if rec.status != "cancelled" and rec.result_summary.strip():
        await _s._deliver(rec)
    self._bus("worker.done", {"id": rec.task_id, "ok": rec.ok, "status": rec.status,
                               "occurrence": f"{rec.uid}:{rec.started}"})


async def _closing(self, rec) -> None:
    from nucleo.workers import missing_datum, task_record   # its transcript on the row; a hold ends with its session
    task_record.flush(rec)
    missing_datum.clear(rec)
    # TOKENS ARE ALWAYS CHARGED, even when CANCELLED (2026-08-13): inside the UI-only `cancelled` `if`, a worker
    # killed by budget was metered at ZERO (704 s, 256 steps, ~$0.20 → 0 Energy). Two concerns, separated.
    u = self._usage or self._usage_partial or {}
    pt, ct = u.get("input_tokens"), u.get("output_tokens")
    # CACHED input is a SEPARATE billable line, not `input_tokens`. Measured against Grok's CLI cost, ignoring it
    # left 29% of the bill out (211k cached vs 74k input). The meter prices it at its own rate.
    cached = u.get("cache_read_input_tokens")
    if pt or ct or cached:
        from nucleo.energy import meter as _energy
        # THE MODEL THAT ACTUALLY RAN (incident 2026-08-18): `claude-opus-4-8[1m]` was `glm-4.7`, billed at Opus
        # prices since tariffs look up BY NAME. The alias prices only when the provider never said.
        _energy.report_worker_usage(
            base_url=self._base_url, model=(rec.real_model or self._model),
            prompt_tokens=pt, completion_tokens=ct, cached_tokens=cached,
        )
    # a CANCELLED session has already emitted its end chip (ok=False) from dispatch.cancel_session — re-emitting
    # here produced TWO contradictory ends (ok=False and ok=True one second later, seen in the 2026-07-14 demo).
    if rec.status != "cancelled":
        # V2-048: the final row carries TOKENS (size chip) + COST + the model — what the task cost.
        extra = {}
        if pt is not None:
            extra["prompt_tokens"] = pt
        if ct is not None:
            extra["completion_tokens"] = ct
        if self._model or rec.real_model:
            # The panel showed the alias, so it LIED about which model ran. The real one wins; the alias is
            # kept beside it, because "what we asked for" is what a routing/config bug is diagnosed from.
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
        # AN ENDING SAYS WHY (V2-237, 2026-08-21): a DEAD worker left `text:""` (harness, `best-plumber-same-day`:
        # the four dead workers said nothing). The RAW text is intentional: this row is the record; what is read
        # aloud goes through `operator_safe_summary`.
        extra["status"] = "waiting" if parked(rec) else str(rec.status or "")
        if parked(rec):
            lbl = f"{lbl} · " + ("died, resumed by id" if rec.waiting_on == "worker" else "waiting for his answer")
            lbl = lbl.strip(" ·")
        elif rec.handoff:
            # V2-238 — a PASSED BATON says so by name; otherwise a handoff's (deliberately empty) ending reads
            # like a dead worker's.
            extra["handoff"] = rec.handoff
            lbl = f"{lbl} · relevada: {rec.handoff}".strip(" ·")
        elif not rec.ok:
            why = " ".join(str(rec.result_summary or "").split())[:200]
            lbl = f"{lbl} · {why}".strip(" ·") if why else (lbl or str(rec.status or "sin completar"))
        self._emit_chip("end", label=lbl, ok=rec.ok or parked(rec), extra=extra)
    # LEAK FIX (marathon 2026-07-22/23): `run()` exits on the first `result`, but `claude --print` stays alive and
    # `_SESSIONS.pop(key)` dropped the only reference (14 zombies after ~2 h). Not closed by `stop()` → close here.
    if not self._stopped:
        try:
            await self._b.stop()
        except Exception:
            pass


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
        await _notices.notify("zaelar", _line, kind="done", key=_key, task_id=_row)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"worker[{rec.task_id}]: entrega proactiva falló: {e}")


# Last, so importing this part on its own finds its own names defined when `session` imports it back (a cycle).
from nucleo.workers import session as _s  # noqa: E402
