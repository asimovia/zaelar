"""Playing a track that is a FILE in the agent's own library (V2-638).

A library track uses the same uri field as streamed tracks, with the local:<rel> scheme.
The page mounts one audio element per play. Its sequence survives a stop so delayed events
cannot close a replay of the same file.
"""
from __future__ import annotations

import os
from widgets.say import say

PREFIX = "local:"


def is_local(track) -> bool:
    return str((track or {}).get("uri") or "").startswith(PREFIX)


def rel_of(track) -> str:
    """The library-relative path inside a `local:` uri."""
    return str((track or {}).get("uri") or "")[len(PREFIX):] if is_local(track) else ""


def track_from_library(rel: str) -> "dict | None":
    """The track shape for an audio file we hold, or None if it is not there / cannot be played."""
    from library import index
    rec = index.entry_for(rel)
    if not rec or rec.get("kind") != "audio" or not rec.get("playable"):
        return None
    stem = os.path.splitext(rec["name"])[0]
    # A file name is all the metadata a bare file has. «Artist - Title» is the one convention worth reading;
    # anything else stays a title, because inventing an artist from a filename is how a library fills with
    # wrong credits that then propagate into Recent, Top and every playlist that ever holds the track.
    artist, title = "", stem
    if " - " in stem:
        left, right = stem.split(" - ", 1)
        if left.strip() and right.strip():
            artist, title = left.strip(), right.strip()
    return {"title": title, "artist": artist, "album": "", "art": "",
            "query": stem, "uri": PREFIX + rec["rel"], "videoId": "", "src": rec["url"]}


def play(db: dict, track: dict) -> dict:
    """Make a local track the current one. Returns the `_play_track` result shape."""
    from library import index
    rel = rel_of(track)
    rec = index.entry_for(rel) if rel else None
    if not rec or not rec.get("playable"):
        return {"ok": False, "message": "", "reason": say("musica", "say_file_gone", "that file is no longer in your library")}
    from connectors import music
    music.claim_start()
    # Remember the last play across stop, even when the same file comes back.
    db["local_seq"] = int(db.get("local_seq") or (db.get("local") or {}).get("seq") or 0) + 1
    db["local"] = {
        "src": rec["url"],
        "rel": rec["rel"],
        "title": track.get("title") or rec["name"],
        "artist": track.get("artist") or "",
        "art": track.get("art") or "",
        "paused": False,
        "seq": db["local_seq"],
    }
    # The bar shows ONE thing. Leaving the YouTube block behind would have the card claiming two songs at once.
    db["yt"] = {}
    return {"ok": True, "message": "", "reason": ""}


def display(db: dict) -> dict:
    """What the playback bar shows for a local track ({} when nothing local is playing)."""
    loc = dict(db.get("local") or {})
    if not loc.get("src"):
        return {}
    out = {"src": loc.get("src", ""), "title": loc.get("title", ""), "artist": loc.get("artist", ""),
           "art": loc.get("art", ""), "paused": bool(loc.get("paused")), "seq": int(loc.get("seq") or 0)}
    # V2-717 — a pending seek travels with the block it belongs to. It is NOT folded into `seq`: `seq` means
    # «start this file again», and a seek that bumped it would restart the song it was asked to move inside.
    if loc.get("seek"):
        out["seek"] = dict(loc["seek"])
    return out
