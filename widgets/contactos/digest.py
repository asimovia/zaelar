# Contacts widget — what the BRAIN reads of the directory: the digest that rides the turn prompt while the card is
# open, the rows a sentence names, and the voice reference index (`data.py` re-exports all three).
#
# The store and the row helpers are read back through `data` (`_d.load_db`, `_d.visible`, …), so a test that
# patches `data.load_db` reaches these readers too.
from i18n import langs as _langs   # V2-778 F3-30: hints are read back aloud, in the agent's language
from . import model
import re


def prompt_digest() -> str:
    """What the directory ACTUALLY holds, compact enough to ride every turn prompt while the card is open
    (`refs.prompt_digest` contract; bounded on its own too). It states the authoritative counts and rows and says
    it outranks memory, so speech about this card starts from what is on screen, not stale pills (V2-576)."""
    from widgets import directory as _dir
    db = _d.load_db()
    contacts = _d.visible(db)
    favs = sum(1 for c in contacts if c.get("favorite"))
    if not contacts:
        return ("Directorio VACÍO: 0 contactos, 0 favoritos. Si tu memoria dice otra cosa, MANDA este "
                "bloque: no afirmes que hay entradas guardadas.")
    # V2-849 — closest first, and the background is COUNTED, never listed: thousands of old rows must not ride the
    # prompt, and «not listed» must not read as «not saved».
    levels = [_dir.level(c) for c in contacts]
    circle, active = levels.count(_dir.CIRCLE), levels.count(_dir.RECENT) + levels.count(_dir.ACTIVE)
    background = len(contacts) - circle - active
    lines = [f"Directorio COMPLETO y real: {len(contacts)} entradas, {favs} favoritas (⭐) — {circle} de su "
             f"círculo, {active} con trato reciente y {background} de fondo (guardadas, no listadas aquí: se "
             "encuentran por su nombre). Para contar lo guardado, MANDA este bloque sobre tu memoria y sobre la "
             "conversación."]
    circles = [c for c in contacts if c.get("kind") == "group"]
    if circles:
        # Real groups are stated so «which groups am I in?» is answered from the card, not memory.
        lines.append("GRUPOS reales (chats y clusters, se les puede escribir): " + " · ".join(
            f"«{g.get('name')}» ({g.get('platform') or g.get('source') or '?'}"
            + (f", {n} miembros" if (n := model.member_count(g)) is not None
               else ", lista de miembros sin confirmar")
            + ")" for g in circles[:8]) + ".")
    sel = ((_d._fresh_view(db) or {}).get("sel")) or {}
    if sel:
        bits = []
        if "favorites" in sel:
            bits.append("solo favoritos" if sel["favorites"] else "solo no-favoritos")
        bits += [f"{k}: {sel[k]}" for k in ("group", "city", "query") if sel.get(k)]
        if bits:
            lines.append("Vista filtrada en pantalla ahora: " + " · ".join(bits) + ".")
    contacts = [c for c in _dir.closest_first(contacts) if _dir.level(c) >= _dir.ACTIVE] or contacts
    for c in contacts[:15]:
        row = ("⭐ " if c.get("favorite") else "· ") + f"{c.get('name') or c.get('id')} {model.ref(c)}".rstrip()
        extra = [str(c.get("kind") or "")] if c.get("kind") not in (None, "", "person") else []
        extra += [str(c.get("city") or "")] if c.get("city") else []
        extra += [", ".join(c.get("groups") or [])] if c.get("groups") else []
        extra += ["flags: " + ", ".join(c["flags"])] if c.get("flags") else []
        # The primary number and HOW MANY more — never all (budget); «+2 más» stops it reading as the only one.
        # The whole list is one `read_query` away.
        tels = model.values(c, "phones") or ([c["phone"]] if c.get("phone") else [])
        if tels:
            extra.append(f"tel {tels[0]}" + (f" (+{len(tels) - 1} más)" if len(tels) > 1 else ""))
        # By WHICH channel he can be written to, and the preferred one. Platforms only, asked through `directory`
        # so the digest and the sending door never disagree about who is reachable (V2-683).
        chans = [str(ch.get("platform")) for ch in _d._reach(c)]
        if chans:
            pref = str(c.get("preferred") or "")
            extra.append("canales: " + ", ".join((p + " (preferido)") if p == pref else p for p in chans))
        if c.get("notes"):
            extra.append(str(c["notes"])[:80])
        if extra:
            row += " (" + "; ".join(x for x in extra if x) + ")"
        lines.append(row)
    if len(contacts) > 15:
        lines.append(f"… y {len(contacts) - 15} entradas más (el widget las enseña todas).")
    return "\n".join(lines)


