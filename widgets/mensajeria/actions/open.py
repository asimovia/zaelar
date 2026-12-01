"""Messaging actions that move the SCREEN: which list or lens is shown, which conversation is open, and asking
the app for more of it (show_view, open, close, load_more, chats_more, readchat).

Every module-level name of `data` is read through it (`_d.<name>`), so a patch on `data` still governs every call.
"""
from __future__ import annotations

from loguru import logger

from .. import chatlist as _cl
from .. import data as _d
from .. import groups as _gr
from .. import group_info as _gi


# CHANGE WHAT IS SHOWN and ANSWER (V2-543): «vuelve a la lista principal» / «muéstrame solo el WhatsApp» are THIS
# action — re-showing the widget changes nothing. Returns the matching chats so the turn answers with names.
_NO_VIEW = ("no reconozco esa vista — vuelve a llamar a show_view con `platform`: 'all' "
            "(la lista principal unificada), 'whatsapp', 'telegram' o 'email'")


def view_of(payload: dict, db: dict) -> tuple[str, str | None, str | None]:
    """`(platform, kind, error)` of a `show_view`: the platform it names — with only a `kind`, the chat list on screen —
    and the kind filter of that list (`chatlist.kind_of`). One reading for the answer and the act."""
    raw = str(payload.get("platform") or payload.get("view") or "").strip().lower()
    if not raw and payload.get("kind"):
        raw = str((db.get("view") or {}).get("platform") or "")
    if raw not in _d._PLAT_ALIASES:
        return "", None, _NO_VIEW
    platform = _d._PLAT_ALIASES[raw]
    kind, why = _cl.kind_of(platform, payload.get("kind"))
    return platform, kind, why


def _a_show_view(action, payload) -> dict:
    db = _d.load_db()
    from .. import picker
    if "new" in payload or (picker.state(db) and ("search" in payload or payload.get("more") is True)):
        return picker.act(db, payload)          # «Nuevo chat»: his contacts as a face of the list
    db.pop("picker", None)                       # any other list view leaves it
    platform, kind, why = view_of(payload, db)
    if why:
        return {"ok": False, "error": why}
    db["active_chat"] = None            # every list view exits an open thread ("volver" included)
    if platform == "email":             # the mail section opens on its folder's list, never on a stale message
        from .. import mailbox as _mbx
        _mbx.section(db)
    # The per-platform view CRITERION (V2-624): `window_h` present sets it (0/negative clears); absent KEEPS the
    # previous one — per-platform state that persists and stays VISIBLE on the lens (a chip with a ✕).
    if platform and "window_h" in payload:
        try:
            win = float(payload.get("window_h") or 0)
        except (TypeError, ValueError):
            return {"ok": False,
                    "error": "window_h tiene que ser un número de HORAS (72 = últimos 3 días); "
                             "0 quita el criterio y vuelve a la vista de pendientes"}
        crit = db.setdefault("lens_criteria", {})
        if win > 0:
            crit[platform] = {"window_h": min(win, _d._WINDOW_MAX_H)}
        else:
            crit.pop(platform, None)
    _d._push_view(db, platform, kind)
    # Entering WhatsApp or Telegram shows its chat list; the first page is (re)asked from the connector here,
    # so the voice and the header icon both get it.
    _cl.ask(db, platform)
    _d.store.save(_d.WIDGET_ID, db)
    out = _d.view_data()
    chats = _view_rows(db, platform, kind, out)
    result = {"platform": platform or "all", "count": len(chats),
              "chats": [{"n": c.get("n"), "name": c.get("name"), "platform": c.get("platform"),
                         "count": c.get("count")} for c in chats[:12]]}
    result.update(_d._activity_answer(_d.load_db(), platform))
    if kind:                            # the chat list's filter: the rows it shows now, by name
        result.update(_cl.of_kind(db, platform, kind))
    return {"ok": True, "result": result, **out}


def _view_rows(db: dict, platform: str, kind, out: dict | None = None) -> list[dict]:
    """The numbered rows a view shows: the one inbox for the chats (V2-955 M3), the mail items for the mail section."""
    if not platform or platform in _cl.LIST_PLATFORMS:
        from ..views import inbox
        return inbox.numbered(db, platform, str(kind or "all"))
    items = (out or {}).get("chats") if out is not None else _d._group_chats(_d._visible_items(db))
    return [c for c in items or [] if c.get("platform") == platform]


