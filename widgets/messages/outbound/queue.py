"""widgets/messages/outbound/queue.py — putting a send in the store's outbound QUEUE: replies and new messages, and the
guard that keeps the same message to the same chat from leaving twice. Nothing here touches the network.
"""
from __future__ import annotations

import os
import re
import time



def enqueue_reply(db: dict, target: dict, text: str, cc: list | None = None,
                  attachments: list | None = None, not_before: float = 0.0, ref: str = "", lane: str = "",
                  typed: bool = False, file_ref: str = "") -> dict | None:
    """The one place a reply/draft is queued for the connector to send. `messageId` (set on ingestion), never
    `n`, is the "real item" signal: only the synthetic thread identity (`resolve_reply_target`, platform + chatId
    alone) lacks it, and it has no pending item to remove. The order that already carried it, when it is not queued
    again (`_same`); None when it was queued."""
    from .. import shape as _d
    from widgets.messages import sent as _sent
    from . import lane as _lane
    ref = str(ref or "") or new_ref()       # every order names itself, so OUR send is attestable (its outbox row)
    lane = _lane.passes("reply", lane, {"ref": ref, "platform": target.get("platform")})   # held → nothing is queued
    if cannot_write(db, target.get("platform"), target.get("chatId")):
        raise _lane.Held("cannot_write", rights_refused(db, target.get("platform"), target.get("chatId")))
    if (dup := _same(db, typed, ref, target, text, attachments)):
        return dup
    _sent.outbox_open(db, ref, target, text, not_before=not_before)
    db.setdefault("pending_reply", []).append({
        "platform": target.get("platform"), "chatId": target.get("chatId"),
        "to": target.get("senderId") or target.get("chatId"),
        "name": _name_of(db, target),         # who it is for, as he hears it if it does not leave
        "messageId": target.get("messageId"), "subject": target.get("subject", ""),
        **{k: target[k] for k in ("accountId", "references") if target.get(k)},
        "msgid": target.get("msgid", ""), "text": text,
        # Reply-ALL (V2-680); empty is a plain reply, the shape every connector that ignores it expects.
        "cc": [str(a) for a in (cc or []) if str(a).strip()],
        # Local paths inside the widget's data dir (media.local_paths): photos, voice notes, documents.
        "attachments": [str(a) for a in (attachments or []) if str(a).strip()],
        **({"_file_ref": file_ref} if file_ref else {}),
        # V2-800 — a reply he asked to send LATER waits in the queue until then (`take_pending_reply`).
        **({"not_before": float(not_before), "at": time.time(), "scheduled": True} if not_before else {}),
        # V2-819 — the card's send names itself, so the connector's echo or failure settles ITS outbox row.
        **({"ref": str(ref)} if ref else {}),
        "lane": lane,                        # who asked for this exit (`connectors/exit.py`)
    })
    if target.get("messageId") is not None:
        db.setdefault("pending_read", []).append(_d._key(target))
        db["items"] = [it for it in db.get("items", []) if it is not target]


def _name_of(db: dict, target: dict) -> str:
    from widgets.chat_names import name_of
    plat, cid = str(target.get("platform") or ""), str(target.get("chatId") or "")
    row = (((db.get("chat_index") or {}).get(plat) or {}).get("rows") or {}).get(cid) or {}
    return name_of(plat, cid, str(row.get("name") or target.get("from") or ""))


def ref_for(payload: dict | None) -> str:
    """The name of the order this call queues: the composer's own (`ref`), else the one its accepted answer gave the
    caller (`contract.ORDER_REF`); "" when neither — `enqueue` then names it itself."""
    from widgets.contract import ORDER_REF
    return str((payload or {}).get("ref") or (payload or {}).get(ORDER_REF) or "")


