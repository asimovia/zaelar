"""Each person of his address book is ONE structured pill of his memory, in a lane of its own (V2-854 F3).

The class: contacts were not in memory at all, so «the girl from the guitar course» could never reach a contact.
Indexing them naively breaks two other things: a pill is text a model reads (a phone number or an address must
never be in it), and thousands of people would win every one of his own recalls by sheer volume. So the line is
structured (names, kind, relation, groups, platforms — no number, no address, notes redacted), it lives in the
`record:contact` lane (out of `own` and `all`), the card's SAVE only marks it pending and the first READ of the lane
writes it (INI-084: no reader waits for a sleep, and a hot save such as a `last_seen` bump pays no pass), a
changed record supersedes its line, a record that leaves the book (or that he hid) has its line invalidated, a pass
that finds nothing changed writes nothing, and a book that was never synced is drained in bounded passes.

Two languages and two kinds on purpose (a person in Spanish, a company in English).
"""
from __future__ import annotations

import json

from memory import retriever
from nucleo.memory_agent import records
from tests.memory.unit._address_book import add, book, contact_pills  # noqa: F401 — `book` is the fixture


def _seed(card) -> tuple[str, str]:
    lucia = add(card, name="Lucía Ferrer", phone="+34 611 222 333", email="lucia.ferrer@example.com",
                group="Curso de guitarra", notes="La conocí en el curso, su móvil es 611 222 333")
    acme = add(card, name="Northwind Plumbing", kind="company", email="desk@northwind.example", city="Leeds")
    return lucia, acme


def test_each_record_is_one_structured_pill_without_a_number_or_an_address(book):
    lucia, acme = _seed(book)
    assert contact_pills(read=False) == []                                     # the save only marked them pending
    pills = {p["slot"]: p for p in contact_pills()}                            # the lane's first read wrote them
    assert records.sync() == {"written": 0, "removed": 0, "pending": 0}
    assert set(pills) == {f"contact:{lucia}", f"contact:{acme}"}
    line = pills[f"contact:{lucia}"]["text"]
    for leak in ("611", "222", "333", "@", "example.com"):
        assert leak not in line, line
    assert "Curso de guitarra" in line and "reachable on: email, phone" in line and f"[contact:{lucia}]" in line
    meta = json.loads(pills[f"contact:{acme}"]["meta"])
    assert meta["contact_id"] == acme and meta["contact_kind"] == "company" and meta["channels"] == ["email"]
    assert "desk@" not in json.dumps(meta)


def test_the_people_never_crowd_his_own_recall_and_are_found_in_their_lane(book):
    lucia, _ = _seed(book)
    own = retriever.search("curso de guitarra Lucía", lane=retriever.LANE_OWN, limit=10)
    every = retriever.search("curso de guitarra Lucía", lane=retriever.LANE_ALL, limit=10)
    assert not [h for h in own + every if h["kind"] == "contact"], own + every
    lane = retriever.search("curso de guitarra Lucía", lane="record:contact", limit=10, expand=False)
    assert lane and lane[0]["slot"] == f"contact:{lucia}" and {h["kind"] for h in lane} == {"contact"}


def test_a_changed_record_supersedes_its_line_and_a_quiet_pass_writes_nothing(book):
    lucia, acme = _seed(book)
    contact_pills()
    assert records.sync() == {"written": 0, "removed": 0, "pending": 0}
    book.apply_action("update_contact", {"contactId": lucia, "groups": "Familia"})
    pills = {p["slot"]: p["text"] for p in contact_pills()}
    assert "Familia" in pills[f"contact:{lucia}"] and "guitarra" not in pills[f"contact:{lucia}"]
    assert len(pills) == 2                                  # superseded, not added beside


def test_a_record_he_hid_or_deleted_leaves_the_index(book):
    lucia, acme = _seed(book)
    book.apply_action("hide_contact", {"contactId": lucia})
    book.apply_action("remove_contact", {"contactId": acme})
    assert contact_pills() == []


def test_a_book_never_synced_is_indexed_closest_first_over_bounded_passes(book, monkeypatch):
    """A base from before the sync (or a book written while the engine was down) is fully pending: bounded passes,
    his circle first, and the start's drain reaches the end."""
    monkeypatch.setattr(records, "touched", lambda widget: None)
    ids = [add(book, name=f"Persona Número{i:03d}") for i in range(7)]
    star = add(book, name="Zoe Marlowe", favorite=True)
    rep = records.sync(limit=3)
    assert rep == {"written": 3, "removed": 0, "pending": 5}
    assert f"contact:{star}" in {p["slot"] for p in contact_pills()}      # his circle first
    assert records.drain()["pending"] == 0
    assert len(contact_pills()) == len(ids) + 1


def test_a_line_is_never_paid_an_embedding_nor_left_for_repair(book):
    """Read by its words only: a vector per person would be the first index's cost, paid for no reader."""
    from memory import db as memdb
    from memory.rem import repair
    _seed(book)
    db = memdb.get_db()
    assert db.vec_available
    ids = [p["id"] for p in contact_pills()]
    ph = ",".join("?" * len(ids))
    assert db.query(f"SELECT COUNT(*) c FROM vec_memories WHERE memory_id IN ({ph})", ids)[0]["c"] == 0
    assert repair._pending_without_vector(db) == 0


def test_a_name_that_is_a_number_or_an_address_never_reaches_a_line(book):
    """Some records are NAMED by their number or address (a chat nobody renamed, an entry made from a mail)."""
    only_number = add(book, name="+34 622 333 444")
    mixed = add(book, name="Pere Oms pere.oms@example.com", city="Reus")
    pills = {p["slot"]: p for p in contact_pills()}
    assert f"contact:{only_number}" not in pills
    line = pills[f"contact:{mixed}"]["text"] + pills[f"contact:{mixed}"]["meta"]
    assert "Pere Oms" in line and "@" not in line and "example.com" not in line


def test_a_store_that_cannot_be_read_invalidates_nothing_and_an_emptied_one_does(book):
    """«Unread» is not «empty»: a state file that does not parse reads as no rows, and a sync that took that for an
    emptied book would wipe every entry. A book he truly emptied is an empty list in a store that was read."""
    from widgets import store
    lucia, acme = _seed(book)
    assert len(contact_pills()) == 2
    path = store._path("contactos")
    good = open(path, encoding="utf-8").read()
    open(path, "w", encoding="utf-8").write(good[: len(good) // 2])          # a torn write
    assert records.sync()["removed"] == 0 and len(contact_pills()) == 2
    open(path, "w", encoding="utf-8").write(good)
    book.apply_action("remove_contact", {"contactId": lucia})
    book.apply_action("remove_contact", {"contactId": acme})
    assert store.load("contactos", {}).get("contacts") == []
    assert contact_pills() == []


def test_the_read_that_ran_fresh_finds_what_it_wrote_with_the_write_queue_running(book):
    """In the running engine memory's writes go through a queue with one consumer: an entry queued by `fresh` would
    land after the read that asked for it. Entries are written directly, so the first read already finds the person."""
    import asyncio
    from memory import api as memory
    from memory.queue import get_queue

    async def run() -> list[int]:
        q = get_queue()
        await q.start()
        try:
            lucia = add(book, name="Lucía Ferrer", group="Curso de guitarra")
            hits = memory.lexical_ids("Lucía Ferrer", lane="record:contact")
            prov = memory.provenance(hits)
            return [h for h in hits if (prov.get(h) or {}).get("slot") == f"contact:{lucia}"]
        finally:
            await q.stop()
    assert asyncio.run(run()), "the read that triggered the sync found nothing: the entry was still queued"
