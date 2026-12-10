"""search/media.py — the MEDIA door of the search service: what can be PLAYED that his words name (V2-860 T2.1).

    from search import find_media
    got = find_media("pon Sueñacuentos", catalogue=connectors.music.catalog.search, condition={})
    got["candidates"]   # [{kind: show|playlist|album|track|video, name, owner, source, uri, video_id, fit}, …]

A separate door, NOT a seventh route of `find()`: the question every turn asks (`route.question`) does not change.
Measured on a phone (2026-11-07): «pon Sueña cuentos» took the first SONG the catalogue returned («Sueña», another
artist) while the podcast «Sueñacuentos» was in the same answer. The class: nothing compared his words with the
NAMES of every kind the catalogue knows. Here they are compared — a string comparison against the catalogue's own
answer, never a table of our words — and the whole (podcast, list, album) his words NAME is told apart from a song.

Sources, in order: music → the caller's catalogue (the connected account, else iTunes — the connector owns that
chain and passes it in; this package never imports a connector), then `search.video.find_videos` when the catalogue
has nothing; video → `find_videos`. The web is not a source: it may fix a misheard NAME, and the door is asked again.
Never raises. One observability row per call through the service's hook.
"""
from __future__ import annotations

import calendar
import json
import time
import unicodedata

from loguru import logger

from . import hooks as _hooks

#: How well his words must fit a podcast/list/album NAME for «play X» to play THAT instead of a song, and by how
#: much it must beat the best song. Below either, the song road stays as it was.
CONTEXT_FIT = 0.5
CONTEXT_MARGIN = 0.15
#: The kinds a catalogue answer carries, where each lives in it, which field is its owner, and the word a request and
#: a reply use for it (`play_music.kind`, the card's numbered list — V2-861); a whole is all but a song.
_KINDS = (("show", "shows", "owner", "podcast"), ("playlist", "playlists", "owner", "list"),
          ("album", "albums", "artist", "album"), ("track", "tracks", "artist", "song"))
_WHOLES = frozenset(kind for kind, _key, _owner, _word in _KINDS if kind != "track")
#: The kind a request NAMES («a list», «the podcast») → the candidate kind it means, and back.
ASKED_KINDS = {word: kind for kind, _key, _owner, word in _KINDS}
SPOKEN_KIND = {kind: word for kind, _key, _owner, word in _KINDS}
#: How many results of each kind are compared (the catalogue answers in relevance order).
_PER_KIND = 8
_PRIVATE = ("item",)


def _norm(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in s.lower()).split())


def name_fit(query: str, name: str) -> float:
    """0..1 — how well a catalogue NAME matches his words: 1.0 for the same words (spaces aside: «Sueña cuentos» is
    «Sueñacuentos»), otherwise the F1 of the words they share, two of his words written together counting as one of
    the name's. Extra words of his lower it a little and never to zero."""
    q, n = _norm(query), _norm(name)
    if not q or not n:
        return 0.0
    if q.replace(" ", "") == n.replace(" ", ""):
        return 1.0
    qw, nw = q.split(), set(n.split())
    used_q, hit_n = set(), set()
    for i, w in enumerate(qw):
        if w in nw:
            used_q.add(i)
            hit_n.add(w)
        elif i + 1 < len(qw) and w + qw[i + 1] in nw:
            used_q.update((i, i + 1))
            hit_n.add(w + qw[i + 1])
    if not hit_n:
        return 0.0
    precision, recall = len(used_q) / len(qw), len(hit_n) / len(nw)
    return round(2 * precision * recall / (precision + recall), 3)


def _fit(query: str, name: str, owner: str) -> float:
    """A work of the creator he named fits on its owner ALONE, any kind: «Madonna»'s songs lost to a podcast «Madonna» (2026-11-14)."""
    fit = name_fit(query, name)
    if owner:
        fit = max(fit, name_fit(query, f"{name} {owner}"), name_fit(query, f"{owner} {name}"), name_fit(query, owner))
    return round(fit, 3)