def new_ref() -> str:
    """The id that ties an order to its echo (`connector.msg_out`) and, through it, to an errand. Not a counter: a
    restart would repeat one, and the binding must never land on somebody else's conversation (V2-259)."""
    import secrets
    return f"s{int(time.time() * 1000) % 10_000_000}-{secrets.token_urlsafe(6)}"


def enqueue(db: dict, target: dict, text: str, *, subject: str = "", objective: str = "",
            ref: str = "", attachments: list | None = None, not_before: float = 0.0,
            file_ref: str = "", scheduled: bool = False, playbook: str = "", lane: str = "", typed: bool = False) -> dict:
    """Put ONE send in the store's outbound queue. The owner flushes it to the bus, exactly as it does with a
    reply — this function never touches the network and never publishes."""
    from . import lane as _lane
    ref = ref or new_ref()
    lane = _lane.passes("send", lane, {"ref": ref, "platform": target.get("platform")})   # held → not queued
    if cannot_write(db, target.get("platform"), target.get("chatId")):
        raise _lane.Held("cannot_write", rights_refused(db, target.get("platform"), target.get("chatId")))
    if (dup := _same(db, typed, ref, target, text, attachments)):
        return dup
    order = {
        "ref": ref,
        "lane": lane,
        "platform": target.get("platform"),
        **({"accountId": target["accountId"]} if target.get("accountId") else {}),
        "to": target.get("to") or "",
        "chatId": target.get("chatId") or "",
        "name": target.get("name") or "",
        "contactId": target.get("contactId") or "",
        "text": str(text or ""),
        "at": time.time(),
    }
    if subject:
        order["subject"] = subject
    if objective:
        order["objective"] = objective
    if playbook:
        order["playbook"] = playbook            # the task's named playbook, stamped by the exit door (V2-859 T562)
    if file_ref:
        order["_file_ref"] = file_ref
    if attachments:
        order["attachments"] = [str(a) for a in attachments]
    if not_before:
        order["not_before"] = float(not_before)   # held in the queue until then — see `take_pending_send`
        if scheduled:
            order["scheduled"] = True             # V2-800: HE asked for later (not the few seconds of typing on screen)
    db.setdefault("pending_send", []).append(order)
    from widgets.messages import sent as _sent
    _sent.outbox_open(db, order["ref"], order, order["text"], not_before=float(not_before or 0))
    return order


def can_write_s() -> float:
    """How long a «he may not write here» the platform reported still holds (seconds): this card's rule
    (`prefs.can_write_s`, a row of his on top). Past it the answer is unknown again, and unknown never blocks."""
    try:
        import rules
        return float(rules.value(rules.path(widget="mensajeria"), "can_write_s", 86400.0) or 0)
    except Exception:  # noqa: BLE001 — unread: the declared default
        return 86400.0


def rights_reread_s() -> float:
    """How often a refused send may ask the platform to read that chat's rights again (seconds): this card's rule."""
    try:
        import rules
        return float(rules.value(rules.path(widget="mensajeria"), "rights_reread_s", 300.0) or 0)
    except Exception:  # noqa: BLE001 — unread: the declared default
        return 300.0


def rights_refused(db: dict, platform, chat_id) -> dict:
    """A send refused because he may not write there: the fact the refusal carries — since when the platform's «no»
    is known — and, at most once per chat every `rights_reread_s`, an ask to the platform to read that chat's rights
    again through the chat-info door (a «no» that went stale is corrected by the next answer; a refused send can
    never loop on it). The ask is saved here: nothing else of a refused send is."""
    row = (((db.get("chat_index") or {}).get(str(platform or "")) or {}).get("rows") or {}).get(str(chat_id)) or {}
    now = time.time()
    try:
        due = now - float(row.get("rightsAskedAt") or 0) >= rights_reread_s()
    except (TypeError, ValueError):
        due = True
    if due and row:
        row["rightsAskedAt"] = now
        db.setdefault("pending_chats", []).append({"platform": str(platform), "chatId": str(chat_id)})
        from .. import shape as _d
        _d.store.save(_d.WIDGET_ID, db)
    return {"since": row.get("can_write_at"), "rights_asked_again": bool(due and row)}


