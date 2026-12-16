#
# youtube/lists — his saved lists as COLLECTIONS (V2-952 T4): each one {id, name, origin, items, updated}, with its own
# page on the card. A list is never the queue: opening one shows its page, and only `play_list` hands its videos to
# the queue. Videos enter a list by IDENTITY (a videoId the card already holds), never by searching.
#
import hashlib
import secrets
import time

from .. import store
from . import sources
from widgets.say import say

WID = "youtube"


def _norm(s) -> str:
    from .helpers import _norm as n
    return n(s)


def _video_row(r: dict) -> dict:
    """A list row from any row the card holds (queue, band, feed, history, channel page), same shape as the queue's."""
    if sources.is_stream(r):
        return sources.identify({k: r[k] for k in tuple(sources.DETAILS) + ("source", "src", "rel", "torrent_id", "title", "channel",
                                                   "published", "url") if k in r})
    vid = str(r.get("videoId") or (r.get("id") if r.get("kind") != "playlist" else "") or "")
    return {**sources.details(r), "videoId": vid, "title": str(r.get("title") or ("youtu.be/" + vid))[:200],
            "channel": str(r.get("channel") or "")[:120], "published": str(r.get("published") or ""),
            "url": r.get("url") or ("https://www.youtube.com/watch?v=" + vid)}


def _thumb(vid: str) -> str:
    return ("https://i.ytimg.com/vi/" + vid + "/mqdefault.jpg") if vid and not sources.stream_id(vid) else ""


def migrate(db: dict) -> None:
    """Old stores held snapshots {name, items, saved_at}: each becomes a collection, names and videos kept. The id is
    derived from what the old row holds, so a read that is never saved gives the same id the next time."""
    for L in db.get("lists") or []:
        if not isinstance(L, dict) or L.get("id"):
            continue
        seed = "%s|%s" % (L.get("name") or "", L.get("saved_at") or "")
        L["id"] = "l" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10]
        L.setdefault("origin", "mine")
        L["updated"] = int(L.pop("saved_at", 0) or L.get("updated") or 0)
        L["items"] = [_video_row(it) for it in (L.get("items") or []) if isinstance(it, dict)]


def find(db: dict, ref) -> "dict | None":
    """A list by its id, else by its exact name — never a fragment («rock» must not catch «punk rock»)."""
    s = str(ref or "").strip()
    if not s:
        return None
    lists = db.get("lists") or []
    hit = next((L for L in lists if L.get("id") == s), None)
    if hit is not None:
        return hit
    n = _norm(s)
    return next((L for L in lists if _norm(L.get("name")) == n), None)


def _ref(p: dict):
    return p.get("list") or p.get("id") or p.get("name") or p.get("title")


def index(db: dict) -> list:
    """What the Lists face shows of each list: no items, just enough to paint its row."""
    return [{"id": L.get("id"), "name": L.get("name") or "", "origin": L.get("origin") or "mine",
             "count": len(L.get("items") or []), "updated": int(L.get("updated") or 0),
             "thumb": _thumb(str(((L.get("items") or [{}])[0] or {}).get("videoId") or ""))}
            for L in db.get("lists") or []]


def page(db: dict) -> dict:
    """The open list page (`list_page` holds its id), or {} when none is open."""
    L = find(db, db.get("list_page")) if db.get("list_page") else None
    return dict(L) if L is not None and L.get("id") == db.get("list_page") else {}


def radius(db: dict, p: dict) -> "int | None":
    """`delete_list` takes the list AND every video in it (the consent rule's sweep, V2-720)."""
    hit = find(db, _ref(p))
    return 1 + len(hit.get("items") or []) if hit is not None else None


def known_video(db: dict, vid: str) -> "dict | None":
    """The row of a video the card ALREADY holds — the playing one, the queue, the band, the feed, the channel page,
    the history. A videoId nobody showed him is refused: a list is filled by identity, never by a search."""
    if not vid:
        return None
    from . import channels
    pools = (db.get("feed"), db.get("related_feed"), db.get("search_results"), db.get("list"),
             db.get("suggested"), [db], db.get("history"))
    def candidates():
        yield from pools
        yield (page(db) or {}).get("items")
        yield (channels.page(db) or {}).get("items")
    for rows in candidates():
        for r in rows or []:
            if isinstance(r, dict) and (r.get("videoId") or r.get("id")) == vid:
                return _video_row(r)
    return None


def fill_queue(db: dict, rows: list) -> int:
    """Replace the queue with `rows` — only `play_list` does this: he asked for that list to PLAY."""
    now = int(time.time())
    db["list"] = [{**_video_row(r), "added_at": now, "added_seq": i + 1} for i, r in enumerate(rows)]
    db["pos"] = -1
    return len(db["list"])


def _no_list(db: dict, ref) -> dict:
    names = [L.get("name") for L in db.get("lists") or []]
    return {"ok": False, "error": "no_list", "name": str(ref or ""), "lists": names, "message": say(
        "youtube", "say_no_list_named" if names else "say_no_lists_yet", "I have no saved list with that name.")}


