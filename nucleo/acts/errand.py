"""Register worker dispatches and observe publication separately from listener receipt."""
from __future__ import annotations

import time

from loguru import logger

from nucleo.acts.errand_birth import born, row_write, rows_settled, whole_request  # noqa: F401 — the birth door

_tasks: dict[int, dict] = {}      # id → {request, started_at, done, summary}
# Ids are per-process (F5): anything DURABLE keyed on them composes `runtime_ids.boot_id()` in (the `32c7dc6` wipe).
from nucleo.runtime_ids import next_seq as _next_seq, reset_seq as _reset_seq, request_token
_MAX = 12                          # keep the most recent; discard old ones (never grows without limit)


class _Dispatch(dict):
    """The bus holds this payload until delivery. The queue retains only a weak reference."""


def _emit_bus(topic: str, payload: dict) -> None:
    """Publish to the nervous system in a loop-agnostic way (FlashBrain runs in LiveKit's job thread)."""
    try:
        import bus
        bus.emit_sync(topic, payload)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"dispatch: {topic} publication uncertain ({type(exc).__name__})")
        if topic == "escalate.requested":
            dispatch_stage(payload, "publish_uncertain")


def dispatch_stage(payload: dict, stage: str) -> bool:
    """Observe the original dispatch, never the request text. A reused id cannot settle its successor."""
    ctx, tid = payload.get("context") or {}, payload.get("id")
    identity = payload.get("dispatch_id")
    _emit("worker dispatch", "", {"dispatch_stage": stage, "id": str(tid), "trace": ctx.get("trace", ""),
                                  "uid": ctx.get("task_uid") or ctx.get("born_uid", ""),
                                  "dispatch_id": identity, "published_at": payload.get("ts")})
    item = _tasks.get(tid) if isinstance(tid, int) else None
    if stage == "received" and item and (item["done"] or item["dispatch_id"] != identity):
        dispatch_stage(payload, "stale")
        return False
    if stage == "received" and item:
        claim = object()
        if item.setdefault("receiver", claim) is not claim:
            dispatch_stage(payload, "duplicate")
            return False
    if stage in ("stopped", "redirected", "deferred") and identity:
        finish(tid, identity=identity)
    return True


_SYSTEM_NOTE_PREFIX = "[SISTEMA]"


def strip_system_notes(text: str) -> str:
    """Strip whole leading system note blocks, including multiline notes."""
    lines = (text or "").split("\n")
    i = 0
    in_note = False
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith(_SYSTEM_NOTE_PREFIX):
            in_note = True
        elif not line:
            i += 1
            if in_note:
                break          # the blank line that separates the notes from what the operator said
            continue
        elif not in_note:
            break              # the operator's own words start here
        i += 1                 # a continuation line: still the note talking
    return "\n".join(lines[i:]).strip()


def escalate_to_slowbrain(request: str, *, context: dict | None = None, task_id: int = 0) -> int:
    """Return a dispatch id, or zero on refusal. Only the listener can confirm receipt."""
    req = whole_request(strip_system_notes(request), part=(context or {}).get("part") is not None)
    if not req:
        # Only system notes: he asked for nothing, so there is no task (it was the worker chasing the worker).
        return 0
    # THE CORE IS NOT MODIFIED (V2-655), checked here, the one portal, before any id exists; the dev channel is ours.
    ctx0 = dict(context or {})
    notify = not ctx0.pop("caller_reports_refusal", False)
    if ctx0.get("kind") != "dev":
        from nucleo import protected_core
        if protected_core.touches_the_engine(req):
            from nucleo.acts.errand_refusals import refuse_engine
            refuse_engine(req, protected_core.refusal(req), notify=notify)
            return 0
    # A STOPPED AGENT OPENS NOTHING (V2-852 T21), read HERE, at the one portal, before any id or row exists: the
    # listener's own check came after the turn had said «I'm on it». The refusal is this door's outcome, said once.
    from nucleo import runstate
    if runstate.blocks_new_work(who="escalate"):
        from nucleo.acts.errand_refusals import refuse_stopped
        refuse_stopped(req, ctx0, notify=notify)
        return 0
    tid = int(task_id) if task_id else _next_seq("escalate.task")
    identity = request_token()
    _tasks[tid] = {"request": req[:200], "started_at": time.time(), "dispatch_id": identity, "done": False, "summary": ""}
    if len(_tasks) > _MAX:
        for k in sorted(_tasks)[: len(_tasks) - _MAX]:
            del _tasks[k]
    ctx = dict(ctx0)          # with what the route added (the flow's sheet, the route itself)
    # TRACEABILITY (V2-044): the bus does NOT copy the asyncio context, so the turn's trace travels in the payload.
    if "trace" not in ctx:
        try:
            from voice import trace as _trace
            _t = _trace.current()
            if _t:
                ctx["trace"] = _t
        except Exception:
            pass
    # …and so does the SCREEN that asked (V2-792), for the same reason: what the errand opens later goes back there.
    if "origin_dev" not in ctx:
        try:
            from voice import screens as _screens
            _o = _screens.origin_of({"trace": ctx.get("trace", "")})
            if _o:
                ctx["origin_dev"] = _o
        except Exception as e:  # noqa: BLE001 — the errand still starts; its cards then open on the last screen
            logger.debug(f"escalate: no screen origin for the errand: {e!r}")
    from nucleo import consequence as _consequence
    if not _consequence.passes("worker.spawn", request=req[:200], kind=str(ctx.get("kind") or "")):
        return tid
    if not (ctx.get("task_uid") or ctx.get("born_uid")):   # a relay, retry or reopen continues its own row
        from nucleo.circuit import ledger as _ledger
        ctx["born_uid"] = _ledger.born(tid, req, ctx)     # V2-844 F1a: the errand exists before the bus carries it
    from nucleo.acts import surface_owner as _own
    _own.errand_born(tid, req, ctx)   # V2-844 F0: a launch of its turn; a fragment for a goal?
    payload = _Dispatch(id=tid, request=req, context=ctx, dispatch_id=identity, ts=time.time())
    if ctx.get("relay_gen") and (uid := ctx.get("task_uid")):
        from nucleo import queue
        with queue._lock:
            queue.deferred[uid] = payload
    dispatch_stage(payload, "publishing")
    _emit_bus("escalate.requested", payload)
    return tid


