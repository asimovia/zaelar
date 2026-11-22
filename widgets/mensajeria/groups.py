#
# groups.py — ONE group, whatever the platform: `{id, platform, name, members[], messages[], files[]}`, the model the
# card's group screen (Chat · Members · Files) paints and the brain reads. WhatsApp and Telegram differ in how they
# are asked, never in this shape.
#
# Who is in a group comes from the connector, through the chat list's own queue (`pending_chats` with a `chatId`:
# that chat's info screen instead of a page) and back on the chat's list row (`members`, `membersAt`). Messages and
# files are the conversation this card already holds — nothing is fetched twice.
#
# Same widget-package contract as data.py: stdlib plus the `widgets` package, never `connectors`.
#
import time

from . import chatlist as _cl

#: Members are asked again at most this often while the group is open (an add or a leave shows within it).
MEMBERS_REFRESH_S = 120
#: A file is a message carrying media that is not a voice note (a voice note is talk, not a file).
_NOT_FILES = ("ptt",)
TABS = ("chat", "members", "files")


def tab_of(active: dict | None) -> str:
    t = str((active or {}).get("tab") or "chat")
    return t if t in TABS else "chat"


def is_group(db: dict, active: dict | None, meta: dict | None = None) -> bool:
    """Whether the open chat is a group: the thread says so, or the chat list's row does."""
    if not active:
        return False
    if (meta or {}).get("isGroup"):
        return True
    return (_cl.row(db, str(active.get("platform") or ""), active.get("chatId")) or {}).get("kind") == "group"


def ask_members(db: dict, platform: str, chat_id) -> bool:
    """Queue «who is in this group» for its connector, unless asked or answered within MEMBERS_REFRESH_S."""
    if platform not in _cl.LIST_PLATFORMS or chat_id is None:
        return False
    rows = _cl._index(db, platform).setdefault("rows", {})
    row = rows.setdefault(str(chat_id), {"chatId": str(chat_id), "kind": "group"})
    now = time.time()
    for k in ("membersAt", "membersAskedAt"):
        try:
            if now - float(row.get(k) or 0) < MEMBERS_REFRESH_S:
                return False
        except (TypeError, ValueError) as e:     # a malformed stamp reads as never asked, and says so
            __import__("loguru").logger.debug(f"groups: {k} of {platform}:{chat_id} unreadable ({e!r})")
    db.setdefault("pending_chats", []).append({"platform": platform, "chatId": str(chat_id)})
    row["membersAskedAt"] = now
    return True


def _files(messages: list) -> list:
    out = []
    for m in messages:
        for u in m.get("media") or []:
            t = str((u or {}).get("type") or m.get("mediaType") or "")
            if t and t not in _NOT_FILES:
                out.append({"type": t, "url": str(u.get("url") or ""), "name": str(u.get("name") or ""),
                            "from": m.get("from") or "", "ts": m.get("ts") or 0, "messageId": m.get("messageId")})
    out.sort(key=lambda f: -float(f.get("ts") or 0))
    return out


def model(db: dict, active: dict | None, messages: list, meta: dict | None = None) -> dict | None:
    """The open group as one platform-agnostic object, or None when the open chat is not a group."""
    if not is_group(db, active, meta):
        return None
    platform, cid = str(active.get("platform") or ""), str(active.get("chatId") or "")
    row = _cl.row(db, platform, cid) or {}
    th = (db.get("threads") or {}).get(f"{platform}|{cid}") or {}
    members = [dict(m) for m in row.get("members") or [] if isinstance(m, dict)]
    members.sort(key=lambda m: (m.get("admin") != "owner", not m.get("admin"), (m.get("name") or m.get("phone") or "").lower()))
    try:
        loading = not row.get("membersAt") and time.time() - float(row.get("membersAskedAt") or 0) < _cl.ASK_TIMEOUT_S
    except (TypeError, ValueError):
        loading = False
    return {"id": cid, "platform": platform, "name": row.get("name") or th.get("name") or cid.split("@")[0],
            "tab": tab_of(active), "members": members, "members_known": bool(row.get("membersAt")),
            "members_loading": loading, "members_error": str(row.get("membersError") or ""),
            "messages": messages, "files": _files(messages)}


def describe(g: dict) -> str:
    """The group as the brain reads it (names, never addresses): who is in it and what it holds."""
    who = ", ".join((m.get("name") or m.get("handle") or m.get("phone") or "?") + (" (admin)" if m.get("admin") else "")
                    for m in g["members"][:40])
    members = (f"{len(g['members'])} miembros: {who}" if g["members"]
               else (f"miembros: pidiéndoselos a {g['platform']}" if g["members_loading"] else "miembros: aún no los tengo"))
    return (f"EN PANTALLA está el GRUPO «{g['name']}» de {g['platform']} (pestaña {g['tab']}); {members}; "
            f"{len(g['messages'])} mensajes guardados, {len(g['files'])} archivos.")