def _candidate(kind: str, item: dict, query: str, owner_key: str) -> dict:
    name = str((item.get("title") if kind in ("track", "video", "episode") else item.get("name")) or "")
    owner = str(item.get(owner_key) or "")
    ms = item.get("duration_ms")
    # the fields a condition is written over (INI-090 S5: «the 2020 album», «under ten minutes»), as the catalogue gave
    # them: a year, the album a song is on, its length in seconds — empty when the catalogue did not say
    return {"kind": kind, "name": name, "owner": owner, "source": str(item.get("source") or ""),
            "uri": str(item.get("uri") or ""), "video_id": str(item.get("videoId") or item.get("video_id") or ""),
            "album": str(item.get("album") or ""), "year": str(item.get("year") or item.get("published_on") or "")[:4],
            "published_on": str(item.get("published_on") or item.get("year") or "")[:10],
            "published_at": item.get("published_at") if isinstance(item.get("published_at"), (int, float)) else None,
            "duration_s": int(ms) // 1000 if isinstance(ms, (int, float)) and ms else item.get("duration_s"),
            "url": str(item.get("url") or ""), "fit": _fit(query, name, owner), "item": item}


def rank(query: str, answer: dict) -> list[dict]:
    """Every podcast, list, album and song of a catalogue answer as a candidate, best fit first. A song keeps a tie
    (an album named like its single plays the single, as it always did); otherwise the catalogue's order stays."""
    out = []
    for kind, key, owner_key, _word in _KINDS:
        for it in ((answer or {}).get(key) or [])[:_PER_KIND]:
            if isinstance(it, dict):
                out.append(_candidate(kind, it, query, owner_key))
    return sorted(out, key=lambda c: (-c["fit"], c["kind"] != "track"))


def named_whole(query: str, candidates: list[dict], kind: str = "") -> "dict | None":
    """The podcast, list or album his words NAME — it fits them at least `CONTEXT_FIT`, beats the best song by
    `CONTEXT_MARGIN`, and carries a uri to open it by. None otherwise: the song road stays as it was.

    `kind` is the kind HE named (`ASKED_KINDS`, V2-861: «put some LIST… Sueñacuentos» played the podcast of the
    same name over four lists): the best fit of that kind wins with no margin over the songs, and «a song» keeps the
    song road. A named kind with nothing of it that fits falls back to the rule above."""
    cands = [c for c in (candidates or []) if isinstance(c, dict)]
    want = ASKED_KINDS.get(str(kind or "").strip().lower(), "")
    if want == "track":
        return None
    if want:
        mine = [c for c in cands if c.get("kind") == want and c.get("uri") and c.get("fit", 0.0) >= CONTEXT_FIT]
        if mine:
            return max(mine, key=lambda c: c.get("fit", 0.0))
    song = max((c.get("fit", 0.0) for c in cands if c.get("kind") == "track"), default=0.0)
    wholes = [c for c in cands if c.get("kind") in _WHOLES and c.get("uri")]
    best = max(wholes, key=lambda c: c.get("fit", 0.0), default=None)
    if best is None or best["fit"] < CONTEXT_FIT or best["fit"] < song + CONTEXT_MARGIN:
        return None
    return best


def _videos(query: str, k: int, after: float | None = None, before: float | None = None, latest: bool = False,
            accept_language: str = "", source=None) -> list[dict]:
    """Video candidates, best name fit first; each keeps `order`, its place in the SOURCE's ranking (a list that shows
    the index's order reads it). `source(query, k, after=, before=, latest=)` is a caller's own fetcher over the one
    video door (a card's, with its filters); without one the door is asked directly."""
    if source is None:
        from .video import find_videos
        kw = {"accept_language": accept_language} if accept_language else {}
        hits = find_videos(query, k, after=after, before=before, latest=latest, **kw) or []
    else:
        hits = source(query, k, after=after, before=before, latest=latest) or []
    cands = [{**_candidate("video", {**h, "source": "youtube"}, query, "channel"), "order": i}
             for i, h in enumerate(h for h in hits if isinstance(h, dict))]
    return sorted(cands, key=lambda c: -c["fit"])


#: The longest the door waits for the condition once the rows are in (the reader's own call times out at 4 s).
_READ_WAIT = 5
#: How many rows the door reads before a condition filters them (it hands back `k` of what fits).
_READ_K = 12
#: How many rows outside the condition it names when none fits — what the reply can offer instead, newest first.
_OUTSIDE = 3


