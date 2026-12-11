#
# views/thread.py — the read side of ONE conversation: resolving a spoken chat name, the conversation view a
# thread renders from, its meta, and `peek` (a conversation handed whole to the brain). Same one-directional seam
# as the rest of `views/`: anything that needs data.py imports it LAZILY inside the function.
#
import unicodedata

from .chats import _group_chats


_PEEK_MAX_MSGS = 40                  # = thread.KEEP: everything a thread can hold live
_PEEK_MAX_BODY = 500
_PEEK_BUDGET = 7000                  # total chars of message text one answer may carry into the turn


def _norm_txt(s) -> str:
    """Accent-stripped lowercase, for matching a spoken chat name against the list."""
    s = unicodedata.normalize("NFD", str(s or "").strip().lower())
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def _known_chats(db: dict) -> list:
    """Conversations we HOLD, pending or not (V2-546). The main list stays an INBOX on purpose, but a conversation
    already dealt with is still readable, so `open` resolves against these too."""
    out = []
    for k, th in (db.get("threads") or {}).items():
        platform, _, chat_id = str(k).partition("|")
        if not chat_id or not isinstance(th, dict):
            continue
        name = th.get("name") or ""
        if not name:
            for m in th.get("msgs") or []:
                if m.get("dir") == "in" and m.get("who"):
                    name = m["who"]
                    break
        out.append({"platform": platform, "chatId": chat_id, "name": name or chat_id,
                    "touched": float(th.get("touched") or 0)})
    out.sort(key=lambda c: -c["touched"])
    return out


def _find_chat_by_name(db: dict, name: str, platform: str = ""):
    """The one chat a spoken name names, or None (none, or several: `_chats_named` says which)."""
    hits = _one_named(_chats_named(db, name, platform))
    return hits[0] if len(hits) == 1 else None


def _tiers(chats: list, want: str) -> tuple:
    """The chats a said name matches, best first: the whole name; then one inside the other as whole words («Ana» in
    «Ana López», «el grupo Proyecto X» holding «Proyecto X»); then inside a word («Hacien» in «Hacienda»)."""
    def words(t: str) -> str:
        return f" {' '.join(t.split())} "
    named = [(c, _norm_txt(c.get("name"))) for c in chats]
    return ([c for c, n in named if n == want],
            [c for c, n in named if n and (words(want) in words(n) or words(n) in words(want))],
            [c for c, n in named if n and (want in n or n in want)])


def _one_named(hits: list) -> list:
    """The chats a name means, as he is asked about them: several conversations of ONE name (the same person by mail
    and by WhatsApp) are the first on screen, as decided 2026-11-14 (a channel he names picks the other); several
    NAMES (Ana and Anabel) are all of them, for him to choose."""
    return hits[:1] if len({_norm_txt(c.get("name")) for c in hits}) == 1 else hits


def _chats_named(db: dict, name: str, platform: str = "") -> list:
    """Every chat a spoken name may mean, from the first pool that has any: the pending list, then the conversations
    held, then every chat-list row (what is on screen wins). A name equal to a chat's wins over one it is only part of
    («Ana» is Ana, not Anabel). A channel he NAMED (`platform`) bounds all three (2026-11-14: her MESSAGE opened her
    mail). Several = he is asked which, never one picked for him."""
    want = _norm_txt(name)
    if not want:
        return []
    from .. import chatlist as _cl
    from .. import data as _d
    from widgets.messages import names as _names
    listed = [{**r, "platform": p} for p in _cl.LIST_PLATFORMS for r in _cl._rows(db, p)]
    # The names he SEES are the names he says (V2-819): the pools are named by the same resolver as the card.
    for pool in (_names.rows(_group_chats(_d._visible_items(db))), _names.rows(_known_chats(db)), _names.rows(listed)):
        mine = [c for c in pool if not platform or c.get("platform") == platform]
        hits = next((t for t in _tiers(mine, want) if t), [])
        seen, out = set(), []
        for c in hits:
            if (key := (c.get("platform"), str(c.get("chatId")))) not in seen:
                seen.add(key)
                out.append(c)
        if out:
            return out
    return []


def _thread_view(db: dict, active: dict, pending_here: list) -> list:
    """The open conversation, oldest first, in the shape widget.js already renders. A message that is STILL
    pending keeps its live fields — above all `n`, which is what the ✓/✕/🗄 buttons address; one that has been
    read (here or in the real app) arrives without them, so the widget shows it as history and offers no
    action on something already dealt with.

    Falls back to the pending items alone when there is no thread yet: the chat must still open."""
    platform, chat_id = active.get("platform"), active.get("chatId")
    try:
        from widgets.messages import thread
        msgs = thread.window(db, platform, chat_id)
    except Exception:  # noqa: BLE001
        msgs = []
    if not msgs:
        return list(pending_here)
    by_id = {str(it.get("messageId")): it for it in pending_here}
    out = []
    for m in msgs:
        live = by_id.pop(str(m.get("id")), None)
        row = {
            "platform": platform, "chatId": chat_id,
            "messageId": m.get("id"), "from": m.get("who") or "?",
            "body": m.get("body") or "", "ts": m.get("ts") or 0,
            "dir": m.get("dir") or "in", "read": bool(m.get("read")),
        }
        if m.get("mediaType"):
            row["mediaType"] = m.get("mediaType")
        if m.get("media"):
            row["media"] = m.get("media")
        # The envelope a MAIL is read by (V2-680), off the THREAD: a mail already read still says who wrote it
        # and who was copied.
        for k in ("subject", "senderId", "recipients"):
            if m.get(k):
                row[k] = m.get(k)
        if live is not None:
            for k in ("n", "urgencia", "dirigido_a_mi", "motivo", "senderId", "subject", "msgid", "group",
                      "recipients"):
                if live.get(k) is not None:
                    row[k] = live.get(k)
        out.append(row)
    # A pending item with no counterpart in the thread is still his mail: appended, never dropped.
    for it in pending_here:
        if str(it.get("messageId")) in by_id:
            out.append(it)
    out.sort(key=lambda r: float(r.get("ts") or 0))
    return out