_NOT_FOUND = "no encuentro ese chat — vuelve a llamar a open con el `n` de la lista o con `name` tal como aparece en ella"
#: How many of the chats a name may mean are named back when he is asked which.
_SEVERAL_MAX = 6


def several(match: dict, act: str = "open") -> dict:
    """A name that means several chats, to open one or read one (`act`): a question to him, never one chosen for him."""
    from widgets.contract import ASKS_WHICH
    return {"ok": False, **ASKS_WHICH, "candidates": match["several"],
            "error": "hay varios chats con ese nombre: " + "; ".join(match["several"])
                     + f" — pregúntale cuál y vuelve a llamar a {act} con el nombre entero o con `platform`"}


def resolve_ref(db: dict, n, name, platform: str = ""):
    """The ONE resolver the veto (`answers._open`) and the action both ask (demo b136, E2: the veto did not know the
    last find): `n` on the list; `name` on the list, the chats held, then the last find by a shared word; neither →
    the last find («open it»)."""
    lf = _d.last_found(db)
    if n is not None:      # `n` addresses the LIST on screen and nothing else: never guess a conversation outside it
        return row_at(db, n)
    named = _d._one_named(_d._chats_named(db, name, platform)) if name else []
    if len(named) > 1:     # several chats answer to that name: he is asked which, none is picked for him
        return {"several": [f"{c.get('name')} ({c.get('platform')})" for c in named[:_SEVERAL_MAX]]}
    match = named[0] if named else None
    if match is None and lf:
        import re as _re
        from ..views.thread import _norm_txt
        words = lambda t: set(_re.findall(r"[^\W_]{4,}", _norm_txt(t)))  # noqa: E731
        if not name or words(name) & words(" ".join(str(lf.get(k) or "") for k in ("name", "chatId", "subject"))):
            match = {"platform": lf["platform"], "chatId": lf["chatId"]}
    return match


def row_at(db: dict, n):
    """The conversation at place `n` of the list he SEES: a platform's chat list (WhatsApp, Telegram — its kind filter
    and window included) when that is on screen, else the main list's numbering. None past its end."""
    view = db.get("view") or {}
    platform = str(view.get("platform") or "")
    if (platform in _cl.LIST_PLATFORMS or not platform) and not db.get("active_chat"):
        # V2-955 M3: the list he sees is the ONE inbox, under the platform mark and the kind he picked — «abre el 3»
        # is its third row, and it opens where that conversation last spoke.
        try:
            i = int(n)
        except (TypeError, ValueError):
            logger.debug(f"mensajeria: «{n!r}» names no row of the list he sees: it is not a number")
            return None
        from ..views import inbox
        rows = inbox.numbered(db, platform, str(view.get("kind") or "all"))
        if not 0 < i <= len(rows):
            return None
        c = rows[i - 1]
        last = next((h for h in c["chats"] if h["platform"] == (platform or c["platform"])), c["chats"][0])
        return {"platform": last["platform"], "chatId": last["chatId"], "name": c["name"], "kind": c["kind"]}
    return next((c for c in _d._group_chats(_d._visible_items(db)) if c.get("n") == n), None)


