"""search/video.py — a video (or a track to play) on YouTube, found THROUGH the search service (V2-833 F1).

The class: YouTube lookups had left the service. The video card (`widgets/youtube/data`) and the music player's
in-page resolver (`connectors/music/youtube_resolve`) each scraped the results page with their own copy — other
headers, another parser — with no health probe, no second source and no outcome. On a hosted engine the music copy
came back empty ten times in a row while the card's copy had worked on the same Machine two days earlier, and
nothing said why (`stack.md`: «a search never leaves the service»).

One door, `find_videos(query, n)`, over the providers declared in `providers/__init__.py`, in order:
  · `youtube_api`     — the YouTube Data API v3 (`search.list`, then `videos.list` for the lengths), when a key is
                        set (`YOUTUBE_API_KEY`): exact publication instants, and a window asked AT the source
                        (`publishedAfter`/`publishedBefore`, INI-090 S5). Free within its daily quota (100 units a
                        search, 1 a lengths call).
  · `youtube`         — the results page over HTTP: free, fast; the one parser (each hit must carry a title).
  · `youtube_browser` — the same page in the service's warm Chromium (a real browser's fingerprint), when the first
                        answered nothing or could not be reached.
Each call reports its outcome (`connectors/outcome`): found · empty · unreachable, with size and hits. A caller gets
`[{videoId, title, channel, published, duration, published_on, duration_s}]` — or [] once every provider has had its say.

A row carries its date and its length in a form a condition can compare (INI-090 S5): `published_at` is the instant
when the source gives one (the Data API), `published_on` is an ISO day,
read from the provider's relative stamp («4 days ago», «hace 4 días») in the language the request asked the page in
(its units are the language pack's `search.age_units`, never ours); `duration_s` is the length in seconds. A stamp
that cannot be read leaves the field empty — a condition on it then matches nothing, never a guess.
"""
from __future__ import annotations

import re
import urllib.parse
import urllib.request

from connectors import outcome as _outcome

_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36")
_ID_RE = re.compile(r'"videoId":"([0-9A-Za-z_-]{11})"')


#: The results page's upload-date filters, the window each one keeps back from now (`sp=`: its own encoded values).
_UPLOAD_BUCKETS = ((3600, "EgIIAQ%253D%253D"), (86400, "EgIIAg%253D%253D"), (7 * 86400, "EgIIAw%253D%253D"),
                   (31 * 86400, "EgIIBA%253D%253D"), (366 * 86400, "EgIIBQ%253D%253D"))


def bucket_for(after: float | None, now: float | None = None) -> str:
    """The page's narrowest upload-date filter that still holds every video since `after` — "" when none does (a
    window older than a year): the page is then asked unfiltered and code filters (`search.media.fits`)."""
    if not after:
        return ""
    import time as _time
    back = (_time.time() if now is None else now) - float(after)
    return next((sp for span, sp in _UPLOAD_BUCKETS if back <= span), "")


def results_url(query: str, *, latest: bool = False, sp: str = "") -> str:
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
    if sp:
        return url + "&sp=" + sp                              # an upload-date filter (the page sorts by relevance)
    return url + "&sp=CAI%3D" if latest else url             # sort by upload date


def _unesc(s: str) -> str:
    """Decode \\uXXXX sequences YouTube embeds in its JSON, without touching already decoded UTF-8."""
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s or "")


# The length a results row shows on its picture («12:45», «1:02:03»): `lengthText` holds an accessibility label (nested
# braces) and the `simpleText` the picture wears; read inside the row's own block, like every other field.
_LENGTH_RE = re.compile(r'"lengthText":\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*?"simpleText":"(\d{1,2}(?::\d{2}){1,2})"')


def parse(html: str, n: int) -> list[dict]:
    """Top-`n` DISTINCT videos of a results page, in page order. A hit the parser cannot NAME is not a candidate
    (V2-469: Shorts blocks repeat `videoId` with no title — skipped, the walk goes on). Each block is bounded at the
    NEXT different id, so a title-less block never steals its neighbour's title."""
    out, seen = [], set()
    ms = list(_ID_RE.finditer(html or ""))
    for i, m in enumerate(ms):
        vid = m.group(1)
        if vid in seen:
            continue
        seen.add(vid)
        end = m.start() + 2500
        for m2 in ms[i + 1:]:
            if m2.group(1) != vid:
                end = min(end, m2.start())
                break
        blk = html[m.start(): end]
        t = re.search(r'"title":\{"runs":\[\{"text":"([^"]{2,140})"', blk)
        if not t:
            continue
        ch = re.search(r'"(?:ownerText|longBylineText)":\{"runs":\[\{"text":"([^"]{1,80})"', blk)
        pub = re.search(r'"publishedTimeText":\{"simpleText":"([^"]{2,40})"', blk)
        dur = _LENGTH_RE.search(blk)                     # optional: a live stream or a Short carries none
        out.append({"videoId": vid, "title": _unesc(t.group(1)), "channel": _unesc(ch.group(1)) if ch else "",
                    "published": _unesc(pub.group(1)) if pub else "", "duration": dur.group(1) if dur else ""})
        if len(out) >= n:
            break
    return out


