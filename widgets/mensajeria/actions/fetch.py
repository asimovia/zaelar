"""Messaging actions that ask the CONNECTOR or read without changing the screen: fetch_now,
search_archive, peek, unread, archive/trash in the real mailbox and unsend (a message of ours, deleted for everyone).

Every module-level name of `data` is read through it (`_d.<name>`), so a patch on `data` still governs every call.
"""
from __future__ import annotations

from .. import data as _d
from ..words import say as _say
from widgets.chat_names import sender_of


# PULL through the connector on demand (V2-624): a platform-wide fetch the connector serves against its real
# source; what arrives lands in the CONVERSATIONS as scrollback, never in triage (the past interrupts nobody).
def _a_fetch_now(action, payload) -> dict:
    raw = str(payload.get("platform") or "").strip().lower()
    platform = _d._PLAT_ALIASES.get(raw, raw)
    if platform not in _d._FETCH_PLATFORMS:
        if platform == "whatsapp":
            return {"ok": False,
                    "error": ("WhatsApp no permite pedirle al teléfono las conversaciones en bloque: lo "
                              "nuevo llega solo en tiempo real, y de un chat CONCRETO que ya tengamos sí "
                              "puedo traer mensajes anteriores (open + load_more)")}
        return {"ok": False,
                "error": "fetch_now necesita `platform`: 'telegram' o 'email' (WhatsApp no soporta la "
                         "traída en bloque; ver su propio error)"}
    try:
        since = float(payload.get("since_hours") or _d._FETCH_DEFAULT_H)
    except (TypeError, ValueError):
        since = _d._FETCH_DEFAULT_H
    since = max(1.0, min(since, _d._WINDOW_MAX_H))
    db = _d.load_db()
    db.setdefault("pending_fetch", []).append({"platform": platform, "since_hours": since})
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True,
            "result": {"asked": True, "platform": platform, "since_hours": since,
                       "detail": "se lo he pedido al conector; las conversaciones de ese período irán "
                                 "apareciendo en unos segundos"},
            **_d.view_data()}


# `peek` (V2-624), `search_archive` and `chat_digest` (V2-628) are ANSWER-ONLY: answer_action returns the conversation's content and nothing here has
# anything to mutate. Falling through to the generic branch would re-save the store for a read.
def _a_search_archive(action, payload) -> dict:
    _d._bring_back_found_mail(payload)
    _d._remember_found(payload)
    return _d.view_data()


def _a_peek(action, payload) -> dict:
    return _d.view_data()


def _a_unread(action, payload) -> dict:
    # Back to UNREAD in his real app (email today): the message he points at, or the one open. The rule the
    # operator set for rehearsals: never archive what the demo opened — leave it unread for the next run.
    db = _d.load_db()
    m = _d._outbound._message_ref(db, payload)
    if not m or not m.get("messageId"):
        return {"ok": False, "error": "no_message", "message": _say("which_unread", "Tell me which message to leave unread.")}
    # The message's time anchors WhatsApp's «mark as unread»; only carried when there is one.
    db.setdefault("pending_unread", []).append({**_d._key(m), **({"ts": m["ts"]} if m.get("ts") else {})})
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"unread": 1, "from": sender_of(m, m.get("who") or ""),
                                   "subject": m.get("subject") or ""}}


# ARCHIVE / DELETE in the REAL mailbox (V2-543; email only). V2-965: each mail by its STABLE id (`messageId`, or
# several in `messageIds`) — in the list, in a kept conversation, or only in the archive. ONE order for all of them, its
# outbox row waits on each mail and is sent when the mailbox confirms the last (`outbox_parts`): the act's receipt.
def disposal_targets(db: dict, payload: dict) -> tuple[list[dict], dict | None]:
    """`([the mail each id names], None)` or `([], refusal)` — ONE reading for the act, its veto, its question and his
    yes. One id that names nothing, or a message that is not a mail, refuses the whole call: said once."""
    from widgets.messages import rowid
    ids = rowid.ids_of(payload)
    if not ids:
        from widgets.contract import ASKS_WHICH
        return [], {"ok": False, **ASKS_WHICH, "error": _say("which_mail", "Tell me which mail: its id.")}
    out = []
    for mid in ids:
        hit, no = rowid.find(db, mid)
        if hit is None:
            return [], {**no, "messageId": mid}
        if hit.get("platform") != "email":
            return [], {"ok": False, "error": "email_only", "message": _say(
                "archive_email_only", "Archiving or deleting in the real app works for mail only: for WhatsApp or "
                "Telegram I can mark it read or hide it here.")}
        out.append(hit)
    return out, None


def _a_archive(action, payload) -> dict:
    from widgets.messages import rowid
    from widgets.messages import sent as _sent
    db = _d.load_db()
    hits, refused = disposal_targets(db, payload)
    if refused:
        return {**refused, **_d.view_data()}
    ref = _d._outbound.ref_for(payload) or _d._outbound.new_ref()
    _sent.outbox_open(db, ref, {**hits[0], "name": sender_of(hits[0])}, "", kind=action)
    gone = {rowid.key(h): h for h in hits}
    hits = list(gone.values())
    _sent.outbox_parts(db, ref, list(gone), [sender_of(h) for h in hits])
    for h in hits:
        db.setdefault(f"pending_{action}", []).append({**_d._key(h), "msgid": str(h.get("msgid") or ""), "ref": ref})
    db["items"] = [it for it in db.get("items", []) if rowid.key(it) not in gone]
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"action": action, "ref": ref, "count": len(hits),
                                   "mails": [{"from": sender_of(h), "subject": h.get("subject", "")} for h in hits],
                                   "detail": "ordered: the mailbox confirms it on the order's row"},
            **_d.view_data()}


