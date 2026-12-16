#
# youtube/home_feed — the calm feed (V2-952): the uploads of every channel he follows, newest first; the same from the
# channels his channels feature («suggested for you»); and what he has WATCHED of each video.
#
# ONE source of rows: the per-channel cache `channels.py` already keeps (public page + RSS). Every channel he follows —
# ours, plus the account's subscriptions when one is connected (the API only says WHICH channels) — is refreshed by the
# same bounded step, `refresh_feed`, which the card repeats while it answers `pending`. `feed` / `related_feed` are
# materialised from those caches at the end of each step, so a render never reads a cache file.
#
# Watched state is OURS: YouTube's API has no watch history, but we are the ones playing the video. The player reports
# its position (`player_progress`); 95 % played, or his «mark as watched», makes it watched.
#
# Stdlib only (the validator checks every import of a widget module).
#
import time
from concurrent.futures import ThreadPoolExecutor, wait

from .. import store
from . import channel_fetch as _f
from . import channels as _ch

WID = "youtube"

_STEP_S = 5.0                 # one call's network budget (the widget door's timeout is 8 s)
_PER_STEP = 8                 # channels refreshed per call, in parallel
_FRESH_S = 20 * 60            # a channel refreshed this recently is not asked again
_FEATURED_S = 7 * 86400       # the «Channels» tab changes rarely: read weekly
_ACCOUNT_S = 6 * 3600         # the account's subscription list
_WINDOW_S = 60 * 86400        # how far back the feed goes
_FEED_MAX, _RELATED_MAX, _RELATED_CH = 250, 150, 8
_KEEP = 2                     # a quiet channel still shows its newest uploads, past the window
_WATCHED = 0.95
_WATCH_MAX = 600


def seed_fields() -> dict:
    return {"feed": [], "related_feed": [], "related_channels": [], "feed_channels": [], "feed_at": 0,
            "account_channels": [], "account_channels_at": 0, "related_dismissed": [],
            "watch": {}, "feed_channel": ""}


# ── which channels ──────────────────────────────────────────────────────────────────────────────────────────

def _subs(db: dict) -> list:
    """Every channel he follows, ours first: [{id, name}] with an id, no duplicates, none blocked."""
    blocked = {_ch._fold(b) for b in db.get("blocked_channels") or []}
    return [{"id": c["id"], "name": c.get("name") or ""} for c in _ch.subscriptions(db)
            if c["id"] and _ch._fold(c.get("name")) not in blocked]


def _items(cache: "dict | None") -> list:
    return (((cache or {}).get("sections") or {}).get("videos") or {}).get("items") or []


def _latin(rows: list) -> "bool | None":
    """Whether most of these titles are written in the Latin alphabet; None with nothing to read."""
    n = [sum(1 for ch in t if ch.isalpha() and ord(ch) < 0x250) / max(1, sum(1 for ch in t if ch.isalpha()))
         for t in (str(r.get("title") or "") for r in rows[:12]) if any(ch.isalpha() for ch in t)]
    return None if not n else sum(n) / len(n) >= 0.5


def _sibling(name: str, of: str) -> bool:
    """The featuring channel's own second channel or dub («Dinge Erklärt – Kurzgesagt», «Veritasium en español»): the
    longest word of its name (5+ letters) inside this one's. The same creator is not a NEW channel to suggest."""
    words = sorted(_ch._fold(of).replace("–", " ").split(), key=len)
    return bool(words) and len(words[-1]) >= 5 and words[-1] in _ch._fold(name).split()


def _related(db: dict, subs: list, caches: dict) -> list:
    """The channels his channels feature, ranked by how many of his feature them, minus his own, blocked, dismissed,
    the featuring creator's own channels, and those whose uploads are in another alphabet than his feed's."""
    mine = {s["id"] for s in subs}
    his = _latin([r for s in subs for r in _items(caches.get(s["id"]))])
    gone = set(db.get("related_dismissed") or [])
    blocked = {_ch._fold(b) for b in db.get("blocked_channels") or []}
    score = {}
    for s in subs:
        for r in (caches.get(s["id"]) or {}).get("featured") or []:
            if r["id"] in mine or r["id"] in gone or _ch._fold(r.get("name")) in blocked or _sibling(r.get("name"), s["name"]):
                continue
            if his is not None and r["id"] not in score:
                theirs = _latin(_items(_ch._load_cache(r["id"])))
                if theirs is not None and theirs != his:
                    continue
            row = score.setdefault(r["id"], dict(r, by=[]))
            row["by"].append(s["name"])
    ranked = sorted(score.values(), key=lambda r: (-len(r["by"]), -int(r.get("subscribers") or 0)))
    return ranked[:_RELATED_CH]


# ── the refresh step ───────────────────────────────────────────────────────────────────────────────────────