def people_named(text: str, limit: int = 4) -> list[dict]:
    """The directory rows the operator's sentence NAMES — the compact public row, platforms only.

    The digest only carries the first rows while the card is open, so a person named by first name needs this.
    A whole name in the sentence wins; otherwise a name whose FIRST word is in the sentence (several come back
    together and the model asks which). Names under three letters never match."""
    import re as _re
    from widgets import directory as _dir
    low = (text or "").lower()
    words = set(_re.findall(r"[^\W\d_]{3,}", low))
    full, first, starts = [], [], {}
    # V2-849 — a word he gave a person («Raquel», «mi tontita», «mamá») names that person outright.
    said = f" {' '.join(_re.findall(r'[^\W_]+', low))} "
    people = _d.visible(_d.load_db())
    for c in people:
        if c.get("aliases") and any(f" {' '.join(_re.findall(r'[^\W_]+', str(a).lower()))} " in said
                                    for a in c["aliases"]):
            full.append(c)
    for c in people:
        if c in full:
            continue
        if c.get("kind") not in (None, "", "person"):
            continue
        named = [(n, _re.findall(r"[^\W\d_]+", n)) for n in (x.strip().lower() for x in _dir.names(c))]
        named = [(n, t) for n, t in named if t]       # V2-850: his name for them, and the name each chat shows
        # The whole name inside his sentence — also for scripts written without spaces between words.
        if any((len(n) >= 2 and (len(t) > 1 or not n.isascii()) and n in low) or (len(t) > 1 and all(x in words for x in t))
               for n, t in named):
            full.append(c)
        elif any(len(t[0]) >= 3 and t[0] in words for _n, t in named):
            first.append(c)
        for _n, t in named:
            if len(t[0]) >= 3:
                starts.setdefault(_dir.sound(t[0]), {})[id(c)] = c
    if not full:
        full = _said_in_two_words(low, starts)
    hits = _dir.closest_first(full or first)
    if not full and hits:
        # A first name: only the closest level that has it — the rest are counted, never listed.
        top = _dir.level(hits[0])
        near = [c for c in hits if _dir.level(c) == top]
        rows = [_aka(c) for c in near[:limit]]
        if len(hits) > len(rows):
            rows[-1]["more"] = len(hits) - len(rows)
        return rows
    return [_aka(c) for c in hits[:limit]]


#: How many two-word names of one sentence are read tolerantly, and over how many people of that first name at most.
_PAIRS_MAX, _NAMESAKES_MAX = 2, 60


def _said_in_two_words(low: str, starts: dict) -> list[dict]:
    """The people a sentence names with a first name plus one more word that no row spells that way — «odile
    kalu» for the «Odile Calu» of a chat app, a surname by its sound or its stem (`who.find`). Read only for a
    pair whose first word SOUNDS like somebody's first name and over those people alone, at most `_PAIRS_MAX`
    pairs a sentence; only a full match counts — a first name alone stays the reading of the caller. Measured 2026-11-18: the name he said was
    how one chat app writes her, and the turn was handed four other people of that first name."""
    import re as _re
    from widgets import directory as _dir
    from . import who
    toks = _re.findall(r"[^\W\d_]{3,}", low)
    out, tried = [], 0
    for a, b in zip(toks, toks[1:]):
        same = list((starts.get(_dir.sound(a)) or {}).values())
        if tried >= _PAIRS_MAX or not same or len(same) > _NAMESAKES_MAX:
            continue
        tried += 1
        got = who.find(f"{a} {b}", same)
        if got["confidence"] in ("one", "several"):
            out += [r["contact"] for r in got["people"] if r["contact"] not in out]
    return out


