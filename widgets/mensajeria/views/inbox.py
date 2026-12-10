"""views/inbox.py — ONE inbox of every chat platform, one conversation per PERSON (V2-955 M3).

The list is the connectors' chat lists (`chatlist._rows`, one per chat platform) folded by WHO is on the other side:
two chats — one on each platform — that belong to the SAME single contact of his directory are one conversation,
keyed `p:<contactId>`; anything else is the chat itself, keyed `c:<platform>|<chatId>`. A group or a channel never
joins, and a chat two contacts claim stays apart (asking is cheaper than writing to the wrong person). Derived at
read time: the store keeps (platform, chatId) and nothing about the fold is written.

The same reading serves the screen, `open`, a reply and the voice (`peek`), so what he sees is what is acted on.
"""
from __future__ import annotations

import logging

_log = logging.getLogger("zaelar.mensajeria.inbox")


def _directory() -> tuple[dict, dict]:
    """ONE pass over his contacts: (platform, chatId) → the ids of the contacts holding that chat, and id → name.
    Built once per reading of the inbox, never a lookup per chat."""
    owners: dict = {}
    names: dict = {}
    try:
        from widgets import directory
        for c in directory._contacts():
            cid = str(c.get("id") or "")
            if not cid:
                continue
            names[cid] = str(c.get("name") or "")
            for ch in c.get("channels") or []:
                p, chat = str(ch.get("platform") or "").strip().lower(), str(ch.get("chatId") or "").strip()
                if p and chat:
                    owners.setdefault((p, chat), set()).add(cid)
    except Exception as e:  # noqa: BLE001 — no directory: every chat is its own conversation
        _log.info(f"inbox: the directory could not be read ({e!r}); no chat is folded")
    return owners, names


def key_of(platform: str, chat_id, owners: dict | None = None, kind: str = "person") -> str:
    """The conversation a chat belongs to."""
    own = (owners if owners is not None else _directory()[0]).get((str(platform), str(chat_id))) if kind == "person" else None
    return f"p:{next(iter(own))}" if own and len(own) == 1 else f"c:{platform}|{chat_id}"


def floor(db: dict, platforms) -> float:
    """The oldest moment the ONE list can show without a gap: each platform pages its own list, so below the oldest
    row loaded from a platform that still has more, a chat of another platform would show out of order."""
    from .. import chatlist
    out = 0.0
    for p in platforms:
        v = chatlist.view(db, p)
        if v.get("more") and v.get("rows"):
            out = max(out, min(float(r.get("ts") or 0) for r in v["rows"]))
    return out


def listed(db: dict, platforms: tuple | None = None, convs: list | None = None) -> list[dict]:
    """The conversations the one list shows: every one newer than `floor`, newest first. `convs`: the fold already
    made in this reading (one fold per reading, never one per question)."""
    from .. import chatlist
    plats = platforms or chatlist.LIST_PLATFORMS
    low = floor(db, plats)
    return [c for c in (convs if convs is not None else conversations(db, plats))
            if c["ts"] >= low or c["key"].startswith("d:")]


def conversations(db: dict, platforms: tuple | None = None) -> list[dict]:
    """Every conversation of the chat platforms, newest first (all of them: a person's thread reads every chat)."""
    from .. import chatlist
    owners, names = _directory()
    muted = {(m.get("platform"), str(m.get("chatId"))) for m in db.get("muted_channels") or []}
    convs: dict = {}
    for p in platforms or chatlist.LIST_PLATFORMS:
        for r in chatlist._rows(db, p):
            cid, kind = str(r.get("chatId")), str(r.get("kind") or "person")
            key = key_of(p, cid, owners, kind)
            c = convs.setdefault(key, {"key": key, "kind": kind, "name": "", "chats": [], "unread": 0,
                                       "forMe": False, "urgent": False, "muted": False, "ts": 0.0, "last": {}})
            c["chats"].append({"platform": p, "chatId": cid, "name": str(r.get("name") or "")})
            c["unread"] += int(r.get("unread") or 0) or int(r.get("pending") or 0)
            c["forMe"] = c["forMe"] or bool(r.get("forMe") or r.get("urgent"))
            c["urgent"] = c["urgent"] or bool(r.get("urgent"))
            c["muted"] = c["muted"] or (p, cid) in muted
            if r.get("photo"):
                c.setdefault("photo", r.get("photo"))
            ts = float(r.get("ts") or 0)
            if ts >= c["ts"] or not c["last"]:
                c["ts"] = ts
                c["name"] = str(r.get("name") or c["name"])
                c["last"] = {"platform": p, "chatId": cid, "ts": ts, "preview": str(r.get("preview") or ""),
                             "fromMe": bool(r.get("fromMe")), "mediaType": str(r.get("mediaType") or "")}
    _drafts_and_failures(db, convs, platforms or chatlist.LIST_PLATFORMS)
    for c in convs.values():
        if c["key"].startswith("p:"):
            c["contactId"] = c["key"][2:]
            c["name"] = names.get(c["contactId"]) or c["name"]
        c["platforms"] = sorted({ch["platform"] for ch in c["chats"]})
    return sorted(convs.values(), key=lambda c: -c["ts"])