def _sync_account(db: dict, now: int, force=False) -> None:
    """The account's subscription LIST (which channels), when one is connected and the list is stale."""
    if not force and now - int(db.get("account_channels_at") or 0) < _ACCOUNT_S:
        return
    if not any(r.get("id") == "youtube" and r.get("connected") for r in db.get("platforms") or []):
        return
    from . import account
    svc = account._svc()
    if svc is None:
        return
    r = svc.subscriptions("youtube")
    db["account_channels_at"] = now
    if r.get("ok"):
        db["account_channels"] = [{"id": c["channel_id"], "name": c["channel"]} for c in r.get("channels") or []
                                  if str(c.get("channel_id") or "").startswith("UC")]


def _refresh_one(cid: str, featured: bool, now: int) -> None:
    cache = _ch._load_cache(cid)
    if _ch.sources.collection(cid, cache, now):
        _ch._save_cache(cid, cache)
        return
    _ch._fetch_section(cid, "videos", cache, now)
    _ch._apply_rss(cache, _f._rss(cid))
    cache["feed_at"] = cache["refreshed_at"] = now
    _ch._save_cache(cid, cache)                           # the uploads land even if the featured read fails below
    if featured and now - int(cache.get("featured_at") or 0) > _FEATURED_S:
        cache["featured"], cache["featured_at"] = _f.featured(cid), now
        _ch._save_cache(cid, cache)


def _stale(db: dict, now: int, fresh: int) -> list:
    """(channel id, read its featured tab?) for every channel whose cache is older than `fresh`, stalest first."""
    subs = _subs(db)
    caches = {s["id"]: _ch._load_cache(s["id"]) for s in subs}
    want = [(s["id"], True) for s in subs] + [(r["id"], False) for r in _related(db, subs, caches)]
    age = {cid: now - int((caches.get(cid) or _ch._load_cache(cid)).get("feed_at") or 0) for cid, _ in want}
    return sorted([w for w in want if age[w[0]] > fresh], key=lambda w: -age[w[0]])


def _unresolved(db: dict, now: int) -> list:
    """Followed rows still without a channel id, due another try (a failed search is retried on the feed's clock)."""
    return [c for c in db.get("channels") or [] if not c.get("id") and now - int(c.get("resolved_at") or 0) > _FRESH_S]


def refresh(db: dict, force: bool = False) -> dict:
    """ONE bounded step: the stalest channels (his first, then the related ones) refreshed in parallel inside
    `_STEP_S`, then the feeds rebuilt. `pending` says how many are still stale — the card asks again while > 0
    (counted AFTER the step: reading his channels' «Channels» tabs is what reveals the related ones)."""
    now = int(time.time())
    _sync_account(db, now, force=force)
    for c in _unresolved(db, now)[:2]:
        _ch._resolve(c)
    todo = _stale(db, now, 0 if force else _FRESH_S)[:_PER_STEP]
    done = 0
    if todo:
        pool = ThreadPoolExecutor(max_workers=len(todo))
        futs = [pool.submit(_refresh_one, cid, feat, now) for cid, feat in todo]
        ok, _ = wait(futs, timeout=_STEP_S)
        done = sum(1 for f in ok if f.exception() is None)
        pool.shutdown(wait=False)                         # a slow page finishes in the background; its cache lands
    rebuild(db)
    db["feed_at"] = now
    store.save(WID, db)
    # A forced step re-reads everything once; what is left after it is only what is stale by the ordinary clock.
    left = [w for w in _stale(db, int(time.time()), _FRESH_S) if w not in todo] + _unresolved(db, int(time.time()))
    return {"ok": True, "refreshed": done, "pending": len(left), "channels": len(_subs(db)),
            "videos": len(db.get("feed") or [])}


# ── the feeds ──────────────────────────────────────────────────────────────────────────────────────────────

def _rows(chan: dict, cache: dict, now: int, keep: int = 0) -> list:
    """The channel's uploads inside the window, newest first; `keep` of them even when older (a quiet channel he
    follows is still in his feed, at the foot)."""
    out = []
    for r in sorted(_items(cache), key=lambda r: -int(r.get("ts") or 0)):
        ts = int(r.get("ts") or 0)
        if not r.get("id") or r.get("live") or not ts or (now - ts > _WINDOW_S and len(out) >= keep):
            continue
        if _ch.sources.is_stream(r):
            out.append(dict(r, channel_id=chan["id"], channel=chan["name"]))
            continue
        out.append({"videoId": r["id"], "title": r.get("title") or "", "channel": chan["name"] or
                    (cache.get("meta") or {}).get("title") or "", "channel_id": chan["id"], "ts": ts,
                    "duration": r.get("duration") or "", "views": int(r.get("views") or 0)})
    return out


def _chan_card(c: dict, cache: dict, last: int) -> dict:
    m = cache.get("meta") or {}
    return {"id": c["id"], "name": c.get("name") or m.get("title") or "", "avatar": c.get("avatar") or m.get("avatar") or "",
            "subscribers": int(c.get("subscribers") or m.get("subscribers") or 0), "last": last,
            **({"by": c["by"]} if c.get("by") else {})}


