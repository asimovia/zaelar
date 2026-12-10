"""connectors/music/youtube_resolve.py — a song query → (videoId, title), for the free in-browser provider.

Through the search service's ONE video door (`search/video.py`: the Data API when keyed, in the music category, then
the results page, then the warm Chromium) — the SAME door the video card uses (V2-833 F1; INI-090 S5 folded the
private Data API call that lived here into the door). The provider is `youtube_audio.py`.
"""
from __future__ import annotations

import logging
import re

logger = logging.getLogger("zaelar.music.youtube")


def _lang() -> str:
    from i18n import langs as _langs
    return (_langs.current_code() or "en").lower()


# ── query resolution -> (videoId, title) ─────────────────────────────────────────────────────────────────


def _accept_language() -> str:
    """The `Accept-Language` for a provider request — the operator's language, never a hardcoded one.

    A third party answers in the language we ask in, and whatever it answers can end up spoken. This is the
    cheapest half of «todo pasa por el idioma del operador»: one header.
    """
    code = _lang()
    # Only where a region is real. Deriving one («en» → «en-EN») invents a locale that does not exist, so
    # anything not in the map travels as the bare language tag, which is valid and honest.
    region = {"es": "es-ES", "en": "en-US", "fr": "fr-FR", "de": "de-DE", "pt": "pt-PT", "it": "it-IT"}
    head = region.get(code, code)
    return f"{head},{code};q=0.9,en;q=0.5"


# A resolved «title» that is nothing but a COUNT is not a name. YouTube labels a playlist that way
# («75 vídeos», «26 videos»), and speaking it produces «Now playing 75 vídeos.» — which says nothing, in
# the wrong language, about songs the operator asked for by NAME. Measured live twice in one minute.
_BARE_COUNT_RE = re.compile(r"^\s*\d+\s*(?:v[ií]deos?|videos?|canciones|songs|tracks|elementos|items)\s*$",
                            re.I)


def is_a_count_not_a_name(title: str) -> bool:
    """True when a provider's «title» is a bare item count, so the caller says what was ASKED for instead."""
    return bool(_BARE_COUNT_RE.match(title or ""))


def _resolve(query: str, skip=()) -> tuple:
    """(videoId, title, why) — `why` is the lookup's outcome: found · empty · unreachable (V2-833 F3: «I could not
    ask» is never told as «there is no such song»). `skip`: videos the page player already REFUSED (V2-873)."""
    skip = frozenset(skip or ())
    # V2-833 F1 / INI-090 S5 — the search service's one video door, in the music category, never a private lookup
    from search import video as _video
    seen: dict = {}
    hits = [h for h in _video.find_videos(f"{query} audio", 1 + len(skip), accept_language=_accept_language(),
                                          outcome=seen, category="10") if h.get("videoId") not in skip]
    vid, title = (hits[0]["videoId"], hits[0]["title"]) if hits else ("", "")
    why = seen.get("reason") or ("found" if vid else "empty")
    # The QUERY is what he actually said; a bare count is what the provider happened to label the list.
    if vid and is_a_count_not_a_name(title):
        return vid, (query or title), why
    return vid, title, why


_YT_URL_RE = re.compile(r"(?:v=|youtu\.be/|/embed/|^)([0-9A-Za-z_-]{11})")


def resolve(query: str, skip=()) -> tuple:
    """The public face of `_resolve`: a song query → (videoId, title, why), skipping `skip` (V2-873)."""
    return _resolve(query, skip)


def _extract_id(uri: str) -> str:
    m = _YT_URL_RE.search((uri or "").replace("yt:", ""))
    return m.group(1) if m else ""