def _gather(q: str, kind: str, k: int, catalogue, video: bool, episodes, latest: bool = False,
            lang: str = "", source=None) -> tuple[list[dict], str]:
    """The candidates the sources answer for `q`, unfiltered, and the source that answered."""
    if kind == "podcast" and episodes is not None:
        eps = [_candidate("episode", it, q, "owner") for it in (episodes(q) or []) if isinstance(it, dict)]
        if eps:
            return sorted(eps, key=lambda c: -c["fit"]), "itunes"
    if kind != "video" and catalogue is not None:
        answer = catalogue(q) or {}
        cands = rank(q, answer)
        if cands:
            return cands[:max(k, 1) * 4], str(answer.get("source") or "")
    if video or kind == "video":
        vids = _videos(q, max(k, _READ_K), latest=latest, accept_language=lang, source=source)
        if vids:
            return vids, "youtube"
    return [], ""


def _windowed(source: str) -> bool:
    """Can the source that answered be asked again inside a window? Declared by the provider (`windows`); nothing
    answered at all → the video door is asked, as a request with no rows would be."""
    from .providers import PROVIDERS
    return not source or bool(getattr(PROVIDERS.get(source), "windows", False))


def _reading(fut) -> dict:
    """The parallel reading, or no condition when it did not come back in time — a slow reader never costs the rows."""
    try:
        return fut.result(timeout=_READ_WAIT) or {}
    except Exception as e:  # noqa: BLE001
        logger.info(f"search.media: the condition reading did not come back ({type(e).__name__}); no condition")
        return {}


def _newest_first(cands: list[dict]) -> list[dict]:
    """Each row once (by its id: the second ask inside the window can answer rows the first already had), the ones
    published last first."""
    seen, once = set(), []
    for c in cands:
        key = c.get("video_id") or c.get("uri") or c.get("url") or (c.get("name"), c.get("owner"))
        if key not in seen:
            seen.add(key)
            once.append(c)
    return sorted(once, key=lambda c: -((_published(c) or (0.0, 0.0))[0]))


def find_media(query: str, kind: str = "music", k: int = 6, *, catalogue=None, video: bool = True,
               condition: dict | None = None, episodes=None, latest: bool = False, accept_language: str = "",
               videos=None) -> dict:
    """{query, kind, source, candidates, condition} — what can be played that his words name, and only what meets
    the condition his request states (INI-090 S5). `catalogue(query) -> answer` is the music catalogue the caller owns
    (the connector's `catalog.search`); `episodes(query) -> [episode]` its podcast-episode index (`kind="podcast"`);
    without one, music falls to video (`video=False`: a caller that only asks which whole his words name pays no video
    lookup). Empty candidates is the honest «not found». Never raises.

    The condition: `condition=None` reads it (`read_condition`, his words this turn and the query) WHILE the sources
    are asked, so a request that states none waits no longer; a dict is the caller's own reading (`{}`: none). Rows
    outside it are dropped by code (`fits`). When none of what came back fits and a source can ask by upload time,
    it is asked once more inside the window. None fits at all → `nothing_matched`, and `outside` names up to three
    rows that came back, newest first, so the reply says what there is instead of playing it."""
    q = " ".join(str(query or "").split())
    out = {"query": q, "kind": kind, "source": "", "candidates": [], "condition": {}}
    if not q:
        return out
    t0 = time.monotonic()
    reading = None
    if condition is None:                                # read in parallel; his words are read HERE, in his context
        from concurrent.futures import ThreadPoolExecutor
        said = _hooks.turn_sentence()
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="media-condition")
        reading = pool.submit(read_condition, q, said)
        pool.shutdown(wait=False)
    cands, kept, n_in = [], [], 0
    try:
        cands, out["source"] = _gather(q, kind, k, catalogue, video, episodes, latest, accept_language, videos)
        n_in = len(cands)
        cond = _reading(reading) if reading is not None else condition_of(condition or {})
        out["condition"] = cond
        kept = [c for c in cands if fits(c, cond)] if cond else cands
        win = window(cond) if cond else None
        if cond and not kept and win and (video or kind == "video") and _windowed(out["source"]):
            again = _videos(cond.get("topic") or q, max(k, _READ_K), after=win[0], before=win[1],
                            accept_language=accept_language, source=videos)
            n_in += len(again)
            kept = [c for c in again if fits(c, cond)]
            if again:
                cands, out["source"] = cands + again, "youtube"
    except Exception as e:  # noqa: BLE001 — a door that fails answers «not found», it never takes the caller down
        logger.debug(f"search.media: {q!r} failed: {e!r}")
        out["failure"] = f"{type(e).__name__}: {str(e)[:160]}"
    cond = out["condition"]
    out["candidates"] = kept[:max(k, 1) * 4] if kind != "video" or not cond else kept[:k]
    if not cond and out["source"] == "youtube":
        out["candidates"] = out["candidates"][:k]
    if cond and not out["candidates"]:
        out["nothing_matched"] = True
        out["outside"] = [public(c) for c in _newest_first(cands)[:_OUTSIDE]]
    _hand(out.get("outside") or [], refused_in=_hooks.turn_key() or "-")
    _hand(out["candidates"])
    whole = named_whole(q, out["candidates"])
    _hooks.note("search", "🎵 media search", role="system", text=q[:160],
                extra={"route": "media", "kind": kind, "source": out["source"], "n": len(out["candidates"]),
                       "n_in": n_in, "condition": {k_: v for k_, v in cond.items() if k_ != "topic"},
                       "named": (whole or {}).get("kind", ""), "ms": int((time.monotonic() - t0) * 1000),
                       **({"nothing_matched": True} if out.get("nothing_matched") else {}),
                       **({"failure": out["failure"]} if out.get("failure") else {})})
    return out


