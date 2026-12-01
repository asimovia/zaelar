"""Opening the conversation with a PERSON, whether or not one exists yet (V2-955 M5c-2c).

`open {contact}` — a name as he says it, the same for the voice and the screen — is resolved by the door every send
uses (`outbound.resolve_target`: the directory's own reading of who and by which channel, «which one?» when his word
fits several, the channel's link when it is down). A conversation that exists is opened as any other. One that does
not is opened EMPTY and leaves nothing behind: no thread, no row of the list, no archive entry — only the pointer to
what he is looking at, which goes when he leaves. It becomes a conversation when something is sent or typed.

From a group's members page his hand may name a row by its id (`_memberId`, the caller's own key): accepted only on
the hand's road and only for a row held on the page of the group he has open. The voice names people, never ids.

Every module-level name of `data` is read when used, so this file imports on its own.
"""
from __future__ import annotations


def _data():
    from . import data
    return data


def _say(key: str, default: str, **kw) -> str:
    from widgets.say import say
    return say("mensajeria", key, default, **kw)


def _member(db: dict, member_id: str) -> tuple[dict | None, dict | None]:
    """A row of the members page of the group he has open, named by its id by his own hand."""
    from connectors import exit as door
    from widgets.messages.outbound import lane
    from .group_edit import _held
    active = db.get("active_chat") or {}
    rows = _held(db, active, member_id)[0] if lane.current() == door.HAND and active.get("chatId") else []
    if not rows:
        return None, {"ok": False, "error": "that person is not on the members page of the group he has open",
                      "message": _say("person_not_here", "I can't open that conversation from here.")}
    return {"platform": str(active["platform"]), "chatId": member_id, "name": rows[0]["name"], "contactId": ""}, None


def target(db: dict, payload: dict) -> tuple[dict | None, dict | None]:
    """`({platform, chatId, name, contactId}, None)`: the chat his words (or his hand) mean — or the refusal, as the
    send's own door words it."""
    d, p = _data(), dict(payload or {})
    if p.get("_memberId"):
        return _member(db, str(p["_memberId"]))
    t = d._outbound.resolve_target({"contact": p.get("contact"), "channel": p.get("platform") or p.get("channel") or "",
                                    "text": "·"})
    if not t.get("ok"):
        return None, {**t, "ok": False, "message": str(t.get("message") or t.get("error") or "")}
    return {"platform": str(t.get("platform") or ""), "chatId": t.get("chatId") or t.get("to"),
            "name": str(t.get("name") or ""), "contactId": str(t.get("contactId") or "")}, None


def held(db: dict, platform: str, chat_id) -> bool:
    """Is there a conversation with that chat already — a thread, a row of its platform's list, a message waiting?"""
    from widgets.messages import thread as _th
    from . import chatlist as _cl
    at = (platform, str(chat_id))
    return bool(_th._thread(db, platform, chat_id, create=False) or _cl.row(db, platform, chat_id) is not None
                or any((i.get("platform"), str(i.get("chatId"))) == at for i in db.get("items") or []))


def open_person(db: dict, payload: dict, open_chat) -> dict:
    """Open his conversation with that person: the one held (`open_chat`, the act's own road), or an empty one that
    is only the pointer `active_chat` with who it is (`fresh`) — nothing else is written."""
    d = _data()
    t, no = target(db, payload)
    if no:
        return {**no, **d.view_data()}
    if not t["platform"] or t["chatId"] in (None, ""):
        return {"ok": False, "error": "no channel to open", "message": _say("person_not_here", "I can't open that conversation from here."),
                **d.view_data()}
    if held(db, t["platform"], t["chatId"]):
        return open_chat(db, t["platform"], t["chatId"])
    db["active_chat"] = {"platform": t["platform"], "chatId": t["chatId"],
                         "fresh": {"name": t["name"], "contactId": t["contactId"]}}
    d.store.save(d.WIDGET_ID, db)
    return d.view_data()
