"""A group's INFO screen (V2-955 M5c): what the group is and what he may change in it, as one more face of the open
group (`groups.model`), the same for the screen and the voice.

What can be changed is what the platform DECLARES (`abilities.group`, passed through as `can`: no platform is named
here or in the client). Whether HE is one of its admins is a dated fact of his own member row — true, false, or not
known (None), and not known never hides a control: the platform answers.

The invite link is a key. It is asked of the platform only when he asks to see it (`open {tab: info, link: show}`), or
to make one where there is none (`link: create`); what comes back waits in memory (`connectors/messaging/link_box`)
and is answered ONLY to his own hand on the screen, in that act's result. The view the card pushes, the brain's
reading and every other caller learn THAT there is a link, never the link.

A question the screen asks before an act that cannot be taken back is the act's OWN question, built by the one
builder (`confirm_gate.own_question`): the client writes none.
"""
from __future__ import annotations

import time

def _row(db: dict, platform: str, chat_id) -> dict | None:
    return (((db.get("chat_index") or {}).get(platform) or {}).get("rows") or {}).get(str(chat_id))


def me_admin(row: dict, within: float) -> bool | None:
    """Is he one of this group's admins, by his own row of its members page read within `within` seconds — None
    when that is not known."""
    mine = next((m for m in row.get("members") or [] if isinstance(m, dict) and m.get("me")), None)
    at = row.get("membersAt")
    if mine is None or not isinstance(at, (int, float)) or time.time() - float(at) > within:
        return None
    return bool(mine.get("admin"))


#: How long the outcome of his last change stays on the Info face.
EDIT_SHOWN_S = 600


def last_edit(db: dict, platform: str, chat_id) -> dict | None:
    """The outcome of the last change he ordered on this group, while it is recent: queued, sent, or failed with its
    reason — what the screen's optimistic value is reconciled against."""
    rows = [r for r in db.get("outbox") or [] if isinstance(r, dict) and r.get("kind") == "group"
            and r.get("platform") == platform and str(r.get("chatId") or "") == str(chat_id)]
    r = rows[-1] if rows else None
    at = float((r or {}).get("settled") or (r or {}).get("ts") or (r or {}).get("at") or 0)
    if r is None or (r.get("state") != "queued" and time.time() - at > EDIT_SHOWN_S):
        return None
    return {"ref": str(r.get("ref") or ""), "state": str(r.get("state") or ""), "reason": str(r.get("reason") or "")}


def view(row: dict, platform: str, chat_id) -> dict:
    """What the Info face draws beside the members: never the link itself."""
    from connectors.messaging import link_box
    from widgets.messages import abilities
    from widgets.messages import outbound
    can = abilities.of(platform).get("group")
    return {"description": str(row.get("description") or ""), "can": dict(can) if isinstance(can, dict) else {},
            "me_admin": me_admin(row, outbound.can_write_s()),
            "has_link": row.get("has_link") if isinstance(row.get("has_link"), bool) else None,
            "link_at": row.get("link_at") or None, "link_ready": bool(link_box.get(platform, chat_id))}


def _by_hand() -> bool:
    from connectors import exit as door
    from widgets.messages.outbound import lane
    return lane.current() == door.HAND


def link(db: dict, active: dict, want: str, timeout_s: float) -> tuple[dict, bool]:
    """`(the link face, whether the store changed)`: `ready` with the link for his own hand (for anyone else, that it
    is on the screen), `none` (the group has no link), `failed` with the platform's declared reason, `not_declared`,
    or `asking` — the platform was asked now, or within `timeout_s`."""
    from connectors.messaging import link_box
    platform, cid = str(active.get("platform") or ""), str(active.get("chatId") or "")
    row, face = _row(db, platform, cid), {"id": cid, "platform": platform}
    if row is None or not (view(row, platform, cid)["can"]).get("link"):
        return {**face, "state": "not_declared"}, False
    held = link_box.get(platform, cid)
    if held:
        # `expires_in`: how long the holder still keeps it — the life of the link on his screen and of an offer of it
        return {**face, "state": "ready", "expires_in": round(link_box.left(platform, cid), 1),
                **({"link": held} if _by_hand() else {"on_screen": True})}, False
    asked, answered = float(row.get("linkAskedAt") or 0), float(row.get("link_at") or 0)
    same = row.get("linkAsked") == want or want == "show"
    if answered >= asked > 0 and same:
        if row.get("link_error"):
            return {**face, "state": "failed", "code": str(row["link_error"])}, False
        if row.get("has_link") is False:
            return {**face, "state": "none"}, False
    if same and time.time() - asked <= timeout_s and answered < asked:
        return {**face, "state": "asking"}, False
    db.setdefault("pending_chats", []).append({"platform": platform, "chatId": cid, "link": want})
    row.update(linkAskedAt=time.time(), linkAsked=want)
    return {**face, "state": "asking"}, True


def question(active: dict, ask: dict) -> dict:
    """The act's own question for the group on screen, or '' when it asks none (or cannot name what it needs)."""
    from widgets import confirm_gate
    act = str((ask or {}).get("act") or "")
    payload = {**dict((ask or {}).get("payload") or {}), "platform": active.get("platform")}
    from widgets import runtime
    spec = ((runtime.get("mensajeria") or {}).get("actions") or {}).get(act) or {}
    of_a_group = str(spec.get("consent_class") or "").startswith(("messaging.group", "messaging.leave_group"))
    q = confirm_gate.own_question("mensajeria", act, payload) if of_a_group else ""      # a group's own acts only
    return {"act": act, "question": q or ""}