def _aka(c: dict) -> dict:
    """The public row plus the other names his chats show (V2-850): «Pablo LT» is «Pablo Lastra» on WhatsApp."""
    from widgets import directory as _dir
    row = _d._public(c)
    also = _dir.names(c)[1:]
    if also:
        row["aka"] = also
    return row


#: The index of the store as it was last read, and what it was read FROM (`_index_key`).
_REFS: dict = {"key": None, "rows": ()}

#: Closest-first is a reading of the clock (who is «recent»): an unchanged store is re-ranked this often.
_RANK_TTL_S = 60


def _index_key():
    """What the index is a function of: the store file as it stands (a write replaces it, so its mtime and size move
    — whichever process wrote), this process's own change count, the language the hints are said in, the clock's
    bucket for the ranking, and the reader itself (a patched `data.load_db` is another store). None = unreadable,
    never memoised."""
    import os
    import time
    from .. import store
    path = os.path.join(store.data_dir(_d.WIDGET_ID), "state.json")
    try:
        st = os.stat(path)
    except OSError as e:
        from loguru import logger
        logger.debug(f"contactos.digest: no state file to key the index by, built afresh — {e}")
        return None
    return (path, st.st_mtime_ns, st.st_size, store.revision(_d.WIDGET_ID), _langs.current_code(),
            int(time.time() // _RANK_TTL_S), _d.load_db)


def ref_index() -> list[dict]:
    """Items the brain can reference by voice (V2-026): every contact, by name (+city to disambiguate two
    «Juan»s). `field` is the payload key every action uses, so refs resolve without the model guessing ids.

    Built once per version of the store: it is the whole directory read and ranked, and a turn asks for it at every
    door that resolves a reference — on the voice loop (measured 2026-11-19: 1–4 s blocked per read with a directory
    of thousands). Every caller gets its own rows."""
    key = _index_key()                       # read BEFORE the store: a write that lands meanwhile misses next time
    if key is None or key != _REFS["key"]:
        rows = tuple(_build_ref_index())
        _REFS.update({"key": key, "rows": rows})
    return [dict(r) for r in _REFS["rows"]]


def _build_ref_index() -> list[dict]:
    out = []
    from widgets import directory as _dir
    # every visible row stays nameable (V2-026, `refs.py` resolves contactId only here), closest first (V2-849)
    rows = _d.visible(_d.load_db())
    ordered = _dir.closest_first(rows)
    ranked = {id(c) for c in ordered}        # by identity: `c not in ordered` compared whole rows, n² of them
    for c in ordered + [c for c in rows if id(c) not in ranked]:         # hidden rows stay MAPPED and stop being referenceable
        label = str(c.get("name") or c.get("id"))
        if c.get("city"):
            label += f" ({c['city']})"
        if c.get("kind") == "group":
            # …and a group says so, plus where it lives: the chat «Familia» is not the label «Familia».
            n = model.member_count(c)
            hint = " · ".join(x for x in (str(c.get("platform") or ""),
                                          (_langs.words("hints.members", default="{n}").format(n=n) if n else "")) if x) \
                or _langs.words("hints.group", default="")
        else:
            hint = ", ".join(c.get("groups") or []) or str(c.get("kind") or "")
        also = list(dict.fromkeys(n for n in [c.get("name"), *(c.get("aliases") or []), *_dir.names(c), given(c)]
                                  if n and n != label))
        out.append({"id": c["id"], "label": label, "field": "contactId", "keys": ("parentId", "otherId"), "hint": hint, "also": also})
    return out


def given(c: dict) -> str:
    """The name a PERSON is called by alone — the first word of the row's own name of two or more words («Tony» of
    «Tony Ferrán»), or "" (not a person, or a one-word name, which is already its own name). The index declares it as
    one of the row's names, so «Tony» identifies the one Tony and two Tonys are homonyms (INI-083 #565). No length
    rule: a short given name is still a name, and two people who share it are asked which."""
    if model.kind(c.get("kind")) != "person":        # a company is never called by its first word
        return ""
    words = re.findall(r"[^\W\d_]+", str(c.get("name") or ""))
    return words[0] if len(words) >= 2 else ""


from . import data as _d  # noqa: E402 — read back at call time (see the header)
