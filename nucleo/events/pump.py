"""The pulse's EVENT beat: the one subscriber per source, the one router, the route obeyed (V2-851 F4, §7).

Each beat drains the bus topics an event comes from (an inbound message — mail is its own stream —, a worker that
ended, a worker that asked), turns each into an event (`nucleo/events.event`), asks `flow_events.route` and
obeys: RESUME a row that waits for it (its session relaunched by id with the event as its re-brief) or hand it to
the claimant that owns it (an errand bound to that conversation, `errands.watch`); STREAM it to the worker of the
rules that subscribe to it; NOTHING leaves the source's own handling standing (the messaging triage, the delivery).
A cron's due job is routed through the same door from `pulse/due` (`publish`). With the conversation manager on, the
routed event enters it as an EVENT (`conversation_host/events_in`) and its door obeys the route there (`obey`); off, it
is obeyed here. Every route is recorded once (`flow` event, literal label). Never raises: an event that cannot be routed
is left to its source.
"""
from __future__ import annotations

import asyncio
import time

from loguru import logger

from nucleo import events as _events

_subs: dict = {}
_OBEY: dict = {}          # claimant name -> obey(claim, ev, now)


def obeys(name: str, fn) -> None:
    """What a claimant does with an event the router gave it (registered beside its `flow_events.claimant`)."""
    _OBEY[str(name)] = fn


def start() -> bool:
    if _subs:
        return True
    try:
        import bus
        from connectors.messaging import ingest
        _subs["msg"] = bus.subscribe(ingest.TOPIC_MSG)
        _subs["done"] = bus.subscribe(_events.WORKER_DONE)
        _subs["ask"] = bus.subscribe(_events.WORKER_ASK)
        return True
    except Exception as e:  # noqa: BLE001 — no bus (a bare self-host): nothing arrives, nothing is routed
        logger.debug(f"events: no bus ({e!r})")
        _subs.clear()
        return False


def stop() -> None:
    for s in list(_subs.values()):
        try:
            s.close()
        except Exception as e:  # noqa: BLE001
            logger.debug(f"events: a subscription did not close ({e!r})")
    _subs.clear()


def _adapt(name, p):
    if not isinstance(p, dict):
        return None
    if name == "msg":
        return _events.of_message(p)
    if name == "done":
        return _events.event(_events.WORKER_DONE, key=str(p.get("id") or ""), ok=bool(p.get("ok")),
                             status=str(p.get("status") or ""), occurrence=p.get("occurrence"))
    return _events.event(_events.WORKER_ASK, key=str(p.get("task_id") or p.get("id") or ""),
                         text=str(p.get("question") or p.get("text") or ""), ask_id=str(p.get("ask_id") or ""))


async def tick(now: float | None = None) -> int:
    """One beat: the stream's budget and held items, then every event that arrived. Returns how many were routed."""
    now = time.time() if now is None else now
    from nucleo.events import stream
    stream.supervise(now)
    from nucleo.events import once
    for item in once.pending("new", "routed", "ready"):
        await _route(item["event"], now, item)
    stream.drain()
    if not start():
        return 0
    admitted = 0
    for name, sub in list(_subs.items()):
        q = sub.queue
        for _ in range(q.qsize()):
            raw = q.get_nowait()
            try:
                ev = _adapt(name, raw)
            except Exception:  # noqa: BLE001 — reject only the malformed item
                ev = None
            result = await publish(ev, now=now)
            if result.get("reason") == "store_error":
                q.put_nowait(raw)  # unbounded subscription; no await before admission
            elif result.get("reason") != "invalid":
                admitted += 1
    return admitted


