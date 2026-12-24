#
# service.py — the provider-agnostic facade over the photo connectors (V2-564). Everything above this line
# (the `fotos` widget, the registry, the control plane) speaks ONE vocabulary; everything below it
# (`google_photos.py`) speaks its provider's. A second provider is a client module plus an entry in
# `providers.py` and NOTHING here — same seam as `connectors/files/service.py`.
#
# ── EVERY FUNCTION IS FAIL-SAFE ────────────────────────────────────────────────────────────────────────────
# {"ok": False, "error": "..."} , never an exception upward — a widget open on this card must never take a
# voice turn down with it because Google's picker API hiccuped.
#
# ── WHAT MAKES THIS DIFFERENT FROM `connectors/files/service.py` ──────────────────────────────────────────
# Drive can be re-listed on demand; Google Photos cannot (see `providers.py`). So THIS facade is not a thin
# pass-through — it owns the import pipeline (picker session → download thumbnails while the signed URL is
# still valid → persist into `store.py`) and answers browse/search from the LOCAL index, never from a live
# Google call. `list_page`/`find` therefore never touch the network at all.
#
from __future__ import annotations

import logging
import re
import time

from connectors.photos import google_photos as _gp
from connectors.photos import oauth as _oauth
from connectors.photos import providers as _pv
from connectors.photos import store as _store

logger = logging.getLogger("zaelar.photos.service")

PROVIDER_ID = "google-photos"
# A thumbnail this size is plenty for a grid tile and small enough that a few thousand of them do not become a
# storage problem on their own — the operator's own worry about "a thousand photos on screen" applies just as
# much to disk as to the DOM.
THUMB_SIZE = 480
PAGE_SIZE = 120


def providers_public() -> list[dict]:
    return _pv.public_list()


def status() -> dict:
    st = _oauth.status()
    row = st[0] if st else {}
    return {
        "ok": True,
        "provider": PROVIDER_ID,
        "app_configured": bool(row.get("app_configured")),
        "connected": bool(row.get("connected")),
        "session_pending": bool(_store.pending_session()),
        "item_count": _store.item_count(),
    }


# ── the picker round trip ─────────────────────────────────────────────────────────────────────────────────
def start_session() -> dict:
    """Create a fresh Google Photos picker session and remember it as PENDING. Returns {ok, picker_uri}."""
    if not _oauth.configured(PROVIDER_ID):
        return {"ok": False, "error": "sin app OAuth registrada para Google Photos. Entra en Configuración → "
                                      "Conectores y pega ahí su client_id (una sola vez).", "needs_app": True}
    token = _oauth.access_token(PROVIDER_ID)
    if not token:
        return {"ok": False, "error": "Google Photos no está conectado todavía", "needs_connect": True}
    try:
        sess = _gp.create_session(token)
    except Exception as e:
        return {"ok": False, "error": f"no pude abrir el selector de Google Photos: {e}"}
    _store.set_pending_session({**sess, "created_at": int(time.time())})
    return {"ok": True, "picker_uri": sess["picker_uri"], "poll_interval_s": sess.get("poll_interval_s") or 5}


def poll_session() -> dict:
    """Check the pending session (if any). {ok, ready, imported, pending} — imports automatically the moment
    Google reports `mediaItemsSet`, then clears the pending flag so nothing polls forever."""
    pend = _store.pending_session()
    if not pend:
        return {"ok": True, "pending": False, "ready": False, "imported": 0}
    token = _oauth.access_token(PROVIDER_ID)
    if not token:
        _store.set_pending_session(None)
        return {"ok": False, "error": "se perdió la conexión con Google Photos mientras esperaba"}
    try:
        sess = _gp.get_session(token, pend["id"])
    except Exception as e:
        # A session that no longer resolves (expired, revoked) is not a system error worth surfacing loudly —
        # it just means the operator has to reopen the picker.
        logger.info(f"photos session poll failed, dropping pending: {e}")
        _store.set_pending_session(None)
        return {"ok": True, "pending": False, "ready": False, "imported": 0,
                "reason": "la sesión del selector caducó, vuelve a intentarlo"}
    if not sess.get("media_items_set"):
        return {"ok": True, "pending": True, "ready": False, "imported": 0}
    imported = _import_session(token, pend["id"])
    _gp.delete_session(token, pend["id"])
    _store.set_pending_session(None)
    return {"ok": True, "pending": False, "ready": True, "imported": imported}