def _thread_meta(db: dict, active: dict) -> dict | None:
    """Where our copy of the conversation STARTS, so the widget can say it out loud instead of pretending the
    thread begins there. Carries `can_load_more` — the button only exists where asking makes sense."""
    from .. import data as _d
    try:
        from widgets.messages import thread
        info = thread.meta(db, active.get("platform"), active.get("chatId"))
    except Exception:  # noqa: BLE001
        return None
    info["platform"] = active.get("platform")
    info["supports_history"] = active.get("platform") in _d._HISTORY_PLATFORMS
    info["can_load_more"] = bool(info.get("can_load_more")) and info["supports_history"] and info["count"] > 0
    if _d._outbound.cannot_write(db, active.get("platform"), active.get("chatId")):
        info["can_write"] = False                  # V2-955 M5a: the bar «only the admins can write» instead of a box
    return info


def _peek_answer(payload: dict) -> dict:
    """A conversation handed WHOLE to the brain (V2-624): analysis is a READ of the thread store, never an index into
    memory. Newest messages win the budget (the question is about NOW); `load_more` is the door to more past."""
    from .. import data as _d
    db = _d.load_db()
    hit = None
    name = str(payload.get("name") or payload.get("chat") or "").strip()
    if str(payload.get("chatId") or "").strip():          # by its stable id (`platform|chatId`), the one reader
        from widgets.messages import rowid
        got = rowid.chat_of(payload, db)
        hit = {"platform": got[0], "chatId": got[1], "name": ""} if got else None
    elif name:
        named = _one_named(_chats_named(db, name))
        if len(named) > 1:      # several chats answer to that name: he is asked which, none is read for him
            from ..actions.open import several
            return several({"several": [f"{c.get('name')} ({c.get('platform')})" for c in named[:6]]}, "peek")
        hit = named[0] if named else None
    elif db.get("active_chat"):
        hit = dict(db["active_chat"])
    if hit is None:      # names the chats it can read, so the next call is right (INI-090 S4)
        from ..actions.open import view_rows
        return {"ok": False, "field": "name", "options": [str(c.get("name")) for c in view_rows(db, "", "all")[:8]],
                "error": "no sé qué conversación leer — vuelve a llamar a peek con `chatId` (el que dan search_archive "
                         "o rows.list) o con `name` (uno de `options`); un asunto no es una conversación"}
    from widgets.messages import thread as _th
    platform, chat_id = hit.get("platform"), hit.get("chatId")
    msgs = _th.window(db, platform, chat_id)
    from . import inbox as _inbox
    conv = _inbox.of_chat(db, platform, chat_id)
    if conv and len(conv["chats"]) > 1:   # a person on several chats: her whole conversation, each message by its platform
        msgs = sorted(({**m, "platform": ch["platform"]} for ch in conv["chats"]
                       for m in _th.window(db, ch["platform"], ch["chatId"])), key=lambda m: float(m.get("ts") or 0))
    if not msgs:
        return {"ok": False,
                "error": "no tengo mensajes guardados de esa conversación — si existe en la app real, "
                         "open + load_more los trae (o fetch_now para traer la actividad reciente del canal)"}
    try:
        limit = max(1, min(_PEEK_MAX_MSGS, int(payload.get("limit") or _PEEK_MAX_MSGS)))
    except (TypeError, ValueError):
        limit = _PEEK_MAX_MSGS
    from widgets.chat_names import name_of, sender_of
    info = _th.meta(db, platform, chat_id)
    group = bool(info.get("isGroup"))
    rows, used = [], 0
    for m in reversed(msgs[-limit:]):
        body = (m.get("body") or "")[:_PEEK_MAX_BODY]
        if used + len(body) > _PEEK_BUDGET and rows:
            break
        used += len(body)
        said = m.get("who") or ("yo" if m.get("dir") == "out" else "?")
        rows.append({"from": sender_of({**m, "from": said, "platform": m.get("platform") or platform, "chatId": chat_id,
                                        "isGroup": group}),
                     "dir": m.get("dir") or "in", "ts": m.get("ts") or 0, "body": body,
                     **({"platform": m["platform"]} if m.get("platform") else {})})
    rows.reverse()
    said = hit.get("name") or ""
    return {"result": {
        "name": said if group else name_of(platform, chat_id, said),
        "platform": platform, "chatId": chat_id,
        **({"platforms": conv["platforms"], "name": conv["name"]} if conv and len(conv["chats"]) > 1 else {}),
        "isGroup": bool(info.get("isGroup")), "held": len(msgs), "returned": len(rows),
        "complete": bool(info.get("complete")),
        "messages": rows,
        "note": "analiza/resume TÚ estos mensajes para contestar al operador — esto es la conversación tal "
                "cual; si necesita más pasado, open + load_more la amplía",
    }}
