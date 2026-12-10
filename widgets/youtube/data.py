#
# youtube — EMBEDDED YouTube player in the canvas (a real <iframe> that PLAYS, not a capture).
# Video is controlled by VOICE: FlashBrain calls apply_action (tool widget_data) and here we store desired
# STATE/command in the store; the client (widget.js) applies it to the player through postMessage (YouTube IFrame API,
# NO library). data.py is pure server code (stdlib) — it never touches the player.
#
import time

from .. import store
from i18n import langs as _langs   # V2-778 F3-30: hints are read back aloud, in the agent's language
from . import account, channels, home_feed, library, lists   # channels: followed channels as cards and pages
from .helpers import (  # noqa: E402,F401 — V2-778 F1: moved, imported back under their names
    _RESULTS_RE, _SEED, _YT_RE, _bump, _drop_blocked, _extract_id, _goto, _index_list, _is_blocked, _norm,
    _oembed_title, _play_pos, _resolve_item, _results_query, _seed, _tab_alias)

WID = "youtube"

#: The card's own faces (V2-632). Mirrored in `widget.js` as `_TABS`; a test pins the two lists
#: equal, because a tab that exists on one side only is an order that silently does nothing.
_TABS = ("inicio", "parati", "historial", "player", "cola", "subs", "listas")


# V2-604 — the widget's OWN library (followed channels, history, preferences, saved lists) lives in
# `library.py` and merges its fields here, so there is one seed and `_seed()`/`_load()` keep normalizing
# every field in one place. It owes nothing to the connector and does not degrade when it is absent.
_SEED.update(library.seed_fields())
_SEED.update(home_feed.seed_fields())     # V2-952 — the calm feed and the watched state

# How long the cached platform rows are trusted before the card asks for a re-sync. Short and cheap: the
# sync reads two local files (token store + credential store), no network.
_PLATFORMS_FRESH_S = 300

# The account layer lives in account.py (extracted 2026-09-09, V2-632) — re-exported so every caller and
# test keeps reaching them through data.py; the blocked-channels filter is injected to avoid a cycle.
_svc = account._svc
_accounts_enabled = account._accounts_enabled
_sync_platforms = account._sync_platforms


account._drop_blocked = _drop_blocked   # the extraction's one seam back (V2-632)

from widgets.youtube import availability as _avail  # noqa: E402  — V2-634, the unplayable-video family
_blocked_ids, _swap_to = _avail.blocked_ids, _avail.swap_to
from . import sources as _sources        # V2-638: where a playable row comes from (youtube | local | torrent)


def _wants_latest(p: dict | None) -> bool:
    """Does the call ask for the MOST RECENT upload («the latest from X», «today's one»)? The model says so in the
    declared `order` field of `load` / `add` / `search` / `queue_search`; no word of the query is read."""
    return str((p or {}).get("order") or "").strip().lower() == "latest"


def _accept_language() -> str:
    """Search results (and their titles) in the INSTANCE language — never a hardcoded Spanish: "fr" -> "fr,en;q=0.5",
    bare "es" -> "es-ES,es;q=0.9". English when the language is unknown."""
    try:
        from i18n import runtime as _rt
        code = str(_rt.active_code() or "en").lower()
    except Exception:
        code = "en"
    if code == "es":
        return "es-ES,es;q=0.9"
    return "en-US,en;q=0.9" if code == "en" else f"{code},en;q=0.5"


def _search_many(q: str, n: int = 5, latest: bool = False, after: float | None = None,
                 before: float | None = None) -> list:
    """Top-N DISTINCT videos for a phrase, in the results-page order — the search service's video door
    (`search/video.py`, V2-833 F1: the page, then the warm Chromium; every call reports its outcome). A media SEARCH
    («find me videos about X») lands several candidates in the player's list (V2-402); an unnamed hit is never one
    (V2-469). Sorted by upload date when the call asks for the most recent (`order: latest`)."""
    from search import video as _video
    return _video.find_videos(q, n, latest=bool(latest), accept_language=_accept_language(), after=after, before=before)


