"""The people of his address book, in his memory (V2-854 F3).

What his memory knows of the people of his book. The INDEX is not here: the card declares its rows a `record` of
kind `contact` and writes the line itself (`widgets/contactos/record.py`); the engine's one record sync
(`records.py`) keeps one entry per person, `slot='contact:<id>'`, in the lane `record:contact`, without a vector.

  · **Who a description means.** `who("the girl from the guitar course last year")` searches his memory (his facts and
    episodes, the messages he received) and the contact lane, and returns candidate contact ids, each with the
    evidence that put it there. A NAME is the contacts resolver's job (`widgets/directory.resolve`); this is the
    other half — the description.
  · **What he said about a person.** A distilled fact that names a person of his book («Noemí es mi mujer», «tiene
    una tienda que se llama X») carries `person = {name}`; `link_fact` stamps the pill with that contact's id when
    exactly one contact is that name, and writes nothing on her card.

And `unify()`, REM's phase — one person's records unified (`memory/rem/contacts.py` decides; this applies the
high-confidence links through `link_contact` and keeps the rest as proposals for him). It runs before `records`: a
link changes the lines.
"""
from __future__ import annotations

from loguru import logger

WIDGET_ID = "contactos"
SLOT_PREFIX = "contact:"
#: The lane its entries are read in (`memory.record_kinds`).
LANE = "record:contact"
#: Links REM applies per pass (each is one save of the book); the rest wait for the next sleep.
LINKS_PER_PASS = 25
#: Proposals kept for him (oldest dropped).
PROPOSALS_MAX = 200
PROPOSALS_KEY = "contacts.unify.proposals"
#: A first name shared by more contacts than this says nothing about which one a memory meant.
FIRST_NAME_MAX = 10


# ── the store (read only; every write goes through the card's door) ───────────────────────────────────────
def _book() -> list[dict]:
    try:
        from widgets import store
        if not store.exists(WIDGET_ID):
            return []
        return [c for c in store.load(WIDGET_ID, {}).get("contacts") or [] if isinstance(c, dict) and c.get("id")]
    except Exception as e:  # noqa: BLE001 — an unreadable book indexes nothing, and says so
        logger.debug(f"memory_agent.contacts: book unreadable ({e!r})")
        return []


def _door(action: str, payload: dict) -> dict:
    from widgets.contactos import data as _card
    return _card.apply_action(action, payload) or {}


def _fold(s) -> str:
    from widgets.textmatch import fold
    return fold(s)


# ── who a description means ───────────────────────────────────────────────────────────────────────────────
def _name_index(book: list[dict]) -> tuple[dict, dict]:
    """(full name → ids, first name → ids), folded; names under three letters name nobody."""
    from widgets.contactos import record
    full: dict[str, set] = {}
    first: dict[str, set] = {}
    for c in book:
        if c.get("hidden"):
            continue
        for n in record.names(c):
            f = _fold(n)
            if len(f) >= 3:
                full.setdefault(f, set()).add(str(c["id"]))
                head = f.split(" ")[0]
                if " " in f and len(head) >= 3:
                    first.setdefault(head, set()).add(str(c["id"]))
    return full, first


def _named_in(text: str, full: dict, first: dict) -> dict[str, float]:
    """The contacts a memory's text names, each with how surely: a whole name or his word for her is sure; a first
    name alone is shared among everyone who has it, and says nothing past `FIRST_NAME_MAX` people."""
    hay = f" {_fold(text)} "
    out: dict[str, float] = {}
    for f, ids in full.items():
        if f" {f} " in hay:
            for i in ids:
                out[i] = max(out.get(i, 0.0), 1.0 / len(ids))
    for f, ids in first.items():
        if len(ids) <= FIRST_NAME_MAX and f" {f} " in hay:
            for i in ids:
                out[i] = max(out.get(i, 0.0), 0.5 / len(ids))
    return out


