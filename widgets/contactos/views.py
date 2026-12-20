"""The contacts card's VIEW and SYNC actions — show, sources, members, auto-sync (split from `actions.py`)."""
from __future__ import annotations

import time

from . import data as _d


def _a_show_sources(action, payload, q, db, contacts, now) -> dict:
    # The plug button, by voice (V2-715). Every control on this card has to be reachable both ways —
    # «ábreme los conectores de contactos» used to have no action at all, so the model's only move was
    # to show the widget and describe a button the operator was already looking at.
    _d._push_view(db, {"screen": "sources"})
    _d.store.save(_d.WIDGET_ID, db)
    d = _d.view_data(q)
    d.update({"ok": True, "result": {"screen": "sources",
                                     "sources": [{"id": p_["id"], "label": p_.get("label"),
                                                  "status": p_.get("status")}
                                                 for p_ in (d.get("providers") or [])]}})
    return d


def _a_show_contact_members(action, payload, q, db, contacts, now) -> dict:
    c = _d._find(db, payload.get("contactId"))
    if not c or c.get("kind") != "group":
        return {"ok": False, "error": "eso no es un grupo — pide el grupo por su nombre"}
    ids = set(c.get("members") or [])
    rows = [_d._public(x) for x in _d.visible(db) if x["id"] in ids]
    _d._push_view(db, {"contactId": c["id"]})          # declared a view: the card opens the group it read out
    _d.store.save(_d.WIDGET_ID, db)
    # The receipt may trim the list. Keep the verdict and total ahead of its sample.
    known = _d.model.member_count(c) == len(rows)
    # The card reads the saved view. Its hidden shelf must not travel back with a membership answer.
    return {"ok": True, "view": _d._fresh_view(db),
            "result": {"membersKnown": known, "memberCount": len(rows) if known else None,
                       "members": rows, "group": _d._public(c)}}


def _a_show_view(action, payload, q, db, contacts, now) -> dict:
    # THE VIEW IS AN ACTION (V2-540's lesson, applied at birth instead of after the incident): filtering
    # what is on screen has a NAME in the manifest, and the same call ANSWERS the query — the matches ride
    # in `result` so «¿cuál es mi restaurante favorito en Barcelona?» is one call, not a promise.
    sel = {}
    for k in ("group", "city", "query", "kind", "source"):
        v = str(payload.get(k) or "").strip()
        if v:
            sel[k] = v
    if sel.get("kind"):
        sel["kind"] = _d._kind(sel["kind"])           # the card compares kinds literally («empresa» → company)
    fl = _d.model.flag(payload.get("flag") or "")
    if fl == "favorite":
        payload = {**payload, "favorites": True}
    elif fl:
        sel["flag"] = fl
    fav = payload.get("favorites")
    if fav is not None and str(fav).strip() != "":
        sel["favorites"] = _d._truthy(fav)
    # The HIDDEN shelf, by voice (V2-715). It is the one rail section that reads a different pool, and
    # without this «enséñame los que oculté» had no answer at all — which is what makes hiding feel
    # like a delete with a softer word.
    hid = _d._truthy(payload.get("hidden"))
    if hid:
        sel["hidden"] = True
    # V2-854 F5 — one of his groups by its id (the card's rail filters by id), and the derived «unclassified».
    grp = _d._groups.find(db, payload.get("groupId")) if str(payload.get("groupId") or "").strip() else None
    if grp is not None:
        sel["groupId"] = str(grp["groupId"])
    if _d._truthy(payload.get("unclassified")):
        sel["unclassified"] = True
    pool = [c for c in (db.get("contacts") or []) if c.get("hidden")] if hid else _d.visible(db)
    found = _d._matches(pool, group=sel.get("group", ""), city=sel.get("city", ""),
                     favorites=sel.get("favorites"), query=sel.get("query", ""),
                     kind=sel.get("kind", ""), source=sel.get("source", ""), flag_=sel.get("flag", ""))
    if grp is not None:
        nats = _d._groups.declared()
        found = [c for c in found if _d._groups.is_member(grp, c, nats)]
    if sel.get("unclassified"):
        found = [c for c in found if _d.model.unclassified(c)]
    if sel.get("query"):
        # The card shows the rows THIS answer found (2026-11-21): its own text filter is a substring, and a name said
        # another way («Tony …» for «Antonio …») was found here and shown as nothing there.
        sel["ids"] = [str(c.get("id") or "") for c in found]
    _d._push_view(db, sel)
    _d.store.save(_d.WIDGET_ID, db)
    d = _d.view_data(q)
    d.update({"ok": True, "result": {"count": len(found), "matches": [_d._public(c) for c in found[:12]],
                                     **({"hidden": True} if hid else {})}})
    return d


def _a_show_contact(action, payload, q, db, contacts, now) -> dict:
    c = _d._find(db, payload.get("contactId"))
    if not c:
        return {"ok": False, "error": "no encuentro ese contacto — show_contact necesita su `contactId`"}
    _d._push_view(db, {"contactId": c["id"]})
    _d.store.save(_d.WIDGET_ID, db)
    kids = [_d._public(x) for x in db.get("contacts", []) if x.get("parentId") == c["id"]]
    d = _d.view_data(q)
    d.update({"ok": True, "result": {"contact": _d._public(c), "linked": kids}})
    return d


def _a_sync_contacts(action, payload, q, db, contacts, now) -> dict:
    # The OUTBOUND switch of Google (2026-11-21, off by default): `out` sets it; a pass runs now, sending his changes
    # only while it is on. `import_google` is an alias a model may have learned.
    st = db.setdefault("sync", {})
    if "out" in payload:
        st["out"] = _d._truthy(payload.get("out"))
    res = _d.gcontacts.sync(db, merge=_d.gmerge.merge_imported, remove=_d.gmerge.drop_deleted,
                         since=float(st.get("last") or 0.0), pull_only=not st.get("out"))
    if not res.get("ok"):
        # Google is not reachable: the card still answers with what it holds, and the reply OFFERS the sources
        # that are connected — importing from one of them is his choice, never done on his behalf.
        from . import sources
        alts = sources.connected_sources(but="google-contacts")
        why = str(res.get("error") or "no se pudo sincronizar")
        tail = (f" Puedo traerlos de {', '.join(sources._LABEL.get(a, a) for a in alts)}, que sí está conectado: "
                f"dime si quieres.") if alts else ""
        return {**_d.view_data(q), "ok": False, "error": why, "offer": alts, "message": f"{why}.{tail}"}
    db.setdefault("sync", {})["lastManual"] = time.time()   # HIS sync — the auto one moves `last` too (V2-880)
    _d.store.save(_d.WIDGET_ID, db)
    d = _d.view_data(q)
    d.update({"ok": True, "result": res})
    return d