def _drafts_and_failures(db: dict, convs: dict, platforms) -> None:
    """What he is writing and what did not leave, on the conversation it belongs to: a draft on its chat's row, a new
    message to somebody with no chat yet as a row of its own (`draftKey`, opened by `open_draft`), and a send that
    failed marks its conversation."""
    by_chat = {(h["platform"], str(h["chatId"])): c for c in convs.values() for h in c["chats"]}
    for key, d in (db.get("drafts") or {}).items():
        t, text = (d or {}).get("target") or {}, str((d or {}).get("text") or "").strip()
        p = str(t.get("platform") or "")
        if p not in platforms or not (text or d.get("files")):
            continue
        c = by_chat.get((p, str(t.get("chatId") or "")))
        if c is not None:
            c["draft"] = text
        elif t.get("new"):
            convs["d:" + key] = {"key": "d:" + key, "draftKey": key, "kind": "person", "name": str(t.get("name") or t.get("to") or ""),
                                 "chats": [], "unread": 0, "forMe": False, "urgent": False, "muted": False,
                                 "ts": float(d.get("at") or 0), "draft": text, "last": {"platform": p, "preview": text}}
    for r in db.get("outbox") or []:
        if isinstance(r, dict) and r.get("state") in ("failed", "unconfirmed"):
            c = by_chat.get((str(r.get("platform") or ""), str(r.get("chatId") or "")))
            if c is not None and float(r.get("at") or 0) >= float((c.get("last") or {}).get("ts") or 0):
                c["failed"] = True


def numbered(db: dict, platform: str = "", kind: str = "all") -> list[dict]:
    """The rows of the one list as he SEES them — under the platform mark and the kind — numbered from 1: what a
    `show_view` answers with and what the card's `ref_index` numbers (`screen_index.list_rows`)."""
    from .. import chatlist
    rows = [c for c in listed(db) if not c["key"].startswith("d:") and (not platform or platform in c["platforms"])
            and chatlist.matches(c, kind or "all")]
    return [{"n": i, "name": c["name"], "platform": (c.get("last") or {}).get("platform"), "count": c["unread"],
             "kind": c["kind"], "key": c["key"], "chats": c["chats"]} for i, c in enumerate(rows, 1)]


def find(db: dict, key: str, convs: list | None = None) -> dict | None:
    """One conversation by its key, or None."""
    return next((c for c in (convs if convs is not None else conversations(db)) if c["key"] == key), None)


def of_chat(db: dict, platform: str, chat_id, convs: list | None = None) -> dict | None:
    """The conversation a chat is part of (a person's, when it folds), or None."""
    hit = (str(platform), str(chat_id))
    return next((c for c in (convs if convs is not None else conversations(db))
                 if any((h["platform"], str(h["chatId"])) == hit for h in c["chats"])), None)


def person_thread(db: dict, conv: dict, thread_view, items: list) -> list:
    """The conversation of one person across platforms: each chat's thread (`views.thread._thread_view`, the shape
    the card renders), every message keeping its platform, oldest first."""
    out: list = []
    for ch in conv.get("chats") or []:
        here = [it for it in items if (it.get("platform"), str(it.get("chatId"))) == (ch["platform"], ch["chatId"])]
        out.extend(thread_view(db, {"platform": ch["platform"], "chatId": ch["chatId"]}, here))
    return sorted(out, key=lambda m: float(m.get("ts") or 0))
