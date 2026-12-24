"""Fotos — a Google-Photos-style gallery fed by the Picker (V2-564).

Only batches explicitly imported through the Picker are indexed. Search runs locally, without library access.

## Why the network never happens in `view_data`

Same split as `archivos` (V2-557): `view_data` serves the CACHE (the widget's own `state.json`, refreshed by
`apply_action` or by `tick`), never touches the connector directly, and stays stdlib-only itself. The
connector import is deferred and is declared in its manifest (`engine:connectors` in `uses`), like `archivos`/`musica`
— somebody's Google account sits behind an OAuth token, and there is no stdlib equivalent of that.

## Background — deliberately narrow (V2-034 asks every widget this)

`tick()` runs every 20s but does real work ONLY while a Picker session is pending: it polls Google once, and
the moment the session resolves (imported or expired) there is nothing left to poll — the widget does not
have standing access to a library it could otherwise watch. A gallery with nothing pending costs nothing per
tick beyond a local-file check.

Search filters by a day range and a label (a batch's name or a filename), the fields the model fills; it never
reads a request's words and does not recognise what a photo shows.
"""
from __future__ import annotations

import datetime as _dt
import time

from .. import store
import logging

from i18n import langs as _langs   # V2-778 F3-30: hints are read back aloud, in the agent's language

logger = logging.getLogger("zaelar.widgets.fotos")

WIDGET_ID = "fotos"
DB_VERSION = 2   # 2: the applied filter is {from, to, label} (1 kept the request's words in `query`)
PAGE_SIZE = 120
_QUERY_LIMIT = 200


def _seed() -> dict:
    return {
        "connected": False, "app_configured": False, "session_pending": False,
        "years": [], "items": [], "cursor": 0, "has_more": False, "total": 0,
        "active_filter": {}, "last_batch": {}, "picker_url": "", "error": "", "reason": "", "updated": 0,
    }


def _migrate(db: dict, from_v: int) -> dict:
    """v1 → v2: `active_filter` {date_from, date_to, label, query} becomes {from, to, label}; the label is the one v1
    searched with (`label`, or the whole `query` when it had none). Idempotent; other keys stay as they were."""
    f = db.get("active_filter")
    if from_v < 2 and isinstance(f, dict) and f and not {"from", "to"} & set(f):
        db["active_filter"] = {"from": str(f.get("date_from") or ""), "to": str(f.get("date_to") or ""),
                               "label": " ".join(str(f.get("label") or f.get("query") or "").split())}
    return db


def _load() -> dict:
    return store.load(WIDGET_ID, _seed(), version=DB_VERSION, migrate=_migrate)


def _save(db: dict) -> dict:
    db["updated"] = int(time.time())
    store.save(WIDGET_ID, db)
    return db


def _svc():
    """The connector, imported here and not at module top — see the module docstring. Returns None if the
    connector package cannot be loaded, which callers report as a plain error instead of raising."""
    try:
        from connectors.photos import service
        return service
    except Exception:
        return None


def _text(raw, cap: int = 200) -> str:
    return " ".join(str(raw or "").split())[:cap]


def _day(value, field: str):
    """A calendar day as sent (`YYYY-MM-DD`), "" when absent; a refusal naming the field otherwise."""
    v = str(value or "").strip()
    if not v:
        return "", None
    if len(v) == 10 and v[4] == v[7] == "-":
        try:
            return _dt.date.fromisoformat(v).isoformat(), None
        except ValueError as e:
            return "", _err("bad_date", f"«{field}» is not a calendar day: {e}", field=field)
    return "", _err("bad_date", f"«{field}» must be a calendar day YYYY-MM-DD", field=field)


def filter_of(payload: dict, cap: int = _QUERY_LIMIT):
    """The search's three declared fields → `({from, to, label}, None)` or `(None, refusal)`. A label is never parsed
    for dates; a bare year typed in the card's box is the one shape the card turns into a range, by FORMAT."""
    out = {}
    for key in ("from", "to"):
        out[key], bad = _day(payload.get(key), key)
        if bad:
            return None, bad
    if out["from"] and out["to"] and out["from"] > out["to"]:
        return None, _err("bad_range", "«from» is after «to»", field="from")
    raw = " ".join(str(payload.get("label") or "").split())
    if len(raw) > cap:
        return None, _err("label_too_long", f"a label has at most {cap} characters", field="label")
    out["label"] = raw
    if not any(out.values()):
        return None, _err("nothing_to_search", "give a day range (from/to), a label, or both", field="label")
    return out, None


