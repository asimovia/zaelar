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

from .. import say as _say, store
from . import held as _held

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


def _menu(items: list) -> str:
    return " · ".join(f"{i}: {str(it.get('title') or it.get('site') or '?')[:40]}" for i, it in enumerate(items[:6], 1))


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
    front = f"EN EL VISOR: nº {i + 1} de {len(items)}" + (f" — «{name[:70]}»" if name else "")
    from widgets import refs as _refs           # a digest replaces the items line in the brief: keep the pictures
    return "\n".join(x for x in (front, _refs.items_line("imagenes")) if x)


def ref_index() -> list[dict]:
    """The pictures currently on screen, in the strip's order, keyed by their url: «the third one» or a title is
    resolved to that id by `widgets/refs.py` (the number the strip shows is `no`)."""
    db = _load()
    out = []
    for k, it in enumerate(db.get("items") or [], 1):
        label = str(it.get("title") or "").strip() or str(it.get("site") or "").strip() or f"foto {k}"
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
             "site": "en este equipo", "page": ""} for n in names[:_MAX]]


def _refused(what: str, error: str, n: int = 0) -> dict:
    """A refusal: `error` is for the model, `say` the bundle key the operator hears (`refusal_line.speakable`)."""
    return {"ok": False, "say": f"widgets.imagenes.refusal_{what}", "error": error, "n": n}