# Open/close a chat thread: pure navigation by click or voice (N = the CHAT `n`; see _group_chats), or by NAME
# (V2-543): containment over accent-stripped forms, both ways.
def _a_open(action, payload) -> dict:
    n, name = _d._open_ref(payload)
    db = _d.load_db()
    if payload.get("contact") or payload.get("_memberId") or payload.get("_contactId") or payload.get("_address"):   # a PERSON, with or without a conversation yet
        from .. import person
        db.pop("picker", None)              # chosen from «Nuevo chat», or by name: the list's face is left
        return person.open_person(db, payload, _open_chat)
    tab = str(payload.get("tab") or "").strip().lower()
    if tab and tab not in _gr.TABS:
        return {"ok": False, "error": f"`tab` es uno de {', '.join(_gr.TABS)}", **_d.view_data()}
    active = db.get("active_chat")
    if tab and active and n is None and not name and payload.get("chatId") is None:
        # A tab of the group already open (Chat · Members · Files): the same chat, another screen of it.
        if tab == "members":                 # its page and his search are that screen's state (V2-955 M5b)
            was = active.get("tab")
            if not _gr.turn(db, active, payload):
                return {"ok": True, **_members_answer(db, active)}     # nothing changed: nothing written, nothing emitted
            _d.store.save(_d.WIDGET_ID, db)
            # a search or one more page of the members face answers with THAT page, never the whole card again
            return {"ok": True, **_members_answer(db, active)} if was == "members" else _d.view_data()
        if tab == "info" and payload.get("ask"):          # the act's own question, for the sheet that asks it
            return {"ok": True, "group_ask": _gi.question(active, payload.get("ask"))}
        changed = active.get("tab") != tab
        active["tab"] = tab
        for k in ("members_q", "members_pages"):
            changed = active.pop(k, None) is not None or changed
        if tab == "info":                                  # who he is in it, fresh: what he may change follows
            changed = _gr.ask_members(db, active.get("platform"), active.get("chatId")) or changed
        face = None
        if tab == "info" and payload.get("link") in ("show", "create"):      # a key: asked of the platform only now
            face, wrote = _gi.link(db, active, payload["link"], _gr._cl.ASK_TIMEOUT_S)
            was_here, changed = not changed, changed or wrote
        if changed:
            _d.store.save(_d.WIDGET_ID, db)
        if face is not None:                # on the Info face already: the link's face alone, never the card again
            return {"ok": True, "group_link": face, **({} if was_here else _d.view_data())}
        return _d.view_data()
    result = _open(db, n, name, payload)
    db = _d.load_db()
    active = db.get("active_chat")
    if result.get("ok") is not False and active and _gr.is_group(db, active):
        if (tab or "chat") == "members":
            _gr.turn(db, active, payload)
        else:
            active["tab"] = tab or "chat"
            _gr.ask_members(db, active.get("platform"), active.get("chatId"))   # who is in it, fresh from the app
        _d.store.save(_d.WIDGET_ID, db)
        return {**result, **_d.view_data()}
    return result


def _members_answer(db: dict, active: dict) -> dict:
    """The members face alone: the answer to a search or to «more», as the card's `group` carries it."""
    platform, cid = str(active.get("platform") or ""), str(active.get("chatId") or "")
    return {"group_members": {"id": cid, "platform": platform,
                              **_gr.members_view(_gr._cl.row(db, platform, cid) or {}, active, platform)}}


def _open(db: dict, n, name, payload: dict) -> dict:
    """ONE door: a reference (`n`, a `name`, «open it») resolves to its identity and opens like a DIRECT one (by name
    only the pointer used to move, and a list row held nothing of closed back to the list as an empty thread)."""
    if payload.get("platform") and payload.get("chatId") is not None and n is None and not name:
        return _open_chat(db, payload.get("platform"), payload.get("chatId"))
    match = resolve_ref(db, n, name, _d._PLAT_ALIASES.get(str(payload.get("platform") or "").strip().lower(), ""))
    if not match:
        return {"ok": False, "error": _NOT_FOUND, **_d.view_data()} if (n is not None or name) else _d.view_data()
    if match.get("several"):
        return {**several(match), **_d.view_data()}
    return _open_chat(db, match["platform"], match["chatId"], known=match)


def _carry_draft(db: dict, was: dict | None, now: dict) -> None:
    """Moving the route of ONE person's conversation to her other chat (the composer's chip, a quote) carries what he
    was writing: the draft — text and files — moves to the newly opened chat and the old chat's is cleared. A move to
    somebody else's chat carries nothing (V2-955 M3)."""
    if not was or (was.get("platform"), str(was.get("chatId"))) == (now["platform"], str(now["chatId"])):
        return
    from ..views import inbox
    conv = inbox.of_chat(db, was.get("platform"), was.get("chatId"))
    if not conv or not any((h["platform"], str(h["chatId"])) == (now["platform"], str(now["chatId"])) for h in conv["chats"]):
        return
    drafts = db.get("drafts") or {}
    old = drafts.pop(_d._drafts.key(was), None)
    if old and (str(old.get("text") or "").strip() or old.get("files")):
        moved = {**old, "key": _d._drafts.key(now), "target": {**(old.get("target") or {}), **now}}
        drafts[moved["key"]] = moved
        if (db.get("draft") or {}).get("key") == old.get("key"):
            db["draft"] = moved