def _page(query: str, n: int, latest: bool, accept_language: str, sp: str = "") -> list[dict]:
    req = urllib.request.Request(results_url(query, latest=latest, sp=sp),
                                 headers={"User-Agent": _UA, "Accept-Language": accept_language})
    raw = _outcome.call("youtube", "results", lambda: urllib.request.urlopen(req, timeout=6).read(),
                        empty=lambda b: not parse(b.decode("utf-8", "ignore"), 1),
                        measure=lambda b: {"bytes": len(b), "hits": b.count(b'"videoId"')})
    return parse(raw.decode("utf-8", "ignore"), n)


def _browser(query: str, n: int, latest: bool, sp: str = "") -> list[dict]:
    from . import browser
    html = _outcome.call("youtube_browser", "results", lambda: browser.page_html_sync(results_url(query, latest=latest, sp=sp)),
                         empty=lambda h: not parse(h, 1), measure=lambda h: {"bytes": len(h)})
    return parse(html, n)



# ── the Data API (INI-090 S5) ─────────────────────────────────────────────────────────────────────────────────────
#: The Data API base — egress's `youtube` family carries exactly this upstream.
_API = "https://www.googleapis.com/youtube/v3/"
_ISO_DUR_UNITS = {"H": 3600, "M": 60, "S": 1}


def iso_duration_s(text: str) -> int | None:
    """An ISO-8601 length as the API gives it («PT1H6M17S», «PT45S», «P0D» for a live stream) → seconds; None for none."""
    t = str(text or "").upper()
    if not t.startswith("P") or "T" not in t:
        return None
    total, num = 0, ""
    for ch in t.split("T", 1)[1]:
        if ch.isdigit():
            num += ch
        elif ch in _ISO_DUR_UNITS and num:
            total, num = total + int(num) * _ISO_DUR_UNITS[ch], ""
        else:
            return None
    return total or None


def _iso(ts: float) -> str:
    import datetime as _dt
    return _dt.datetime.fromtimestamp(float(ts), _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _api_get(path: str, params: dict) -> dict:
    """One Data API call, through egress like every keyed provider (`nucleo.energy.egress.route_url`): self-hosted it
    goes to Google with the key in the `X-Goog-Api-Key` header; mediated, to egress's `youtube` family with this
    process's own credential. A 503 (egress has no key for the family) reads as «not keyed»: the next provider."""
    import json as _json
    import urllib.error
    from nucleo.energy import egress as _egress
    from .providers import keys as _keys
    url, key = _egress.route_url(_API + path, _keys.key("youtube_api"))
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
                                 headers={"User-Agent": _UA, "X-Goog-Api-Key": key})
    try:
        raw = _outcome.call("youtube_api", path, lambda: urllib.request.urlopen(req, timeout=6).read(),
                            empty=lambda b: b'"items": []' in b or b'"items":[]' in b,
                            measure=lambda b: {"bytes": len(b)})
    except urllib.error.HTTPError as e:
        if e.code == 503:
            raise LookupError("youtube_api: egress holds no key for the family") from e
        raise
    return _json.loads(raw.decode("utf-8", "ignore") or "{}")


def api_rows(found: dict, lengths: dict) -> list[dict]:
    """A `search.list` answer and a `videos.list` answer → the door's rows, in the search's order. A row carries the
    exact `published_at` (epoch seconds), its local `published_on` and `duration_s` from the lengths call."""
    import datetime as _dt
    dur = {str(v.get("id") or ""): iso_duration_s((v.get("contentDetails") or {}).get("duration"))
           for v in (lengths or {}).get("items") or [] if isinstance(v, dict)}
    out = []
    for it in (found or {}).get("items") or []:
        vid = str(((it or {}).get("id") or {}).get("videoId") or "")
        sn = (it or {}).get("snippet") or {}
        if not vid or not sn.get("title"):
            continue
        at = None
        stamp = str(sn.get("publishedAt") or "")
        if stamp:
            at = _dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
        d = dur.get(vid)
        out.append({"videoId": vid, "title": _html_text(sn.get("title")), "channel": _html_text(sn.get("channelTitle")),
                    "published": stamp, "duration": "", "published_at": at,
                    "published_on": _dt.datetime.fromtimestamp(at).date().isoformat() if at else "",
                    "duration_s": d})
    return out


def _html_text(s) -> str:
    import html as _html
    return _html.unescape(str(s or ""))