def rebuild(db: dict) -> None:
    now = int(time.time())
    subs = _subs(db)
    caches = {s["id"]: _ch._load_cache(s["id"]) for s in subs}
    feed, cards = [], []
    for s in subs:
        rows = _rows(s, caches[s["id"]], now, _KEEP)
        feed += rows
        cards.append(_chan_card(s, caches[s["id"]], max((r["ts"] for r in rows), default=0)))
    seen = set()
    feed = [r for r in sorted(feed, key=lambda r: -r["ts"]) if not (r["videoId"] in seen or seen.add(r["videoId"]))]
    db["feed"] = feed[:_FEED_MAX]
    db["feed_channels"] = sorted(cards, key=lambda c: -c["last"])
    rel, rfeed, rcards = _related(db, subs, caches), [], []
    for r in rel:
        cache = _ch._load_cache(r["id"])
        rows = _rows(r, cache, now)
        rfeed += rows
        rcards.append(_chan_card(r, cache, max((x["ts"] for x in rows), default=0)))
    ordered = sorted(rfeed, key=lambda r: -r["ts"])
    db["related_feed"] = [r for r in ordered if not (r["videoId"] in seen or seen.add(r["videoId"]))][:_RELATED_MAX]
    db["related_channels"] = rcards


# ── watched state ──────────────────────────────────────────────────────────────────────────────────────────

def _vid(p: dict, db: dict) -> str:
    v = str(p.get("videoId") or p.get("id") or db.get("videoId") or "").strip()
    return v if 0 < len(v) <= 20 and all(c.isascii() and (c.isalnum() or c in "-_") for c in v) else ""   # an id, never a phrase


def progress(db: dict, p: dict) -> dict:
    """The player says where it is. Never unwatches: a watched video replayed stays watched."""
    vid = _vid(p, db)
    try:
        pos, dur = max(0.0, float(p.get("pos") or 0)), max(0.0, float(p.get("dur") or 0))
    except (TypeError, ValueError):
        return {"ok": False, "error": "bad_position"}
    if not vid or not dur:
        return {"ok": False, "error": "no_video"}
    w = db.setdefault("watch", {})
    row = w.get(vid) or {}
    row.update({"p": int(pos), "d": int(dur), "at": int(time.time())})
    if pos / dur >= _WATCHED and not row.get("w"):
        row["w"] = int(time.time())
    w[vid] = row
    _trim(w)
    return {"ok": True, "watched": bool(row.get("w"))}


def mark(db: dict, p: dict, watched: bool) -> dict:
    vid = _vid(p, db)
    if not vid:
        return {"ok": False, "error": "no_video"}
    w = db.setdefault("watch", {})
    row = w.get(vid) or {}
    row.update({"w": int(time.time()) if watched else 0, "at": int(time.time())})
    if not watched:
        row["p"] = 0
    w[vid] = row
    _trim(w)
    return {"ok": True, "videoId": vid, "watched": watched}


def _trim(w: dict) -> None:
    if len(w) > _WATCH_MAX:
        for k in sorted(w, key=lambda k: int(w[k].get("at") or 0))[:len(w) - _WATCH_MAX]:
            del w[k]


def watch_for(db: dict, out: dict) -> dict:
    """The watched state of the rows the card is SERVED, not the whole table (it rides every push)."""
    w = db.get("watch") or {}
    ids = {out.get("videoId")}
    for k in ("feed", "related_feed", "history", "list", "search_results", "suggested"):
        ids.update(r.get("videoId") for r in out.get(k) or [] if isinstance(r, dict))
    ids.update(r.get("videoId") for r in (out.get("list_open") or {}).get("items") or [])
    ids.update(r.get("id") for r in (out.get("channel_page") or {}).get("items") or [])
    return {k: w[k] for k in ids if k and k in w}


# ── the actions ────────────────────────────────────────────────────────────────────────────────────────────

def apply(action: str, p: dict, db: dict) -> "dict | None":
    if action == "refresh_feed":
        return refresh(db, force=bool(p.get("force")))
    if action in ("player_progress", "mark_watched"):    # the player's clock, or his tap on «Mark as watched»
        on = p.get("on") is not False and str(p.get("on")).lower() != "false"
        r = progress(db, p) if action == "player_progress" else mark(db, p, on)
        if r.get("ok"):
            store.save(WID, db)
        return r
    if action == "filter_feed":                          # the channel Inicio is kept to; "" = all of them
        db["feed_channel"] = next((s["id"] for s in _subs(db) if s["id"] == str(p.get("channel_id") or "").strip()), "")
        store.save(WID, db)
        return {"ok": True, "feed_channel": db["feed_channel"]}
    if action == "dismiss_related":
        cid = str(p.get("id") or p.get("channel_id") or "").strip()
        if not cid:
            return {"ok": False, "error": "no_channel"}
        gone = db.setdefault("related_dismissed", [])
        if cid not in gone:
            gone.append(cid)
        rebuild(db)
        store.save(WID, db)
        return {"ok": True, "dismissed": cid}
    return None
