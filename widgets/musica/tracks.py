# musica — the TRACK and LIST model: a track built from a payload or a resolved provider track, the display
# clean-up of an upload title, and the resolution of a spoken list or track reference (`data.py` re-exports all).
import re
import uuid
import unicodedata


# Track / list model.
def _track_query(t: dict) -> str:
    q = (t.get("query") or "").strip()
    if q:
        return q
    parts = [t.get("title") or "", t.get("artist") or ""]
    return " ".join(p for p in parts if p).strip() or (t.get("title") or "")


_ARTIST_TITLE_SEP = re.compile(r"\s+[-–—:]\s+")   # "Artist - Title" / "Artist – Title" / "Artist: Title"


def _split_artist_title(text: str) -> "tuple[str, str]":
    """Best-effort split of a combined search string into (artist, title), on an EXPLICIT delimiter only.
    Plain concatenation is left untouched: with no metadata to guess from, a wrong split is worse than none."""
    parts = _ARTIST_TITLE_SEP.split(text, maxsplit=1)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        return parts[0].strip(), parts[1].strip()
    return "", text.strip()


# YouTube upload boilerplate ("(Official Video)", "[Lyric Video]"…) stripped for DISPLAY ONLY — the STORED title
# never changes, so the no-restart guard on `yt.query` is untouched (V2-047 F5). Only a KNOWN, closed set of tags,
# applied repeatedly for stacked ones: recognize, don't invent.
_YT_TAG_RE = re.compile(
    r"\s*[\(\[]\s*(?:official\s*(?:music\s*)?(?:video|audio|lyric\s*video)?|lyrics?(?:\s*video)?|"
    r"audio\s*(?:only)?|visualizer|hq|hd|4k|remaster(?:ed)?(?:\s*\d{2,4})?)\s*[\)\]]\s*$",
    re.IGNORECASE,
)


def _clean_yt_title(title: str) -> str:
    t = str(title or "").strip()
    seen = set()
    while t and t not in seen:
        seen.add(t)
        stripped = _YT_TAG_RE.sub("", t).strip(" -–—")
        if not stripped:                      # never strip a title down to nothing
            break
        t = stripped
    return t or str(title or "").strip()


def _yt_display(yt: dict) -> dict:
    """The `yt` block reshaped for what the card SHOWS: boilerplate stripped, an artist split off an explicit
    delimiter. Never mutates the stored block: the OTHER fields pass through byte-identical, which
    `widget.js::syncYtPlayer`'s equality checks depend on."""
    if not yt or not yt.get("videoId"):
        return yt or {}
    out = dict(yt)
    title = _clean_yt_title(yt.get("title"))
    artist, stripped = _split_artist_title(title)
    out["title"] = stripped if artist else title
    out["artist"] = artist           # read off THIS title only: an `artist` left in the block belongs to an older song
    return out


def _track_from_payload(p: dict) -> "dict | None":
    """Build a track from flexible payload: {track:{...}} or {query|title[,artist,album]}."""
    src = p.get("track")
    if isinstance(src, dict):
        title = (src.get("title") or p.get("query") or "").strip()
        return {"title": title, "artist": (src.get("artist") or "").strip(),
                "album": (src.get("album") or "").strip(), "art": src.get("art") or "",
                "query": (src.get("query") or title).strip(), "uri": src.get("uri") or "",
                "videoId": src.get("videoId") or ""}
    q = (p.get("query") or (src if isinstance(src, str) else "") or p.get("title") or "").strip()
    if not q:
        return None
    title = (p.get("title") or q).strip()
    artist = (p.get("artist") or "").strip()
    if not artist and not p.get("title"):          # a bare `query` — try the explicit-delimiter split
        guessed_artist, guessed_title = _split_artist_title(q)
        if guessed_artist:
            artist, title = guessed_artist, guessed_title
    return {"title": title, "artist": artist,
            "album": (p.get("album") or "").strip(), "art": "", "query": q, "uri": "", "videoId": ""}


def _spoken_name(name) -> str:
    """Fold accents and word separators without dropping non-Latin letters from a destructive target."""
    chars = unicodedata.normalize("NFD", str(name or "").casefold())
    words = "".join(" " if unicodedata.category(c).startswith("P") else c for c in chars if not unicodedata.combining(c))
    return " ".join(words.split())