def apply_action(action: str, payload: dict = None) -> dict:
    p = payload or {}
    a = str(action or "").strip().lower()
    db = _load()
    items = db.get("items") or []

    if a == "show":
        rows = _rows(p.get("items"))
        # An empty `show` must not blank a set that IS on screen: the operator would be left staring at an
        # empty card with no way back, and the honest report is that nothing was found (V2-377's lesson,
        # applied to pictures). But a set already held that answers the request IS the show (`held`).
        if not rows and not (held := _held.answers_show(db, p)):
            return _refused("none", "no llegó ninguna imagen", len(items))
        db["set_seq"] = int(db.get("set_seq") or 0) + 1   # one more set on screen: the end state of a show
        if not rows:
            store.save(WIDGET_ID, _clamp(db))
            return held
        db.update({"items": rows, "i": 0, "auto": False,   # a fresh set starts STILL (V2-589)
                   "title": " ".join(str(p.get("title") or p.get("query") or "").split())[:120],
                   "query": " ".join(str(p.get("query") or "").split())[:120],
                   "source": str(p.get("source") or "")[:40]})
        store.save(WIDGET_ID, _clamp(db))
        return {"ok": True, "n": len(rows), "shown": rows[0].get("title") or rows[0].get("site") or ""}

    if a == "add":
        rows = _rows(items + _rows(p.get("items")))
        added = len(rows) - len(items)
        if not added:
            error = _say.say("imagenes", "refusal_no_new", "No new picture fits in this set.")
            return _refused("no_new", error, len(items))
        if not items:  # The first append after clearing starts a different set.
            db["set_seq"] = int(db.get("set_seq") or 0) + 1
        db["items"] = rows
        store.save(WIDGET_ID, _clamp(db))
        return {"ok": True, "added": added, "n": len(rows)}

    if a == "local":
        rows = _rows(_local_files())
        if not rows:
            return _refused("no_local", "no hay imágenes guardadas en este equipo", len(items))
        db.update({"items": rows, "i": 0, "auto": False, "title": _say.say("imagenes", "saved_title", "Saved images"), "query": "", "source": "local",
                   "set_seq": int(db.get("set_seq") or 0) + 1})
        store.save(WIDGET_ID, _clamp(db))
        return {"ok": True, "n": len(rows), "source": "local"}

    if a in ("select", "next", "previous"):
        if not items:
            return _refused("empty", "no hay ninguna imagen en pantalla")
        if a == "select":
            # An explicit choice STOPS the slideshow: a viewer that keeps advancing after the operator picked
            # a photo is fighting the operator (V2-551's rule). next/previous keep it — same gesture as the pase.
            if db.get("auto"):
                db["auto"] = False
            k = _by_url(items, p.get("url"))
            if k is None:
                # The refusal NAMES what is on screen (V2-463): with the choices in the error, the next model turn
                # can actually pick one (through its id, which `ref_index` gives).
                pide = ("dime cuál (su url)" if not str(p.get("url") or "").strip()
                        else f"no encuentro «{str(p.get('url'))[:60]}»")
                return {"ok": False, "error": f"{pide}. En pantalla: {_menu(items)}", "n": len(items)}
        elif a == "next":
            k = (int(db.get("i") or 0) + 1) % len(items)
        else:
            k = (int(db.get("i") or 0) - 1) % len(items)
        db["i"] = k
        store.save(WIDGET_ID, _clamp(db))
        cur = items[k]
        return {"ok": True, "i": k + 1, "n": len(items),
                "shown": cur.get("title") or cur.get("site") or "", "url": cur.get("url") or ""}

    if a in ("wallpaper", "set_wallpaper"):
        # V2-641 — «usa la número 3 de fondo»: the DESKTOP wallpaper is set from the picture the operator is
        # looking at, named by its id exactly like `select` (its url — a number or title resolved to it — or, with none, the one
        # currently shown). The widget only RESOLVES; the persisted value goes through config.settings'
        # sanitizer (the CSS-injection seam), and the live push rides the same widget event channel as show/close.
        if not items:
            return _refused("empty", "no hay ninguna imagen en pantalla que poner de fondo")
        wants = str(p.get("url") or "").strip()
        k = _by_url(items, wants)
        if k is None:
            if wants:
                return {"ok": False, "error": f"no encuentro «{wants[:60]}». En pantalla: {_menu(items)}", "n": len(items)}
            k = int(db.get("i") or 0)          # «ponla de fondo» → the one being viewed
        it = items[k]
        url = str(it.get("url") or it.get("thumb") or "").strip()
        # The framework owns persistence + the live push (widgets/desktop_props.py): data.py stays
        # stdlib-only, which the validator enforces — importing `config` here is how this broke on day one.
        from widgets import desktop_props as _props
        stored = _props.set_wallpaper(url, str(it.get("title") or ""))
        if not stored.get("url"):
            return {"ok": False, "error": "esa imagen no tiene una URL utilizable como fondo", "n": len(items)}
        db["i"] = k                            # the viewer shows what the desktop now wears
        store.save(WIDGET_ID, _clamp(db))
        out = {"ok": True, "wallpaper": stored["url"], "i": k + 1, "n": len(items),
               "shown": it.get("title") or it.get("site") or ""}
        if stored.get("copied") is False:
            out["warning"] = (f"{it.get('site') or 'ese sitio'} no me deja descargar la imagen: el fondo puede no "
                              "verse. Dilo así y ofrece otra de las que hay en pantalla")
        try:
            w, hgt = int(it.get("w") or 0), int(it.get("h") or 0)
            if 0 < w < 1200:
                out["note"] = (f"la imagen es pequeña ({w}x{hgt}) y puede verse borrosa de fondo; "
                               "puedo buscar una más grande")
        except Exception:
            pass
        return out

    if a in ("wallpaper_clear", "clear_wallpaper"):
        from widgets import desktop_props as _props
        _props.clear_wallpaper()          # clearing nothing is a no-op, not a write
        return {"ok": True, "wallpaper": ""}

    if a == "slideshow":
        # V2-589 — the capability the model PROMISED four times in one live session («voy a ponerlas en modo
        # presentación») with zero tools behind it: it did not exist, so narrating was the only move available.
        # The index stays server-owned; widget.js only re-arms a timer that calls the ordinary `next`.
        if not items:
            return _refused("empty", "no hay ninguna imagen en pantalla que pasar")
        if len(items) < 2:
            return {"ok": False, "error": "solo hay una imagen — no hay nada que pasar", "n": 1}
        try:
            every = int(p.get("every_s") or 0)
        except Exception:  # noqa: BLE001
            every = 0
        db["auto"] = True
        db["every_s"] = max(2, min(60, every)) if every else int(db.get("every_s") or 6)
        store.save(WIDGET_ID, _clamp(db))
        return {"ok": True, "auto": True, "every_s": db["every_s"], "n": len(items)}

    if a == "slideshow_stop":
        was = bool(db.get("auto"))
        db["auto"] = False
        store.save(WIDGET_ID, _clamp(db))
        return {"ok": True, "auto": False, "was_running": was, "n": len(items)}

    if a == "clear":
        store.save(WIDGET_ID, {**_seed(), "set_seq": int(db.get("set_seq") or 0) + 1})
        return {"ok": True, "n": 0}

    return {"ok": False, "error": f"acción desconocida: {action}"}


def facts(order: dict, report: dict, store: dict) -> dict:
    """The picture its ORDER puts in front (plan estado-UI N1), for the state line with no screen: which one of the
    set (1-based, 0 = none) and its title, as the viewer's header names it."""
    items = (store or {}).get("items") or []
    if not items:
        return {"shown": 0, "title": ""}
    i = max(0, min(int(order.get("i") or 0), len(items) - 1))
    cur = items[i] if isinstance(items[i], dict) else {}
    return {"shown": i + 1, "title": str(cur.get("title") or (store or {}).get("title") or (store or {}).get("query") or "")[:40]}