def filter_key(f: dict | None) -> str:
    """The applied filter as ONE comparable value ("" = none): what the `search` end state reads."""
    f = f or {}
    if not any(str(f.get(k) or "") for k in ("from", "to", "label")):
        return ""
    return f"{f.get('from') or ''}|{f.get('to') or ''}|{f.get('label') or ''}"


def spec_call(action, payload):
    """The `search` end state names the filter the card will apply; one it would refuse attests nothing."""
    if action == "search":
        f, bad = filter_of(payload)
        payload["filter_key"] = None if bad else filter_key(f)
    return action, payload


def _err(code: str, detail: str = "", **extra) -> dict:
    out = {"ok": False, "error": code, "detail": _text(detail, 300)}
    out.update(extra)
    return out


def _sync_status(db: dict, svc) -> dict:
    st = svc.status()
    db["connected"] = bool(st.get("connected"))
    db["app_configured"] = bool(st.get("app_configured"))
    db["session_pending"] = bool(st.get("session_pending"))
    db["total"] = int(st.get("item_count", db.get("total")) or 0)
    last = getattr(svc, "last_batch", None)
    db["last_batch"] = last() if callable(last) else (db.get("last_batch") or {})
    return db


def _load_page(db: dict, svc, offset: int = 0) -> dict:
    res = svc.list_page(offset, PAGE_SIZE)
    db["items"] = res.get("items") or []
    db["cursor"] = res.get("next_offset") or 0
    db["has_more"] = bool(res.get("has_more"))
    db["total"] = int(res.get("total") or 0)
    db["years"] = svc.years()
    db["active_filter"] = {}
    return db


# ── read ───────────────────────────────────────────────────────────────────────────────────────────────────
def view_data(q: str = ""):
    """The cached view. CHEAP by contract: no network, no credential store, no import of the connector."""
    db = _load()
    return {
        "connected": bool(db.get("connected")),
        "app_configured": bool(db.get("app_configured")),
        "session_pending": bool(db.get("session_pending")),
        "years": db.get("years") or [],
        "items": db.get("items") or [],
        "cursor": int(db.get("cursor") or 0),
        "has_more": bool(db.get("has_more")),
        "total": int(db.get("total") or 0),
        "active_filter": db.get("active_filter") or {},
        # The filter on screen as VALUES ("" when no search is applied): the end states read them, and a key the
        # view omitted would read «unverifiable», never unmet.
        "query": str((db.get("active_filter") or {}).get("label") or ""),
        "filter_key": filter_key(db.get("active_filter")),
        "last_batch_label": str((db.get("last_batch") or {}).get("label") or ""),
        "picker_url": str(db.get("picker_url") or "") if db.get("session_pending") else "",
        "error": db.get("error") or "",
        "reason": db.get("reason") or "",
        "updated": int(db.get("updated") or 0),
    }


#: How many of a search's photos the brain reads by number.
DIGEST_FOUND = 12


def ref_index() -> list[dict]:
    """Photo ids currently on screen — the model NEVER invents a photo id (V2-026 precedent)."""
    out = []
    for it in (_load().get("items") or [])[:200]:
        iid = str(it.get("id") or "")
        if iid:
            out.append({"id": iid, "label": it.get("filename") or iid, "field": "id", "hint": _langs.words("hints.photo", default="")})
    return out


