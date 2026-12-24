"""Boot phase 2 — the «Colmena» brain's own processes: the orchestrator loop and its pulse, the Brain Worker
dispatcher and what a restart left behind, the action-map and context-pack watchers (from the lifespan of
`server/__init__.py`, V2-778 F1 → refactor2710-13 T-03; same code, same order). Everything here is ONLY with
BRAIN=nucleo and each piece has its own flag."""
from __future__ import annotations

import asyncio
import os

from loguru import logger

from bus.sse import publish as _sse_publish   # ONLY gate into the observer topic: stamps install+session


def orchestrator_loop(active_brain) -> bool:
    # v2 «Colmena» — orchestrator loop (nucleo/pulse/loop.py, V2-005): the v2 brain's OWN heartbeat (scheduled tasks +
    # 🔥 sparks + memory consolidation) — completely replaces the retired brain's cron. ONLY with BRAIN=nucleo. Same
    # loop as voice; never blocks the hot path (heavy work goes to a thread). Disabled by flag for clones that do
    # not want it.
    loop_on = active_brain() == "nucleo" and os.getenv("ZAELAR_LOOP", "1") == "1"
    if loop_on:
        try:
            from nucleo.pulse import loop as nucleo_loop
            nucleo_loop.start()
            logger.info("Loop orquestador v2 montado (nucleo/pulse/loop.py)")
        except Exception as e:
            logger.warning(f"orchestrator loop start failed (voice/chat unaffected): {e}")
    return loop_on


def pulse_sse_bridge(first_lifespan_entry: bool, loop_on: bool) -> tuple:
    """(subscription, task) of the heartbeat→SSE bridge, or (None, None)."""
    # Orb ECG (V2-039) — HEARTBEAT→SSE bridge. Forwards the bus `loop.tick` event (the orchestrator loop's own
    # ~1 Hz heartbeat, nucleo/pulse/loop.py:127) to the `observer` topic — the one consumed by GET /events — as
    # {kind:"pulse"}. At REST the frontend ECG beats at this REAL server rhythm (only checking crons + running
    # processes that have generated events); FlashBrain turns and live tasks already speed it up client-side.
    # Same fine-grained, decoupled pattern as the memory bridge: it goes DIRECTLY to the observer topic
    # (bus.emit_sync) → NOT through the /debug ring (zero observability noise). nucleo/ does not know the
    # frontend; the bus handles cross-loop delivery (job-thread↔uvicorn).
    if not (loop_on and first_lifespan_entry):
        return None, None
    try:
        import bus
        sub = bus.subscribe("loop.tick")

        async def _pulse_sse_forward(sub=sub):
            async for ev in sub:
                try:
                    ev = ev or {}
                    # cat:"pulse" (V2-043) → the viewer groups it under its own chip (OFF by default): the
                    # ~1 Hz heartbeat keeps feeding the orb ECG (sse.js), but does NOT pollute the live log
                    # unless the operator enables the «Pulse» chip. That leaves REAL memory in/out calls
                    # visible.
                    _sse_publish({"kind": "pulse", "label": "tick", "cat": "pulse",
                                  "n": ev.get("n"), "ts": ev.get("ts")})
                except Exception:
                    pass

        task = asyncio.create_task(_pulse_sse_forward())
        logger.info("Puente latido→SSE montado (loop.tick → /events; ECG del orbe en vivo)")
        return sub, task
    except Exception as e:
        logger.warning(f"pulse→SSE bridge failed (voice/chat unaffected): {e}")
        return None, None


def dispatcher(active_brain, first_lifespan_entry: bool) -> bool:
    # v2 «Colmena» — SlowBrain dispatcher (nucleo/dispatch.py, V2-007): consumes FlashBrain escalations (bus
    # `escalate.requested`), dispatches them to async work agents (web/code/generic), and delivers the result by
    # voice+UI+[SYSTEM]. ONLY with BRAIN=nucleo (the listener only reacts to a topic emitted by the nucleo provider;
    # a baseline brain never touches it). Disabled by flag for clones that do not want it.
    slow_on = active_brain() == "nucleo" and os.getenv("ZAELAR_SLOWBRAIN", "1") == "1"
    if not slow_on:
        return slow_on
    try:
        from nucleo import dispatch as nucleo_dispatch
        nucleo_dispatch.start()
        logger.info("SlowBrain dispatcher v2 montado (nucleo/dispatch.py)")
    except Exception as e:
        logger.warning(f"slowbrain dispatcher start failed (voice/chat unaffected): {e}")
    # WHAT A RESTART LEFT HALFWAY — the queue takes its tasks back (`nucleo/queue/boot.py`): a pending row is resumed
    # BY ID on its own row, a running one goes back to the head of its lane, one that waits keeps waiting. It is the
    # one relauncher of a boot, and it goes HERE because the escalation listener is started here (the resume waits for
    # its subscription). A silent no-op when nothing was in flight, which is the normal case for any clean boot.
    if first_lifespan_entry:
        try:                     # V2-979 step 5: an answer a restart cut is reconciled BEFORE anything runs again
            from nucleo.circuit import answer_claim
            answer_claim.reconcile()
        except Exception as e:
            logger.warning(f"answer claims at boot failed (voice/chat unaffected): {e}")
        try:
            from nucleo.queue import boot as nucleo_queue_boot
            nucleo_queue_boot.at_boot()
        except Exception as e:
            logger.warning(f"queue at boot failed (voice/chat unaffected): {e}")
        try:                     # V2-953 #6: scheduled tasks claim their clocks; the row is the registry
            from nucleo.circuit import later as nucleo_later
            nucleo_later.subscribe()
            from nucleo.circuit import later_migrate     # INI-090 S1 F4: clocks written before rows, onto rows
            later_migrate.migrate()
        except Exception as e:
            logger.warning(f"scheduled tasks at boot: migration failed (voice/chat unaffected): {e}")
        try:                     # V2-981: the clocks and sentences of the contract widgets
            from widgets._host import bridge as widget_bridge
            widget_bridge.start()
        except Exception as e:
            logger.warning(f"contract widgets at boot failed (voice/chat unaffected): {e}")
        try:                     # its own block: the rows' clocks are rebuilt even when the migration failed
            from nucleo.circuit import later as nucleo_later
            nucleo_later.reconcile()
        except Exception as e:
            logger.warning(f"scheduled tasks at boot failed (voice/chat unaffected): {e}")
        try:                     # INI-078 Q-7 — there are no task lists: a live one a restart finds is archived
            from nucleo.queue import boot as nucleo_queue_boot
            _gone = nucleo_queue_boot.lists_retired()
            if _gone:
                logger.info(f"task lists archived at boot (lists no longer exist): {_gone}")
        except Exception as e:
            logger.warning(f"task-list archive failed (voice/chat unaffected): {e}")
    return slow_on



async def start(app, first_lifespan_entry: bool) -> dict:
    """Runs the phase; returns the handles the shutdown needs."""
    from config.v2 import active_brain
    loop_on = orchestrator_loop(active_brain)
    pulse_sub, pulse_task = pulse_sse_bridge(first_lifespan_entry, loop_on)
    slow_on = dispatcher(active_brain, first_lifespan_entry)
    try:   # V2-859: the genome is named, kept as the last good generation, and absorbed on a generation change
        import genome
        genome.boot()
    except Exception as e:  # noqa: BLE001 — the genome's bookkeeping never stops the engine booting
        logger.warning(f"genome: boot step failed ({e!r})")
    return {"loop_on": loop_on, "pulse_sse_sub": pulse_sub, "pulse_sse_task": pulse_task,
            "slow_on": slow_on}