def _open_chat(db: dict, platform, chat_id, known: dict | None = None) -> dict:
    """Open one conversation by identity; a bare one (no `known` row) must be held or listed, never arbitrary."""
    db.pop("picker", None)              # any conversation opened leaves «Nuevo chat»: back is his inbox
    from widgets.messages import thread as _th
    key_, at = (platform, chat_id), (platform, str(chat_id))
    _carry_draft(db, db.get("active_chat"), {"platform": platform, "chatId": chat_id})
    db["active_chat"] = {"platform": platform, "chatId": chat_id}
    if _th.window(db, *key_) or any((i.get("platform"), str(i.get("chatId"))) == at for i in db.get("items", [])):
        # Opening IS reading, locally only (the lens dot reads it); marking read in the real app stays `read`.
        _th.mark_read(db, *key_)
        _d.await_found(db, *key_)   # the found mail not held yet: asked back, kept open
        _d.store.save(_d.WIDGET_ID, db)
        return _d.view_data()
    if _d.await_found(db, *key_):   # the last archive find, asked back and kept open while it arrives
        _d.store.save(_d.WIDGET_ID, db)
        return _d.view_data()
    listed = _cl.row(db, *key_) or known
    if listed is None:
        db["active_chat"] = None
        return {"ok": False, "error": "no tengo esa conversación guardada", **_d.view_data()}
    # Held nothing of yet: the thread is born with the list's name, its latest messages are asked, and `opening`
    # keeps it from auto-closing as empty meanwhile.
    th = _th._thread(db, *key_)
    th["name"] = th.get("name") or listed.get("name") or ""
    if listed.get("kind") == "group" or listed.get("isGroup"):
        th["isGroup"] = True
    db["opening"] = {"key": _th.key(*key_), "at": _d.time.time()}
    if platform in _d._HISTORY_PLATFORMS:
        db.setdefault("pending_history", []).append({
            "platform": platform, "chatId": chat_id, "limit": _d._HISTORY_LIMIT,
            "beforeTs": float(listed.get("ts") or 0) + 1, "beforeId": listed.get("lastId") or "",
            "beforeFromMe": bool(listed.get("fromMe")), "includeAnchor": True,
        })
    _d.store.save(_d.WIDGET_ID, db)
    return _d.view_data()


def _a_close(action, payload) -> dict:
    db = _d.load_db()
    if db.get("active_chat") is not None:
        db["active_chat"] = None
        _d.store.save(_d.WIDGET_ID, db)
    return _d.view_data()


# LOAD PREVIOUS messages of the open conversation (V2-546) — by button or by voice («tráeme los anteriores»).
# Enqueues an order the platform's connector fulfils against its real source; nothing is fabricated here.
def _a_load_more(action, payload) -> dict:
    db = _d.load_db()
    chat = db.get("active_chat")
    if payload.get("platform") and payload.get("chatId") is not None:
        chat = {"platform": payload.get("platform"), "chatId": payload.get("chatId")}
    if not chat:
        return {"ok": False,
                "error": "no hay ninguna conversación abierta — abre primero el chat con open y vuelve a "
                         "llamar a load_more",
                **_d.view_data()}
    if not (payload.get("platform") and payload.get("chatId") is not None):
        from ..views import inbox
        conv = inbox.of_chat(db, chat.get("platform"), chat.get("chatId"))
        if conv and len(conv["chats"]) > 1:       # a person on several chats: each pages its own past (V2-955 M3)
            asked = [_page_history(db, ch, payload) for ch in conv["chats"]]
            _d.store.save(_d.WIDGET_ID, db)
            return {"ok": True, "result": {"asked": sum(1 for a in asked if a), "chats": len(asked)}, **_d.view_data()}
    platform = chat.get("platform")
    if platform not in _d._HISTORY_PLATFORMS:
        return {"ok": False,
                "error": f"traer mensajes anteriores no está soportado para {platform} todavía",
                **_d.view_data()}
    info = _d._thread_meta(db, chat) or {}
    if info.get("complete"):
        return {"ok": True, "result": {"loaded": 0, "complete": True,
                                       "detail": "ya tienes el principio de esta conversación"},
                **_d.view_data()}
    try:
        limit = max(1, min(100, int(payload.get("limit") or _d._HISTORY_LIMIT)))
    except (TypeError, ValueError):
        limit = _d._HISTORY_LIMIT
    db.setdefault("pending_history", []).append({
        "platform": platform, "chatId": chat.get("chatId"),
        "beforeTs": info.get("oldest_ts") or 0, "beforeId": info.get("oldest_id") or "",
        "limit": limit,
    })
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True,
            "result": {"asked": limit, "platform": platform,
                       "detail": "se los he pedido a la app; aparecerán arriba en cuanto lleguen"},
            **_d.view_data()}