def _new(db: dict, name: str, items: list, origin: str = "mine") -> dict:
    L = {"id": "l" + secrets.token_hex(5), "name": name, "origin": origin or "mine",
         "items": [_video_row(it) for it in items], "updated": int(time.time())}
    db.setdefault("lists", []).append(L)
    return L


def _pos(raw, n: int) -> "int | None":
    """A 1-based destination ("3") → 0-based index, or None out of range."""
    s = str(raw).strip()
    if not s.isdigit():
        return None
    i = int(s) - 1
    return i if 0 <= i < n else None


def _done(db: dict, L: dict, **extra) -> dict:
    L["updated"] = int(time.time())
    store.save(WID, db)
    return {"ok": True, "id": L.get("id"), "name": L.get("name"), "count": len(L.get("items") or []),
            "lists": [x.get("name") for x in db.get("lists") or []], **extra}


def apply(action: str, p: dict, db: dict) -> "dict | None":
    """The list actions; None when `action` is not one of them (the `library.apply` contract)."""
    if not action.endswith("_list"):                    # the queue's own *_list acts are answered before this
        return None
    if action in ("save_list", "create_list"):
        name = str(p.get("name") or p.get("title") or p.get("item") or
                   (db.get("list_name") if action == "save_list" else "") or "").strip()[:80]
        if not name:
            return {"ok": False, "error": "no_name",
                    "message": say("youtube", "say_which_name", "Tell me what name to save it under.")}
        prev = next((L for L in db.get("lists") or [] if _norm(L.get("name")) == _norm(name)), None)
        if action == "create_list" and prev is not None:
            return {"ok": True, "already": True, "id": prev.get("id"), "name": prev.get("name"),
                    "count": len(prev.get("items") or [])}
        items = [dict(it) for it in db.get("list") or []] if action == "save_list" else []
        if prev is not None:                            # saving under a name he already used replaces its videos
            prev["items"] = [_video_row(it) for it in items]
            L = prev
        else:
            L = _new(db, name, items)
        if action == "save_list":
            db["list_name"] = name
        return _done(db, L, replaced=prev is not None)
    if action == "close_list":
        db["list_page"] = ""
        store.save(WID, db)
        return {"ok": True}
    L = find(db, _ref(p))
    if L is None:
        return _no_list(db, _ref(p))
    items = L.setdefault("items", [])
    if action == "open_list":                           # the list's own page; the queue is not touched
        from .helpers import _goto
        db["list_page"] = L.get("id")
        _goto(db, "listas")
        store.save(WID, db)
        return {"ok": True, "id": L.get("id"), "name": L.get("name"), "count": len(items),
                "titles": [it.get("title") for it in items]}
    if action == "delete_list":
        db["lists"].remove(L)
        if db.get("list_page") == L.get("id"):
            db["list_page"] = ""
        store.save(WID, db)
        return {"ok": True, "id": L.get("id"), "name": L.get("name"), "lists": [x.get("name") for x in db["lists"]]}
    if action == "rename_list":
        name = str(p.get("to") or (p.get("name") if p.get("list") else "") or "").strip()[:80]
        if not name:
            return {"ok": False, "error": "no_name",
                    "message": say("youtube", "say_which_name", "Tell me what name to save it under.")}
        L["name"] = name
        return _done(db, L)
    if action == "add_to_list":
        vid = str(p.get("videoId") or "").strip()
        row = known_video(db, vid)
        if row is None:
            return {"ok": False, "error": "unknown_video", "videoId": vid,
                    "message": say("youtube", "say_not_in_list", "I can't find that video in the list.")}
        if any(it.get("videoId") == vid for it in items):
            return {**_done(db, L), "already": True, "title": row["title"]}
        items.append(row)
        return _done(db, L, title=row["title"])
    if action in ("remove_from_list", "move_in_list"):   # a row of the list by its id (V2-965), never its place
        vid = str(p.get("videoId") or "").strip()
        i = next((k for k, it in enumerate(items) if vid and it.get("videoId") == vid), None)
        if i is None:
            return {"ok": False, "error": "item_not_found", "videoId": vid,
                    "message": say("youtube", "say_not_in_list", "I can't find that video in the list.")}
        if action == "remove_from_list":
            gone = items.pop(i)
            return _done(db, L, removed=gone.get("title"))
        j = _pos(p.get("to"), len(items))                # the DESTINATION, 1-based
        if j is None:
            return {"ok": False, "error": "bad_position", "count": len(items)}
        items.insert(j, items.pop(i))
        return _done(db, L, order=[it.get("title") for it in items])
    if action == "play_list":                           # the list becomes the queue; its first video plays
        rows = list(items)
        if not rows:
            return {"ok": False, "error": "empty_list", "name": L.get("name")}
        if str(p.get("shuffle") or "").lower() in ("1", "true", "yes", "on"):
            secrets.SystemRandom().shuffle(rows)
        fill_queue(db, rows)
        db["list_name"] = L.get("name") or ""
        from .helpers import _play_pos
        return {**_play_pos(db, 0, "play_item"), "name": L.get("name"), "count": len(rows)}
    return None
