"""The messaging card's ANSWERING actions — ops that return data and never write (V2-778 F1). Every name of `data` is
read through the module (`_d.<name>`) so a patch on `data` still governs it; `data.answer_action` resolves here."""
from __future__ import annotations

from widgets.mensajeria import data as _d
from widgets.contract import ASKS_WHICH


def answer_action(action: str, payload: dict | None = None) -> dict | None:
    """READ-ONLY answer/validation for the backed route (V2-543): computes the ANSWER and vetoes an invalid order
    without touching the store (the mutation still goes through the owner). Must never call store.save."""
    payload = payload or {}
    if action in ("send_to", "forward"):
        return _named(payload, _send_or_forward(action, payload))
    if action in ("reply", "send_draft", "create_group", "add_to_group", "remove_from_group", "leave_group", "unsend"):
        from .actions.send import would_refuse      # a reply with nothing to answer, a draft or a group not there
        return _named(payload, would_refuse(action, payload))
    if action == "show_view":
        return _show_view(payload)
    if action == "fetch_now":
        return _fetch_now(payload)
    if action == "peek":
        return _d._peek_answer(payload)
    if action == "search_archive":
        return _d._search_archive_answer(payload)
    if action == "chat_digest":
        return _d._chat_digest_answer(payload)
    if action == "open":
        return _open(payload)
    if action == "load_more":
        return _load_more(payload)
    if action in ("archive", "trash"):
        return _archive_or_trash(action, payload)
    if action in ("readchat", "hide"):
        return _by_number(action, payload)
    if action in ("read", "dismiss"):
        return _message_by_number(payload)
    if action in ("discard_draft", "cancel_send"):
        return _held_row(action, payload)
    return None


def _held_row(action: str, payload: dict) -> dict | None:
    """A held draft dropped, or a scheduled send stopped: refused BEFORE the owner's queue when it names nothing there,
    by the act's own reader on a copy (`held.cancel` edits the dict it is given). A queued act that finds nothing
    answers nobody, and his «get rid of them» was told done while both drafts stayed."""
    import copy
    db = _d.load_db()
    if action == "discard_draft":
        key, refused = _d._held.to_discard(db, contact=str(payload.get("contact") or ""), key=str(payload.get("key") or ""))
        return refused or {"ok": True, "result": {"will": "discard", "key": key}}
    out = _d._held.cancel(copy.deepcopy(db), ref=str(payload.get("ref") or ""), contact=str(payload.get("contact") or ""))
    return None if out.get("ok") else out


def _named(payload: dict, ans: dict | None) -> dict | None:
    """The answer of an accepted order (a message, a group act), carrying the order's `ref` (the composer's own, else
    minted now: nothing is written) so whoever asked can follow THAT order to its receipt — the owner queues it under
    the same name (`server_api._route_backed`, `outbound.ref_for`); a refusal as is."""
    if isinstance(ans, dict) and ans.get("ok") is False:
        return ans
    ans = ans or {"ok": True, "result": {}}
    return {**ans, "result": {**(ans.get("result") or {}), "ref": str(payload.get("ref") or "") or _d._outbound.new_ref()}}


def _message_by_number(payload: dict) -> dict | None:
    """`read`/`dismiss` of a message by number or id: refused before the owner runs it when the list has no such
    message (None = it is there, the act answers for itself)."""
    n, mid = payload.get("n"), payload.get("messageId")
    n = int(n) if isinstance(n, str) and n.strip().isdigit() else n
    items = _d._renumber(_d.load_db().get("items", []))
    if any((n is not None and it.get("n") == n) or (mid and it.get("messageId") == mid) for it in items):
        return None
    return {"ok": False, **ASKS_WHICH, "error": _no_message(n)}


def _by_number(action: str, payload: dict) -> dict:
    """A write in his real app by number (`readchat`, `hide`): WHICH chat it will reach, by the act's own reader, or the
    refusal of a row the list he sees does not have — said before the owner runs it, never a past."""
    from .actions.groups import hide_target
    from .actions.open import no_row, row_at
    db = _d.load_db()
    n = payload.get("n")
    if action == "readchat":
        m = row_at(db, n) if n is not None else None
        hit = (m["platform"], m["chatId"], m.get("name") or "") if m else None
    else:
        hit = hide_target(db, n)
    if not hit:
        return {"ok": False, **ASKS_WHICH, "error": no_row(n)}
    return {"ok": True, "result": {"will": action, "chat": hit[2], "platform": hit[0]}}


def _send_or_forward(action: str, payload: dict) -> dict | None:
    # V2-683 — the veto runs BEFORE the owner's mailbox: an unresolvable recipient is never queued to fail unseen.
    if action == "forward":
        # full21 E3: a forward with no note must be refused in forward's own words, not send_to's.
        if not str(payload.get("text") or "").strip():
            return {"ok": False, "error": "falta `text` en forward: la nota para esa persona con lo que el "
                                          "operador quiere decirle — vuelve a llamar a forward con contact, "
                                          "text y from"}
        # The channel he named, else the contact's own (`resolve_target` → `directory.channel_for`), as the act does.
        named = str(payload.get("channel") or payload.get("platform") or "").strip().lower()
        payload = {**{k: v for k, v in payload.items() if k not in ("channel", "platform")},
                   "contact": payload.get("contact") or payload.get("to"), **({"channel": named} if named else {})}
        if (no_files := _d._forward_files.forward_without_files(_d.load_db(), payload)):
            return no_files
    t = _d._outbound.resolve_target(payload)
    if not t.get("ok"):
        return t
    return {"ok": True, "result": {"to": t.get("name"), "channel": t.get("platform")}}