async def publish(ev: dict, *, now: float | None = None) -> dict:
    """Route ONE event and obey the route. The entry for any source (`pulse/due` for a cron's job)."""
    now = time.time() if now is None else now
    from nucleo.events import once
    from nucleo.events import route as flow_events
    try:
        ev = once.normalized(ev)
    except Exception:  # noqa: BLE001 — invalid input never poisons the next arrival
        ev = None
    if not ev:
        import uuid
        once.trace({"_id": uuid.uuid4().hex}, "accept", "invalid")
        return {"as": flow_events.NOTHING, "reason": "invalid"}
    try:
        if not once.first(ev):
            return {"as": flow_events.NOTHING, "again": True}
    except Exception:  # noqa: BLE001 — no admission, no effect
        once.trace(ev, "accept", "store_error")
        return {"as": flow_events.NOTHING, "reason": "store_error"}
    return await _route(ev, now)


async def _route(ev, now, item=None):
    from nucleo.conversation_host import events_in
    from nucleo.events import once, route
    began = time.time()
    try:
        if item and item.get("target"):
            if events_in.handed(ev["_id"]):
                return
            r = restore(item)
            if not r:
                return
        else:
            r = await asyncio.to_thread(route.route, ev)
            once.trace(ev, "route", r.get("reason", "selected"), r, began=began)
            if r.get("reason"):
                return r
            if ev.get("_id") and not once.move(ev, ("new",), "routed", r):
                return {"as": route.NOTHING, "again": True}
        if not events_in.give(ev, r, now):
            obey(ev, r, now)
        return r
    except Exception:  # noqa: BLE001 — the next pulse owns unfinished admissions
        once.trace(ev, "route", "error", began=began)
        return {"as": route.NOTHING, "reason": "error"}


def restore(item):
    """Rebuild from the same wait, claimant or live subscriptions. Never transfer an old decision to a new owner."""
    from nucleo.events import once, route
    ev, target = item["event"], item["target"]
    if target["as"] == route.STREAM:
        from rules import subscriptions
        rules = [r for r in subscriptions.rows(ev["origin"]) if subscriptions.matches(r, ev)]
        r = {"as": route.STREAM, "rules": [r for r in rules if once.rule_ref(r) in target["rules"]]}
    elif target["as"] == route.RESUME:
        r = route.owner(ev)
    else:
        r = {"as": route.NOTHING}
    if not r or once.destination(r) != target:
        once.trace(ev, "retry", "changed")
        return None
    once.trace(ev, "retry", "matched", r)
    return r


def obey(ev: dict, r: dict, now: float, *, admitted=False) -> str:
    """A positive dispatch id transfers recovery to the task. An uncertain launch is never repeated."""
    from nucleo.events import once, route
    how = r.get("as")
    try:
        if ev.get("_id") and not admitted and not once.move(ev, ("routed", "ready"), "ready", r):
            return _unclaimed(ev, r)
        if how == route.RESUME and once.destination(route.owner(ev) or {"as": route.NOTHING}) != once.destination(r):
            once.trace(ev, "delivery", "changed", r)
            return "nothing"
        if how == route.STREAM:
            from nucleo.events import stream
            if not stream.ready(ev):
                return "held" if once.move(ev, ("ready", "held"), "held", r) else _unclaimed(ev, r)
        if not once.move(ev, ("ready", "held"), "started", r):
            return _unclaimed(ev, r)
    except Exception:  # Never re-enter the manager's retry path after starting an effect.
        once.trace(ev, "delivery", "store_error", r)
        return "retry"
    began, state = time.time(), "done"
    try:
        if how == route.RESUME and r.get("by") == "row":
            from nucleo.cli import worker_api_resume
            if not worker_api_resume.resume_soon(str(r["task"]), {"event": ev}, src="event"):
                state = "unknown"
        elif how == route.RESUME:
            _OBEY[r["by"]](r.get("claim"), ev, now)
            state = "delegated"
        elif how == route.STREAM:
            if not stream.deliver(ev, list(r.get("rules") or [])):
                state = "held"
    except Exception:  # noqa: BLE001 — the owner may already have launched
        state = "unknown"
    once.move(ev, ("started",), state, r)
    once.trace(ev, "result", state, r, began=began)
    return state


def _unclaimed(ev, route):
    from nucleo.events import once
    if any(i["event"] == ev for i in once.pending("routed", "ready", strict=True)):
        return "retry"
    once.trace(ev, "delivery", "duplicate", route)
    return "nothing"
