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


# ARCHIVE / DELETE in the REAL mailbox (V2-543; email only). Same `n` addressing as read/dismiss. The item leaves
# the widget AND the order travels to the connector: archiving only here would make the widget lie about the inbox.
def _a_archive(action, payload) -> dict:
    n = payload.get("n")
    mid = payload.get("messageId")
    db = _d.load_db()
    items = _d._renumber(db.get("items", []))
    hit = next((it for it in items
                if (n is not None and it.get("n") == n) or (mid and it.get("messageId") == mid)), None)
    if hit is None:
        from widgets.contract import ASKS_WHICH
        return {"ok": False, **ASKS_WHICH,
                "error": _no_message(n),
                **_d.view_data()}
    if hit.get("platform") != "email":
        return {"ok": False,
                "error": ("archivar/borrar en la app real solo está soportado para EMAIL hoy — para "
                          "WhatsApp/Telegram usa read (marcar leído) o dismiss (descartar del widget)"),
                **_d.view_data()}
    db.setdefault(f"pending_{action}", []).append(_d._key(hit))
    db["items"] = [it for it in db.get("items", []) if it is not hit]
    _d.store.save(_d.WIDGET_ID, db)
    verb = "archivado" if action == "archive" else "enviado a borrar"
    return {"ok": True, "result": {"action": action, "from": sender_of(hit),
                                   "subject": hit.get("subject", ""), "detail": verb},
            **_d.view_data()}


def _mail_at(payload: dict) -> dict | None:
    """The mail a call names by its number in the list (or its id), as `_a_archive` finds it."""
    n, mid = payload.get("n"), payload.get("messageId")
    items = _d._renumber(_d.load_db().get("items", []))
    return next((it for it in items if (n is not None and str(it.get("n")) == str(n))
                 or (mid and it.get("messageId") == mid)), None)


def asked_mail(payload: dict) -> dict:
    """The mail a trash names, for its question (`confirm_values`): «its subject — its sender». {} when not found."""
    hit = _mail_at(payload)
    return {"item": " — ".join(x for x in (str(hit.get("subject") or "").strip(), sender_of(hit)) if x)} if hit else {}


def bound_mail(payload: dict) -> dict:
    """The call bound to the mail it names NOW (V2-950 P5b): its id, never its position — a mail that arrives
    between the question and his yes renumbers the list, and his yes deletes the mail he was asked about."""
    hit = _mail_at(payload)
    if not hit or not hit.get("messageId"):
        return payload
    return {**{k: v for k, v in payload.items() if k != "n"}, "messageId": hit["messageId"]}


def chat_of(payload: dict) -> dict:
    """Whom a reply goes to, read off the card's chat `n` even when it is not on screen, and its channel (an unreadable
    card is said by its reader, `exit_risk._card_values`)."""
    v, n = _d.view_data(), payload.get("n")
    rows = (v.get("active_items") or []) if v.get("active_chat") else (v.get("chats") or [])
    hit = next((r for r in rows if r.get("n") == n), None) or {}
    who = str(hit.get("from") or hit.get("name") or "")
    return {"who": who, "channel": _d._outbound.label(str(hit.get("platform") or ""))} if who else {}


def _no_message(n) -> str:
    """The refusal of a write by number on a message the list does not have (`actions/open.no_row`)."""
    from widgets.mensajeria.actions.open import no_row
    return no_row(n) if n is not None else "no encuentro ese mensaje: ¿cuál quiere?"


#: Where a message that was already sent can be deleted for everyone. Any other channel is a declared refusal.
_UNSEND_PLATFORMS = ("whatsapp",)


def unsent(db: dict, payload: dict) -> tuple[dict | None, dict | None]:
    """`(the message of OURS an `unsend` call names, None)` or `(None, refusal)`: in the chat of `contact` (the open
    chat with none), the LAST one we sent — or the last one carrying `text` — that its connector knows by a real id
    (never the `sent:<ts>` of a send whose id did not come back). The ONE reading for the act, its dry check and its
    question."""
    p = dict(payload or {})
    if str(p.get("contact") or "").strip():
        t = _d._outbound.resolve_target({**p, "text": "-"})
        if not t.get("ok"):
            return None, t
    else:
        a = db.get("active_chat") or {}
        t = {"platform": str(a.get("platform") or ""), "chatId": str(a.get("chatId") or ""), "name": ""}
        if not t["chatId"]:
            return None, {"ok": False, "error": "unsend needs `contact`: whose chat the message is in",
                          "needs": ["contact"], "slot": "contact", "say": "widgets.mensajeria.refusal_who_to"}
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
    m, no = unsent(db, payload)
    if no:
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
