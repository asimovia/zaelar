"""One video identity across the queue, collections, history and subscriptions.

YouTube rows retain their embed ID. Library and download rows keep their own
stream route for playback and an opaque ID for all widget actions.
"""
from __future__ import annotations
from widgets.say import say

YOUTUBE = "youtube"
LOCAL = "local"
TORRENT = "torrent"

# What the player understands. Anything else is treated as YouTube, because every row written before this
# module existed carries no `source` at all and must keep playing exactly as it did.
KNOWN = (YOUTUBE, LOCAL, TORRENT)


def source_of(it) -> str:
    """The source of a row, defaulting to youtube — the value every pre-existing row implies by omission."""
    s = str((it or {}).get("source") or "").strip().lower()
    return s if s in KNOWN else YOUTUBE


def is_stream(it) -> bool:
    """Does this row play through a plain `<video src>` rather than the YouTube embed?"""
    return source_of(it) in (LOCAL, TORRENT)


def identify(row: dict) -> dict:
    """Keep provider ids intact. Stream ids are stable, opaque and outside the 11-character embed namespace."""
    if row.get("src") and is_stream(row) and not stream_id(row.get("videoId")):
        import hashlib
        key = source_of(row) + "/" + row["src"]
        row["videoId"] = "v_" + hashlib.sha256(key.encode()).hexdigest()[:18]
        row["channel_id"] = source_of(row)
    return row


def normalize(db: dict) -> None:
    identify(db)
    for pool in [db.get("list"), db.get("history"), *(x.get("items") for x in db.get("lists") or [])]:
        for row in pool or []:
            identify(row)


def stream_id(vid) -> bool:
    return isinstance(vid, str) and len(vid) == 20 and vid.startswith("v_")


def select(db, vid, play):
    """Only stored rows can supply a stream URL."""
    from .lists import known_video
    row = known_video(db, vid)
    if not row or not is_stream(row):
        return {"ok": False, "error": "unknown_video"}
    if not play:
        return enqueue(db, row, False)
    from . import data
    data._swap_to(db, row)
    data._sound.wants_sound(db)
    data._goto(db, "player")
    return data._bump(db, "load")


def enqueue(db, row, play):
    from . import data
    rows = db.setdefault("list", [])
    idx = data._row_of(rows, identify(row)["videoId"])
    if idx is None:
        idx = len(rows)
        rows.append({**row, "added_at": int(data.time.time()),
                     "added_seq": max((it.get("added_seq", 0) for it in rows), default=0) + 1})
    if play:
        return data._play_pos(db, idx, "play")
    data.store.save(data.WID, db)
    return {"ok": True, "position": idx + 1, "count": len(rows), "title": row.get("title")}


def collection(cid, cache, now):
    """Build the same video section as a channel, using only the source's own catalogue."""
    if cid == LOCAL:
        from library import index
        rows = [dict(_file_row(r), ts=int(r["updated"])) for r in index.listing("video", playable_only=True)]
    elif cid == TORRENT:
        from connectors.torrent import service
        rows = [item_from_torrent(r["id"], r.get("name")) for r in service.active()
                if r.get("kind") == "video" and r.get("playable")]
    else:
        return False
    old = cache.get("sections", {}).get("videos", {}).get("items", [])
    dates = {r["id"]: r["ts"] for r in old}
    for r in rows:
        r["id"] = identify(r)["videoId"]
        r.setdefault("ts", dates.get(r["id"], now))
    cache.update(tabs=["videos"], meta={"videos": len(rows)}, refreshed_at=now, feed_at=now,
                 sections={"videos": {"items": rows, "fetched_at": now}})
    return True


