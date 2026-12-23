"""widgets/contactos/naming_actions.py — HOW HE NAMES a person: his words for them and who they are to him.

`set_alias` writes a word of his (or one learned from his pick of a «which one?») and the relation he declares; one
word names one person. `relations` is the manifest's declared vocabulary. Split out of `actions.py` by responsibility
(the card's fields and lifecycle stay there); `data`'s names are read through it (`_d.<name>`), so a patch governs.
"""
from __future__ import annotations

from . import data as _d
from . import model
from ..contract import ASKS_WHICH


def relations() -> tuple[str, ...]:
    """Who a person can be to him — the manifest's declared vocabulary (`relations`), never a list in code."""
    try:
        from widgets import runtime
        return tuple(str(r) for r in (runtime.get(_d.WIDGET_ID) or {}).get("relations") or [])
    except Exception as e:  # noqa: BLE001 — unreadable: no relation can be written, and the refusal says so
        from loguru import logger
        logger.debug(f"contactos: relations unreadable ({e!r})")
        return ()


def _a_set_alias(action, payload, q, db, contacts, now) -> dict:
    """V2-849 — how HE names this person: a word of his («Raquel», «mi tontita», «mamá») and/or who they are to him
    (`relation`, a value of the manifest's `relations`). Either makes the person his circle and an exact match from
    then on. `remove: true` takes the word back («no, esa no»); an empty `relation` clears it. It names the person by
    her `contactId` (V2-965), so a worker of his errand reaches it like any data op; his pick of a «which one?» writes it
    too (`directory.answered`, source `learned`), and the memory's distiller only stamps a pill with the id."""
    c = _d._find(db, payload.get("contactId"))
    alias = str(payload.get("alias") or "").strip()
    has_rel = "relation" in payload
    rel = str(payload.get("relation") or "").strip().lower()
    if not c or not (alias or has_rel):
        return {"ok": False, "error": "set_alias necesita el `contactId` y la palabra que usa él (`alias`) o `relation`"}
    if rel and rel not in relations():
        return {"ok": False, "error": f"«{rel}» no es una relación declarada — usa una de: {', '.join(relations())}"}
    if has_rel:
        c["relation"] = rel
    if alias and _d._truthy(payload.get("remove"), default=False):
        c["aliases"] = [a for a in c.get("aliases") or [] if model.norm(a) != model.norm(alias)]
    elif alias:
        # One word names one person: never a name another row already goes by (a message would reach the wrong
        # person), and a word only LEARNED never takes another row's word from it. His own word moves (below).
        src = str(payload.get("source") or "his").strip().lower()
        held = _held_by(db, c, alias, aliases=src == "learned")
        if held:
            return {"ok": False, "error": f"«{alias}» ya nombra a {held.get('name')} (contactId {held.get('id')}) — "
                                          "una palabra nombra a una sola persona; no la guardo", **ASKS_WHICH}   # he says which word
        # One person per word: it moves to this contact, as it would in his own head.
        for other in db.get("contacts") or []:
            if other is not c:
                other["aliases"] = [a for a in other.get("aliases") or [] if model.norm(a) != model.norm(alias)]
        c["aliases"] = [a for a in c.get("aliases") or [] if model.norm(a) != model.norm(alias)] + [alias]
        # V2-854 — where the word came from: «learned» from his pick of a «which one?», else his. A word he types
        # again by hand becomes his.
        srcs = {a: v for a, v in (c.get("aliasSources") or {}).items() if model.norm(a) != model.norm(alias)}
        c["aliasSources"] = {**srcs, **({alias: "learned"} if src == "learned" else {})}
    model.normalize(c)
    _d._touch(c, now)
    _d.store.save(_d.WIDGET_ID, db)
    d = _d.view_data(q)
    d.update({"ok": True, "result": {"contact": _d._public(c)}})
    return d


def _held_by(db: dict, c: dict, word: str, *, aliases: bool) -> dict | None:
    """The OTHER row `word` already names: its own name, a name another source gave it, the name its chat shows —
    and, when `aliases`, a word he gave it. None when the word names nobody else."""
    from .identity import names
    w = model.norm(word)
    for other in db.get("contacts") or []:
        if other is c or not isinstance(other, dict):
            continue
        if w in {model.norm(n) for n in names(other) + (list(other.get("aliases") or []) if aliases else [])}:
            return other
    return None


def held_words(db: dict) -> dict[str, dict[str, dict]]:
    """Every word of a row that is ANOTHER row's name today — learned or his, written before one word named one person
    (INI-083 H8): {row id: {word: {"id", "name"} of the row it names}}. Read only: the card marks it and he decides
    with `set_alias remove`; nothing of his is deleted without his word."""
    out: dict[str, dict[str, dict]] = {}
    for c in db.get("contacts") or []:
        if not isinstance(c, dict):
            continue
        for a in c.get("aliases") or []:
            other = _held_by(db, c, a, aliases=False)
            if other is not None:
                out.setdefault(str(c.get("id")), {})[a] = {"id": other.get("id"), "name": other.get("name")}
    return out