# «Cargar más» at the bottom of a platform's chat list (button or voice: «enséñame más chats de WhatsApp»).
def _page_history(db: dict, chat: dict, payload: dict) -> bool:
    """Queue one chat's next page of older messages; False when it has none to give or its transport cannot."""
    if chat.get("platform") not in _d._HISTORY_PLATFORMS:
        return False
    info = _d._thread_meta(db, chat) or {}
    if info.get("complete"):
        return False
    try:
        limit = max(1, min(100, int(payload.get("limit") or _d._HISTORY_LIMIT)))
    except (TypeError, ValueError):
        limit = _d._HISTORY_LIMIT
    db.setdefault("pending_history", []).append({"platform": chat.get("platform"), "chatId": chat.get("chatId"),
                                                 "beforeTs": info.get("oldest_ts") or 0,
                                                 "beforeId": info.get("oldest_id") or "", "limit": limit})
    return True


def _a_chats_more(action, payload) -> dict:
    db = _d.load_db()
    raw = str(payload.get("platform") or (db.get("view") or {}).get("platform") or "").strip().lower()
    platform = _d._PLAT_ALIASES.get(raw, raw)
    if not platform:            # the one inbox: every chat platform pages its own list (V2-955 M3)
        for p in _cl.LIST_PLATFORMS:
            if ((db.get("platforms") or {}).get(p) or {}).get("status") == "connected":
                _cl.more(db, p)
        _d.store.save(_d.WIDGET_ID, db)
        return {"ok": True, "result": {"platform": "all"}, **_d.view_data()}
    if platform not in _cl.LIST_PLATFORMS:
        return {"ok": False,
                "error": "la lista de chats existe para 'whatsapp' y 'telegram' — vuelve a llamar a chats_more "
                         "con `platform`",
                **_d.view_data()}
    res = _cl.more(db, platform)
    _d.store.save(_d.WIDGET_ID, db)
    out = _d.view_data()
    rows = (out.get("chat_list") or {}).get(platform, {}).get("rows") or []
    return {"ok": True, "result": {**res, "platform": platform,
                                   "chats": [{"name": r.get("name"), "kind": r.get("kind"),
                                              "unread": r.get("unread")} for r in rows[-_cl.PAGE:]]},
            **out}


# Mark an entire chat read without opening it (voice: [[msg.readchat:N]], N = the CHAT `n`).
def _a_readchat(action, payload) -> dict:
    db = _d.load_db()
    match = row_at(db, payload.get("n")) if payload.get("n") is not None else _open_one(db)
    if not match:          # a write in his real app: never on a row that is not there
        from widgets.contract import ASKS_WHICH
        return {"ok": False, **ASKS_WHICH, "error": no_row(payload.get("n")), **_d.view_data()}
    key = (match["platform"], str(match["chatId"]))
    pending = db.get("pending_read", [])
    keep = []
    for it in db.get("items", []):
        if (it.get("platform"), str(it.get("chatId"))) == key:
            pending.append(_d._key(it))
        else:
            keep.append(it)
    db["items"] = keep
    db["pending_read"] = pending
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"will": "readchat", "chat": match.get("name") or "", "platform": key[0]},
            **_d.view_data()}


def _open_one(db: dict) -> dict | None:
    """The conversation open on the card, as a row (`{platform, chatId, name}`): «this chat», with no number."""
    a = db.get("active_chat")
    return {"platform": a["platform"], "chatId": a["chatId"], "name": ""} if a and a.get("platform") else None


def no_row(n) -> str:
    """The refusal of an act by number on a row the list he sees does not have: that row, and the question — never
    another row named or invited (a write in his real app reaches only the row HE named)."""
    return f"no hay ninguna fila {n} en la lista que se ve: ¿cuál quiere?"