def _show_view(payload: dict) -> dict | None:
    from .actions.open import view_of          # the act's own reading of platform and kind: never refuse what it shows
    from . import chatlist as _cl
    db = _d.load_db()
    platform, kind, why = view_of(payload, db)
    if why:
        return {"ok": False, "error": why}
    chats = [c for c in _d._group_chats(_d._visible_items(db))
             if not platform or c.get("platform") == platform]
    result = {"platform": platform or "all", "count": len(chats),
              "chats": [{"n": c.get("n"), "name": c.get("name"), "platform": c.get("platform"),
                         "count": c.get("count")} for c in chats[:12]]}
    # V2-624 — PREVIEW of the criterion the owner is about to persist: `window_h` answers with that window's rows NOW.
    if platform and "window_h" in payload:
        try:
            win = float(payload.get("window_h") or 0)
        except (TypeError, ValueError):
            return {"ok": False,
                    "error": "window_h tiene que ser un número de HORAS (72 = últimos 3 días); "
                             "0 quita el criterio y vuelve a la vista de pendientes"}
        if win > 0:
            rows = _d._activity_chats(db, platform, min(win, _d._WINDOW_MAX_H))
            result.update({"criteria": {"window_h": min(win, _d._WINDOW_MAX_H)},
                           "activity_count": len(rows),
                           "activity": [{"name": r["name"], "isGroup": r["isGroup"],
                                         "unread": r["unread"], "inWindow": r["inWindow"]}
                                        for r in rows[:12]]})
            if platform in _d._FETCH_PLATFORMS and len(rows) < 3:
                result["detail"] = (f"solo tengo {len(rows)} conversación(es) guardadas en esa ventana — "
                                    f"fetch_now {{platform:'{platform}'}} trae del conector la actividad "
                                    f"real del período")
    else:
        result.update(_d._activity_answer(db, platform))
    if kind:
        result.update(_cl.of_kind(db, platform, kind))
    return {"result": result}


def _fetch_now(payload: dict) -> dict | None:
    raw = str(payload.get("platform") or "").strip().lower()
    platform = _d._PLAT_ALIASES.get(raw, raw)
    if platform not in _d._FETCH_PLATFORMS:
        if platform == "whatsapp":
            return {"ok": False,
                    "error": ("WhatsApp no permite pedirle al teléfono las conversaciones en bloque: lo "
                              "nuevo llega solo en tiempo real, y de un chat CONCRETO que ya tengamos sí "
                              "puedo traer mensajes anteriores (open + load_more)")}
        return {"ok": False,
                "error": "fetch_now necesita `platform`: 'telegram' o 'email'"}
    try:
        since = float(payload.get("since_hours") or _d._FETCH_DEFAULT_H)
    except (TypeError, ValueError):
        since = _d._FETCH_DEFAULT_H
    since = max(1.0, min(since, _d._WINDOW_MAX_H))
    return {"result": {"asked": True, "platform": platform, "since_hours": since,
                       "detail": "pedido al conector — las conversaciones de ese período irán apareciendo "
                                 "en unos segundos; vuelve a mirar (show_view o peek) cuando lleguen"}}


def _open(payload: dict) -> dict | None:
    n, name = _d._open_ref(payload)
    if n is None and not name:
        return None
    from .actions.open import _NOT_FOUND, resolve_ref, several   # the action's own resolver: never refuse what it opens
    hit = resolve_ref(_d.load_db(), n, name, _d._PLAT_ALIASES.get(str(payload.get("platform") or "").strip().lower(), ""))
    if hit is None:
        return {"ok": False, "error": _NOT_FOUND}
    if hit.get("several"):
        return several(hit)
    return {"result": {"found": hit.get("name"), "platform": hit.get("platform")}}   # what it resolved, never a past: the owner has not run it yet


def _load_more(payload: dict) -> dict | None:
    db = _d.load_db()
    chat = db.get("active_chat")
    if payload.get("platform") and payload.get("chatId") is not None:
        chat = {"platform": payload.get("platform"), "chatId": payload.get("chatId")}
    if not chat:
        return {"ok": False,
                "error": "no hay ninguna conversación abierta — abre primero el chat con open y vuelve a "
                         "llamar a load_more"}
    if chat.get("platform") not in _d._HISTORY_PLATFORMS:
        return {"ok": False,
                "error": f"traer mensajes anteriores no está soportado para {chat.get('platform')} todavía"}
    if (_d._thread_meta(db, chat) or {}).get("complete"):
        return {"result": {"loaded": 0, "complete": True,
                           "detail": "ya tienes el principio de esta conversación"}}
    return {"result": {"asked": True, "platform": chat.get("platform"),
                       "detail": "se los he pedido a la app; aparecerán arriba en cuanto lleguen"}}


def _archive_or_trash(action: str, payload: dict) -> dict | None:
    n = payload.get("n")
    mid = payload.get("messageId")
    items = _d._visible_items(_d.load_db())
    hit = next((it for it in items
                if (n is not None and it.get("n") == n) or (mid and it.get("messageId") == mid)), None)
    if hit is None:
        return {"ok": False, **ASKS_WHICH,
                "error": _no_message(n)}
    if hit.get("platform") != "email":
        return {"ok": False,
                "error": ("archivar/borrar en la app real solo está soportado para EMAIL hoy — para "
                          "WhatsApp/Telegram usa read (marcar leído) o dismiss (descartar del widget)")}
    from widgets.chat_names import sender_of
    return {"result": {"will": action, "from": sender_of(hit), "subject": hit.get("subject", "")}}   # queued for the owner: not done yet


def _no_message(n) -> str:
    """The refusal of a write by number on a message the list does not have (`actions/open.no_row`)."""
    from widgets.mensajeria.actions.open import no_row
    return no_row(n) if n is not None else "no encuentro ese mensaje: ¿cuál quiere?"