def who(description: str, *, limit: int = 3) -> list[dict]:
    """The contacts `description` can mean, best first: `[{contact_id, name, score, evidence: [{memory_id, text,
    why}]}]`, `why` ∈ card (her own line matched) · linked (a memory written about her) · named (a memory that
    names her). Empty when nothing in his memory points at anyone — the caller asks him, never guesses."""
    if not str(description or "").strip():
        return []
    from memory import api as memory
    book = _book()
    by_id = {str(c["id"]): c for c in book if not c.get("hidden")}
    full, first = _name_index(book)
    score: dict[str, float] = {}
    evidence: dict[str, list] = {}

    def note(cid: str, w: float, hit: dict, why: str) -> None:
        if cid not in by_id or w <= 0:
            return
        score[cid] = score.get(cid, 0.0) + w
        evidence.setdefault(cid, []).append({"memory_id": hit["id"], "text": str(hit.get("text") or "")[:240],
                                             "why": why})

    # Read by the description's WORDS, both halves: the lexical channel alone (`search(lexical_only)` falls back to
    # a substring of the first word when FTS finds nothing, and «la» is inside every «Laura»), and his memories by the
    # full recall but counted only when a word of the description is in them — a vector channel always returns its
    # nearest rows, relevant or not, and the person a far episode names is not the one he described. The memory is
    # monolingual (his language), so his words are the ones it holds. Her own line carries no vector at all.
    card_ids = memory.lexical_ids(description, k=8, lane=LANE)
    card_prov = memory.provenance(card_ids)
    lines = {r["slot"]: r["text"] for r in memory.by_slot_prefix(SLOT_PREFIX, limit=100_000)}
    for pos, mid in enumerate(card_ids):
        slot = str((card_prov.get(mid) or {}).get("slot") or "")
        note(slot.removeprefix(SLOT_PREFIX), 1.0 / (1 + pos), {"id": mid, "text": lines.get(slot, "")}, "card")
    worded = set(memory.lexical_ids(description, k=64, lane="all"))
    recall = memory.query(description, limit=8, lane="all", reinforce_used=False)["memories"]
    hits = [h for h in recall if h["id"] in worded]
    prov = memory.provenance([h["id"] for h in hits])
    for hit in hits:
        p = prov.get(hit["id"]) or {}
        s = float(hit.get("score") or 0.0)
        if p.get("contact_id"):
            note(str(p["contact_id"]), s, hit, "linked")
            continue
        for cid, w in _named_in(f"{hit.get('text') or ''} {p.get('entity') or ''}", full, first).items():
            note(cid, s * w, hit, "named")
    ranked = sorted(score, key=lambda i: -score[i])[:max(1, int(limit))]
    return [{"contact_id": i, "name": by_id[i].get("name"), "score": round(score[i], 4),
             "evidence": evidence[i][:3]} for i in ranked]


# ── what he said about a person ───────────────────────────────────────────────────────────────────────────
def link_fact(person: dict) -> str:
    """A fact he said names `person` ({name}). When exactly ONE contact is that name, return its id: the pill is
    stamped with it, so `who()` finds her by everything the pill says («mi mujer» reaches her through «Noemí es su
    mujer»). Nothing is written on her card: what the distiller reads in his turn — a relation, another name — is its
    deduction, not his act, and a card is what a send resolves by. Who she is to him enters the card only by his own
    turn (`set_alias`, `worker: false`). Ambiguous or unknown: no stamp, and nobody is asked."""
    if not isinstance(person, dict) or not str(person.get("name") or "").strip():
        return ""
    try:
        from widgets import directory
        hits = directory.resolve(str(person["name"]), tolerant=False)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"memory_agent.contacts: resolve failed ({e!r})")
        return ""
    return str(hits[0].get("id") or "") if len(hits) == 1 else ""


# ── REM: one person, several records ──────────────────────────────────────────────────────────────────────
def unify(*, apply: bool = True) -> dict:
    """Apply the high-confidence links (`LINKS_PER_PASS`), keep the proposals for him. `apply=False` measures."""
    from memory import api as memory
    found = memory.same_person_records(_book())
    linked = 0
    if apply:
        for link in found["links"][:LINKS_PER_PASS]:
            if (_door("link_contact", {"contactId": link["child"], "parentId": link["parent"]}) or {}).get("ok"):
                linked += 1
        memory.kv_set(PROPOSALS_KEY, found["proposals"][-PROPOSALS_MAX:])
    return {"links": len(found["links"]), "linked": linked, "proposals": len(found["proposals"])}


def _register() -> None:
    try:
        from memory import api as memory
        memory.register_sleep_phase("contacts", unify)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"memory_agent.contacts: REM phase not registered ({e!r})")


_register()
