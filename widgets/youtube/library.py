#
# youtube/library — the widget's OWN library: followed channels, watch history, preferences and saved lists.
#
# Operator's standing rule (2026-09-06): "our core, our engine, our memory, our widget are the ones who have
# control". None of this depends on a connector: the account connector only EXTENDS what lives here, and
# nothing here degrades when it is absent. Preference ops live in `library_prefs.py`, saved lists in `lists.py`.
#
import time

from .. import store
from . import channels, sources
from widgets.say import say

WID = "youtube"

# How much history is kept. Long enough to answer "what was that thing I watched last week", short enough
# that the store stays a store and not a log: the rows are ~120 bytes and view_data serves the whole db.
_HISTORY_MAX = 300

#: Preference keys this widget can actually ENFORCE, each with the mechanism that enforces it. A preference
#: we cannot honour is not stored as though we could — that is the "true sentence about the wrong mechanism"
#: failure V2-603 paid for. Anything outside this table lands in `prefs_notes` and SAYS so.
_ENFORCEABLE = {
    "min_definition": "el reproductor compara la calidad disponible del vídeo con este mínimo",
    "captions": "los subtítulos se activan solos al cargar cada vídeo",
    "volume": "el volumen de arranque de cada vídeo",
    "hide_watched": "las listas del widget ocultan los vídeos ya vistos; los empezados se siguen viendo",
    "autoplay": "al acabar un vídeo empieza el siguiente de la cola (activado si no dice lo contrario)",
}

# YouTube's own quality level names → vertical resolution. `getAvailableQualityLevels` is the ONLY honest
# source of a video's definition we own: the results page does not publish it (measured 2026-09-07 — of ~20
# hits, only 4K carries a badge at all), so a "minimum 720p" rule can be checked when the player has the
# video and never before. `auto`/`default` carry no information and are ignored rather than guessed at.
_QUALITY = {
    "tiny": 144, "small": 240, "medium": 360, "large": 480,
    "hd720": 720, "hd1080": 1080, "hd1440": 1440, "hd2160": 2160, "highres": 2160,
}


def seed_fields() -> dict:
    """The library's slice of the widget seed, merged into `data._SEED` so there is ONE seed, not two."""
    return {
        # Channels the operator follows — OUR subscription list, built by voice and owned by us. The mirror
        # image of `blocked_channels`: that one says what he refuses, this one says what he wants.
        "channels": [],           # [{name, added_at, id?, meta?, resolved_at?}] — card facts: channels.py
        # The channel PAGE that is open, if any ({id, name, tab, limit, playlist, rev, new_ids}). Only the
        # pointer lives here; the pages themselves are cached per channel outside the state (channels.py).
        "channel_view": {},
        # What was actually PLAYED, recorded by the player itself. This is the piece the YouTube API can
        # never give us (watchHistory has returned empty for every account since 2016): we own
        # it precisely BECAUSE we are the ones playing the video.
        "history": [],            # [{videoId, title, channel, url, played_at, quality}]
        # Enforceable preferences (see _ENFORCEABLE) and the notes he gave that we cannot enforce: both are
        # rows of the rules table at `widget:youtube` (V2-806), laid over the store on load by `prefs.overlay`.
        "prefs": {},
        "prefs_notes": [],        # [{text, added_at, id}]
        # Saved lists as COLLECTIONS (V2-952 T4, `lists.py`); `list_page` is the id of the one whose page is open.
        "lists": [],              # [{id, name, origin: mine|imported|channel, items, updated}]
        "list_page": "",
        "history_query": "",      # what the history face (a VIEW) is narrowed to by `show_history{query}`; "" = all
        # Definition the player REPORTED for the current video (0 = it has not said). Its own
        # field rather than a derived one: it is a fact from outside, like `player_error`.
        "quality": 0,
    }


def _norm(s: str) -> str:
    from . import data
    return data._norm(s)


def quality_rank(level: str) -> int:
    """Vertical resolution of a YouTube quality level name, or 0 when the name carries no information."""
    return int(_QUALITY.get(str(level or "").strip().lower(), 0))


def best_quality(levels) -> int:
    """The highest resolution the player says this video HAS. 0 = it told us nothing (never a verdict)."""
    return max((quality_rank(l) for l in (levels or [])), default=0)


def min_definition(db: dict) -> int:
    try:
        return int((db.get("prefs") or {}).get("min_definition") or 0)
    except (TypeError, ValueError):
        return 0


def record_play(db: dict, item: dict) -> None:
    """Called by data.py the moment a video actually starts. Deduped by moving an existing row to the front
    rather than appending a second one: "what have I been watching" wants distinct videos, and a replayed
    video is the SAME video watched again — its `played_at` moves, its row does not multiply."""
    from .lists import _video_row
    item = _video_row(item or {})
    vid = item.get("videoId")
    if not vid:
        return
    hist = db.setdefault("history", [])
    row = next((h for h in hist if h.get("videoId") == vid), None)
    if row is not None:
        hist.remove(row)
        row.update({k: v for k, v in item.items() if v})
        row["played_at"] = int(time.time())
        row["plays"] = int(row.get("plays") or 1) + 1
    else:
        row = {**item, "played_at": int(time.time()), "plays": 1, "quality": 0}
    hist.insert(0, row)
    del hist[_HISTORY_MAX:]


