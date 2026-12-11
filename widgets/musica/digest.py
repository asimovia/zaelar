# musica — what the BRAIN reads of the card: the voice reference index and the now-playing digest (`data.py`
# re-exports both because the runtime looks them up there).
import logging

from i18n import langs as _langs   # V2-778 F3-30: hints are read back aloud, in the agent's language

_log = logging.getLogger("zaelar.widgets.musica")


# ref_index (V2-026, V2-965): every row an act names, by its id — the lists by name; a list's songs (`trackId`), the
# search results (`uri`) and the queue (`query`) numbered as the card paints them, so «the third one» is that row's id.
def ref_index() -> list:
    try:
        from . import player
        db = _d._load_db()
        queue = (player.queue_view(_d._live_fields(db), db) or {}).get("items") or []
    except Exception as _e:
        _log.debug("ref_index: degraded, carrying on without it: %s", _e)
        return []
    out, shown = [], (db.get("view") or {}).get("id") if (db.get("view") or {}).get("kind") == "playlist" else None
    for pl in db.get("playlists") or []:
        n = len(pl.get("tracks") or [])
        out.append({"id": pl.get("id"), "label": pl.get("name") or pl.get("id"), "field": "playlist",
                    "hint": _langs.words("hints.song_one" if n == 1 else "hints.song_many", default="{n}").format(n=n)})
        out += [{"id": t.get("trackId"), "field": "trackId", "label": t.get("title") or t.get("query"),
                 "hint": " · ".join(x for x in (t.get("artist"), pl.get("name")) if x),
                 **({"no": i} if pl.get("id") == shown else {})} for i, t in enumerate(pl.get("tracks") or [], 1)]
    out += [{"id": r.get("uri"), "field": "uri", "label": r.get("name"), "hint": r.get("owner") or "", "no": i}
            for i, r in enumerate(((db.get("browse") or {}).get("search") or {}).get("candidates") or [], 1)]
    return out + [{"id": q.get("query"), "field": "query", "label": q.get("title") or q.get("query"),
                   "hint": q.get("artist") or "", "no": i} for i, q in enumerate(queue, 1)]


def prompt_digest() -> str:
    """What the OPEN card shows, for the brain (V2-812): the song and WHICH player makes the sound and where; for a
    provider's device, playing or paused and the volume as the provider says. The page player's own state is its
    report (the app's state line, V2-884), never painted here from the order. Empty string when nothing plays: the
    lists line (`refs.items_line`) is then the whole truth."""
    try:
        db = _d._load_db()
        live = _d._live_fields(db, fresh_s=_d._NP_FRESH_S)
    except Exception as _e:  # noqa: BLE001
        _log.debug("prompt_digest: degraded, carrying on without it: %s", _e)
        return ""
    from . import player as _player
    from . import sound as _sound
    mode = live.get("mode")
    np = live.get("now_playing") or {}
    cur = (np if np.get("title") else None) if mode == "spotify" else (
        (live.get("local") or None) if mode == "local" else _d._current_track_from_live(live))
    found = _found_lines(db)
    if mode == "idle" or not cur:
        return "\n".join(found)
    if mode == "spotify":
        where = f"Spotify, on the device «{np.get('device') or '?'}» (not this page)"
        if (live.get("elsewhere") or {}).get("device"):
            # His session was taken on another device: nothing here controls it until he takes control
            # (`take_over`) or lets it go (`release`) — a pause or a skip would be refused.
            where += " — TAKEN by another device of the account: controls locked; take_over or release"
        playing = bool(np.get("playing"))
        vol = _player.volume(live, db)
        level = "?" if vol.get("level") is None else f"{vol['level']}%"
        heard = (" · playing" if playing else " · paused") + f" · volume {level}" + (" (MUTED)" if vol.get("muted") else "")
    else:   # the page player: whether it plays, its sound and volume are what it REPORTS — the app's state line
        screen = _screen_word((db.get("source") or {}).get("screen", ""))
        where = "the page player of this widget" + (f", on his {screen}" if screen else "")
        heard = ""
    lines = [f"MUSIC WIDGET — NOW: «{cur.get('title') or '?'}"
             + (f" — {cur.get('artist')}" if cur.get("artist") else "") + f"» · source: {where}" + heard]
    if (snd := _sound.digest_line(live)):
        lines.append(snd)
    n = len((_player.queue_view(live, db) or {}).get("items") or [])
    if n:
        lines.append(f"queue: {n} after this one")
    return "\n".join(lines + found)


def _found_lines(db: dict) -> list:
    """What the card FOUND for his last request, numbered, with each one's owner and the one sounding marked
    (V2-861). «Not this one» / «which ones do you have?» is answered from here — the others said with who made them —
    and his pick is `play_result`; searching again would renumber the list. Costs prompt only while the card is open."""
    srch = (db.get("browse") or {}).get("search") or {}
    rows = list(srch.get("candidates") or [])
    if not rows:
        return []
    chosen = str(srch.get("chosen") or "")
    from search.media import SPOKEN_KIND
    out = [f"MUSIC SEARCH ON THE WIDGET («{str(srch.get('query') or '')[:60]}», {len(rows)} numbered, ▶ = the one "
           "started): pick one with play_result{item: number | name | owner}. «Not this one» / «which ones?» → say "
           "the others with their owners and let him choose; never search again (it renumbers)."]
    for i, r in enumerate(rows, 1):
        mark = "▶ " if chosen and r.get("uri") == chosen else ""
        owner = f" — {str(r['owner'])[:40]}" if r.get("owner") else ""
        out.append(f"  {i}. {mark}{SPOKEN_KIND.get(r.get('kind', ''), r.get('kind', ''))} «{str(r.get('name') or '')[:60]}»{owner}")
    if srch.get("failed"):
        out.append(f"  (the start did not sound: {srch['failed']})")
    return out


def _screen_word(dev: str) -> str:
    try:
        from voice import screens
        return screens.surface(dev) if dev else ""
    except Exception as _e:  # noqa: BLE001
        _log.debug("_screen_word: degraded, carrying on without it: %s", _e)
        return ""


from . import data as _d  # noqa: E402 — read back at call time: data owns the store and re-exports these
