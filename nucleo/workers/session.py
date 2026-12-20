"""nucleo/workers/session.py — `WorkerSession`: a live Brain Worker session (V2-038).

Wraps a `WorkerBackend` and drives its lifecycle: starts the engine, PUMPS its normalized events
(`WorkerEvent`) → updates the IN-MEMORY RECORD (source of truth, §v2·C) + publishes on the bus (`worker.*`) + emits
the activity chip + DELIVERS the result through voice+UI. Manages the **injection queue** (↓, §v3·H: pending→
delivered, no double delivery) and **courteous shutdown** (group kill, §v2·D).

The session does NOT speak to the user directly or resolve `ask`/`act` (that is the worker_api request/response
plane + supervisor loop): here we only pump the backend stream (spawned/phase/result/error/done) and keep the record
consistent. Design: initiatives/V2-038-brain-workers-interactivos.md.
"""
from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass, field

from loguru import logger

from . import progress as _progress
from .session_notes import _PLACE, SessionNotes  # noqa: F401 — V2-778 F1: the session's notes; _PLACE re-exported
from . import stall as _stall
from . import ended as _ended
from .base import WorkerBackend, WorkerSpec
from nucleo.request import kind as _errand_kind
from nucleo.circuit import close as _harness   # the circuit judges the ending, never the worker's word
from .relay import _say
from .relay import relay_out_of_fuel as _relay_out_of_fuel
from .relay import restart_stalled as _restart_stalled


# CONTEXT BUDGET (incident 2026-08-18), deliberately below the model's ceiling: input PLUS the CLI's unknown output
# reservation must fit. The dead worker reached 138,492 on a ~200k model (~140k in practice); warning at 110k leaves
# room to deliver. `0` disables the watchdog (`_finish` still catches the crash).
_CTX_BUDGET = int(os.getenv("ZAELAR_WORKER_CTX_BUDGET", "110000"))


from nucleo.workers.stall import denied_fragment  # noqa: F401 — moved to stall.py (V2-645), re-export


#: AUTOMATIC relaunches an errand gets before we stop and SAY so: two (blown context, provider out of quota). A cap
#: bounds the CHAIN — an unbounded retry on a non-retryable error spent money silently (six workers, one car
#: search, 2026-08-17).
_RELAY_CAP_DEFAULT = 2


from nucleo.workers import session_events as _sev, session_finish as _sfin  # noqa: E402


