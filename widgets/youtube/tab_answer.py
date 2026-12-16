"""widgets/youtube/tab_answer.py — what a face of the card SHOWS, as the answer of the op that turned to it.

Measured in `build-a-video-playlist-from-links` (ES, 2026-10-11, turns 2 and 7): «¿qué hay en la lista?» and «revisa
la cola» both ran `show_tab {tab: cola}` with two videos in the list. The op answered `{"ok": true, "tab": "cola"}`,
the text channel composed the spoken reply from that answer (`widget_data_turn.answer_in_words`), and with nothing
in it the reply was «la pestaña de la cola aparece vacía» — then «no hay ningún segundo puesto… ya no está en la
lista». Turning to a face that lists the queue answers with the queue, as the card holds it.
"""
from __future__ import annotations

from i18n import langs as _langs
from . import playability as _plays, channels

#: The faces that render the queue.
QUEUE_TABS = frozenset({"cola", "player"})


def result(db: dict, tab: str) -> dict:
    """`{"queue": [...], "total": N}` for a face that shows the queue, {} for any other."""
    if tab == "subs":                                # the count the screen shows is the count the reply gives
        names = [str(c.get("name") or "")[:80] for c in channels.subscriptions(db)]
        return {"channels_followed_in_widget": names, "total": len(names)}
    if tab not in QUEUE_TABS:
        return {}
    pos = int(db.get("pos", -1))
    rows = []
    for i, it in enumerate(db.get("list") or []):
        if not isinstance(it, dict):
            continue
        row = {"n": i + 1, "videoId": it.get("videoId") or "",
               "title": str(it.get("title") or it.get("url") or "")[:90]}
        if str(it.get("channel") or "").strip():
            row["channel"] = str(it["channel"])[:40]
        if i == pos:
            row["current"] = True
        if _plays.unplayable(db, it):
            row["cannot_play_here"] = _plays.hint(db, it)
        rows.append(row)
    return {"queue": rows, "total": len(rows)}


def _queue_hint(db: dict, it: dict, playing: bool) -> str:
    # V2-469: «the one that is playing» over a broken player is a lie; V2-791: the date rides the hint
    roto = bool(str(db.get("player_error") or "").strip())
    estado = _langs.words("hints.cannot_play" if roto else "hints.playing", default="") if playing else ""
    estado = estado or _plays.hint(db, it)    # a refused row is still in the list (2026-10-11)
    return " · ".join(p for p in (str(it.get("channel") or "").strip(), str(it.get("published") or "").strip(),
                                  estado) if p)


def browsing(db, face):
    """Match the visible collection and its filters before resolving spoken positions."""
    from . import library, lists
    if face == "historial":
        return library.history_view(db)
    if face == "listas":
        return (lists.page(db) or {}).get("items") or []
    if face == "channel":
        return [lists._video_row(r) for r in channels.page(db).get("items", []) if r.get("kind") != "playlist"]
    if face == "inicio" and db.get("search_results"):
        return db["search_results"]
    if face not in ("inicio", "feed", "parati"):
        return []
    related = face == "parati"
    rows = db.get("related_feed" if related else "feed") or []
    only = None if related else db.get("feed_channel")
    hide = (db.get("prefs") or {}).get("hide_watched")
    watch = db.get("watch") or {}
    return [r for r in rows if (not only or r.get("channel_id") == only)
            and not (hide and watch.get(r.get("videoId"), {}).get("w"))]


def on_screen(db: dict, face: str) -> list:
    """The card's `ref_index` (V2-965, CRIT-K74): every video it shows, keyed by `videoId`, so `refs.resolve` turns «the
    third one», a title or «before the second» (`keys`) into the id every row act reads — no handler reads a place.
    The rows ON the face he sees come first with their painted number (`no`): Home's search band, or the queue as its
    face paints it (the one playing, then what comes next, under his filter). The other collection's rows follow
    unnumbered: nameable by id or title, never by a number he did not see."""
    lst, band = db.get("list") or [], db.get("search_results") or []
    pos, filt = int(db.get("pos", -1)), str(db.get("list_filter") or "").strip().lower()
    painted = [it for i, it in enumerate(lst) if i >= max(pos, 0) and (i == pos or not filt or filt in (
        str(it.get("title") or "") + " " + str(it.get("channel") or "")).lower())]
    playing = lst[pos].get("videoId") if 0 <= pos < len(lst) else None
    queue = [(it, _queue_hint(db, it, it.get("videoId") == playing)) for it in painted + lst]
    found = [(r, " · ".join(str(r.get(k) or "") for k in ("channel", "published") if r.get(k))) for r in band]
    visible = browsing(db, face)
    if face in ("inicio", "feed", "parati", "historial", "channel", "listas"):
        rows = [(r, _queue_hint(db, r, r.get("videoId") == playing)) for r in visible] + queue + found
        on_face = len(visible)
    else:
        rows, on_face = (queue + found, len(painted)) if lst else (found, len(band))
    out, seen = [], set()
    for k, (it, hint) in enumerate(rows):
        vid = str(it.get("videoId") or "")
        if not vid or vid in seen or not str(it.get("title") or it.get("url") or "").strip():
            continue
        seen.add(vid)
        row = {"id": vid, "field": "videoId", "label": str(it.get("title") or it.get("url"))[:80], "hint": hint,
               "keys": ["before", "after"]}
        if k < on_face:
            row["no"] = k + 1
        out.append(row)
    return out
