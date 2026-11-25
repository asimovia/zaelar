"""Messaging actions that ask the CONNECTOR or read without changing the screen: fetch_now,
search_archive, peek, unread and archive/trash in the real mailbox.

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


def _no_message(n) -> str:
    """The refusal of a write by number on a message the list does not have (`actions/open.no_row`)."""
    from widgets.mensajeria.actions.open import no_row
    return no_row(n) if n is not None else "no encuentro ese mensaje: ¿cuál quiere?"
