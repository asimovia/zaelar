"""The arrival ledger. Persist before routing, take once just before dispatch and retry only proven non-starts."""
from __future__ import annotations

import hashlib
import json
import math
import time

from loguru import logger

from nucleo import events
from nucleo.events import vocabulary

KEY = "events:routed"  # legacy receipts


def _ref(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _account():
    from nucleo.conversation_host import boot
    return boot.account()


def _pending():
    return "events:pending:" + _ref(_account())


def key_of(ev: dict) -> str:
    fields = ev.get("fields") or {}
    thread = ev.get("key")
    if ev["origin"] in (events.CONNECTOR_MSG, events.MAIL_IN):
        thread = tuple(fields[k] for k in ("platform", "chat", "connector_account") if fields.get(k))
    return _ref(_account(), ev["origin"], thread, original(ev))


def original(ev):
    fields = ev.get("fields") or {}
    if ev["origin"] in (events.CONNECTOR_MSG, events.MAIL_IN):
        return str(fields.get("message") or "")
    return str(fields.get("ask_id" if ev["origin"] == events.WORKER_ASK else "occurrence") or "")


def trace(ev, stage, result, route=None, *, began=None, attempt=0):
    """Only locally generated opaque references and bounded labels cross the observer boundary."""
    try:
        from nucleo.events import stream
        from voice.observer import emit
        r, now = route or {}, time.time()
        task = row_of(r).get("id")
        if r.get("as") == "stream":
            task = stream.uid_of(stream.name_of(ev["origin"]))
        from observability.evidence import message_ref
        fields = ev.get("fields") or {}
        link = message_ref(fields.get("connector_account"), fields.get("platform"),
                           fields.get("chat"), fields.get("message"))
        ref, wait = ev.get("_id", ""), row_of(r).get("waiting_for")
        emit("flow", "event delivery", role="system", text="", extra={
            "cat": "events", "event_id": ref, "message_id": link, "intervention_id": ref, "stage": stage, "result": result,
            "task_id": task or "", "wait_ref": _ref(wait) if wait else "",
            "channel": ev["origin"] if ev.get("origin") in vocabulary.names() else "unknown",
            "destination": r.get("as", ""), "attempt": attempt, "age_ms": max(0, round((now - ev.get("at", now)) * 1000)),
            "duration_ms": max(0, round((now - (began or now)) * 1000))})
    except Exception as exc:  # noqa: BLE001 — instrumentation cannot change delivery
        logger.debug(f"event trace unavailable ({type(exc).__name__})")


def normalized(ev):
    """Only fields from the adapter. No embedded route, trust, raw connector object or caller-supplied identity."""
    if not isinstance(ev, dict) or not isinstance(ev.get("fields"), dict):
        return None
    if not isinstance(ev.get("at"), (float, int)) or not math.isfinite(ev["at"]):
        return None
    if not all(isinstance(ev.get(k), str) for k in ("key", "text", "origin")):
        return None
    fields = {k: v for k, v in ev["fields"].items() if k != "_raw" and isinstance(k, str)
              and isinstance(v, (str, bool, int, float)) and (not isinstance(v, float) or math.isfinite(v))}
    item = dict(origin=ev["origin"], key=ev["key"], text=ev["text"], fields=fields, at=ev["at"])
    return item if valid(item) else None


def valid(ev):
    topic, fields = ev.get("origin"), ev.get("fields") or {}
    if topic in (events.CONNECTOR_MSG, events.MAIL_IN):
        return bool(all(isinstance(fields.get(k), str) and fields[k].strip() for k in ("platform", "message", "chat"))
                    and ev["key"] == events.thread(fields["platform"], fields["chat"], fields.get("connector_account"))
                    and (fields["platform"] == "email") == (topic == events.MAIL_IN))
    # The producer's occurrence distinguishes successive firings and successive dispatches on the same row.
    if topic == events.WORKER_ASK:
        return bool(ev["key"] and fields.get("ask_id"))
    return topic in (events.CRON_DUE, events.WORKER_DONE) and bool(ev["key"] and fields.get("occurrence"))


def first(ev: dict, *, notice=False) -> bool:
    """A duplicate never replaces the accepted data or its destination. A pulse retries an unfinished record."""
    from memory import api
    began = time.time()
    uid = ev["_id"] = key_of(ev)
    pending, receipt = _pending(), "events:spent:" + uid
    f = ev["fields"]
    legacy = f"{f.get('platform')}:{f.get('chat')}:{f.get('message')}"
    with api.kv_edit(pending, receipt, KEY) as records:
        rows = records.get(pending, {})
        fresh = receipt not in records and uid not in rows and legacy not in records.get(KEY, [])
        if fresh:
            rows[uid] = {"event": ev, "state": "new", "attempt": 0}
            if notice:
                rows[uid]["notice"] = True  # Only the publishing source can request a fallback.
            records[pending] = rows
    trace(ev, "accept", "stored" if fresh else "duplicate", began=began)
    return fresh


def pending(*states, strict=False):
    from memory import api
    try:
        rows = api.kv_get(_pending(), strict=True)
        return [r for r in (rows or {}).values() if not states or r["state"] in states]
    except Exception:  # noqa: BLE001 — leave all records in place while the store is unreadable
        if strict:
            raise
        trace({}, "retry", "store_error")
        return []


def row_of(r):
    claim = r.get("claim") or {}
    return r.get("row") or claim.get("row") or claim


def destination(r):
    """Store the binding, never a copy of the task or the authority of a past rule."""
    row = row_of(r)
    return {"as": r["as"], "by": r.get("by"), "task": row.get("id"), "wait": row.get("waiting_for"),
            "since": row.get("waiting_since"), "ask": row.get("ask_id"),
            "rules": [rule_ref(rule) for rule in r.get("rules", [])]}


def move(ev, before, state, route=None):
    """Only one owner can cross into started. A lost result leaves a barrier, never a blind retry."""
    from memory import api
    uid = ev["_id"]
    pending_key, receipt = _pending(), "events:spent:" + uid
    with api.kv_edit(pending_key, receipt) as records:
        rows = records.get(pending_key, {})
        item = rows.get(uid)
        if not item or item["state"] not in before or item["event"] != ev:
            return False
        if route:
            target = destination(route)
            if item.get("target", target) != target:
                return False
            item["target"] = target
        if state == "superseded" and item.get("notice"):
            state = "notice"
            item.update(target=destination({"as": "nothing"}), returned=True)
        if state in ("done", "unknown", "delegated", "superseded"):
            del rows[uid]
            records[receipt] = state
        else:
            item["state"] = state
            item["attempt"] += int(state == "started")
    trace(ev, "delivery", state, route, attempt=item["attempt"])
    return True


def rule_ref(rule):
    return _ref(rule.get("id"), rule.get("key"), rule.get("value"), rule.get("text"), rule.get("scope"))