def _search_door(q: str, n: int = 5, latest: bool = False) -> tuple[list, dict]:
    """(hits, receipt) through the search service's MEDIA door (INI-090 S5): the condition his request states —
    «today's», «under ten minutes» — is read once and applied by code, so every hit meets it; none does → no hits and
    the receipt says `nothing_matched` with what there was. Hits keep the source's order and every field it gave."""
    from search import media as _media
    got = _media.find_media(q, "video", n, latest=bool(latest), accept_language=_accept_language(),
                            videos=lambda q_, k, **kw: _search_many(q_, k, **kw))
    kept = sorted(got.get("candidates") or [], key=lambda c: c.get("order", 0))    # the list keeps the index's order
    hits = [{**c["item"], "published_on": c.get("published_on") or c["item"].get("published_on") or "",
             "duration_s": c.get("duration_s")} for c in kept]
    rec = _media.receipt(got)
    if got.get("nothing_matched"):
        rec.update({"nothing_matched": True, "outside": [
            {"title": str(o.get("name") or "")[:48], "channel": str(o.get("owner") or "")[:24],
             "published_on": o.get("published_on") or "", "duration_s": o.get("duration_s")}
            for o in got.get("outside") or []]})
    return hits, rec


def _row_ids(node):
    """The video ids of every row the card holds (its band, its list, what plays, its history kept in the store)."""
    if isinstance(node, dict):
        if isinstance(node.get("videoId"), str) and node["videoId"]:
            yield node["videoId"]
        for v in node.values():
            yield from _row_ids(v)
    elif isinstance(node, list):
        for v in node:
            yield from _row_ids(v)


def not_from_the_door(vids, p, db) -> dict | None:
    """An id this act names that came by no door (INI-090 S5, class 1): refused, and the act is told to ask by name —
    the media door then applies his condition. The engine's own swaps (`pick: ours`) went through the door already."""
    if str(p.get("pick") or "") == "ours":
        return None
    from search import media as _media
    held = set(_row_ids(db))
    foreign = [v for v in vids if v and not _media.from_the_door(v, held)]
    if not foreign:
        return None
    return {"ok": False, "error": "not_from_the_door", "videoIds": foreign,
            "detail": "That video id did not come from a search of this card or from him: ask for it by name "
                      "(`query`), so the video search finds it with his condition."}


def _search_id(q: str, blocked: list = None, blocked_ids: set = None, latest: bool = False, where: dict = None) -> dict:
    """Best-effort: resolve a phrase ("Messi goal") to the first YouTube video. Stdlib, 6s, fail-open.
    With `latest` (the call's `order: latest`), sort by upload date.
    Returns {videoId,title,channel,published,latest} — publication date lets the operator VERIFY it is the correct
    video (V2-057: do not execute blindly; deliver a checkable result at a glance).

    V2-596: with blocked channels declared, the FIRST hit is the first hit from a channel the operator still
    wants — a few candidates are fetched and the blocked ones skipped, so «pon el vídeo de X» never lands on a
    channel he told us to filter out."""
    q = (q or "").strip()
    out = {"videoId": "", "title": "", "channel": "", "published": "", "latest": bool(latest)}
    if isinstance(where, dict) and where:          # the act wrote its own condition: the rows are fetched as they come
        hits = _search_many(q, 6 if (blocked or blocked_ids) else 3, latest=bool(latest))
    else:                                          # else the door reads the request's own (INI-090 S5 step 4)
        hits, rec = _search_door(q, 6 if (blocked or blocked_ids) else 3, latest=bool(latest))
        out.update(rec)
        if rec.get("nothing_matched"):
            return {**out, "refused": {"ok": False, "error": "nothing_matched", **rec,
                                       "detail": "No video meets the request's condition: nothing was played."}}
    if blocked:
        hits, _ = _drop_blocked(hits, blocked)
    if blocked_ids:   # V2-634: a video the player already refused is never offered again
        hits = [h for h in hits if h["videoId"] not in blocked_ids]
    from . import embed_check   # V2-877 #6: nor one whose owner refuses the embed (the first hits, checked at once)
    bad = embed_check.refused([h["videoId"] for h in hits[:3]])
    hits = [h for h in hits if h["videoId"] not in bad]
    if isinstance(where, dict) and where:          # INI-090 S5: the first hit that meets his condition, or none
        from widgets import rows as _rows
        got = _rows.pick(WID, "search_results", where, rows=hits)
        if not got.get("ok"):
            return {**out, "refused": got}
        hits = hits[got["index"]:]
    if hits:
        h = hits[0]
        out.update({"videoId": h["videoId"], "title": h["title"] or q,
                    "channel": h["channel"], "published": h["published"]})
    return out

