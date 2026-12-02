"""«Nuevo chat»: HIS CONTACTS as one face of the list (V2-955 M5c-2c) — a page at a time, searched on the server.

The people are the directory's own (`widgets.directory.people`, closest first); this widget reads no other widget's
store. Listed are the ones he can be written to NOW — a channel on a chat platform whose link is up — and the rest
are one honest number («12 more with no connected channel»), never greyed rows. Choosing a person is the existing
`open` (the conversation that exists, or an empty one).

On HIS screen a row may carry what tells two namesakes apart (a handle, a number): it is his own address book.
Nothing else carries it: what the brain reads of this face is that it is open, how many, and what he searches
(`describe`), and the widget's state report has no field for it.

Every module-level name of `data` is read when used, so this file imports on its own.
"""
from __future__ import annotations

#: Rows per page when the widget's rule says nothing.
PAGE = 50
MODES = ("chat", "group")
#: This run of the engine. The face is where he was a moment ago, not a place to come back to: one left open by a
#: run that ended is not standing where his inbox should be after a restart.
RUN = f"{__import__('os').getpid()}.{__import__('time').time():.0f}"


def _data():
    from . import data
    return data


def state(db: dict) -> dict | None:
    s = db.get("picker")
    return s if isinstance(s, dict) and s.get("mode") in MODES and s.get("run") == RUN else None


def turn(db: dict, payload: dict) -> bool:
    """Apply `show_view {new, search, more}` to the face's state; True when it changed. `new` empty closes it."""
    p, was = dict(payload or {}), state(db)
    if "new" in p and str(p.get("new") or "") not in MODES:
        return db.pop("picker", None) is not None
    now = dict(was or {"mode": str(p.get("new") or "chat"), "q": "", "pages": 1, "run": RUN})
    if "new" in p:
        now["mode"] = str(p["new"])
        now.pop("creating", None)           # the face opened anew: an order of before is not this face's
    if "search" in p:
        q = " ".join(str(p.get("search") or "").split())
        now.update(q=q, pages=1) if q != now.get("q") else None
    if p.get("more") is True:
        now["pages"] = int(now.get("pages") or 1) + 1
    if now == was:
        return False
    db["picker"] = now
    return True


def _up(db: dict) -> set:
    """The chat platforms he can be reached by now: the ones whose link is up (all of them while that is not known)."""
    from widgets.messages.outbound import targets
    known = targets.connected_platforms(db)
    chat = set(_data()._chatlist.LIST_PLATFORMS)
    return chat if known is None else chat & set(known)


def creating(db: dict, s: dict) -> dict | None:
    """The outcome so far of the group he ordered from this face (`create_group` with the caller's `_open`): its
    order's own outbox row — queued (with how long the wait still is), failed with the reason, or UNCONFIRMED: nothing
    said it was made within the outbox's own wait (`sent.OUTBOX_STALE_S`, a connector that is down never answers).
    The wait has an end: he is never left on a face that waits for ever. Done is not a state here: the face is gone."""
    import time
    from widgets.messages import sent
    ref = str((s or {}).get("creating") or "")
    row = next((r for r in db.get("outbox") or [] if isinstance(r, dict) and r.get("ref") == ref), None) if ref else None
    if not row:
        return None
    state, left = str(row.get("state") or ""), sent.OUTBOX_STALE_S - (time.time() - float(row.get("at") or 0))
    if state == "queued" and left <= 0:
        state = "unconfirmed"
    return {"ref": ref, "state": state, "reason": str(row.get("reason") or ""),
            **({"wait_s": round(left, 1)} if state == "queued" else {})}


def created(db: dict, platform: str, row: dict) -> bool:
    """The platform's echo of a group ordered from this face: he lands IN it — the conversation open, its composer
    ready — and the face is left. Only while the face is still the one waiting for that order; True when it opened."""
    s = state(db)
    if not s or not row.get("ref") or s.get("creating") != row.get("ref") or row.get("chatId") in (None, ""):
        return False
    db.pop("picker", None)
    db["active_chat"] = {"platform": platform, "chatId": row["chatId"], "tab": "chat"}
    return True


def _is_address(platform: str, text: str) -> bool:
    import re
    from widgets.messages import abilities
    pattern = abilities.address(platform)[0]
    return bool(pattern and re.match(pattern, text))


def face(db: dict) -> dict | None:
    """The face as the screen draws it: one page of the people he can write to now, with the honest counts."""
    from widgets import directory as book
    from .views.thread import _norm_txt
    s = state(db)
    if s is None:
        return None
    up, rows, out = _up(db), [], 0
    for c in book.people():
        chs = [ch for ch in book.channels(c) if str(ch.get("platform") or "") in up]
        if not chs:
            out += 1
            continue
        rows.append({"id": str(c.get("id") or ""), "name": str(c.get("name") or ""), "names": book.names(c),
                     "platforms": sorted({str(ch["platform"]) for ch in chs}),
                     "sub": str(chs[0].get("handle") or "")})
    q = _norm_txt(s.get("q") or "")
    hits = [r for r in rows if not q or any(q in _norm_txt(n) for n in r["names"])]
    shown = hits[:max(1, int(s.get("pages") or 1)) * PAGE]
    typed = " ".join(str(s.get("q") or "").split())
    return {"mode": s["mode"], "q": s.get("q") or "", "total": len(rows), "matched": len(hits) if q else None,
            "creating": creating(db, s),      # the group he just ordered from this face: asked, or refused with its reason
            # nobody of his has that name, and what he typed has the SHAPE of an address a connected platform declares:
            # one row per such platform offers to write to it (his hand choosing it names the channel)
            "addresses": [{"platform": p, "address": typed} for p in sorted(up) if typed and not hits and _is_address(p, typed)],
            "rows": [{k: r[k] for k in ("id", "name", "platforms", "sub")} for r in shown],
            "more": len(hits) > len(shown), "unreachable": out}


def describe(f: dict | None) -> str:
    """What the BRAIN reads of this face: that it is open, how many, what he searches — never a person's row."""
    if not f:
        return ""
    found = f" — busca «{f['q']}», {f['matched']} coinciden" if f.get("q") else ""
    return (f"EN PANTALLA está la lista para un chat NUEVO: {f['total']} contactos a los que puede escribir ahora{found}. "
            f"Para abrir la conversación con uno: `open` con `contact`.")


def act(db: dict, payload: dict) -> dict:
    """`show_view {new, search, more}`: the face opened, closed, searched or paged. A search or one more page of the
    face already on screen answers with the face ALONE; an act that changes nothing writes nothing."""
    d = _data()
    was = state(db)
    if "new" in payload and str(payload.get("new") or "") in MODES and db.get("active_chat") is not None:
        db["active_chat"] = None            # a list view exits an open conversation, like every other
        changed = True
    else:
        changed = False
    if turn(db, payload) or changed:
        d.store.save(d.WIDGET_ID, db)
    now = state(db)
    if was and now and was.get("mode") == now.get("mode") and not changed:
        return {"ok": True, "new_chat": face(db)}
    return d.view_data()
