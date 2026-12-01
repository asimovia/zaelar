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
from . import group_info as _info

#: Members are asked again at most this often while the group is open (an add or a leave shows within it).
MEMBERS_REFRESH_S = 120
#: The page of a member list when its platform declares none (`abilities.members.page`).
PAGE = 50
#: How many names of the page on screen the brain reads (never forty strangers in every prompt).
SAID = 10
#: A file is a message carrying media that is not a voice note (a voice note is talk, not a file).
_NOT_FILES = ("ptt",)
TABS = ("chat", "members", "files", "info")      # `info`: what it is and what he may change (`group_info`)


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


def _abil(platform: str) -> dict:
    """What the platform DECLARES about a member list (`connectors/catalog/<p>.json` → `abilities.members`): its page,
    who searches past what we hold (`platform` | `local`) and whether it answers a total. No platform is named here."""
    from widgets.messages import abilities
    block = abilities.of(platform).get("members")
    return block if isinstance(block, dict) else {}


def over_limit(platform: str, would_be: int) -> dict | None:
    """The refusal when a group of `would_be` people is more than its platform DECLARES a group holds
    (`abilities.group.max_members`, sourced in the catalogue) — a fact with its number, said before anything is
    queued. A platform that declares no limit refuses nothing here: it answers."""
    from widgets.messages import abilities
    from widgets.say import say
    block = abilities.of(platform).get("group")
    top = block.get("max_members") if isinstance(block, dict) else None
    if not isinstance(top, int) or isinstance(top, bool) or would_be <= top:
        return None
    return {"ok": False, "error": "too_many_members", "max": top, "would_be": would_be,
            "message": say("mensajeria", "group_members_too_many",
                           "A group there holds at most {n} people, so nothing was changed.", n=top)}


def page_size(platform: str) -> int:
    try:
        return max(1, int(_abil(platform).get("page") or PAGE))
    except (TypeError, ValueError):
        return PAGE


def _recent(row: dict, key: str, within: float) -> bool:
    try:
        return time.time() - float(row.get(key) or 0) < within
    except (TypeError, ValueError) as e:         # a malformed stamp reads as never asked, and says so
        __import__("loguru").logger.debug(f"groups: {key} unreadable ({e!r})")
        return False


def _row(db: dict, platform: str, chat_id) -> dict | None:
    if platform not in _cl.LIST_PLATFORMS or chat_id is None:
        return None
    rows = _cl._index(db, platform).setdefault("rows", {})
    return rows.setdefault(str(chat_id), {"chatId": str(chat_id), "kind": "group"})


def ask_members(db: dict, platform: str, chat_id) -> bool:
    """Queue «who is in this group» (its first page) for its connector, unless asked or answered within
    MEMBERS_REFRESH_S."""
    row = _row(db, platform, chat_id)
    if row is None or _recent(row, "membersAt", MEMBERS_REFRESH_S) or _recent(row, "membersAskedAt", MEMBERS_REFRESH_S):
        return False
    db.setdefault("pending_chats", []).append({"platform": platform, "chatId": str(chat_id)})
    row["membersAskedAt"] = time.time()
    return True


def ask_further(db: dict, platform: str, chat_id, active: dict) -> bool:
    """What the page on screen needs that we do not hold, asked once: the next page of a platform that pages (its
    declared `total`), or — where the platform declares it searches — his search past the rows held."""
    row, abil = _row(db, platform, chat_id), _abil(platform)
    if row is None or not row.get("membersAt") or row.get("membersHidden"):
        return False
    held, total = len(row.get("members") or []), row.get("membersTotal")
    short = isinstance(total, int) and held < min(total, int(row.get("membersCap") or total))
    q = str(active.get("members_q") or "").strip()
    ask = None
    if q and short and abil.get("search") == "platform":
        if (row.get("membersFound") or {}).get("q") != q and row.get("membersSearchAsked") != q:
            ask, row["membersSearchAsked"] = {"q": q}, q
    elif not q and short and abil.get("total") and int(active.get("members_pages") or 1) * page_size(platform) > held:
        if row.get("membersMoreAsked") != held:
            ask, row["membersMoreAsked"] = {"offset": held}, held
    if ask is None:
        return False
    db.setdefault("pending_chats", []).append({"platform": platform, "chatId": str(chat_id), "members": ask})
    row["membersFurtherAt"] = time.time()
    return True


def turn(db: dict, active: dict, payload: dict) -> bool:
    """The members face as his act leaves it (`open {tab: members, search?, more?}`): what he searches and how many
    pages he has asked for are the screen's state, the same for the box and for the voice. True when anything changed
    or was asked of the platform — an act that changes nothing writes nothing."""
    before = (active.get("tab"), active.get("members_q") or "", int(active.get("members_pages") or 1))
    active["tab"] = "members"
    if "search" in payload:
        q = " ".join(str(payload.get("search") or "").split())[:80]
        if q != (active.get("members_q") or ""):
            active["members_pages"] = 1               # a new search starts at its first page
        active["members_q"] = q
    if payload.get("more"):
        active["members_pages"] = int(active.get("members_pages") or 1) + 1
    platform, cid = active.get("platform"), active.get("chatId")
    if payload.get("retry") and (row := _row(db, platform, cid)) is not None and row.get("membersError"):
        for k in ("membersAt", "membersAskedAt", "membersError"):      # his «try again» asks now, not in two minutes
            row.pop(k, None)
    asked = ask_members(db, platform, cid)
    asked = ask_further(db, platform, cid, active) or asked
    return asked or before != (active.get("tab"), active.get("members_q") or "", int(active.get("members_pages") or 1))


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


