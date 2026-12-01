"""Opening the conversation with a PERSON, whether or not one exists yet (V2-955 M5c-2c).

`open {contact}` — a name as he says it, the same for the voice and the screen — is resolved by the READ half of the
door every send uses (`outbound.resolve_target(sending=False)`: the directory's own reading of who and by which
channel, «which one?» when his word fits several, the channel's link when it is down). It invents no message and
leaves no question of a send behind: the «which one?» it answers with is this act's own refusal. A conversation that exists is opened as any other. One that does
not is opened EMPTY and leaves nothing behind: no thread, no row of the list, no archive entry — only the pointer to
what he is looking at, which goes when he leaves. It becomes a conversation when something is sent or typed; when
the resolver could only give an address, the send's receipt names the chat by the platform's own id and the pointer
follows it (`owner/seams._repoint_fresh`), so what he sent and what comes back are the conversation in front of him.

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
    return {"platform": str(active["platform"]), "chatId": member_id, "to": rows[0]["to"], "known": True,
            "name": rows[0]["name"], "contactId": ""}, None


def _address(db: dict, platform: str, address: str) -> tuple[dict | None, dict | None]:
    """An address he chose on the «Nuevo chat» screen for a platform that declares its shape: his hand only, a
    platform whose link is up, and the text must BE that shape. Whether anyone answers there is the send's answer."""
    from connectors import exit as door
    from widgets.messages.outbound import lane
    from . import picker
    if lane.current() != door.HAND or platform not in picker._up(db) or not picker._is_address(platform, address):
        return None, {"ok": False, "error": "that address cannot be opened from here",
                      "message": _say("person_not_here", "I can't open that conversation from here.")}
    return {"platform": platform, "chatId": address, "to": address, "known": False, "name": address, "contactId": ""}, None


def target(db: dict, payload: dict) -> tuple[dict | None, dict | None]:
    """`({platform, chatId, name, contactId}, None)`: the chat his words (or his hand) mean — or the refusal, as the
    send's own door words it."""
    d, p = _data(), dict(payload or {})
    if p.get("_memberId"):
        return _member(db, str(p["_memberId"]))
    if p.get("_address"):
        return _address(db, str(p.get("platform") or ""), " ".join(str(p["_address"]).split()))
    t = d._outbound.resolve_target({"contact": p.get("contact") or p.get("_contactId"),      # `_contactId`: the row he chose
                                    "channel": p.get("platform") or p.get("channel") or "",   # in «Nuevo chat», never a name read again
                                    **({"contact_id": str(p["_contactId"])} if p.get("_contactId") else {})},
                                   sending=False)       # the read half: no message, and no ask of a send left behind
    if not t.get("ok"):
        return None, {**t, "ok": False, "message": str(t.get("message") or t.get("error") or "")}
    return {"platform": str(t.get("platform") or ""), "chatId": t.get("chatId") or t.get("to"), "to": str(t.get("to") or ""),
            "known": bool(t.get("chatId")), "name": str(t.get("name") or ""), "contactId": str(t.get("contactId") or "")}, None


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
                         "fresh": {"name": t["name"], "contactId": t["contactId"], "to": t["to"], "known": t["known"]}}
    d.store.save(d.WIDGET_ID, db)
    return d.view_data()


def first_send(db: dict, target: dict) -> dict | None:
    """The order for what he writes in a conversation opened empty: a FIRST message to that person, which leaves by
    the road that opens a conversation (the connector resolves the address and its receipt names the real chat) —
    never as a reply to a chat that does not exist yet. None when the target is not that conversation."""
    active = db.get("active_chat") or {}
    fresh = active.get("fresh")
    if not fresh or (active.get("platform"), str(active.get("chatId"))) != (target.get("platform"), str(target.get("chatId"))):
        return None
    return {"platform": active["platform"], "to": fresh.get("to") or str(active["chatId"]),
            "chatId": str(active["chatId"]) if fresh.get("known") else "",
            "name": fresh.get("name") or "", "contactId": fresh.get("contactId") or ""}