_avail._search_id = _search_id   # the injected search door (see availability.py docstring)


def _load() -> dict:
    db = store.load(WID, _seed())
    for k, v in _SEED.items():                          # normalize missing fields (old store)
        if k in db:
            continue
        db[k] = [] if isinstance(v, list) else ({} if isinstance(v, dict) else v)
    lists.migrate(db)                                  # old snapshots {name, items, saved_at} become collections
    from . import prefs as _prefs
    return _prefs.overlay(db, library._ENFORCEABLE)   # his preferences are rows of the rules table (V2-806)


def radius(action: str, payload: dict | None = None) -> int | None:
    """What THIS call removes, for the consent rule — the seam `nucleo/acts` looks for: only `delete_list` sweeps, the
    list AND its videos (`lists.radius`), so an empty one runs and a full one asks."""
    return lists.radius(_load(), dict(payload or {})) if action == "delete_list" else None


def view_data(q: str = "") -> dict:
    try:
        db = _load()
    except Exception as e:
        return {**_seed(), "error": str(e)[:120]}
    # Computed, never stored (a cache written before a restart is still a cache with an age): the card reads
    # this on mount to ask for ONE `sync_platforms` — the same `needs_refresh` shape archivos uses.
    out = dict(db)
    age = int(time.time()) - int(db.get("platforms_at") or 0)
    out["platforms_stale"] = age > _PLATFORMS_FRESH_S or not db.get("platforms_at")
    # V2-603 F2 — is the ACCOUNT layer usable at all? While no OAuth client exists anywhere the card renders
    # no platform row and no connect screen: a door that cannot open is worse than no door (measured, session
    # e1acdcca). DERIVED from the connector, so it turns on by itself the day a client id lands.
    out["accounts_enabled"] = _accounts_enabled()
    # V2-632 — the connector SHELF: what video sources exist, live or not, with their honest state. The card's
    # 🔌 screen renders it exactly like messaging's — including the shut doors, on purpose (the wishlist
    # rule: what we do NOT have is shown, never narrated). Composed from the V2-526 catalog (data, stdlib json)
    # merged with the live platform rows; fail-soft to [] — a broken catalog must not blank the player.
    out["connector_shelf"] = _sources.connector_shelf(db)
    # V2-638 — a download being watched while it fills; {} for every other source, so the card shows nothing.
    out["download"] = _sources.live_status(db)
    # V2-755 — does this card HOLD anything? The errand harness asks every widget this and takes silence as
    # «unverifiable»; this one never answered, so the goal born at «muéstrame el widget de vídeo» could never
    # be met and the prompt carried «la hoja `youtube` sigue VACÍA» over six results and a playing video for
    # three minutes (session 665e666a). Anything the operator can SEE counts: what is in the player, the
    # numbered search band, and the queue — the three surfaces the card renders.
    out["empty"] = not (db.get("videoId") or db.get("src") or db.get("search_results") or db.get("list"))
    out["channel_cards"], out["channel_page"] = channels.cards(db), channels.page(db)
    # V2-952 — the card asks for `refresh_feed` on mount when this is true; it gets only the watched rows it shows.
    out["feed_stale"] = int(time.time()) - int(db.get("feed_at") or 0) > 30 * 60
    out["watch"] = home_feed.watch_for(db, out)
    out["autoplay"], out["lists_index"], out["list_open"] = library.autoplay(db), lists.index(db), lists.page(db)  # V2-952
    out["history_view"] = library.history_view(db) if db.get("history_query") else []   # [] = the whole `history`
    return out