def cannot_write(db: dict, platform, chat_id) -> bool:
    """V2-955 M5a — the platform REPORTED that he may not write in this chat (an admins-only group, a channel he
    only reads), recently. Only a reported `false` refuses: absent, unknown or older than `can_write_s` lets the
    send go, and the platform's own refusal then comes back as a failed send with its reason."""
    if not chat_id:
        return False
    row = (((db.get("chat_index") or {}).get(str(platform or "")) or {}).get("rows") or {}).get(str(chat_id))
    if not isinstance(row, dict) or row.get("can_write") is not False:
        return False
    at = row.get("can_write_at")
    return isinstance(at, (int, float)) and time.time() - float(at) <= can_write_s()   # no «when» = unknown


def same_send_s() -> float:
    """How long the same message to the same chat is ONE send: this card's rule (`prefs.same_send_s` on its manifest,
    a row of his on top) — the one the exit door reads for a second task of his (`exit_risk.elsewhere`)."""
    try:
        import rules
        return float(rules.value(rules.path(widget="mensajeria"), "same_send_s", 180.0) or 0)
    except Exception:  # noqa: BLE001 — unread: the declared default
        return 180.0


def _send_key(t: dict) -> str:
    """Where a message goes: the chat — and, for a reply to ONE message, that message (V2-965: «yes» to two of her
    messages is two replies, never one repeated)."""
    key = f"{t.get('platform') or ''}|{str(t.get('to') or t.get('chatId') or '').strip().lower()}"
    if t.get("accountId"):
        key = f"{key}|{t['accountId']}"
    return f"{key}|{t['messageId']}" if t.get("messageId") not in (None, "") and not t.get("new") else key


def _file_key(paths) -> list[str]:
    return sorted(os.path.basename(str(p)) for p in paths or [])


def _words(text) -> str:
    return " ".join(re.findall(r"\w+", str(text or "").casefold()))


def just_sent(db: dict, target: dict, text, attachments=None) -> dict | None:
    """The order that carried this very message to this very chat a moment ago (`same_send_s`) — the same files, or
    the same words with no file — or None. An order that failed, or was stopped before it left, carried nothing."""
    since, key, files, words = time.time() - same_send_s(), _send_key(target), _file_key(attachments), _words(text)
    lost = {r.get("ref") for r in db.get("outbox") or [] if isinstance(r, dict) and r.get("state") == "failed"}
    return next((r for r in db.get("recent_sent") or []
                 if float(r.get("at") or 0) >= since and r.get("to") == key and r.get("files") == files
                 and (files or (words and r.get("text") == words)) and r.get("ref") not in lost), None)


def _same(db: dict, typed: bool, ref: str, target: dict, text, attachments) -> dict | None:
    """The last step every send shares never queues the same message twice: an order `just_sent` already carried is
    NOT queued — it answers with that order's `ref` and `already_sent`, and its own ref's row follows that order's
    outcome. Else it is remembered, and None. What he `typed` in the card's own box is his to repeat: always queued."""
    from widgets.messages import sent as _sent
    dup = None if typed else just_sent(db, target, text, attachments)
    if dup and str(dup.get("ref") or "") == str(ref or ""):
        dup = None                      # another part of the SAME order (a batch of replies): its own message
    if dup:
        _sent.outbox_same(db, ref, str(dup.get("ref") or ""), target, text)
        return {"ref": dup.get("ref"), "already_sent": True}
    now = time.time()
    db["recent_sent"] = [r for r in db.get("recent_sent") or [] if now - float(r.get("at") or 0) <= same_send_s()][-40:] \
        + [{"ref": ref, "to": _send_key(target), "files": _file_key(attachments), "text": _words(text), "at": now}]
    return None
