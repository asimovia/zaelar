"""screen_index.py — the rows the operator SEES, in the order he sees them, each keyed by the act's stable id (V2-965).

`widgets/refs.resolve` reads this index (the card's `ref_index`) to turn his words or a position («archiva el tercero»,
«contesta a Ana») into the id the act reads — the ONE place a position is read. A worker has no screen: it sends ids.
The index follows the view on screen, because the card has four numberings and «the third one» means the third of
the one he is looking at:

  · a conversation OPEN → its messages, oldest first, as the thread draws them (`messageId`);
  · the mail section → the open folder's rows (`messageId`, INBOX only: only an inbox mail is archived or answered);
  · the list → its conversations, as the one inbox lists them under his platform mark and kind: the chat (`chatId`) and
    its newest pending message (`messageId`), both numbered by the row.

Every id is composite (`platform|chatId|messageId`, `platform|chatId`), so no id ever looks like a position.
"""
from __future__ import annotations


def _msg_row(m: dict, platform: str, chat_id, no=None) -> dict | None:
    mid = m.get("messageId") if m.get("messageId") is not None else m.get("id")
    if mid in (None, ""):
        return None
    who = str(m.get("from") or m.get("who") or "")
    subject = str(m.get("subject") or "")
    row = {"id": f"{platform}|{chat_id}|{mid}", "field": "messageId", "label": " — ".join(x for x in (who, subject) if x)
           or str(m.get("body") or "")[:60] or str(mid), "hint": str(m.get("body") or "")[:80]}
    if isinstance(no, int):
        row["no"] = no
    return row


def thread_rows(view: dict) -> list[dict]:
    """The open conversation's messages as the card draws them (`active_items`, oldest first)."""
    active = view.get("active_chat") or {}
    out = []
    for i, m in enumerate(view.get("active_items") or [], 1):
        if isinstance(m, dict) and m.get("dir") != "out":
            row = _msg_row(m, str(m.get("platform") or active.get("platform") or ""),
                           m.get("chatId") if m.get("chatId") is not None else active.get("chatId"),
                           m.get("n") if isinstance(m.get("n"), int) else i)
            if row:
                out.append(row)
    return out


def mail_rows(view: dict) -> list[dict]:
    """The open mail folder's rows, in the card's order; only the inbox's carry an act id."""
    mb = view.get("mailbox") or {}
    if str(mb.get("folder") or "INBOX").upper() != "INBOX":
        return []
    out = []
    for i, r in enumerate(mb.get("rows") or [], 1):
        if isinstance(r, dict) and r.get("uid"):
            row = _msg_row({"messageId": r["uid"], "from": r.get("from") or r.get("name") or "",
                            "subject": r.get("subject") or ""}, "email", r.get("chatId") or r.get("address") or "", i)
            if row:
                out.append(row)
    return out


def list_rows(db: dict) -> list[dict]:
    """The list's conversations, numbered as he sees them (`inbox.numbered`): each row's chat and newest pending
    message."""
    from .views import inbox
    view = db.get("view") or {}
    out = []
    for r in inbox.numbered(db, str(view.get("platform") or ""), str(view.get("kind") or "all")):
        chats = r.get("chats") or []
        last = next((c for c in chats if c.get("platform") == r.get("platform")), chats[0] if chats else None)
        if not last:
            continue
        plat, cid = str(last.get("platform") or ""), last.get("chatId")
        out.append({"id": f"{plat}|{cid}", "field": "chatId", "label": str(r.get("name") or cid), "no": r["n"]})
        mine = [it for it in db.get("items") or [] if (it.get("platform"), str(it.get("chatId"))) == (plat, str(cid))]
        newest = max(mine, key=lambda it: float(it.get("ts") or 0)) if mine else None
        if newest is not None and (row := _msg_row(newest, plat, cid, r["n"])):
            row["label"] = str(r.get("name") or row["label"])
            out.append(row)
    return out


def ref_index() -> list[dict]:
    """The card's `ref_index`: the rows of the view on screen now, in its order. Never raises."""
    from . import data as _d
    try:
        db = _d.load_db()
        if db.get("active_chat"):
            return thread_rows(_d.view_data())
        if str((db.get("view") or {}).get("platform") or "") == "email":
            return mail_rows(_d.view_data())
        return list_rows(db)
    except Exception as e:  # noqa: BLE001 — an unreadable screen publishes no rows: the voice asks «which?»
        import logging
        logging.getLogger("zaelar.widgets.mensajeria").info(f"ref_index unreadable: {e!r}")
        return []


def at(no, field: str) -> str | None:
    """The id of row `no` of the view on screen, for the act field `field` — what a position the operator said, or a
    numbered brief carries (`[[msg.read:N]]`), names. None past the view's end: the act then asks which."""
    try:
        i = int(no)
    except (TypeError, ValueError):     # not a place: nothing on screen is named by it
        __import__("loguru").logger.debug(f"screen_index: {no!r} is not a place")
        return None
    return next((r["id"] for r in ref_index() if r.get("field") == field and r.get("no") == i), None)