def prompt_digest() -> str:
    """What the OPEN card is showing that the brain must not guess at (V2-576's seam, open cards only):
    the dashboard's numbered search results — «reproduce el tercero» has to resolve against THESE rows, and
    without this block the model either invents an index or re-searches what is already on screen."""
    try:
        db = _load()
    except Exception:  # noqa: BLE001
        return ""
    # V2-634 — what just happened to playback is a FACT the model must say instead of narrate.
    lines = _avail.notice_lines(db)
    # «bloquéame este canal» / «sigue a este» point at the playing video's author: the name rides here so the
    # reply can say WHICH channel (video-blocked-channel-respected, 2026-10-10). Only while a video is loaded.
    if db.get("videoId") and str(db.get("channel") or "").strip():
        # V2-791 — and WHEN it was published: «is this today's?» is answered from here, never from the title
        pub = str(db.get("published") or "").strip()
        # V2-884 1a: what is LOADED, never whether it plays or sounds — that is the app's reported state line
        lines.append(f"EN EL REPRODUCTOR: «{str(db.get('title') or '')[:70]}» — canal «{str(db['channel'])[:40]}»"
                     + (f" — publicado «{pub[:30]}»" if pub else ""))
    res = db.get("search_results") or []
    if not res:
        if lines and db.get("list"):          # a digest replaces the items line in the brief: keep the queue
            from widgets import refs as _refs
            lines.append(_refs.items_line(WID))
        return "\n".join(lines)
    q = str(db.get("search_query") or "").strip()
    # V2-756 — the NEGATIVE belongs here too. «ponme el vídeo número tres» over this band came back as
    # `play_video(action=list)`, a fresh search, three turns running. This block costs prompt only while
    # the card is open (V2-526's pattern), which is exactly when the sentence is true.
    lines += [f"BÚSQUEDA DE VÍDEOS EN PANTALLA («{q}», {len(res)} resultados numerados — "
              "«el tercero» = el 3; reproducir: play_result{item:N} · a la cola: add_results{items:\"1,3\"|\"all\"}"
              " · quitar varios de la cola: remove{items:\"4,5,6\"}. Elegir uno de ESTOS por número NO es "
              "play_video: volver a buscar RENUMERA esta lista):"]
    for i, r in enumerate(res, 1):
        bits = [str(r.get("title") or "")[:70]]
        if r.get("channel"):
            bits.append(str(r["channel"])[:30])
        if r.get("published"):                           # V2-791: when — «the one from today» is read, not guessed
            bits.append(str(r["published"])[:30])
        lines.append(f"  {i}. " + " — ".join(bits))
    from widgets import result_refs as _rr
    lines.append(_rr.queue_line(db))
    return "\n".join(lines)


def confirm_values(action: str, payload: dict) -> dict:
    """What a question names for this call, as the card reads it (V2-950 P5b): the saved list a `delete_list` removes."""
    if action != "delete_list":
        return {}
    hit = lists.find(_load(), lists._ref(payload or {}))
    return {"item": str(hit.get("name") or "")} if hit else {}


def ref_index() -> list:
    """The videos in the LIST, so the brain can name one instead of guessing an index (`widgets/refs.py`).

    The only member of the media family that did not publish its items — measured 2026-08-28 comparing the
    three: `musica` and `imagenes` answer, this one returned "". Two consequences, and the second is the
    expensive one: «play the third one» / «remove the Beatles one» had nothing to resolve against (and the
    model must never invent an id, V2-026); and with the card OPEN AND EMPTY the brief could not say so,
    which is exactly the «I consider what is missing delivered» that V2-377/380/383 each paid for once.

    `field: "item"` matches `play_item`/`remove`/`move`'s own payload key, and the label is the title the
    operator would actually say. The CURRENT one is marked in the hint: «the one that is playing» is a real way to
    refer to a video, and without it the brain cannot tell which of twelve is playing."""
    try:
        db = _load()
    except Exception:  # noqa: BLE001
        return []
    # `db.get("pos") or -1` was a falsy-zero bug (V2-469): with the FIRST video playing (pos=0, the most
    # common case) the `or` turned it into -1 and no item was ever marked as playing.
    cur = int(db.get("pos", -1))
    # «the one that is playing» over a broken player is a lie (V2-469, measured: play → player_error ×2, embedding
    # disabled, and the model answered «what is playing?» with evasions for four turns — nothing it READS
    # carried the fact). V2-401 fixed the producing predicate; this is the hint's half.
    roto = bool(str(db.get("player_error") or "").strip())
    out = []
    for i, it in enumerate(db.get("list") or []):
        titulo = str(it.get("title") or it.get("url") or it.get("videoId") or "").strip()
        if not titulo:
            continue
        _estado = ""
        if i == cur:
            _estado = _langs.words("hints.cannot_play" if roto else "hints.playing", default="")
        _estado = _estado or _plays.hint(db, it)    # a refused row is still in the list (2026-10-11)
        # V2-791 — the publication date rides the hint: «which of these is today's?» is read, not guessed
        pistas = [p for p in (str(it.get("channel") or "").strip(), str(it.get("published") or "").strip(),
                              _estado) if p]
        out.append({"id": str(i + 1), "label": titulo[:80], "field": "item",
                    "hint": " · ".join(pistas)})
    return out