def finish(tid: int, summary: str = "", *, identity: str = "") -> None:
    """Mark an escalation as resolved."""
    t = _tasks.get(tid)
    if t and not t["done"] and (not identity or identity == t["dispatch_id"]):
        t["done"] = True
        t["summary"] = (summary or "").strip()[:160]
        _emit_bus("escalate.done", {"id": tid, "summary": t["summary"]})


def pending() -> list[dict]:
    """In-flight (unresolved) escalations, oldest first, with elapsed seconds."""
    now = time.time()
    return [{"id": tid, "request": _tasks[tid]["request"], "secs": int(now - _tasks[tid]["started_at"])}
            for tid in sorted(_tasks) if not _tasks[tid]["done"]]


def reset() -> None:
    """Clear the registry (tests)."""
    _tasks.clear()
    _reset_seq("escalate.task")


CLASS_KEY = "errand_class"
_CLASSES = (
    ("none", "the errand only looks, builds, schedules or reports for HIM — nothing leaves on his behalf, nothing is paid (finding or booking a time to talk with someone sends them nothing)"),
    ("sends_for_him", "he asks that something be SENT in his name to someone (a message, an invite, a form, a booking request) — not a step you would add"),
    ("moves_money", "the errand PAYS, buys, subscribes or otherwise moves his money"),
    ("account_change", "the errand changes, cancels or closes one of his accounts or subscriptions"),
)


def class_of(verdict: dict | None, request: str) -> str:
    """Read the licensed class. The exit of a concrete action owns its own consent."""
    from nucleo import jev
    choice, conf = str((verdict or {}).get("choice") or ""), float((verdict or {}).get("confidence") or 0.0)
    cls = choice if choice and conf >= jev.MIN_CONFIDENCE else "none"
    _emit("🧭 errand class read from the call", f"{cls} · {request[:80]}",
          {"cat": "flash", "errand_class": cls, "from": "verdict" if cls != "none" or (choice and conf >= jev.MIN_CONFIDENCE)
           else ("no verdict" if not choice else "below the licence"), "confidence": conf})
    return cls


def asks_first(cls: str, *, confirmed: bool, verdict: dict | None = None) -> bool:
    """Only declared critical classes ask here, subject to the same licence and consent rules."""
    from nucleo import consent
    from nucleo import jev
    from nucleo.events import vocabulary as _evoc
    t = _evoc.of(f"errand.{cls}") if cls != "none" else None
    if t is None or t.level != "critical" or not t.asks_first:
        return False
    if verdict is not None and (conf := float(verdict.get("confidence") or 0.0)) < jev.VETO and not confirmed:
        return _emit("🧭 a critical class read unsure — its exit asks", f"{cls} · {conf:.2f}", {"cat": "flash"}) or False
    return consent.asks(consent.decide_act(f"errand.{cls}", channel="errand", his_yes=confirmed, licensed=True))


def _emit(label: str, text: str, extra: dict) -> None:
    try:
        from voice.observer import emit
        emit("task", label, text=text, role="system", extra=extra)
    except Exception as e:  # noqa: BLE001 — the record never decides the class
        logger.debug(f"errand: class not recorded ({e!r})")