def asked_mail(payload: dict) -> dict:
    """The mails a trash names, for its question (`confirm_values`): «subject — sender», each. {} when one is not found."""
    hits, refused = disposal_targets(_d.load_db(), dict(payload or {}))
    if refused or not hits:
        return {}
    named = ["  — ".join(x for x in (str(h.get("subject") or "").strip(), sender_of(h)) if x).replace("  — ", " — ")
             for h in hits]
    return {"item": "; ".join(f"«{x}»" for x in named), "n": str(len(named))}


def bound_mail(payload: dict) -> dict:
    """The call bound to the mails it names NOW (V2-950 P5b), each by its composite id: what his yes deletes is what
    he was asked about, whatever arrives in between."""
    from widgets.messages import rowid
    hits, refused = disposal_targets(_d.load_db(), dict(payload or {}))
    if refused or not hits:
        return payload
    rest = {k: v for k, v in payload.items() if k not in ("messageId", "messageIds")}
    return {**rest, "messageIds": [rowid.key(h) for h in hits]}


#: Where a message that was already sent can be deleted for everyone. Any other channel is a declared refusal.
_UNSEND_PLATFORMS = ("whatsapp",)


def unsent(db: dict, payload: dict) -> tuple[dict | None, dict | None]:
    """`(the message of OURS an `unsend` call names, None)` or `(None, refusal)`: in the chat of `contact` (the open
    chat with none), the LAST one we sent — or the last one carrying `text` — that its connector knows by a real id
    (never the `sent:<ts>` of a send whose id did not come back). The ONE reading for the act, its dry check and its
    question."""
    p = dict(payload or {})
    if (mid := str(p.get("messageId") or "").strip()):         # V2-965: the message of ours by its stable id
        from widgets.messages import rowid
        plat, cid, own = rowid.split(mid)
        a = db.get("active_chat") or {}
        plat, cid = plat or str(a.get("platform") or ""), cid or str(a.get("chatId") or "")
        th = (db.get("threads") or {}).get(f"{plat}|{cid}") or {}
        m = next((m for m in th.get("msgs") or [] if isinstance(m, dict) and str(m.get("id") or "") == own
                  and m.get("dir") == "out"), None)
        if m is None or own.startswith("sent:"):
            return None, {"ok": False, "error": "no_message", "message": _say(
                "unsend_none", "I find no message of ours in that chat that I can delete.")}
        if plat not in _UNSEND_PLATFORMS:
            return None, {"ok": False, "error": "unsupported", "message": _say(
                "unsend_unsupported", "{channel} does not let me delete a message that was already sent.",
                channel=_d._outbound.label(plat))}
        return {"platform": plat, "chatId": cid, "name": str(th.get("name") or cid), "messageId": own,
                "body": str(m.get("body") or "")}, None
    if str(p.get("contact") or "").strip():
        t = _d._outbound.resolve_target({**p, "text": "-"})
        if not t.get("ok"):
            return None, t
    else:
        a = db.get("active_chat") or {}
        t = {"platform": str(a.get("platform") or ""), "chatId": str(a.get("chatId") or ""), "name": ""}
        if not t["chatId"]:
            return None, {"ok": False, "error": "unsend needs `contact`: whose chat the message is in",
                          "needs": ["contact"], "slot": "contact", "say": "widgets.messages.refusal_who_to"}
    plat = str(t.get("platform") or "")
    if plat not in _UNSEND_PLATFORMS:
        return None, {"ok": False, "error": "unsupported", "message": _say(
            "unsend_unsupported", "{channel} does not let me delete a message that was already sent.",
            channel=_d._outbound.label(plat))}
    digits = "".join(ch for ch in str(t.get("to") or "") if ch.isdigit())
    chat, th = next(((cid, th) for k, th in (db.get("threads") or {}).items() for p_, _s, cid in [str(k).partition("|")]
                     if p_ == plat and isinstance(th, dict) and (cid in (t.get("chatId"), t.get("to")) or (
                         digits and cid.split("@")[0] == digits))), ("", {}))
    want = " ".join(str(p.get("text") or "").casefold().split())
    ours = [m for m in reversed(th.get("msgs") or []) if isinstance(m, dict) and m.get("dir") == "out"
            and str(m.get("id") or "") and not str(m["id"]).startswith("sent:")
            and (not want or want in " ".join(str(m.get("body") or "").casefold().split()))]
    if not ours:
        return None, {"ok": False, "error": "no_message", "message": _say(
            "unsend_none", "I find no message of ours in that chat that I can delete.")}
    return {"platform": plat, "chatId": chat, "name": str(t.get("name") or th.get("name") or chat),
            "messageId": str(ours[0]["id"]), "body": str(ours[0].get("body") or "")}, None


def _a_unsend(action, payload) -> dict:
    """Delete for everyone a message WE sent: the order goes to its connector (`msg.trash`), and its outbox row is
    its receipt — sent when the connector says it is gone, failed with the platform's own reason."""
    db = _d.load_db()
    from .replies import fingerprint, mismatch
    m, no = unsent(db, payload)
    if no or (no := mismatch(payload, fingerprint, m)):
        return no
    ref = _d._outbound.ref_for(payload) or _d._outbound.new_ref()
    lane = _d._outbound.lane.passes("unsend", "", {"ref": ref, "platform": m["platform"]})   # held → nothing is queued
    from widgets.messages import sent as _sent
    _sent.outbox_open(db, ref, m, m["body"], kind="unsend")
    db.setdefault("pending_trash", []).append({"platform": m["platform"], "chatId": m["chatId"],
                                               "messageId": m["messageId"], "ref": ref, "lane": lane,
                                               "kind": "unsend"})
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"to": m["name"], "channel": m["platform"], "ref": ref, "text": m["body"]},
            **_d.view_data()}
