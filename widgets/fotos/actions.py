"""widgets/fotos/actions.py — one function per action of the gallery (the table lives in `data.py`).

Every refusal is a code the model reads (`error`) with an English `detail`; the model says it in his language.
"""
from __future__ import annotations

from . import data as _d


def _svc_db():
    svc = _d._svc()
    if svc is None:
        return None, None
    return svc, _d._sync_status(_d._load(), svc)


def _no_connector(action: str) -> dict:
    return _d._err("connector_unavailable", f"the photo connector is not installed here, so «{action}» cannot run")


def _a_refresh(action: str, p: dict) -> dict:
    svc, db = _svc_db()
    if svc is None:
        return _no_connector(action)
    imported = None
    if db.get("session_pending"):
        res = svc.poll_session()
        if res.get("ready"):
            db["session_pending"] = False
            imported = res.get("imported", 0)
        elif not res.get("pending"):
            db["session_pending"] = False
    if not db.get("session_pending"):
        db["picker_url"] = ""
    db = _d._load_page(db, svc, 0)
    _d._save(db)
    out = {"ok": True, "total": db["total"], "pending": bool(db.get("session_pending"))}
    if imported is not None:
        out["imported"] = imported
    return out


def _a_pick(action: str, p: dict) -> dict:
    svc, db = _svc_db()
    if svc is None:
        return _no_connector(action)
    res = svc.start_session()
    if not res.get("ok"):
        needs_app, needs_connect = bool(res.get("needs_app")), bool(res.get("needs_connect"))
        out = _d._err("picker_unavailable", _d._text(res.get("error") or "Google's photo picker did not open", 300),
                      needs_app=needs_app, needs_connect=needs_connect)
        if needs_app or needs_connect:
            # Not a dead stop: the connect path stays, and the reply OFFERS what works without Google.
            out["alternatives"] = [dict(a) for a in _d._PICK_ALTERNATIVES]
            out["message"] = _d._offer_text()
        return out
    url = str(res.get("picker_uri") or "")
    db["session_pending"] = True
    db["picker_url"] = url if url.startswith("https://") else ""
    _d._save(db)
    # A browser opens a window only inside a tap: the card's own button opens it on the spot (`ctx.connect`); asked by
    # voice, the card shows «Open Google's picker» and HE taps it. The reply says so instead of claiming it opened.
    return {"ok": True, "url": db["picker_url"], "opens": "on_tap",
            "detail": "the picker is ready: it opens when he taps «Open Google's picker» on the card"}


def _a_more(action: str, p: dict) -> dict:
    svc, db = _svc_db()
    if svc is None:
        return _no_connector(action)
    if not db.get("has_more"):
        return _d._err("no_more", "every photo of this view is already on the card", shown=len(db.get("items") or []))
    res = svc.list_page(int(db.get("cursor") or 0), _d.PAGE_SIZE)
    db["items"] = (db.get("items") or []) + (res.get("items") or [])
    db["cursor"] = res.get("next_offset") or db["cursor"]
    db["has_more"] = bool(res.get("has_more"))
    db["total"] = int(res.get("total") or db.get("total") or 0)
    _d._save(db)
    return {"ok": True, "count": len(db["items"]), "has_more": db["has_more"]}


def _a_search(action: str, p: dict) -> dict:
    f, bad = _d.filter_of(p)
    if bad:
        return bad
    svc = _d._svc()
    db = _d._load()
    if svc is not None:
        _d._sync_status(db, svc)
        hits, source = svc.find(f["from"], f["to"], f["label"]).get("items") or [], ""
    else:
        # The connector is a PREFERENCE for reading, never a gate: what was already imported is ours, so a search
        # still answers from the local index (or, failing that, from what the card already holds).
        hits, source = _d._find_offline(db, f), "local"
    db["items"], db["has_more"], db["cursor"], db["active_filter"] = hits, False, 0, f
    _d._save(db)
    # The matches TRAVEL BACK (V2-541): "do I have Morocco photos?" is a question.
    out = {"ok": True, "filter": f, "count": len(hits), "matches": hits[:20]}
    if f["label"] and not hits:
        out["detail"] = ("a label matches a trip's name or a file name only: the gallery does not recognise what a "
                         "photo shows")
    if source:
        out["source"] = source
    return out


def _a_clear_search(action: str, p: dict) -> dict:
    svc, db = _svc_db()
    if svc is None:
        return _no_connector(action)
    db = _d._load_page(db, svc, 0)
    _d._save(db)
    return {"ok": True, "total": db["total"]}


def _a_label_batch(action: str, p: dict) -> dict:
    label = _d._text(p.get("label"), 120)
    if not label:
        return _d._err("label_missing", "say the name to put on the last imported batch", field="label")
    svc, db = _svc_db()
    if svc is None:
        return _no_connector(action)
    res = svc.label_last_batch(label)
    if not res.get("ok"):
        return _d._err(res.get("error") or "label_failed", res.get("detail") or "the last batch kept its name")
    db["last_batch"] = svc.last_batch()
    _d._save(db)
    return {"ok": True, "label": label, "photos": int(db["last_batch"].get("count") or 0)}
