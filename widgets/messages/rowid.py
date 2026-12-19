"""widgets/messages/rowid.py — a message and a chat named by their STABLE ids (V2-965): the one reader every row act of a
message card uses. A row act names its object by the id `read`, `rows.list` and `search_archive` return — never by the
place a list shows it at (a position is the screen's alias, turned into this id by `widgets/refs.resolve` alone).

A message's id is its platform's own `messageId`. The same id may repeat in two chats of one platform (Telegram numbers
per chat), so the composite `<platform>|<chatId>|<messageId>` is accepted too and is always unique; a bare id that names
messages in several chats is refused as ambiguous, never guessed. A message is found in the card's pending list first,
then in the conversations it keeps, then in the permanent archive — a mail that left the list is still the same mail.
"""
from __future__ import annotations


def platforms() -> tuple:
    from . import shape
    return tuple(shape._platforms())


def key(m: dict) -> str:
    """The composite id of a message row: unique across every chat of every platform."""
    mid = m.get("messageId") if m.get("messageId") is not None else ""
    if m.get("accountId"):
        mid = f"~{m['accountId']}~{mid}"
    return f"{m.get('platform') or ''}|{m.get('chatId') or ''}|{mid}"


def _parts(mid):
    """`(platform, chatId, messageId)` of a composite id; `("", "", mid)` for a bare one."""
    s = str(mid if mid is not None else "").strip()
    plat, sep, rest = s.partition("|")
    if sep and plat in platforms() and "|" in rest:
        chat, _, m = rest.rpartition("|")
        account, tag, native = m[1:].partition("~") if m.startswith("~") else ("", "", "")
        return (plat, chat, native, account) if tag else (plat, chat, m, "")
    return "", "", s, ""


def split(mid) -> tuple[str, str, str]:
    return _parts(mid)[:3]


def ids_of(payload: dict | None, key_: str = "messageId") -> list[str]:
    """Every id a call names in `key_` and its plural (`messageIds`): a string, a list, or a comma-separated text."""
    p = payload if isinstance(payload, dict) else {}
    out: list[str] = []
    for v in (p.get(key_), p.get(key_ + "s")):
        if isinstance(v, (list, tuple)):
            vals = list(v)
        elif isinstance(v, str) and "," in v and "|" not in v:
            vals = v.split(",")
        else:
            vals = [v]
        for x in vals:
            s = str(x).strip() if x is not None else ""
            if s and s not in out:
                out.append(s)
    return out


def _in(m: dict, plat: str, chat: str, mid: str) -> bool:
    own = m.get("messageId") if m.get("messageId") is not None else m.get("id")
    return (str(own if own is not None else "") == mid and (not plat or str(m.get("platform") or "") == plat)
            and (not chat or str(m.get("chatId") or "") == chat))


def _from_threads(db: dict, plat: str, chat: str, mid: str) -> list[dict]:
    out = []
    for tkey, th in (db.get("threads") or {}).items():
        p_, _, c_ = str(tkey).partition("|")
        if (plat and p_ != plat) or (chat and c_ != chat) or not isinstance(th, dict):
            continue
        for m in th.get("msgs") or []:
            if isinstance(m, dict) and str(m.get("id") or "") == mid:
                out.append({**m, "platform": p_, "chatId": c_, "messageId": mid, "from": m.get("who") or "",
                            "isGroup": bool(th.get("isGroup")), "group": th.get("name") if th.get("isGroup") else None})
    return out


def _from_archive(plat: str, chat: str, mid: str, account: str) -> list[dict]:
    try:
        from connectors.messaging import archive
    except Exception as e:  # noqa: BLE001 — a card with no archive reads its own store only
        __import__("loguru").logger.debug(f"rowid: archive unread ({e!r})")
        return []
    return [{"platform": r.get("platform"), "chatId": r.get("chat_id"), "messageId": str(r.get("msg_id")),
             "accountId": r.get("account_id"), "msgid": r.get("rfc_id"), "references": (r.get("refs") or "").split(),
             "from": r.get("sender") or "", "who": r.get("sender") or "", "body": r.get("body") or "",
             "ts": r.get("ts"), "dir": r.get("direction"), "isGroup": bool(r.get("is_group")),
             **({"senderId": r.get("chat_id")} if not r.get("is_group") and r.get("direction") != "out" else {}),
             "archived": True}       # a one-to-one chat's id IS who wrote what came in
            for r in archive.by_id(mid, platform=plat or None, chat=chat or None, account=account or None)]


def find(db: dict, mid) -> tuple[dict | None, dict | None]:
    """`(the message this id names, None)` or `(None, refusal)`. The pending list first (its row carries `in_list`),
    then the kept conversations, then the archive. Never raises."""
    plat, chat, m, account = _parts(mid)
    if not m:
        return None, refusal("no_message")
    readers = (lambda: [dict(it, in_list=True) for it in db.get("items") or []
                        if isinstance(it, dict) and _in(it, plat, chat, m)],
               lambda: _from_threads(db, plat, chat, m),
               lambda: _from_archive(plat, chat, m, account))
    matches = {}
    for read in readers:
        try:
            hits = read()
        except Exception as e:  # noqa: BLE001 — no archive: the id is looked for in the card alone
            __import__("loguru").logger.debug(f"rowid: archive unread ({e!r})")
            hits = []
        for h in hits:
            if not account or h.get("accountId") == account:
                matches.setdefault((h.get("platform"), str(h.get("chatId")), h.get("accountId") or ""), h)
    if len(matches) == 1:
        return next(iter(matches.values())), None
    if matches:
        return None, refusal("ambiguous", rows=[key(h) for h in matches.values()][:6])
    return None, refusal("no_message")


def refusal(error: str, rows: list | None = None) -> dict:
    """The refusal of an id that names no message, or several: said once, with the composite ids to call again by."""
    from .words import say as _say
    if error == "ambiguous":
        return {"ok": False, "error": "ambiguous_id", "rows": list(rows or []),
                "message": _say("id_ambiguous", "That id names messages in several chats: call again with its full id.")}
    return {"ok": False, "error": "no_message", "message": _say("id_unknown", "I don't have a message with that id.")}


def chat_of(payload: dict | None, db: dict) -> tuple[str, str] | None:
    """The chat a chat act names: `platform` + `chatId`, a composite `platform|chatId`, or neither — the conversation
    OPEN. None when the id names no single chat."""
    p = payload if isinstance(payload, dict) else {}
    cid = str(p.get("chatId") or "").strip()
    plat = str(p.get("platform") or "").strip().lower()
    if cid and not plat and "|" in cid and cid.partition("|")[0] in platforms():
        plat, _, cid = cid.partition("|")
    if cid:
        if not plat:
            hits = {str(t).partition("|")[0] for t in (db.get("threads") or {}) if str(t).partition("|")[2] == cid}
            hits |= {str(it.get("platform")) for it in db.get("items") or [] if str(it.get("chatId")) == cid}
            if len(hits) != 1:
                return None
            plat = hits.pop()
        return plat, cid
    a = db.get("active_chat") or {}
    return (str(a.get("platform")), str(a.get("chatId"))) if a.get("chatId") is not None else None
