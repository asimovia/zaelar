"""A viewer, not an editor (V2-457).

The operator asked for "a previewer, with no editing and no strange functions": one picture large, the set as
thumbnails underneath, arrows, a title and its source on top, all of it drivable by voice. Everything here
serves that and stops there — no crop, no filters, no export.

It holds no opinion about where pictures come from. `show` is handed a set that someone else found (the fast
search in `nucleo/acts/images.py`, or a Brain Worker that curated something better) and `local` reads the
files this engine already has on disk. That split is the widget contract: `data.py` is stdlib-only and never
touches the network, so the thing that searches cannot live in here.

The current picture is kept as an INDEX, not as a copy of the item. A viewer whose "current" is a duplicate of
the row goes stale the moment the set is re-sorted or re-fetched, and then the big picture and the highlighted
thumbnail disagree — which is the one bug a picture viewer cannot have.
"""
from __future__ import annotations

import os

from .. import store

WIDGET_ID = "imagenes"
DB_VERSION = 1
# What a browser will actually render. `.svg` is deliberately absent: these come from web search results, and an
# SVG is a document that can carry script, not just a picture.
_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp")
_MAX = 60


def _seed() -> dict:
    return {"_v": DB_VERSION, "title": "", "query": "", "source": "", "items": [], "i": 0, "set_seq": 0}


def _load() -> dict:
    return store.load(WIDGET_ID, _seed(), version=DB_VERSION)


def _clean(it) -> dict:
    """One row, trimmed to what the viewer shows. Anything without a URL is not a picture and is dropped."""
    if not isinstance(it, dict):
        return {}
    url = str(it.get("url") or it.get("image") or "").strip()
    if not url.startswith(("http://", "https://", "/widgets/")):
        return {}
    def _n(v):
        try:
            return int(v)
        except Exception:  # noqa: BLE001
            return 0
    return {
        "url": url,
        "thumb": str(it.get("thumb") or "").strip() or url,
        "title": " ".join(str(it.get("title") or "").split())[:160],
        "site": str(it.get("site") or "").strip()[:80],
        "page": str(it.get("page") or "").strip()[:400],
        "w": _n(it.get("w")), "h": _n(it.get("h")),
        "weight": str(it.get("weight") or "").strip()[:16],
        **({"local": True} if it.get("local") is True else {}),   # on this computer: the card names it in his language
    }


def _rows(raw, limit=_MAX) -> list:
    rows = {}
    for it in raw if isinstance(raw, list) else ():
        if row := _clean(it):
            rows.setdefault(row["url"], row)
            if len(rows) >= limit:
                break
    return list(rows.values())


def spec_call(action, payload):
    """Bind the URL to a position in this set. An append must deliver every new picture."""
    if action == "select":
        db = _load()
        i = _by_url(db.get("items") or [], payload.get("url"))
        return action, {"generation": int(db.get("set_seq") or 0), "shown": i + 1 if i is not None else -1}
    if action == "add":
        rows = _rows(payload.get("items"), _MAX + 1)
        held = {row["url"] for row in _load().get("items") or []}
        return action, rows if len(rows) <= _MAX and any(r["url"] not in held for r in rows) else []
    return action, payload


def _clamp(db: dict) -> dict:
    n = len(db.get("items") or [])
    db["i"] = 0 if n == 0 else max(0, min(int(db.get("i") or 0), n - 1))
    return db


def view_data(q: str = "") -> dict:
    db = _clamp(_load())
    items = db.get("items") or []
    i = int(db.get("i") or 0)
    cur = items[i] if items else {}
    return {
        "title": str(db.get("title") or ""),
        "query": str(db.get("query") or ""),
        "source": str(db.get("source") or ""),
        "n": len(items),
        "i": i,
        "current": cur,
        "items": items,
        # V2-589 slideshow: widget.js re-arms its one-shot timer from these; producers reads `auto` too.
        "auto": bool(db.get("auto")),
        "every_s": int(db.get("every_s") or 6),
        "empty": not items,                                  # V2-776 L2
        "set_seq": int(db.get("set_seq") or 0),
    }