def _import_session(token: str, session_id: str) -> int:
    """Pull every media item of a finished session, download a THUMBNAIL for each while its `baseUrl` is
    still valid, and persist the batch. Returns how many NEW items landed (re-running is safe — `store.py`
    upserts by id)."""
    raw_items: list[dict] = []
    page_token = ""
    for _ in range(20):                    # hard cap: a picker selection is a human choosing photos, not a library
        res = _gp.list_media_items(token, session_id, page_token)
        raw_items.extend(res.get("items") or [])
        page_token = res.get("next") or ""
        if not page_token:
            break
    normalized = []
    for raw in raw_items:
        entry = _normalize(raw)
        if entry:
            _download_thumb(entry)
            normalized.append(entry)
    if not normalized:
        return 0
    batch_id = _store.add_batch([e["id"] for e in normalized], PROVIDER_ID)
    return _store.upsert_items(normalized, batch_id)


def _normalize(raw: dict) -> dict | None:
    mf = raw.get("mediaFile") or {}
    iid = str(raw.get("id") or "")
    if not iid:
        return None
    meta = mf.get("mediaFileMetadata") or {}
    return {
        "id": iid,
        "filename": str(mf.get("filename") or "(sin nombre)"),
        "taken_at": _iso_date(str(raw.get("createTime") or "")),
        "mime": str(mf.get("mimeType") or ""),
        "width": int(meta.get("width") or 0) or None,
        "height": int(meta.get("height") or 0) or None,
        "provider": PROVIDER_ID,
        "_base_url": str(mf.get("baseUrl") or ""),   # only used to fetch the thumbnail right now; never persisted
    }


def _iso_date(rfc3339: str) -> str:
    """`createTime` → `YYYY-MM-DD`, best-effort. An unparsable/missing value returns "" rather than a guess —
    an undated photo sorts after dated ones instead of lying about when it was taken."""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", rfc3339 or "")
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""


def _download_thumb(entry: dict) -> None:
    base = entry.pop("_base_url", "")
    if not base:
        return
    try:
        data = _gp.download_bytes(_gp.thumb_url(base, THUMB_SIZE))
        _store.thumb_path(entry["id"]).write_bytes(data)
        entry["has_thumb"] = True
    except Exception as e:
        logger.info(f"photos thumbnail download failed for {entry.get('id')}: {e}")
        entry["has_thumb"] = False


def disconnect() -> dict:
    _oauth.forget(PROVIDER_ID)
    _store.set_pending_session(None)
    return {"ok": True}


# ── browsing the LOCAL index (no network, ever) ───────────────────────────────────────────────────────────
def years() -> list[dict]:
    return _store.years_summary()


def list_page(offset: int = 0, size: int = PAGE_SIZE) -> dict:
    res = _store.page(offset, size)
    return {"ok": True, **res, "items": [_public_item(it) for it in res["items"]]}


def label_last_batch(label: str) -> dict:
    bid = _store.last_batch_id()
    if not bid:
        return {"ok": False, "error": "no_batch", "detail": "no photos imported yet: nothing to label"}
    _store.label_batch(bid, label)
    return {"ok": True, "batch_id": bid, "label": label}


def find(date_from: str = "", date_to: str = "", label: str = "") -> dict:
    """Photos taken between two calendar days (inclusive, `YYYY-MM-DD`, either may be "") whose batch label or
    filename contains `label` — over the LOCAL index, never the model, never Google. The caller fills the three
    fields; nothing here reads a request's words (no content recognition either: a beach is not a label)."""
    matches = _store.filter_items(date_from, date_to, label)
    return {"ok": True, "count": len(matches), "items": [_public_item(it) for it in matches[:60]]}


def last_batch() -> dict:
    """The newest imported batch, as `{label, count}` ({} before any import): what `label_last_batch` names."""
    d = _store.load()
    bid = _store.last_batch_id()
    b = (d.get("batches") or {}).get(bid) if bid else None
    return {"label": str(b.get("label") or ""), "count": len(b.get("item_ids") or [])} if b else {}


def _public_item(it: dict) -> dict:
    iid = str(it.get("id") or "")
    has_thumb = bool(it.get("has_thumb")) or _store.thumb_path(iid).exists()
    return {"id": iid, "filename": it.get("filename") or "", "taken_at": it.get("taken_at") or "",
            "provider": it.get("provider") or "", "thumb": f"/api/photos/thumb/{iid}" if has_thumb else ""}
