"""Receive worker dispatches and account for each adoption, redirection or refusal."""
from __future__ import annotations

import asyncio
import weakref

from loguru import logger

from nucleo import dispatch as _d


def _note_screen(key: str, ctx: dict, rec) -> None:
    try:
        from voice import screens as _screens
        _screens.note_task(key, ctx.get("origin_dev") or _screens.origin_of({"trace": rec.trace_id}))
    except Exception as e:  # noqa: BLE001 — where a card opens never stops the errand from starting
        logger.debug(f"dispatch: no screen origin for {key}: {e!r}")


def _unrowed(key: str, request: str, e: Exception) -> None:
    """A task row that could not be written: the worker runs anyway, and the console's alert says what has no row."""
    logger.warning(f"dispatch: the task row of {key} was not written ({e!r}) — the worker runs without one")
    try:
        from voice.observer import emit
        emit("alert", f"a task runs without its row: {request[:80]}", role="system",
             extra={"cat": "task", "kind_diag": "row_not_written", "id": key, "error": repr(e)[:160]})
    except Exception as e2:  # noqa: BLE001
        logger.debug(f"dispatch: alert not emitted ({e2!r})")


_SUBSCRIBED: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def subscribed() -> asyncio.Event:
    """Boot waits for this loop's subscription before publishing resumptions."""
    return _SUBSCRIBED.setdefault(asyncio.get_running_loop(), asyncio.Event())