def _api(query: str, n: int, latest: bool, lang: str, after: float | None, before: float | None,
         category: str = "") -> list[dict]:
    """The Data API's answer as rows, or [] when it is not keyed (the next provider is asked)."""
    from .providers import keys as _keys
    if not _keys.key("youtube_api"):
        raise LookupError("youtube_api: no key")
    params = {"part": "snippet", "type": "video", "q": query, "maxResults": max(1, min(int(n), 25)),
              "relevanceLanguage": lang or "en"}
    if latest or after:
        params["order"] = "date"
    if after:
        params["publishedAfter"] = _iso(after)
    if before:
        params["publishedBefore"] = _iso(before)
    if category:
        params["videoCategoryId"] = category
    found = _api_get("search", params)
    ids = [str((it.get("id") or {}).get("videoId") or "") for it in found.get("items") or [] if isinstance(it, dict)]
    lengths = _api_get("videos", {"part": "contentDetails", "id": ",".join(i for i in ids if i)}) if any(ids) else {}
    return api_rows(found, lengths)

#: Seconds in each unit of the packs' `search.age_units`, in their order: second, minute, hour, day, week, month, year.
_UNIT_S = (1, 60, 3600, 86400, 7 * 86400, 30 * 86400, 365 * 86400)


def published_on(stamp: str, lang: str, now: float | None = None) -> str:
    """The ISO day a provider's relative stamp names («hace 4 días», «Streamed 2 weeks ago»), or "". The stamp's
    number and the word after it; the word is looked up in the language pack the page was asked in."""
    import datetime as _dt
    import time as _time
    from i18n import langs as _langs
    groups = _langs.words("search.age_units", code=lang) or ()
    words = str(stamp or "").lower().replace(",", " ").split()
    for i, w in enumerate(words[:-1]):
        if not w.isdigit():
            continue
        unit = next((n for n, g in enumerate(groups[:len(_UNIT_S)]) if words[i + 1] in g), None)
        if unit is None:
            return ""
        at = (now if now is not None else _time.time()) - int(w) * _UNIT_S[unit]
        return _dt.datetime.fromtimestamp(at).date().isoformat()
    return ""


def duration_s(text: str) -> int | None:
    """«12:45» → 765, «1:02:03» → 3723; None when the row carries no length (a live stream, a Short)."""
    parts = str(text or "").split(":")
    if len(parts) < 2 or not all(p.isdigit() for p in parts):
        return None
    total = 0
    for p in parts:
        total = total * 60 + int(p)
    return total


def with_fields(hit: dict, lang: str, now: float | None = None) -> dict:
    """A hit with the fields a condition compares: `published_on` (ISO day) and `duration_s` (seconds)."""
    return {**hit, "published_on": published_on(hit.get("published", ""), lang, now),
            "duration_s": duration_s(hit.get("duration", ""))}


def find_videos(query: str, n: int = 5, *, latest: bool = False, accept_language: str = "en-US,en;q=0.9",
                outcome: dict | None = None, after: float | None = None, before: float | None = None,
                category: str = "") -> list[dict]:
    """The videos a phrase names, through every declared provider until one answers. Never raises. `outcome`, when
    given, is filled with `reason`: found · empty (a provider answered, nothing named) · unreachable (none answered).
    `after`/`before` (epoch seconds) ask a source that can filter by upload time to do so — the Data API exactly, the
    page by its narrowest bucket that holds the window; what comes back is still filtered by the caller's condition
    (`search.media.fits`). `category`: a Data API category id (music is «10»), ignored by the page."""
    q = " ".join(str(query or "").split())
    if not q or n <= 0:
        return []
    lang = str(accept_language or "en").split(",", 1)[0].split("-", 1)[0].strip().lower()
    sp = bucket_for(after)
    answered = False
    for name, source in (("youtube_api", lambda: _api(q, n, latest, lang, after, before, category)),
                         ("youtube", lambda: _page(q, n, latest, accept_language, **({"sp": sp} if sp else {}))),
                         ("youtube_browser", lambda: _browser(q, n, latest, **({"sp": sp} if sp else {})))):
        try:
            hits = source()
        except LookupError as e:                         # not keyed: not asked, and not «unreachable» either
            __import__("logging").getLogger(__name__).debug("video lookup: %s", e)
            continue
        except Exception as e:  # noqa: BLE001 — reported by the outcome door; the next provider is asked
            __import__("logging").getLogger(__name__).debug("video lookup: %s unreachable: %r", name, e)
            continue
        answered = True
        if hits:
            if outcome is not None:
                outcome["reason"] = _outcome.FOUND
            return hits if name == "youtube_api" else [with_fields(h, lang) for h in hits]
    if outcome is not None:
        outcome["reason"] = _outcome.EMPTY if answered else _outcome.UNREACHABLE
    return []
