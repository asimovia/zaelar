"""gmerge.py — THE GOOGLE MERGE (V2-714, split from `gcontacts.py`): which row a Google person is, and Google's rows
and deletions folded in by the one law every source follows (`imports._refresh` / `imports.forget`, 2026-11-21).

`_norm`/`_touch`/`store` resolve through `data` lazily: `data` imports this module at its top, and bound names make
the direction of that dependency visible (a moved block keeps its globals only when they are bound here).
"""
from __future__ import annotations

import time


def _model():
    """The record shape, lazily — `model.py` is a leaf and this module is imported BY `data.py`."""
    from . import model
    return model


def _norm(s):
    from .data import _norm as _n
    return _n(s)


def _touch(c, now):
    from .data import _touch as _t
    return _t(c, now)


class _StoreProxy:
    """`store.save(...)` as the moved block spells it, resolved through `data` so there is ONE store."""

    def __getattr__(self, name):
        from .data import store as _s
        return getattr(_s, name)


store = _StoreProxy()


def match_imported(contacts: list[dict], inc: dict, index=None) -> dict | None:
    """Which existing contact this Google person IS, or None for somebody new (V2-699).

    In descending order of how much each PROVES:

      1. what `identity.find` reads: the same Google resource (it survives him renaming the person here), then a
         PHONE or an ADDRESS shared with a row — any of the ones either side holds. Two rows sharing an account
         are one person (the rule V2-693 settled for Telegram), unless this very address book keeps two differently
         named people on one line.
      2. name + city, normalized — `add_contact`'s own rule, so the two doors agree.
      3. the name ALONE, but only when exactly ONE contact here carries it. This is what makes a second
         import safe: Google routinely knows a city he never typed — so «Marta Ruiz» with no city here and
         «Marta Ruiz, Soria» there would otherwise import as a SECOND Marta every single time. When two
         contacts share the name it stops: adding a duplicate he can merge beats silently folding two
         people into one.
    """
    from . import identity
    hit = identity.find(index or identity.Index(contacts), {**inc, "source": "google"}, "google")
    if hit is not None:
        return hit
    nm, city = _norm(inc.get("name")), _norm(inc.get("city"))
    if not nm:
        return None
    for c in contacts:
        if _norm(c.get("name")) == nm and _norm(c.get("city")) == city:
            return c
    same_name = [c for c in contacts if _norm(c.get("name")) == nm]
    return same_name[0] if len(same_name) == 1 else None


def merge_imported(db: dict, rows: list[dict]) -> dict:
    """Fold Google's side into ours by the one law every source follows (`imports._refresh`, 2026-11-21): Google's
    fields replace ours, its phones, addresses, groups and names join ours. What he edits here reaches Google by his
    button (`gcontacts.sync`'s push half), which runs before this when he presses it."""
    contacts = db.setdefault("contacts", [])
    now = time.strftime("%Y-%m-%d")
    added = updated_n = unchanged = 0
    from . import data as _d, identity
    from .imports import _record, _refresh, give_way
    index = identity.Index(contacts, identity.apart_pairs(db))
    for i, inc in enumerate(rows or []):
        give_way(i)                      # E0: a thousand rows in the widget thread give the loop its turn
        c = match_imported(contacts, inc, index)
        if c is None:
            cid = f"c{db.get('next_id', 1)}"
            db["next_id"] = int(db.get("next_id", 1)) + 1
            c = {"id": cid, "kind": inc.get("kind") or "person", "name": inc["name"],
                 "city": inc.get("city", ""), "address": inc.get("address", ""),
                 "phone": inc.get("phone", ""), "email": inc.get("email", ""),
                 "notes": inc.get("notes", ""), "groups": list(inc.get("groups") or []),
                 "favorite": bool(inc.get("favorite")), "channels": [], "preferred": "",
                 "phones": list(inc.get("phones") or []), "emails": list(inc.get("emails") or []),
                 "parentId": "", "created": now, "updated": now,
                 "source": "google", "googleId": inc.get("googleId", "")}
            _model().normalize(c)
            for n in inc.get("knownAs") or []:           # the nicknames his address book holds for the person
                identity.known_as(c, n, "google")
            _record(c, inc, "google")
            contacts.append(c)
            index.add(c)
            added += 1
            continue
        identity.surface(c)              # his address book lists them: whatever kept the row back is over
        touched = _refresh(c, inc, "google", _d)
        if touched:
            # NOT `_touch`: Google filling in a blank is not the operator changing his mind, and stamping
            # `touchedAt` here would make the next push send Google's own value straight back at it.
            c["updated"] = now
            index.add(c)
            updated_n += 1
        else:
            unchanged += 1

    merged = identity.unify(db)["merged"] if added or updated_n else 0   # what the pass proved to be one person
    return {"added": added, "updated": updated_n, "unchanged": unchanged, "read": len(rows or []), "merged": merged}


#: A single pass may never remove more than this share of the address book, nor more than this many rows,
#: whichever bites first. It is not a policy about how many contacts a person deletes in a minute — it is a
#: circuit breaker around OUR OWN code: the failure mode of a sync token gone wrong is «everything looks
#: deleted», and the difference between a bug and a catastrophe is whether anything acted on that.
_DELETE_CAP_SHARE = 0.2
_DELETE_CAP_ROWS = 25


def drop_deleted(db: dict, google_ids: list[str]) -> int:
    """Mirror the deletions Google reported by the one law (`imports.forget`): the row goes, edited or ★ alike,
    unless what is left proves the person better than what Google brought. Returns how many rows went."""
    from .imports import forget
    ids = {str(g).strip() for g in (google_ids or []) if str(g).strip()}
    contacts = db.get("contacts") or []
    victims = [c for c in contacts if ids and str(c.get("googleId") or "") in ids]
    if not victims:
        return 0
    cap = max(_DELETE_CAP_ROWS, int(len(contacts) * _DELETE_CAP_SHARE))
    if len(victims) > cap:
        db.setdefault("sync", {})["blockedDeletes"] = len(victims)
        return 0
    db.get("sync", {}).pop("blockedDeletes", None)
    return sum(forget(db, c, "google") for c in victims)