def _order(m: dict) -> tuple:
    return (m.get("admin") != "owner", not m.get("admin"), (m.get("name") or m.get("handle") or m.get("phone") or "").lower())


def _matches(m: dict, q: str) -> bool:
    from .views.thread import _norm_txt
    return any(q in _norm_txt(m.get(k)) for k in ("name", "phone", "handle"))


def members_view(row: dict, active: dict | None, platform: str) -> dict:
    """The members face as the screen draws it and the brain reads it: ONE page of the rows held (searched by name,
    phone and handle), with the honest counts — how many the group has, how many match, how many are on screen —
    and its state: `hidden` (the platform does not let him see them), `failed`, `loading`, else `ready`."""
    from .views.thread import _norm_txt
    active = active or {}
    held = sorted((dict(m) for m in row.get("members") or [] if isinstance(m, dict)), key=_order)
    q = " ".join(str(active.get("members_q") or "").split())
    hits = held
    found = row.get("membersFound") if isinstance(row.get("membersFound"), dict) else {}
    if q:
        hits = [m for m in held if _matches(m, _norm_txt(q))]
        if found.get("q") == q:                      # what the platform found past the rows held, each once
            seen = {str(m.get("id")) for m in hits}
            hits = sorted(hits + [dict(m) for m in found.get("rows") or [] if str(m.get("id")) not in seen], key=_order)
    shown = hits[:max(1, int(active.get("members_pages") or 1)) * page_size(platform)]
    total = row.get("membersTotal") if isinstance(row.get("membersTotal"), int) else (len(held) if row.get("membersAt") else None)
    listable = min(total, int(row.get("membersCap"))) if total is not None and row.get("membersCap") else total
    asking = _recent(row, "membersFurtherAt", _cl.ASK_TIMEOUT_S) and (
        (bool(q) and row.get("membersSearchAsked") == q and found.get("q") != q)
        or (not q and row.get("membersMoreAsked") == len(held)))
    loading = (not row.get("membersAt") and _recent(row, "membersAskedAt", _cl.ASK_TIMEOUT_S)) or asking
    state = ("hidden" if row.get("membersHidden") else "failed" if row.get("membersError") and not held
             else "loading" if loading else "ready")
    beyond = total - len(held) if total is not None and total > len(held) and not _abil(platform).get("total") else 0
    return {"members": shown, "members_total": total, "members_held": len(held), "members_q": q,
            "members_beyond": beyond or None,       # rows the platform gave and this list does not keep: said, with its number
            "members_matched": len(hits) if q else None,
            "members_more": len(hits) > len(shown) or (not q and listable is not None and len(held) < listable),
            "members_cap": row.get("membersCap") if row.get("membersCap") and total and row["membersCap"] < total else None,
            "members_state": state, "members_hidden_at": row.get("membersHidden") or None,
            "members_known": bool(row.get("membersAt")), "members_loading": loading,
            "members_error": str(row.get("membersError") or "")}


def model(db: dict, active: dict | None, messages: list, meta: dict | None = None) -> dict | None:
    """The open group as one platform-agnostic object, or None when the open chat is not a group."""
    if not is_group(db, active, meta):
        return None
    platform, cid = str(active.get("platform") or ""), str(active.get("chatId") or "")
    row = _cl.row(db, platform, cid) or {}
    th = (db.get("threads") or {}).get(f"{platform}|{cid}") or {}
    return {"id": cid, "platform": platform, "name": row.get("name") or th.get("name") or cid.split("@")[0],
            "tab": tab_of(active), **members_view(row, active, platform), **_info.view(row, platform, cid), "edit": _info.last_edit(db, platform, cid),
            "messages": messages, "files": _files(messages)}


def _who(m: dict) -> str:
    return (m.get("name") or m.get("handle") or m.get("phone") or "?") + (" (admin)" if m.get("admin") else "")


def describe(g: dict) -> str:
    """The group as the brain reads it (names, never addresses): how many are in it, its admins, at most `SAID` names
    of the page on screen, and that a member can be searched — never the whole list in every prompt."""
    shown, total = g["members"], g.get("members_total")
    if g.get("members_state") == "hidden":
        members = f"miembros: {g['platform']} no deja ver quién está en él"
    elif not shown and g.get("members_q"):
        members = f"miembros: ninguno coincide con «{g['members_q']}» (de {total if total is not None else '?'})"
    elif shown:
        admins = [m for m in shown if m.get("admin")][:SAID]
        rest = [m for m in shown if not m.get("admin")][:max(0, SAID - len(admins))]
        of = f" de {total}" if total is not None and total > len(shown) else ""
        cap = f"; {g['platform']} solo deja listar {g['members_cap']}" if g.get("members_cap") else ""
        cap += f"; {g['members_beyond']} más no están en esta lista" if g.get("members_beyond") else ""
        members = (f"{total if total is not None else len(shown)} miembros, en pantalla {len(shown)}{of}"
                   + (f" que coinciden con «{g['members_q']}»" if g.get("members_q") else "")
                   + f": {', '.join(_who(m) for m in admins + rest)}{cap}; se puede buscar un miembro (`open` con `search`)")
    else:
        members = (f"miembros: pidiéndoselos a {g['platform']}" if g.get("members_loading") else "miembros: aún no los tengo")
    members += {True: "; él es admin", False: "; él NO es admin"}.get(g.get("me_admin"), "")
    members += "; tiene enlace de invitación (se ve en su pantalla Info, nunca se dice)" if g.get("has_link") or g.get("link_ready") else ""
    return (f"EN PANTALLA está el GRUPO «{g['name']}» de {g['platform']} (pestaña {g['tab']}); {members}; "
            f"{len(g['messages'])} mensajes guardados, {len(g['files'])} archivos.")