# ── THE CONDITION a media request states (INI-090 S5) ─────────────────────────────────────────────────────────────
# «today's market close», «yesterday's match», «last week», «the last 10 days», «last year», «under five minutes»: the
# time and the length a request asks of what is played. One short structured call READS it (the host's fast model,
# `hooks.model`) — never a table of our words — in a RELATIVE shape, and code turns that shape into instants: a model
# asked for dates did date arithmetic wrong (measured 7/10), asked for the shape it read 12/12, ES and EN. Code then
# applies it to rows that carry their fields (`published_on`, `duration_s`); a row without the field a condition
# needs does not fit it — never a guess. The process clock is his zone (`config.settings`), so «today» is his day.

#: The units a `when` counts in → a rolling unit's length in seconds (None: a month or a year rolls by the calendar).
UNITS = {"hour": 3600, "day": 86400, "week": 7 * 86400, "month": None, "year": None}
#: «about half an hour»: a length he stated once (min == max) is a band this wide either side.
ABOUT_BAND = 0.2
#: The furthest back a `when` may count (a reading beyond it is not a condition anyone states).
_MAX_BACK = 1000

CONDITION_SYSTEM = (
    "Read a request to find or play media (a video, music, a podcast, a film). Return JSON only, no prose, no dates "
    'computed: {"topic": the thing to search, without the words of time or length; '
    '"when": null, or {"unit": "hour|day|week|month|year", "back": N, "span": "calendar|rolling"} where calendar '
    "back=0 is the current one (today, this week, this year), calendar back=1 the previous one (yesterday, last week, "
    "last year), and rolling back=N the last N units up to now (the last 10 days, the past 3 hours); "
    '"min_s": int or null, "max_s": int or null — a length in seconds, only when one is stated (about half an hour: '
    'both 1800)}. Fill when, min_s and max_s ONLY when the request states them; a request that states neither has all '
    "three null.")