async def run_listener(stop: "asyncio.Event | None" = None) -> None:
    import bus
    from nucleo.acts.errand import dispatch_stage

    sub = bus.subscribe("escalate.requested")
    ready = subscribed()
    ready.set()
    logger.info("dispatch: listener de escalados (Brain Workers) arrancado")
    try:
        while stop is None or not stop.is_set():
            try:
                ev = await asyncio.wait_for(sub.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            except Exception:
                break
            payload = ev if isinstance(ev, dict) else {}
            tid = payload.get("id")
            request = (payload.get("request") or "").strip()
            ctx = payload.get("context") or {}
            if not request or not dispatch_stage(payload, "received"):
                continue
            key = str(tid or "?")
            kind = str(ctx.get("kind", "generic"))
            # V2-092: with the agent STOPPED (⏻) no new work opens (paused workers resume on start). Rejected
            # VISIBLY (`task/blocked`), never silently.
            from nucleo import runstate
            _halted = runstate.blocks_new_work(who="dispatch")   # V2-655: falla CERRADO, ver ese docstring
            relay = bool(ctx.get("relay_gen") and ctx.get("task_uid"))
            if _halted and not relay:                         # the portal's own refusal (`refuse_stopped`): one row, one line
                from nucleo.acts.errand_refusals import refuse_stopped
                refuse_stopped(request, ctx)
                _unborn(ctx)
                dispatch_stage(payload, "stopped")
                continue
            # Similar requests are evidence for review. Only an explicit binding resumes a row.
            _bound = relay or bool(ctx.get("answers") or (ctx.get("resume") or {}).get("rebrief"))   # its own row coming back
            if not (_bound or ctx.get("confirmed")):
                _near(request, kind if kind != "generic" else _d._kind_of(ctx.get("errand_kind")), key, ctx)
            # The continuity owner can inherit a sheet or redirect an unbound follow-up.
            ctx, _redirected = (ctx, False) if _bound else _d._continuity.inherit_and_maybe_rerun(
                request, kind if kind != "generic" else _d._kind_of(ctx.get("errand_kind")), ctx, key)
            if _redirected:
                _d._close_escalated_flow(ctx, ok=True, status="linear_rerun")
                _unborn(ctx)
                dispatch_stage(payload, "redirected")
                continue
            task = _d.Task(id=key, request=request, kind=kind,
                        trusted=bool(ctx.get("trusted", True)), context=ctx)
            rec = _d.SessionRecord(task_id=key, goal=request[:200], kind=task.kind,
                                parent_task_id=str(ctx.get("parent_task_id", "")),
                                depth=int(ctx.get("depth", 0) or 0),
                                # Preserve the relay budget, sheet and completion criterion across sessions.
                                relay_gen=int(ctx.get("relay_gen", 0) or 0),
                                sheet=str(ctx.get("sheet", "") or ""), uid=str(ctx.get("task_uid", "") or ""),
                                done_when=dict(ctx.get("done_when") or {}),
                                trace_id=str(ctx.get("trace", "") or ""), heard=str(ctx.get("heard", "") or ""),
                                run=str(ctx.get("run", "") or ""))
            # Seal the declared surface before opening a sheet, including after a handoff.
            from nucleo.circuit import ledger as _tasks
            rec.uid = rec.uid or _tasks.task_uid(key)    # V2-852 I1: named by its ROW, registered before its first act
            checkpoint = ctx.get("src") == "priority" or bool((ctx.get("resume") or {}).get("checkpoint"))
            if relay or checkpoint:
                from nucleo.queue import handoff
                from nucleo.acts.errand_birth import adopt_relay
                try:
                    stage = adopt_relay(payload, rec, _halted, _unrowed) if relay else ("" if handoff.accept(rec, ctx) else "deferred")
                except Exception as exc:  # noqa: BLE001
                    logger.warning(f"dispatch: resume deferred ({type(exc).__name__})")
                    stage = "deferred"
                if stage:
                    if stage == "stopped":
                        from nucleo.acts.errand_refusals import refuse_stopped
                        refuse_stopped(request, ctx)
                    dispatch_stage(payload, stage)
                    continue
            else:
                _d._SESSIONS[key] = rec
            _note_screen(key, ctx, rec)   # V2-792: its cards open on the screen that commissioned it
            _d.surfaces.set_once(rec, ctx.get("surface"))
            # …and a sheet surface OPENS NOW, empty, on its process tab: here, not at delivery, his blank screen ends.
            if _d.surfaces.opens_sheet(getattr(rec, "surface", "")):
                _d._sheet_open(rec)
            elif _d.surfaces.opens_doc(getattr(rec, "surface", "")):   # a REPORT opens the DOCUMENT sheet (V2-644)
                _d._docsheet.doc_open(rec)
            # V2-728 — the DURABLE row (a restart empties `_SESSIONS`), written at the same single door.
            # Best-effort: a failed store must not lose the worker.
            try:
                if not (checkpoint or relay):
                    _tasks.opened(rec, ctx)
            except Exception as e:  # noqa: BLE001 — W14a: the worker still runs (it carries the order and says its
                _unrowed(key, request, e)           # end); its row is missing, said where the console shows it
            __import__("nucleo.chat_refs", fromlist=["x"]).opened(rec, ctx)   # V2-862: its box on his chat wall, or why not
            _d._name_errand(rec)          # V2-530 — asynchronous; the sheet is already open under its brief

            rec.task = asyncio.create_task(_d._run_session(task), name=f"worker-session-{key}")
            dispatch_stage(payload, "opened")
            _d.sync_state()
    finally:
        ready.clear()
        sub.close()
        logger.info("dispatch: listener de escalados detenido")


def _unborn(ctx: dict | None) -> None:
    """The row the turn wrote for an escalation that did not become a worker of its own goes (V2-844 F1a)."""
    try:
        from nucleo.circuit import ledger as _ledger
        from nucleo.acts.errand_birth import row_write
        row_write(_ledger.unborn, str((ctx or {}).get("born_uid") or ""))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"dispatch: a born row was not withdrawn — {type(e).__name__}: {e}")


def _near(request: str, kind: str, key: str, ctx: dict) -> None:
    """A new task that looks very much like an open one: recorded for the auditor, never folded. Never raises."""
    try:
        dup, ev = _d.dedup_scan(request, kind)
        if not dup:
            return
        from voice.observer import emit
        emit("route", "near", role="system", text=request[:200],
             extra={"new": key, "open": str(dup), "by": str(ev.get("by") or ""), "trace": str(ctx.get("trace") or "")})
    except Exception as e:  # noqa: BLE001 — a record for the auditor never decides an errand
        logger.debug(f"dispatch: near not recorded for {key} ({e!r})")