class WorkerSession(SessionNotes):
    def __init__(self, backend: "WorkerBackend", spec: "WorkerSpec", record: "SessionRecord"):
        self._b = backend
        self._spec = spec
        self._rec = record
        self._stopped = False
        self._reaped = None
        self._model = spec.model or ""     # V2-048: worker model (observability chip) — refined by `spawned`
        self._usage: dict = {}             # `result` tokens (input/output) → size chip in the final row
        self._usage_partial: dict = {}     # tokens ACCUMULATED message by message: all we have if we kill it
        self._cost = None                  # USD cost of `result` → final-row text (informational, NOT used for
                                            # used for Energy — see energy_meter.report_worker_usage docstring)
        self._base_url = ""                # actual endpoint of the tier serving the session (energy_meter, 2026-08-05)
        self._provider = ""                # the NAME of that tier (`providers.chain()`), on the start and end rows
        self._started_at = time.time()     # to measure the worker's FIRST output (its TTFT) — see _emit_note
        self._first_output_at = 0.0
        # V2-241 — correction ran ONCE per session (V2-211); the measured worker hit the gate THREE times and died
        # silently. Every hit is now corrected up to a cap, and the LAST one changes its message.
        self._perm_hits = 0
        self._spin: dict = {}              # identical consecutive steps (stall.spin_count)
        self._spin_dead = False
        self._ctx_warned = False           # the wrap-up turn is injected ONCE (incident 2026-08-18): repeating it
                                            # every message past the budget would spend the little room that is left

    @property
    def alive(self) -> bool:
        return self._b.alive and not self._stopped

    # ── complete session lifecycle ──────────────────────────────────────────────────────────────────────────
    async def run(self, prompt: str) -> None:
        rec = self._rec
        self._retired = asyncio.get_running_loop().create_future()
        rec.status = "running"
        rec.backend = self._b.name
        rec.phase = _progress.say("starting", "starting")
        self._prompt_chars = len(prompt or "")     # V2-851 F3: the first request's brief size, in `worker_start`
        try:    # V2-776 D1 — the durable row says it too, or the store reads «pending» for the whole run
            from nucleo.circuit import ledger as _tasks
            _tasks.started(rec)
        except Exception:  # noqa: BLE001
            pass
        self._touch()
        self._emit_chip("start", rec.label or _default_label(rec.kind))
        self._bus("worker.spawned", {"id": rec.task_id, "kind": rec.kind, "goal": rec.goal[:120]})
        try:
            await self._b.start(prompt, spec=self._spec)
            if getattr(rec, "checkpoint_at", None):
                from nucleo.queue import handoff
                handoff.consumed(rec)
            it = self._b.events().__aiter__()
            while True:
                # V2-645 — a hung provider stream must not hold this loop forever (nucleo/workers/stall.py).
                kind, ev = await _stall.bounded_next(it, frozen=lambda: self._b.paused, retired=self._retired)
                if kind == "end" or rec.parking_question:
                    break
                if kind == "stalled":
                    if not self._b.alive:
                        break                     # the process already died; _finish() reads the record
                    _stall.mark_stalled(rec, self._emit_chip)
                    try:
                        await self._b.stop(grace=2.0)
                    except Exception:  # noqa: BLE001
                        pass
                    break
                self._touch()
                self._on_event(ev)
                if self._spin_dead:
                    _stall.mark_spinning(rec, self._emit_chip, self._spin.get("n", 0))
                    try:
                        await self._b.stop(grace=2.0)
                    except Exception:  # noqa: BLE001
                        pass
                    break
                if ev.type == "done":
                    break
        except asyncio.CancelledError:
            logger.info(f"worker[{rec.task_id}]: run CANCELADO")
            if _ended.his_cancel(rec.stop_reason):   # a host stop is not his cancel (V2-877 #2): `_finish` keeps it
                rec.status = "cancelled"
            raise
        except Exception as e:  # noqa: BLE001
            logger.warning(f"worker[{rec.task_id}]: run failed: {e}")
            rec.status = "error"
            rec.ok = False
            rec.result_summary = rec.result_summary or "No pude completar la tarea."
        finally:
            if rec.parking_question:
                # The provider may send EOF before the last HTTP response has been flushed.
                from nucleo.workers.task_files import finish_local
                _, cancelled = await finish_local(self._finish_question())
                if cancelled:
                    raise cancelled
            elif self._reaped is None:
                await self._finish()
            else:
                from nucleo.workers.task_files import finish_local
                _, cancelled = await finish_local(self._finish_transfer())
                if cancelled:
                    raise cancelled

    async def _finish_question(self):
        await self._retired
        await self._finish()

    async def _finish_transfer(self):
        # EOF can precede process exit. Reaping and accounting are one obligation even on cancellation.
        await self._reaped.wait()
        process = getattr(self._b, "_proc", None)
        if process is not None and process.returncode is None:
            await process.wait()
        await self._finish()

    _on_event = _sev._on_event

    _RELAY_CAP = _RELAY_CAP_DEFAULT

    _finish = _sfin._finish

    # ── injection (↓) ───────────────────────────────────────────────────────────────────────────────────────
    async def inject(self, text: str, source: str = "operator", *, intervention=None) -> None:
        """Queues an instruction for the worker (§v3·H). PRIMARY delivery = piggyback (worker_api serves it on the
        bridge's next contact); SECONDARY = backend stdin (conversational engines)."""
        text = (text or "").strip()
        if not text:
            return
        from nucleo.workers import task_record
        if source == "operator" and not intervention and getattr(self._rec, "uid", ""):
            intervention = task_record.said(self._rec.uid, text)
        self._rec.injects.append(Inject(text=text, ts=time.time(), source=source, intervention=intervention))
        if source == "operator" and getattr(self._rec, "uid", "") and not intervention:
            return  # the bridge retries registration from RAM, never send an anonymous duplicate
        if intervention:
            task_record.trace(self._rec.uid, intervention, "attempt", "stdin")
            text = task_record.instruction(intervention)
        try:
            state = await self._b.send(text)
        except Exception:
            state = "failed"
        if intervention:
            stage = state if state in ("written", "closed", "failed", "unsupported") else "unknown"
            task_record.trace(self._rec.uid, intervention, stage, "stdin", reason="transport")

    def take_pending_injects(self) -> list[dict]:
        from nucleo.workers import task_record
        return task_record.pending(self._rec)

    # ── courteous shutdown ─────────────────────────────────────────────────────────────────────────────────
    async def stop(self, *, grace: float = 3.0, reason: str = "operator") -> None:
        if self._stopped:
            return
        self._stopped = True
        if reason == _ended.PRIORITY:
            self._reaped = asyncio.Event()
        self._rec.stop_reason = str(reason or _ended.OPERATOR)
        if _ended.his_cancel(reason):
            self._rec.status = "cancelled"
        self._b.stop_reason = self._rec.stop_reason     # what the backend may keep (the generator's build)
        try:
            await self._b.stop(grace=grace)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"worker[{self._rec.task_id}]: backend stop failed: {e}")
        finally:
            if self._reaped is not None:
                self._reaped.set()
        if reason != _ended.PRIORITY:
            self._bus("worker.cancelled", {"id": self._rec.task_id, "reason": reason})

    # ── V2-065: pause ≠ stop (see workers/base.py) — freezes without setting `status="cancelled"` ───────────
    def pause(self) -> bool:
        if self._stopped or not self._b.pause():
            return False
        self._rec.paused = True
        self._bus("worker.paused", {"id": self._rec.task_id})
        return True

    def resume(self) -> bool:
        if self._stopped or not self._b.resume():
            return False
        self._rec.paused = False
        self._bus("worker.resumed", {"id": self._rec.task_id})
        return True

    # ── helpers ────────────────────────────────────────────────────────────────────────────────────────────
    def _touch(self) -> None:
        self._rec.last_event_at = time.time()

    def _bus(self, topic: str, payload: dict) -> None:
        try:
            import bus
            bus.emit_sync(topic, payload)
        except Exception:
            pass


    _maybe_warn_context = _sev._maybe_warn_context

    # V2-211 — THE GATE IS OURS, and the worker dies there silently: three cases one day (`cd … was blocked`,
    # `requires approval: curl -s …`, `requires approval: cd /Users/…`); headless, nobody approves. `dispatch_prompts`
    # prevents it upstream; this is the NET: one injected turn, ONCE, saying what happened and how to rewrite it.
    _DENIED_NEEDLES = ("requires approval", "was blocked", "permission to use", "requested permissions",
                       "may only change directories")

    _maybe_hand_web = _sev._maybe_hand_web

    _PERM_MAX = 3          # the number the harness measured in one worker before it died silently

    _maybe_unstick_permission = _sev._maybe_unstick_permission


    _relay_search = _sev._relay_search


def _default_label(kind: str) -> str:
    return _errand_kind.default_label(kind)


# V2-276 — `operator_safe_summary` / `context_handoff` live in `handoff.py` since 2026-08-24 (architectural
# ratchet); this file governs the LIFECYCLE. Re-exported for tests and `providers.py`.
from nucleo.workers.handoff import (  # noqa: F401,E402 — re-export
    context_handoff, operator_safe_summary,
)

from nucleo.workers.session_record import (  # noqa: E402,F401
    Inject, SessionRecord)
from nucleo.workers.session_finish import (  # noqa: E402,F401
    _deliver)