def _follow_row(name: str, p: dict) -> dict:
    """A followed channel's row; a card row that already knows WHICH channel carries its id (V2-952)."""
    row = {"name": name, "added_at": int(time.time())}
    cid = str(p.get("channel_id") or "").strip()
    if sources.is_stream({"source": cid}) or (cid.startswith("UC") and len(cid) < 40):
        row["id"] = cid
    return row


def _find_channel(db: dict, name: str, cid=None) -> "dict | None":
    n = _norm(name)
    if not n:
        return None
    chans = channels.subscriptions(db)
    if cid:
        return next((c for c in chans if c.get("id") == cid), None)
    for c in chans:                                     # exact first, so «Ana» never removes «Ana María»
        if _norm(c.get("name")) == n:
            return c
    return next((c for c in chans if n in _norm(c.get("name"))), None)


def _dated(rows: list) -> list:
    """V2-791 — each row's title WITH when it was published: «is the one playing today's?» is read off this."""
    return [{"title": r.get("title") or "", "published": r.get("published") or ""} for r in rows]


def autoplay(db: dict) -> bool:
    """Does the end of a video start the next one? ON unless he switched it off (V2-952 T2)."""
    return bool((db.get("prefs") or {}).get("autoplay", True))


def history_view(db: dict) -> list:
    """The history rows the history face shows: all of it, or what matches `history_query` in title or channel."""
    hist, q = db.get("history") or [], _norm(db.get("history_query") or "")
    return [h for h in hist if q in _norm(" ".join([h.get("title") or "", h.get("channel") or ""]))] if q else hist