def _int(v):
    """A whole number ≥ 0 as the reading wrote it (an int, or digits), else None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, str) and v.strip().isdigit():
        v = int(v.strip())
    return v if isinstance(v, int) and v >= 0 else None


def condition_of(raw) -> dict:
    """A reading (a dict, or the model's JSON text) as a condition `{when, min_s, max_s}` — anything malformed in it
    is dropped, never repaired: `{}` is «no condition». `topic` is kept when the reading gave one."""
    if isinstance(raw, str):
        txt = raw.strip()
        i, j = txt.find("{"), txt.rfind("}")
        try:
            raw = json.loads(txt[i:j + 1]) if i >= 0 < j else {}
        except ValueError as e:
            logger.debug(f"search.media: an unreadable condition reading is no condition ({e})")
            raw = {}
    raw = raw if isinstance(raw, dict) else {}
    out: dict = {}
    w = raw.get("when")
    if isinstance(w, dict):
        unit, back, span = str(w.get("unit") or "").lower(), _int(w.get("back")), str(w.get("span") or "").lower()
        if unit in UNITS and back is not None and back <= _MAX_BACK and span in ("calendar", "rolling") \
                and not (span == "rolling" and back == 0):
            out["when"] = {"unit": unit, "back": back, "span": span}
    lo, hi = _int(raw.get("min_s")), _int(raw.get("max_s"))
    if lo is not None and hi is not None and lo > hi:
        lo, hi = hi, lo
    if lo:
        out["min_s"] = lo
    if hi:
        out["max_s"] = hi
    topic = " ".join(str(raw.get("topic") or "").split())
    if out and topic:
        out["topic"] = topic[:200]
    return out


def read_condition(query: str = "", sentence: str | None = None) -> dict:
    """The condition HIS request states, read once: his words this turn (`hooks.turn_sentence`, when `sentence` is not
    given) and the query the act carries — a query the model wrote can drop «today» (measured on a ride). `{}` when
    nothing is stated, the reader is absent (the service alone) or it fails: no condition is ever guessed."""
    said = " ".join(str(sentence if sentence is not None else _hooks.turn_sentence()).split())
    q = " ".join(str(query or "").split())
    if not (said or q):
        return {}
    user = f"{said}\n(search: {q})" if said and q else (said or q)      # both, whenever both exist
    t0 = time.monotonic()
    got = condition_of(_hooks.ask_model(CONDITION_SYSTEM, user[:800]) or "")
    _hooks.note("search", "🎵 media condition", role="system", text=user[:160],
                extra={"route": "media", "condition": {k: v for k, v in got.items() if k != "topic"},
                       "ms": int((time.monotonic() - t0) * 1000)})
    return got


def _month_start(y: int, m: int, back: int) -> tuple[int, int]:
    k = y * 12 + (m - 1) - back
    return k // 12, k % 12 + 1


def window(cond: dict, now: float | None = None) -> "tuple[float, float] | None":
    """The `when` of a condition as `[from, to)` instants on the process clock (his zone): calendar units are whole
    hours, days, ISO weeks (Monday first), months and years; rolling ones run back from now. None without a `when`."""
    import datetime as _dt
    w = (cond or {}).get("when")
    if not isinstance(w, dict) or w.get("unit") not in UNITS:
        return None
    now = time.time() if now is None else now
    at = _dt.datetime.fromtimestamp(now)
    unit, back = w["unit"], int(w.get("back") or 0)
    if w.get("span") == "rolling":
        # back from now on HIS calendar: a day is a calendar day (a daylight-saving change makes it 23 or 25 hours),
        # a month keeps the day of the month, clamped to the target month's length (31 Jul − 1 month = 30 Jun)
        if unit == "hour":
            return now - back * UNITS["hour"], now
        if unit in ("day", "week"):
            return (at - _dt.timedelta(days=back * (7 if unit == "week" else 1))).timestamp(), now
        y, m = _month_start(at.year, at.month, back * (12 if unit == "year" else 1))
        day = min(at.day, calendar.monthrange(y, m)[1])
        return at.replace(year=y, month=m, day=day).timestamp(), now
    if unit == "hour":
        start = at.replace(minute=0, second=0, microsecond=0) - _dt.timedelta(hours=back)
        return start.timestamp(), (start + _dt.timedelta(hours=1)).timestamp()
    day0 = at.replace(hour=0, minute=0, second=0, microsecond=0)
    if unit == "day":
        start = day0 - _dt.timedelta(days=back)
        return start.timestamp(), (start + _dt.timedelta(days=1)).timestamp()
    if unit == "week":
        start = day0 - _dt.timedelta(days=at.weekday() + 7 * back)
        return start.timestamp(), (start + _dt.timedelta(days=7)).timestamp()
    if unit == "month":
        y, m = _month_start(at.year, at.month, back)
        ny, nm = _month_start(y, m, -1)
        return day0.replace(year=y, month=m, day=1).timestamp(), day0.replace(year=ny, month=nm, day=1).timestamp()
    y = at.year - back
    return day0.replace(year=y, month=1, day=1).timestamp(), day0.replace(year=y + 1, month=1, day=1).timestamp()


def _published(row: dict) -> "tuple[float, float] | None":
    """When a row was published, as the span its data can say: an instant (`published_at`: start == end), a day
    (`published_on` «2026-12-09»: that whole day) or a year (a catalogue that knows only «2020»: that whole year)."""
    import datetime as _dt
    at = row.get("published_at")
    if isinstance(at, (int, float)) and at > 0:
        return float(at), float(at)
    day = str(row.get("published_on") or "")[:10]
    try:
        if len(day) == 4 and day.isdigit():
            y = int(day)
            return _dt.datetime(y, 1, 1).timestamp(), _dt.datetime(y + 1, 1, 1).timestamp()
        start = _dt.datetime.fromisoformat(day)
        return start.timestamp(), (start + _dt.timedelta(days=1)).timestamp()
    except ValueError:
        logger.debug(f"search.media: a row's date {day!r} is unreadable; it meets no date condition")
        return None


def fits(row: dict, cond: dict, now: float | None = None) -> bool:
    """Does a row meet the condition? Its publication inside the window — an instant inside it, a day or a year known
    only as such when it overlaps it — and its length inside the band. A row without the field a condition asks of it
    does not fit: the field unknown is never read as met. No condition: every row fits."""
    cond = cond or {}
    win = window(cond, now)
    if win is not None:
        got = _published(row or {})
        if got is None:
            return False
        (start, end), (lo, hi) = got, win
        if not (lo <= start < hi if start == end else start < hi and end > lo):
            return False
    lo_s, hi_s = cond.get("min_s"), cond.get("max_s")
    if lo_s or hi_s:
        d = (row or {}).get("duration_s")
        if not isinstance(d, (int, float)) or d <= 0:
            return False
        if lo_s and hi_s and lo_s == hi_s:
            lo_s, hi_s = lo_s * (1 - ABOUT_BAND), hi_s * (1 + ABOUT_BAND)
        if (lo_s and d < lo_s) or (hi_s and d > hi_s):
            return False
    return True


#: The video ids a media door handed back lately, newest last, each with the turn that REFUSED it: "" for a row the
#: door handed back as meeting the request; a turn's key for a row it named outside the condition — playable only in a
#: later turn (his answer to «there is none from today, there is this»), never in the turn that refused it.
_HANDED: dict[str, str] = {}
_HANDED_MAX = 600


def _hand(rows: list[dict], refused_in: str = "") -> None:
    for r in rows or []:
        vid = str((r or {}).get("video_id") or "")
        if vid:
            _HANDED.pop(vid, None)
            _HANDED[vid] = refused_in
    while len(_HANDED) > _HANDED_MAX:
        _HANDED.pop(next(iter(_HANDED)))


def from_the_door(video_id: str, held=()) -> bool:
    """May an act play this video id? Inside a turn, only when HE handed it over (the id is in his words this turn), a
    media door handed it back (one it named outside the condition: not in the turn that refused it), or the card holds
    its row (`held`: the video ids of the card's own rows). An id the agent found by another road (a web search, a page
    it read) is not a second way to play: it asks the door by name. Outside a turn — his hand on the card — every id
    is his. Identity, never words: the id itself is compared."""
    vid = str(video_id or "").strip()
    said = _hooks.turn_sentence()
    if not vid or not said:
        return True
    if vid in said or vid in set(held or ()):
        return True
    if vid not in _HANDED:
        return False
    refused_in = _HANDED[vid]
    return not refused_in or refused_in != _hooks.turn_key()


def as_where(cond: dict, now: float | None = None) -> dict:
    """The condition in the rows grammar (`widgets/rows.py`) a receipt and a pick read: the window as ISO days, the
    band as seconds. A window that starts and ends inside one day still bounds by day: rows carry `published_on`."""
    import datetime as _dt
    where: dict = {}
    win = window(cond or {}, now)
    if win:
        day = lambda t: _dt.datetime.fromtimestamp(t).date().isoformat()  # noqa: E731
        where["published_on>="] = day(win[0])
        where["published_on<="] = day(win[1] - 1)
    lo, hi = (cond or {}).get("min_s"), (cond or {}).get("max_s")
    if lo and hi and lo == hi:
        lo, hi = int(lo * (1 - ABOUT_BAND)), int(hi * (1 + ABOUT_BAND))
    if lo:
        where["duration_s>="] = int(lo)
    if hi:
        where["duration_s<="] = int(hi)
    return where


def receipt(got: dict, now: float | None = None) -> dict:
    """What an act that went through the door carries for whoever reads its receipt: the condition, its window as
    local times and the rows-grammar `where` — empty when the request stated none."""
    import datetime as _dt
    cond = (got or {}).get("condition") or {}
    if not cond:
        return {}
    out = {"condition": {k: v for k, v in cond.items() if k != "topic"}, "where": as_where(cond, now)}
    win = window(cond, now)
    if win:
        out["window"] = [_dt.datetime.fromtimestamp(t).isoformat(timespec="minutes") for t in win]
    return out


def public(candidate: dict) -> dict:
    """A candidate without its private reference to the raw catalogue row — what a card or a worker is handed."""
    return {k: v for k, v in (candidate or {}).items() if k not in _PRIVATE}
