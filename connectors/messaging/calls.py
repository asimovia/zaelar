"""One private observer event per handoff, with separate operation and provider identities."""
from __future__ import annotations

import time
from nucleo.runtime_ids import request_token

from loguru import logger
from observability.evidence import message_ref, opaque


def _inbound_src(platform) -> str:
    """An arrival belongs to the platform service that received it."""
    return f"connectors/{platform}/service/inbound.py"


def _record(platform, op, m, ok, began, *, ms=None, files=0, error=None):
    try:
        from voice.observer import emit
        platform = platform if platform in ("whatsapp", "telegram", "email") else "other"
        outgoing = op in ("reply", "send")
        route = ("connector", platform) if outgoing else (
            (platform, "connector") if op == "inbound" else
            (("widget", "connector") if op == "queued" else ("connector", "widget")))
        chat = str(m.get("chatId") or m.get("to") or "")
        scope = (m.get("accountId") or "", platform, chat)
        mid = str(m.get("messageId") or "")
        parent = m.get("replyTo") or (mid if op == "queued" else "")
        data = {"platform": platform, "op": op, "ok": ok, "event_id": request_token(),
                "origin": route[0], "destination": route[1], "result": op if ok else "failed",
                "ms": ms if ms is not None else round((time.monotonic() - began) * 1000),
                "thread_id": opaque(scope), "message_id": message_ref(*scope, mid),
                "cause_id": message_ref(*scope, parent),
                "provider_id": opaque((*scope, m.get("msgid") or mid)) if mid else "",
                "operation_id": opaque((platform, m["ref"])) if m.get("ref") else ""}
        if op == "inbound":
            atts = m.get("attachments") or m.get("media") or []
            data.update(group=bool(m.get("isGroup")), attachments=len(atts) if isinstance(atts, (list, tuple)) else 1)
        if files:
            data["files"] = int(files)
        if not ok:
            data["error"] = ("unavailable" if isinstance(error, ConnectionRefusedError)
                             or getattr(error, "status", None) == 503 else
                             "timeout" if isinstance(error, TimeoutError) else "failed")
        if op == "inbound":
            emit("connector", f"📨 {platform}", role="system", extra=data, src=_inbound_src(platform))
        elif outgoing:
            emit("connector", f"📤 {platform} · {op} · {'✅' if ok else '⚠️'}", role="system", extra=data)
        else:
            emit("flow", "message exchange", role="system", extra=data)
    except Exception:  # noqa: BLE001 — telemetry never participates in delivery
        logger.debug("message trace unavailable")


def inbound(platform: str, msg: dict, *, ok=True, began=None) -> None:
    _record(platform, "inbound", msg, ok, began or time.monotonic())


def sent(platform: str, op: str, *, ok: bool, ms: int, to="", ref="", files=0, error=None, mid="", account="") -> None:
    _record(platform, "reply" if op == "reply" else "send", {"to": to, "ref": ref, "messageId": mid, "accountId": account},
            ok, time.monotonic(), ms=ms, files=files, error=error)


def handoff(bus, topic, msg, op):
    began = time.monotonic()
    ok = False
    try:
        bus.emit_sync(topic, msg)
        ok = op != "failed"
    finally:
        _record(msg.get("platform"), op, msg, ok, began)
