"""The operator's connected cloud drives as an Archivos provider: status fold, listing and navigation (V2-557).
The connector itself is reached through `data._svc()` by the caller.
"""
from __future__ import annotations

import time

from ..say import say
from . import data as _d

# ── cloud drives ───────────────────────────────────────────────────────────────────────────────────────────
def _sync_status(db: dict, svc) -> dict:
    """Fold connection state AND the provider catalog into ONE `providers` list — never touches `provider`
    itself, which only the operator's `set_provider` action (or a connector picked by voice) may change."""
    st = svc.status()
    live = {p.get("id"): p for p in (st.get("providers") or [])}
    merged = []
    for cat in (svc.providers_public() or []):
        row = dict(cat)
        row.update(live.get(cat.get("id"), {}) or {})
        merged.append(row)
    for pid, row in live.items():
        if not any(m.get("id") == pid for m in merged):
            merged.append(dict(row))
    db["providers"] = merged
    db["connected"] = bool(st.get("connected"))
    db["providers_updated"] = int(time.time())
    return db


def _failure(db: dict, res: dict) -> str:
    """The drive connector may fall back to another account between status and a read."""
    if not res.get("ok"):
        return _d._text(res.get("error"), 300) or say("archivos", "no_result", "The drive did not return a result.")
    if res.get("provider") and res["provider"] != db.get("provider"):
        return say("archivos", "drive_unavailable", "The selected drive is no longer available.")
    return ""


def _relist_cloud(db: dict, svc, folder_id: str) -> dict:
    res = svc.list_folder(db.get("provider") or "", folder_id or "")
    if error := _failure(db, res):
        return {**db, "error": error}
    db["query"] = ""
    db["error"] = ""
    db["reason"] = _d._text(res.get("reason"), 300)
    db["entries"] = res.get("entries") or []
    db["next"] = res.get("next") or ""
    db["folder_id"] = folder_id or ""
    db["selected"] = None
    crumb = svc.breadcrumb(folder_id or "", db.get("provider") or "")
    db["trail"] = [] if _failure(db, crumb) else crumb.get("trail") or []
    return db


def _handle_cloud_nav(db: dict, svc, act: str, payload: dict) -> dict:
    if act == "open_file":
        fid = _d._text(payload.get("fileId") or payload.get("id"), 200)
        if not fid:
            return _d._err("dime QUÉ archivo abro: pásame su fileId (o su nombre)")
        res = svc.item(fid, db.get("provider") or "")
        if error := _failure(db, res):
            return _d._err(error)
        entry = res.get("entry") or {}
        db.update(selected=entry, preview=None)       # a cloud file opens on its web, not in this card's viewer
        _d._save(db)
        return {"ok": True, "file": {k: entry.get(k) for k in
                                     ("id", "name", "kind", "mime", "size", "modified", "web_url")}}

    if act == "refresh" and db.get("query"):
        act, payload = "search_files", {"query": db["query"]}
    if act == "search_files":
        q = _d._text(payload.get("query") or payload.get("q"), 200)
        if not q:
            return _d._err("dime qué busco dentro de tus archivos")
        res = svc.search(q, db.get("provider") or "")
        if error := _failure(db, res):
            return _d._err(error)
        db["query"] = q
        db["folder_id"] = db.get("folder_id") or ""
        db["trail"] = []
        db["entries"] = res.get("entries") or []
        db["next"] = ""
        db["selected"] = None
        db["error"] = ""
        db["reason"] = _d._text(res.get("reason"), 300)
        _d._save(db)
        return {"ok": True, "query": q, "count": len(db["entries"]),
                "reason": db.get("reason") or "", "matches": _d._matches(db["entries"])}

    if act == "go_home":
        target = ""
    elif act == "open_folder":
        target = _d._text(payload.get("folderId") or payload.get("id"), 200)
        if not target:
            return _d._err("dime QUÉ carpeta abro: pásame su folderId (o su nombre, y lo resuelvo con lo "
                        "que hay en pantalla)")
    elif act == "go_up":
        trail = db.get("trail") or []
        target = str(trail[-2]["id"]) if len(trail) >= 2 else ""
    else:                                                  # refresh
        target = db.get("folder_id") or ""
    db = _relist_cloud(db, svc, target)
    if db.get("error"):
        return _d._err(db["error"])
    _d._save(db)
    return {"ok": True, "folder_id": db["folder_id"], "count": len(db["entries"]),
            "where": _d._where(db), "reason": db.get("reason") or "", "entries": _d._matches(db["entries"])}
