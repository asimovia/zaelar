"""widgets/imagenes/actions.py — one function per action of the viewer (the table lives in `data.py`).

A refusal carries its code in `error`, an English `detail` for the model and, where the operator hears it, the
bundle key in `say`; the model says it in his language. Stdlib-only, like the rest of the widget.
"""
from __future__ import annotations

from .. import say as _say, store
from . import data as _d, held as _held


def _no(code: str, detail: str, n: int, **extra) -> dict:
    """A refusal the model words itself (no operator line of its own)."""
    return {"ok": False, "error": code, "detail": detail, "n": n, **extra}


def _on_screen(items: list) -> list:
    """What is on screen, by the number the strip prints and its id: the next call can name one (V2-463)."""
    return [{"no": k, "url": it.get("url"), "title": str(it.get("title") or it.get("site") or "")[:40]}
            for k, it in enumerate(items[:6], 1)]


def _save(db: dict) -> None:
    store.save(_d.WIDGET_ID, _d._clamp(db))


def _a_show(action: str, p: dict) -> dict:
    db = _d._load()
    items = db.get("items") or []
    rows = _d._rows(p.get("items"))
    # An empty `show` must not blank a set that IS on screen: the operator would be left staring at an empty card with
    # no way back, and the honest report is that nothing was found (V2-377's lesson, applied to pictures). But a set
    # already held that answers the request IS the show (`held`).
    if not rows and not (held := _held.answers_show(db, p)):
        return _d._refused("none", "no picture came with the call: nothing was shown", len(items))
    db["set_seq"] = int(db.get("set_seq") or 0) + 1   # one more set on screen: the end state of a show
    if not rows:
        _save(db)
        return held
    db.update({"items": rows, "i": 0, "auto": False,   # a fresh set starts STILL (V2-589)
               "title": " ".join(str(p.get("title") or p.get("query") or "").split())[:120],
               "query": " ".join(str(p.get("query") or "").split())[:120],
               "source": str(p.get("source") or "")[:40]})
    _save(db)
    return {"ok": True, "n": len(rows), "shown": rows[0].get("title") or rows[0].get("site") or ""}


def _a_add(action: str, p: dict) -> dict:
    db = _d._load()
    items = db.get("items") or []
    rows = _d._rows(items + _d._rows(p.get("items")))
    added = len(rows) - len(items)
    if not added:
        return _d._refused("no_new", _say.say("imagenes", "refusal_no_new", "No new picture fits in this set."),
                           len(items))
    if not items:  # The first append after clearing starts a different set.
        db["set_seq"] = int(db.get("set_seq") or 0) + 1
    db["items"] = rows
    _save(db)
    return {"ok": True, "added": added, "n": len(rows)}


def _a_local(action: str, p: dict) -> dict:
    db = _d._load()
    rows = _d._rows(_d._local_files())
    if not rows:
        return _d._refused("no_local", "no picture is saved on this computer", len(db.get("items") or []))
    db.update({"items": rows, "i": 0, "auto": False, "title": _say.say("imagenes", "saved_title", "Saved images"),
               "query": "", "source": "local", "set_seq": int(db.get("set_seq") or 0) + 1})
    _save(db)
    return {"ok": True, "n": len(rows), "source": "local"}


def _a_move(action: str, p: dict) -> dict:
    db = _d._load()
    items = db.get("items") or []
    if not items:
        return _d._refused("empty", "the viewer holds no picture")
    if action == "select":
        # An explicit choice STOPS the slideshow: a viewer that keeps advancing after the operator picked a photo is
        # fighting the operator (V2-551's rule). next/previous keep it — same gesture as the slideshow.
        db["auto"] = False
        k = _d._by_url(items, p.get("url"))
        if k is None:
            asked = str(p.get("url") or "").strip()
            return _no("not_on_screen" if asked else "which_one",
                       f"«{asked[:60]}» is not in this set" if asked else "name the picture: its number or its url",
                       len(items), on_screen=_on_screen(items))
    else:
        k = (int(db.get("i") or 0) + (1 if action == "next" else -1)) % len(items)
    db["i"] = k
    _save(db)
    cur = items[k]
    return {"ok": True, "i": k + 1, "n": len(items),
            "shown": cur.get("title") or cur.get("site") or "", "url": cur.get("url") or ""}


def _a_wallpaper(action: str, p: dict) -> dict:
    # V2-641 — «use number 3 as the background»: the DESKTOP wallpaper is set from the picture he is looking at, named
    # by its id exactly like `select` (or, with none, the one shown). The widget only RESOLVES; the persisted value goes
    # through the settings sanitizer (the CSS-injection seam), and the live push rides the widget event channel.
    db = _d._load()
    items = db.get("items") or []
    if not items:
        return _d._refused("empty", "the viewer holds no picture to use as the background")
    wants = str(p.get("url") or "").strip()
    k = _d._by_url(items, wants)
    if k is None:
        if wants:
            return _no("not_on_screen", f"«{wants[:60]}» is not in this set", len(items), on_screen=_on_screen(items))
        k = int(db.get("i") or 0)          # «make it the background» → the one being viewed
    it = items[k]
    url = str(it.get("url") or it.get("thumb") or "").strip()
    # The framework owns persistence + the live push (widgets/desktop_props.py): data.py stays stdlib-only.
    from widgets import desktop_props as _props
    stored = _props.set_wallpaper(url, str(it.get("title") or ""))
    if not stored.get("url"):
        return _no("no_usable_url", "that picture has no address a background can use", len(items))
    db["i"] = k                            # the viewer shows what the desktop now wears
    _save(db)
    out = {"ok": True, "wallpaper": stored["url"], "i": k + 1, "n": len(items),
           "shown": it.get("title") or it.get("site") or ""}
    if stored.get("copied") is False:
        out["warning"] = (f"{it.get('site') or 'its site'} does not let the picture be downloaded: the background may "
                          "not show. Say so and offer another of the pictures on screen")
    w, hgt = _num(it.get("w")), _num(it.get("h"))
    if 0 < w < 1200:
        out["note"] = f"the picture is small ({w}x{hgt}) and may look blurred as a background; a larger one can be found"
    return out


def _num(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _a_wallpaper_clear(action: str, p: dict) -> dict:
    from widgets import desktop_props as _props
    _props.clear_wallpaper()          # clearing nothing is a no-op, not a write
    return {"ok": True, "wallpaper": ""}


def _a_slideshow(action: str, p: dict) -> dict:
    # V2-589 — promised four times in one live session with zero tools behind it. The index stays server-owned;
    # widget.js only re-arms a timer that calls the ordinary `next`.
    db = _d._load()
    items = db.get("items") or []
    if not items:
        return _d._refused("empty", "the viewer holds no picture to show in turn")
    if len(items) < 2:
        return _no("one_only", "there is a single picture: nothing to show in turn", 1)
    every = _num(p.get("every_s"))
    db["auto"] = True
    db["every_s"] = max(2, min(60, every)) if every else int(db.get("every_s") or 6)
    _save(db)
    return {"ok": True, "auto": True, "every_s": db["every_s"], "n": len(items)}


def _a_slideshow_stop(action: str, p: dict) -> dict:
    db = _d._load()
    was = bool(db.get("auto"))
    db["auto"] = False
    _save(db)
    return {"ok": True, "auto": False, "was_running": was, "n": len(db.get("items") or [])}


def _a_clear(action: str, p: dict) -> dict:
    db = _d._load()
    store.save(_d.WIDGET_ID, {**_d._seed(), "set_seq": int(db.get("set_seq") or 0) + 1})
    return {"ok": True, "n": 0}