def connector_shelf(db: dict) -> list:
    """The 🔌 screen: what video sources exist, live or not, with their honest state (V2-632).

    Composed from the V2-526 catalog (data, stdlib json) merged with the live platform rows; fail-soft to []
    — a broken catalog must not blank the player. The shut doors are shown ON PURPOSE (the wishlist
    rule: what we do NOT have is shown, never narrated)."""
    rows = []
    try:
        from connectors import catalog as _cat
        live = {str(r.get("id") or ""): r for r in (db.get("platforms") or [])}
        for m in _cat.load_manifests():
            if m.get("family") != "video" or m.get("kind") != "connector":
                continue
            pid = str(m.get("id") or "")
            lv = live.get(pid) or {}
            rows.append({"id": pid, "label": _cat.label(m),
                         "state": str(m.get("state") or "planned"),
                         "connected": bool(lv.get("connected")),
                         "note": _cat.why_not(m)[:220]})
    except Exception:  # noqa: BLE001
        return []
    # YouTube first (the one people ask about), then buildable, then shut doors.
    rank = {"built": 0, "planned": 1, "not-possible": 2}
    rows.sort(key=lambda r: (0 if r["id"] == "youtube" else 1, rank.get(r["state"], 3), r["label"]))
    return rows


DETAILS = {"channel_id": None, "author": None, "published_on": None, "ts": None, "views": None, "duration": None}


def details(row):
    return {k: row[k] for k in DETAILS if row.get(k)}


def carry(db: dict, it: dict) -> None:
    """Copy a row's SOURCE identity onto the db root, where the player reads it.

    Called from `_play_pos` and the load paths. Always writes both keys, never only the one that applies: a
    stale `src` left behind by the previous item is how a YouTube video ends up playing the last local file's
    bytes, and a stale `source` is how a plain `<video>` gets asked to postMessage."""
    src_kind = source_of(it)
    db["source"] = src_kind
    db["videoId"] = identify(it).get("videoId") or ""
    db.update(DETAILS | details(it))
    db["torrent_id"] = it.get("torrent_id") or ""
    db["rel"] = it.get("rel") or ""
    db["src"] = str(it.get("src") or "") if src_kind in (LOCAL, TORRENT) else ""


def item_from_library(rel: str) -> dict:
    """A player row for a file in the agent's own library, or `{}` if it is not there / not playable."""
    from library import index
    rec = index.entry_for(rel)
    if not rec or rec.get("kind") != "video" or not rec.get("playable"):
        return {}
    return _file_row(rec)


def _file_row(rec):
    return {"source": LOCAL, "videoId": "", "src": rec["url"], "title": rec["name"],
            "channel": "Biblioteca", "published": "", "url": rec["url"], "rel": rec["rel"]}


def item_from_torrent(rid: str, title: str = "") -> dict:
    """A player row for a download in progress — it plays while it fills."""
    from connectors.torrent import service
    return {"source": TORRENT, "videoId": "", "src": service.stream_url(rid),
            "title": title or "Descarga en curso", "channel": "Torrent", "published": "",
            "url": "", "torrent_id": rid}


def play_local(db: dict, path: str) -> dict:
    """Action body: play a file from the library. Returns the row to make current, or an error dict."""
    it = item_from_library(path)
    if not it:
        from library import index
        rec = index.entry_for(path)
        if rec and not rec.get("playable"):
            return {"ok": False, "error": say("youtube", "say_file_unplayable", "that file can't be played in the browser"),
                    "download_url": rec.get("download_url") or ""}
        return {"ok": False, "error": say("youtube", "say_not_in_library", "I can't find that video in your library")}
    return {"ok": True, "item": it}


def play_torrent(db: dict, query: str = "", magnet: str = "", keep: bool = False, id: str = "") -> dict:
    """Start a download or adopt one from the downloads widget by ID."""
    from connectors.torrent import service
    if not service.available():
        return {"ok": False, "error": service.unavailable_reason()}
    if id:
        st = service.status(id)
        if not st.get("ok"):
            return {"ok": False, "error": st.get("error") or "esa descarga ya no está activa"}
        return {"ok": True, "item": item_from_torrent(id, st.get("name") or query)}
    res = (service.add_magnet(magnet, want="video", keep=keep) if magnet
           else service.search_and_play(query, want="video", keep=keep))
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "no pude iniciar la descarga",
                "unplayable": res.get("unplayable") or ""}
    return {"ok": True, "item": item_from_torrent(res["id"], res.get("title") or query)}


def live_status(db: dict) -> dict:
    """Download progress for the row being played, so the card can show it filling. `{}` when not a torrent."""
    if str(db.get("source") or "") != TORRENT:
        return {}
    rid = str(db.get("torrent_id") or "")
    if not rid:
        return {}
    from connectors.torrent import service
    st = service.status(rid)
    return st if isinstance(st, dict) else {}