def prompt_digest() -> str:
    db = _load()
    f = db.get("active_filter") or {}
    if not (db.get("connected") or db.get("total") or db.get("items") or filter_key(f)):
        return "PHOTOS: Google Photos is not connected yet."
    total = int(db.get("total") or 0)
    if not total and not filter_key(f):
        return "PHOTOS: none imported yet (pick opens Google's picker to import a batch)."
    years = db.get("years") or []
    by_year = ", ".join(f"{y['year']}: {y['count']}" for y in years[:6])
    head = f"PHOTOS: {total} imported" if total else "PHOTOS"
    if by_year:
        head += f" — {by_year}"
    last = db.get("last_batch") or {}
    if last:
        head += f"; last batch {last.get('count', 0)} photos, label «{str(last.get('label') or '')[:40]}»"
    if db.get("session_pending"):
        head += "; Google's picker is waiting for his choice"
    if not filter_key(f):
        return head
    # V2-861 — what a search FOUND, numbered as he says them («the third one»): the brain answers «which ones?» from
    # here instead of searching again.
    items = db.get("items") or []
    rows = [f"  {n}. {str(it.get('filename') or '')[:60]}" + (f" — {str(it.get('taken_at'))[:10]}" if it.get("taken_at") else "")
            for n, it in enumerate(items[:DIGEST_FOUND], 1)]
    more = len(items) - len(rows)
    shown = " ".join(x for x in (f.get("from") and f"from {f['from']}", f.get("to") and f"to {f['to']}",
                                 f.get("label") and f"label «{f['label'][:60]}»") if x)
    return "\n".join([head, f"SEARCH ON SCREEN ({shown}, {len(items)} photos):"] + rows
                      + ([f"  (and {more} more)"] if more > 0 else []))


# ── write ──────────────────────────────────────────────────────────────────────────────────────────────────
from .actions import (_a_refresh, _a_pick, _a_more, _a_search,  # noqa: E402 — the handlers read this module
                      _a_clear_search, _a_label_batch)

ACTIONS = {name[3:]: fn for name, fn in list(globals().items()) if name.startswith("_a_")}   # the manifest's acts, one `_a_<act>` each


def apply_action(action: str, payload: dict | None = None):
    handler = ACTIONS.get(action) if isinstance(action, str) else None
    if handler is None:
        return {"ok": False, "error": "unknown_action", "action": action}
    return handler(action, dict(payload or {}))


# ── without the connector / without a connection ──────────────────────────────────────────────────────────
#: What the operator can use instead of Google's picker: images saved on this machine, and the files card. Each is a
#: real action of another card (or the connect panel's tool), so the reply can offer it by name instead of stopping.
_PICK_ALTERNATIVES = (
    {"tool": "show_panel", "args": {"panel": "conectores", "connector": "google-photos"}},
    {"widget": "imagenes", "action": "local", "payload": {}},
    {"widget": "archivos", "action": "open_folder", "payload": {"folderId": "images"}},
)

def _offer_text() -> str:
    """The offer when Google Photos is not connected — the `voice` pack's `apps.photos_offer`, English floor."""
    try:
        return _langs.words("apps.photos_offer", default="") or _langs.words("apps.photos_offer", code="en", default="")
    except Exception as e:  # noqa: BLE001 — no pack: the offer keeps its alternatives, without words
        logger.debug(f"fotos: offer line unreadable: {e!r}")
        return ""


def _find_offline(db: dict, f: dict) -> list[dict]:
    """`search` with the connector package unavailable: the local index first, then the card's own cached items."""
    try:
        from connectors.photos import store as _pstore
        return [{"id": str(it.get("id") or ""), "filename": it.get("filename") or "",
                 "taken_at": it.get("taken_at") or "", "provider": it.get("provider") or "", "thumb": ""}
                for it in _pstore.filter_items(f["from"], f["to"], f["label"])[:60]]
    except Exception:  # noqa: BLE001 — not even the local index: what the card already shows
        needle, lo, hi = f["label"].lower(), f["from"], f["to"]
        return [it for it in (db.get("items") or [])
                if needle in str(it.get("filename") or "").lower()
                and (not lo or str(it.get("taken_at") or "") >= lo) and (not hi or (str(it.get("taken_at") or "") or "~") <= hi)][:60]


# ── background (V2-034) ───────────────────────────────────────────────────────────────────────────────────
def tick(ctx) -> None:
    """Only does real work while a picker session is PENDING — see the module docstring. Imports the
    connector lazily (background runs off-thread, but this file stays stdlib-only at import time)."""
    db = _load()
    if not db.get("session_pending"):
        return
    svc = _svc()
    if svc is None:
        return
    res = svc.poll_session()
    if res.get("ready"):
        db["session_pending"] = False
        db["picker_url"] = ""
        db = _load_page(db, svc, 0)
        _save(db)
    elif not res.get("pending"):
        db["session_pending"] = False
        db["picker_url"] = ""
        _save(db)