def _by_url(items: list, url) -> "int | None":
    """Resolve the stable URL from refs.resolve to its index in this set (CRIT-K74)."""
    want = str(url or "").strip()
    return next((k for k, it in enumerate(items) if want and it.get("url") == want), None)


def prompt_digest() -> str:
    """Which picture is IN FRONT, as a fact the brain reads (open cards only, `refs.prompt_digest`).

    show-real-photo-of-a-new-car__es (V2-834 T18): `imagenes:select {item: 4}` ran and photo 4 was in the viewer, but
    nothing anyone read said so — the tester kept asking for «la número 4», and the brain, asked «¿cuál estoy viendo?»,
    had only the list. One reading for both (S1 audit H8). "" with fewer than two pictures: then there is no «which»."""
    db = _clamp(_load())
    items = db.get("items") or []
    if len(items) < 2:
        return ""
    i = int(db.get("i") or 0)
    cur = items[i] if i < len(items) else {}
    name = str(cur.get("title") or cur.get("site") or "").strip()
    site = "this computer" if cur.get("local") else str(cur.get("site") or "").strip()
    front = (f"IN THE VIEWER: no. {i + 1} of {len(items)}" + (f" — «{name[:70]}»" if name else "")
             + (f" (from {site[:40]})" if site and site != name else ""))
    from widgets import refs as _refs           # a digest replaces the items line in the brief: keep the pictures
    return "\n".join(x for x in (front, _refs.items_line("imagenes")) if x)


def ref_index() -> list[dict]:
    """The pictures currently on screen, in the strip's order, keyed by their url: «the third one» or a title is
    resolved to that id by `widgets/refs.py` (the number the strip shows is `no`)."""
    db = _load()
    out = []
    for k, it in enumerate(db.get("items") or [], 1):
        label = str(it.get("title") or "").strip() or str(it.get("site") or "").strip() or f"#{k}"
        out.append({"id": it["url"], "label": label, "field": "url", "no": k, "hint": str(it.get("site") or "").strip()})
    return out


def _local_files() -> list:
    """Pictures already on this engine's disk, served through the widget's own asset route.

    They live in this widget's data directory because that is the only place a widget is allowed to read and
    write, and `/widgets/<id>/asset/<name>` is the existing route that serves it (path-safe, basename only).
    """
    d = store.data_dir(WIDGET_ID)
    try:
        names = sorted(n for n in os.listdir(d) if n.lower().endswith(_EXT))
    except OSError:
        return []
    return [{"url": f"/widgets/{WIDGET_ID}/asset/{n}", "title": os.path.splitext(n)[0],
             "site": "", "page": "", "local": True} for n in names[:_MAX]]


def _refused(what: str, detail: str, n: int = 0, **extra) -> dict:
    """A refusal: `error` is its code, `detail` says it to the model in English, `say` is the bundle key the operator
    hears (`refusal_line.speakable`)."""
    return {"ok": False, "say": f"widgets.imagenes.refusal_{what}", "error": what, "detail": detail, "n": n, **extra}


from .actions import (_a_show, _a_add, _a_local, _a_move as _a_select, _a_wallpaper,  # noqa: E402 — they read this module
                      _a_wallpaper_clear, _a_slideshow, _a_slideshow_stop, _a_clear)

_a_next = _a_previous = _a_select   # one move, three names: by position, forward, back
ACTIONS = {name[3:]: fn for name, fn in list(globals().items()) if name.startswith("_a_")}


def apply_action(action: str, payload: dict = None) -> dict:
    handler = ACTIONS.get(action) if isinstance(action, str) else None
    if handler is None:
        return {"ok": False, "error": "unknown_action", "action": action}
    return handler(action, dict(payload or {}))


def facts(order: dict, report: dict, store: dict) -> dict:
    """The picture its ORDER puts in front (plan estado-UI N1), for the state line with no screen: which one of the
    set (1-based, 0 = none) and its title, as the viewer's header names it."""
    items = (store or {}).get("items") or []
    if not items:
        return {"shown": 0, "title": ""}
    i = max(0, min(int(order.get("i") or 0), len(items) - 1))
    cur = items[i] if isinstance(items[i], dict) else {}
    return {"shown": i + 1, "title": str(cur.get("title") or (store or {}).get("title") or (store or {}).get("query") or "")[:40]}