def playlist_matches(db: dict, ref, *, exact_only=False) -> list:
    """Changes require a unique full spoken name or stable ID, even if a literal spelling wins on reads."""
    ref = str(ref or "").strip()
    lists = db.get("playlists") or []
    ids = [pl for pl in lists if pl.get("id") == ref]
    if ids or not ref:
        return ids
    literal = [pl for pl in lists if str(pl.get("name") or "").strip().casefold() == ref.casefold()]
    if literal and not exact_only:
        return literal
    key = _spoken_name(ref)
    if not key:
        return literal
    named = [(_spoken_name(pl.get("name")), pl) for pl in lists]
    exact = [pl for name, pl in named if name == key]
    if exact_only:
        return exact
    return exact or [pl for name, pl in named if name and (key in name or name in key)]


def _find_playlist(db: dict, ref, *, exact_only=False) -> "dict | None":
    matches = playlist_matches(db, ref, exact_only=exact_only)
    return matches[0] if len(matches) == 1 else None


def _closest_playlist(db: dict, ref) -> "dict | None":
    """Last-resort resolution for a SPOKEN reference STT garbled («Trublo» for «True Blue»). Normalized,
    space-stripped similarity; only a CLEAR, UNIQUE winner resolves (≥0.6, runner-up under 0.5). Anything
    murkier stays a refusal that names what exists — never a guess between two plausible lists."""
    from difflib import SequenceMatcher
    nref = _d._norm(str(ref or "")).replace(" ", "")
    if not nref or playlist_matches(db, ref):
        return None
    scored = []
    for pl in (db.get("playlists") or []):
        nn = _d._norm(pl.get("name") or "").replace(" ", "")
        if nn:
            scored.append((SequenceMatcher(None, nref, nn).ratio(), pl))
    scored.sort(key=lambda t: -t[0])
    if scored and scored[0][0] >= 0.6 and (len(scored) == 1 or scored[1][0] < 0.5):
        return scored[0][1]
    return None


def mint_track_ids(db: dict) -> int:
    """Every track of every list gets its `trackId` once and keeps it (V2-965): the one name the card's buttons, his
    voice (a place on screen resolved by `ref_index`) and a worker send — a place moves, a title repeats."""
    new = [t for pl in db.get("playlists") or [] for t in pl.get("tracks") or [] if isinstance(t, dict) and not t.get("trackId")]
    for t in new:
        t["trackId"] = uuid.uuid4().hex[:12]
    return len(new)


def _track_at(db: dict, track_id) -> "tuple[dict | None, int]":
    """The list holding the track `track_id` names, and its place there; (None, -1) when no track has that id."""
    for pl in db.get("playlists") or []:
        for i, t in enumerate(pl.get("tracks") or []):
            if str(track_id or "") and t.get("trackId") == str(track_id):
                return pl, i
    return None, -1


def place(to, n: int) -> "int | None":
    """A DESTINATION («to 1» = the first place) as a 0-based index of a list of `n`; None when it is no place there."""
    s = str(to if to is not None else "").strip()
    return int(s) - 1 if s.isdigit() and 1 <= int(s) <= n else None


def _track_from_resolved(query: str, track) -> dict:
    """What gets remembered in Recent/Top when the card plays a bare query: the RESOLVED provider `Track` (title,
    artist, album, cover art) when the connector found one, the operator's own words otherwise."""
    title = getattr(track, "title", "") if track is not None else ""
    if not title:
        return {"title": query, "query": query}
    clean = _clean_yt_title(title)
    artist = (getattr(track, "artist", "") or "").strip()
    if not artist:                            # YouTube never splits artist/title; Spotify already does
        guessed_artist, guessed_title = _split_artist_title(clean)
        if guessed_artist:
            artist, clean = guessed_artist, guessed_title
    return {"title": clean, "artist": artist, "album": (getattr(track, "album", "") or "").strip(),
            "art": getattr(track, "art", "") or "", "query": query,
            "uri": getattr(track, "uri", "") or "", "videoId": getattr(track, "id", "") or ""}


from . import data as _d  # noqa: E402 — read back at call time: data owns the store and re-exports these