def apply(action: str, p: dict, db: dict) -> "dict | None":
    """The library's actions. Returns None when `action` is not one of ours, so data.py keeps owning its own
    dispatch and the two cannot disagree about who answers what."""

    if action == "follow_channel":
        ch = str(p.get("channel") or p.get("name") or p.get("item") or "").strip()[:120]
        if not ch:
            return {"ok": False, "error": "no_channel", "message": say("youtube", "say_which_channel_follow", "Tell me which channel to follow.")}
        if ch == db.get("channel") and db.get("channel_id") and not p.get("channel_id"):
            p = dict(p, channel_id=db["channel_id"])
        if _find_channel(db, ch, p.get("channel_id")) is not None:
            return {"ok": True, "already": True, "channel": ch,
                    "channels": [c.get("name") for c in channels.subscriptions(db)]}
        # Following a channel he has blocked is a contradiction: the newer sentence wins, and the answer says the
        # older one was undone — a filter that disappears in silence is a filter he cannot trust.
        blocked = db.setdefault("blocked_channels", [])
        n = _norm(ch)
        unblocked = [b for b in blocked if _norm(b) == n or n in _norm(b) or _norm(b) in n]
        for b in unblocked:
            blocked.remove(b)
        row = _follow_row(ch, p)
        hidden = db.get("hidden_subscriptions") or []
        if row.get("id") in hidden:
            hidden.remove(row["id"])
        cache = {}
        if sources.collection(row.get("id"), cache, int(time.time())):
            channels._save_cache(row["id"], cache)
            row.update(meta=cache["meta"], resolved_at=cache["refreshed_at"])
        if not any(c["id"] == row.get("id") for c in channels.subscriptions(db)):
            db.setdefault("channels", []).append(row)
        store.save(WID, db)
        out = {"ok": True, "channel": ch, "channels": [c.get("name") for c in channels.subscriptions(db)]}
        if unblocked:
            out["unblocked"] = unblocked
        return out

    if action == "unfollow_channel":
        ch = str(p.get("channel") or p.get("name") or p.get("item") or "").strip()
        hit = _find_channel(db, ch, p.get("channel_id"))
        if hit is None:
            return {"ok": False, "error": "not_followed", "channel": ch,
                    "channels": [c.get("name") for c in channels.subscriptions(db)],
                    "message": say("youtube", "say_not_following", "I don't follow that channel.")}
        for row in hit.get("local", []):
            db["channels"].remove(row)
        if hit["account"]:
            db.setdefault("hidden_subscriptions", []).append(hit["id"])
        if hit["id"] == db.get("feed_channel"):
            db["feed_channel"] = ""
        store.save(WID, db)
        return {"ok": True, "channel": hit.get("name"),
                "channels": [c.get("name") for c in channels.subscriptions(db)]}

    if action == "channel_videos":
        # The latest from a channel, WITHOUT an account: a date-sorted search kept to the hits that really match.
        from . import data
        ch = str(p.get("channel") or p.get("name") or p.get("item") or "").strip()
        if not ch:
            names = [c.get("name") for c in channels.subscriptions(db)]
            if len(names) != 1:
                return {"ok": False, "error": "no_channel", "channels": names,
                        "message": "Dime de qué canal." if names else "Todavía no sigues ningún canal."}
            ch = names[0]
        known = _find_channel(db, ch)
        if known is not None:
            ch = known.get("name") or ch
        try:
            n = max(1, min(int(p.get("count") or 6), 10))
        except (TypeError, ValueError):
            n = 6
        if known and sources.is_stream({"source": known.get("id")}):
            channels.apply("open_channel", {"channel": ch}, db)
            channels.apply("refresh_channel", {}, db)
            rows = channels.page(db)["items"][:n]
            return {"ok": True, "channel": ch, "count": len(rows), "titles": [r["title"] for r in rows],
                    "videos": _dated(rows), "shown": True}
        db["adding"] = ch                                # visible state while the network search runs
        store.save(WID, db)
        hits = data._search_many(ch + " últimos vídeos", n + 8, latest=True)
        db["adding"] = ""
        want = _norm(ch)
        mine = [h for h in hits if want and (want in _norm(h.get("channel")) or _norm(h.get("channel")) in want)]
        mine, n_blocked = data._drop_blocked(mine, db.get("blocked_channels"))
        if not mine:
            store.save(WID, db)
            return {"ok": False, "error": "no_video", "channel": ch,
                    "message": say("youtube", "say_no_recent", "I couldn't find recent videos from that channel.")}
        # V2-952 T4 — the answer is the channel's PAGE, never the queue: the queue holds only what he sends in.
        # The videos found ride the result (with their dates, V2-791); the page opens for him to see them.
        shown = channels.apply("open_channel", {"channel": ch, "tab": "videos"}, db) or {}
        store.save(WID, db)
        rows = mine[:n]
        out = {"ok": True, "channel": ch, "count": len(rows), "titles": [r.get("title") or "" for r in rows],
               "videos": _dated(rows), "shown": bool(shown.get("ok"))}
        if n_blocked:
            out["blocked_out"] = n_blocked
        return out

    if action == "show_history":
        # A READ view (V2-952 T4): the history face shows what he played, narrowed by `query`; the queue is untouched.
        hist = db.get("history") or []
        if not hist:
            return {"ok": False, "error": "no_history",
                    "message": say("youtube", "say_no_history", "I haven't played any video yet, so there's no history.")}
        q = str(p.get("query") or p.get("q") or "").strip()
        rows = history_view({**db, "history_query": q})  # «el que vi de cocina» — HIS history, not the net
        if not rows:
            return {"ok": False, "error": "no_match", "query": q,
                    "message": say("youtube", "say_not_in_history", "I can't find anything like that in the history.")}
        try:
            n = max(1, min(int(p.get("count") or 10), 25))
        except (TypeError, ValueError):
            n = 10
        from .helpers import _goto
        db["history_query"] = q
        _goto(db, "historial")
        store.save(WID, db)
        return {"ok": True, "count": min(n, len(rows)), "total": len(hist), "query": q,
                "titles": [r.get("title") or "" for r in rows[:n]], "videos": _dated(rows[:n])}

    if action == "clear_history":
        n = len(db.get("history") or [])
        db["history"] = []
        store.save(WID, db)
        return {"ok": True, "cleared": n}

    if action in ("set_preference", "clear_preference"):
        from .library_prefs import _apply_pref    # lazy: library_prefs reads this module's names
        return _apply_pref(action, p, db)

    if action == "player_quality":
        # Internal, from the IFrame API's report — the ONLY moment a video's definition is knowable, so a
        # "minimum 720p" rule is checked here. It WARNS and never skips: an explicit order outranks a filter.
        vid = str(p.get("videoId") or db.get("videoId") or "").strip()
        best = best_quality(p.get("levels"))
        if not vid or not best:
            return {"ok": True, "known": False}          # told us nothing: never a verdict, never a warning
        for h in db.get("history") or []:
            if h.get("videoId") == vid:
                h["quality"] = best
                break
        db["quality"] = best
        store.save(WID, db)
        want = min_definition(db)
        out = {"ok": True, "known": True, "quality": best, "min": want, "videoId": vid}
        if want and best < want:
            out["below_min"] = True
            out["message"] = ("Este vídeo solo llega a %dp y tienes puesto un mínimo de %dp." % (best, want))
        return out

    return None


def apply_prefs(db: dict, fresh: bool) -> None:
    """Put the operator's standing preferences on the video that is about to start.

    `captions` is re-asserted on EVERY video, which is what a preference about content means and what the
    player already does with the flag (V2-590). `volume` is only applied when playback is starting from
    nothing (`fresh`): re-imposing it on every item would fight the operator — he turns it down for one
    video and the next one shouts again — and a preference that undoes his last explicit order is not a
    preference, it is a bug with a settings screen."""
    prefs = db.get("prefs") or {}
    if "captions" in prefs:
        db["captions"] = bool(prefs["captions"])
    if fresh and "volume" in prefs:
        try:
            db["volume"] = max(0, min(100, int(prefs["volume"])))
            db["muted"] = db["volume"] == 0
        except (TypeError, ValueError):
            pass