# V2-778 F1-12 — the action handlers live in `actions.py`, imported back under their names (that module
# reads this one).
from .actions import (  # noqa: E402,F401
    _a_torrent, _a_load, _a_add, _a_search, _a_play_result, _a_add_results, _a_show_tab, _a_clear_search, _a_next)
from .list_actions import (  # noqa: E402,F401
    _a_remove, _a_move, _a_sort_list, _a_filter_list, _a_name_list, _a_clear_list)
from .player_actions import (  # noqa: E402,F401
    _a_play_item, _a_previous, _a_ended, _a_play, _a_player_error, _a_pause, _a_mute, _a_unmute,
    _a_captions_on, _a_captions_off, _a_volume_up, _a_volume_down, _a_set_volume, _a_restart, _a_close)
from . import playability as _plays  # noqa: E402 — which rows the player refused
from .queue_search import _a_queue_search  # noqa: E402 — V2-781: «a few videos, back to back»
from . import blocking as _blocking  # noqa: E402 — which channel «este canal» is, and the block itself
from . import sound as _sound  # noqa: E402 — V2-791: what was ordered vs what the player lets be heard


# V2-778 F1-12 — one function per action (in `actions.py`), and `apply_action` is the table lookup. Each body
# is the branch it was, moved verbatim; the contract gate reads the table's keys
# (`widgets/validator._table_actions`).


ACTIONS = {
    "play_local": _a_torrent,
    "play_torrent": _a_torrent,
    "load": _a_load,
    "add": _a_add,
    "search": _a_search,
    "play_result": _a_play_result,
    "add_results": _a_add_results,
    "queue_search": _a_queue_search,
    "show_tab": _a_show_tab,
    "clear_search": _a_clear_search,
    "block_channel": _blocking.block,
    "unblock_channel": _blocking.unblock,
    "remove": _a_remove,
    "move": _a_move,
    "sort_list": _a_sort_list,
    "filter_list": _a_filter_list,
    "name_list": _a_name_list,
    "clear_list": _a_clear_list,
    "play_item": _a_play_item,
    "next": _a_next,
    "previous": _a_previous,
    "ended": _a_ended,
    "play": _a_play,
    "player_error": _a_player_error,
    "pause": _a_pause,
    "mute": _a_mute,
    "unmute": _a_unmute,
    "captions_on": _a_captions_on,
    "captions_off": _a_captions_off,
    "volume_up": _a_volume_up,
    "volume_down": _a_volume_down,
    "set_volume": _a_set_volume,
    "restart": _a_restart,
    "close": _a_close,
    "player_adopt": _sound.player_adopt,
}


def apply_action(action: str, payload: dict = None) -> dict:
    p = payload or {}
    db = _load()

    # V2-632 — «este vídeo me gusta: sigue al autor» names nobody; the CURRENT video's channel is the obvious
    # referent, and demanding the name back is an argument the sentence never fills (the V2-609 class).
    if action == "follow_channel" and not str(p.get("channel") or p.get("name") or p.get("item") or "").strip():
        cur = str(db.get("channel") or "").strip()
        if cur:
            p = dict(p); p["channel"] = cur
    handler = ACTIONS.get(action) if isinstance(action, str) else None
    if handler is not None:
        return handler(action, p, db)
    r = account.apply(action, p, db)                     # the ACCOUNT layer (V2-597, account.py)
    if r is not None:
        return r

    r = home_feed.apply(action, p, db)                   # V2-952 — the feed and the watched state
    if r is not None:
        return r
    r = (channels.apply(action, p, db) or library.apply(action, p, db)   # channel pages · V2-604 library
         or lists.apply(action, p, db))                                  # · V2-952 T4 lists as collections
    if r is not None:
        if action in ("follow_channel", "unfollow_channel", "block_channel", "unblock_channel") and r.get("ok"):
            home_feed.rebuild(db)                        # the feed follows who he follows, at once
            store.save(WID, db)
        return r

    return {"ok": False, "error": "unknown_action", "action": action}


facts = _sound.facts   # V2-884: the derived facts its manifest declares (`widgets/state_render`)
