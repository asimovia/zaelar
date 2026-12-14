"""A row fused from two people of ONE source holds both of that source's resources (V2-973 S2).

Two people of one address book become one row (a fold: a shared phone, a full name, his word). At the source they
are still two resources. Read before this change: the row kept one resource of the writable source in a slot of
its own that every read overwrote, so whichever of the two was read LAST became the row's resource — and a removal
owed the source only the one that happened to be there, so the other came back on the next read.

The class: *a row holds several resources of one source, and a piece read or wrote only one of them*. The rule now:
every source, the writable one included, holds its resources the same way (a primary and the others beside it); a
read never moves the primary; a removal owes each written source EVERY resource of it the row holds.

Per-resource fields (which of the two people's city the row shows) are the verdict's (S3), not this test's.
The fake sources here are not Google: the mechanism is the same for any source the store writes to.
"""
from __future__ import annotations

import pytest


@pytest.fixture
def ct(tmp_path, monkeypatch):
    """ISOLATED store — never the operator's real directory."""
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.contactos import data as d
    return d


def _person(source: str, rid: str, name: str, phone: str, city: str) -> dict:
    """One person as a source normalises it: the writable address book names its resource `googleId`, every other
    source in `externalIds`."""
    p = {"name": name, "phone": phone, "city": city}
    if source == "google":
        p["googleId"] = rid
    else:
        p["externalIds"] = {source: rid}
    return p


def _read(db: dict, source: str, people: list[dict]) -> None:
    from widgets.contactos import gmerge, imports
    if source == "google":
        gmerge.merge_imported(db, people)
    else:
        imports.merge_contacts(db, people, source=source)


def _held(row: dict, source: str) -> list[str]:
    """The resources of `source` the stored row holds, primary first — read off the record, not off the code."""
    primary = row.get("googleId") if source == "google" else (row.get("externalIds") or {}).get(source)
    return [str(primary or "")] + [str(r.get("id")) for r in row.get("alsoIds") or [] if r.get("source") == source]


def _fused(source: str, n: int) -> tuple[dict, list[dict]]:
    """A store holding ONE row folded (by his word) from `n` people of `source`, and those people as it reads them."""
    from widgets.contactos import fusion
    people = [_person(source, f"{source}/r{i}", f"Persona {i} Apellido", f"+3460000{i:04d}", f"Ciudad {i}")
              for i in range(n)]
    db: dict = {"contacts": [], "next_id": 1}
    _read(db, source, people)
    rows = list(db["contacts"])
    assert len(rows) == n, rows
    for other in rows[1:]:
        fusion.fold(db, rows[0], other, by="his")
    assert len(db["contacts"]) == 1
    return db, people


def _writable(db: dict, source: str) -> dict:
    """The store's write state of `source`, switched to written (the outbound switch on)."""
    if source == "google":
        return db.setdefault("sync", {}) | {"out": True}
    return {"out": True}


def _owe(db: dict, source: str) -> None:
    st = _writable(db, source)
    if source == "google":
        db["sync"] = st
    else:
        db.setdefault("sources", {})[source] = st


def _pending(db: dict, source: str) -> list[str]:
    st = db.get("sync") if source == "google" else (db.get("sources") or {}).get(source)
    return list((st or {}).get("pendingDeletes") or [])


SOURCES = ("google", "fakebook")


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("n", (2, 3))
def test_a_read_of_any_order_never_moves_the_primary_resource(source, n):
    db, people = _fused(source, n)
    row = db["contacts"][0]
    first = _held(row, source)
    assert sorted(first) == sorted(f"{source}/r{i}" for i in range(n)), first
    for order in (people, list(reversed(people))):
        _read(db, source, order)
        assert len(db["contacts"]) == 1, "a read split the person again"
        assert _held(db["contacts"][0], source) == first, f"the read of {order[-1]['name']} moved the resources"


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("n", (2, 3))
def test_removing_the_row_owes_the_source_every_resource_it_holds(ct, source, n):
    from widgets import store
    db, _ = _fused(source, n)
    _owe(db, source)
    store.save(ct.WIDGET_ID, db)
    got = ct.apply_action("remove_contact", {"contactId": db["contacts"][0]["id"]})
    assert got.get("ok"), got
    assert sorted(_pending(ct.load_db(), source)) == sorted(f"{source}/r{i}" for i in range(n))
    assert ct.apply_action("restore_contact", {}).get("ok")
    after = ct.load_db()
    assert _pending(after, source) == [], "a restored row is still owed to the source"
    assert sorted(_held(after["contacts"][0], source)) == sorted(f"{source}/r{i}" for i in range(n)), \
        "a deletion that never left took the row's resources with it"


def test_two_written_sources_on_one_row_are_each_owed_their_own_and_a_read_one_nothing(ct):
    """The variant: a second writable fake source on the same row, and a source that is only read."""
    from widgets import store
    from widgets.contactos import fusion
    db, _ = _fused("fakebook", 2)
    _read(db, "otherbook", [_person("otherbook", "otherbook/x", "Persona 0 Apellido", "+34600000000", "")])
    _read(db, "telegram", [_person("telegram", "tg/7", "Persona 1 Apellido", "+34600000001", "")])
    rows = db["contacts"]
    for other in rows[1:]:
        fusion.fold(db, rows[0], other, by="his")
    assert len(db["contacts"]) == 1, db["contacts"]
    _owe(db, "fakebook")
    _owe(db, "otherbook")
    store.save(ct.WIDGET_ID, db)
    ct.apply_action("remove_contact", {"contactId": db["contacts"][0]["id"]})
    after = ct.load_db()
    assert sorted(_pending(after, "fakebook")) == ["fakebook/r0", "fakebook/r1"]
    assert _pending(after, "otherbook") == ["otherbook/x"]
    assert _pending(after, "telegram") == [], "a source only read was owed a deletion"


def test_a_source_whose_switch_is_off_is_owed_nothing(ct):
    from widgets import store
    db, _ = _fused("fakebook", 2)
    store.save(ct.WIDGET_ID, db)
    ct.apply_action("remove_contact", {"contactId": db["contacts"][0]["id"]})
    assert _pending(ct.load_db(), "fakebook") == []


@pytest.mark.parametrize("source", SOURCES)
def test_a_deletion_that_left_drops_the_resources_whatever_the_switch_says_at_restore(ct, source):
    """Whether a deletion left is a fact about the deletion, not about the switch when the row comes back: removed
    with the switch on, the queue spent by a pass, the switch off, restored → the row holds nothing of that source
    (an id kept for a person no longer there is refused on every pass and never created again)."""
    from widgets import store
    db, _ = _fused(source, 2)
    _owe(db, source)
    store.save(ct.WIDGET_ID, db)
    ct.apply_action("remove_contact", {"contactId": db["contacts"][0]["id"]})
    db = ct.load_db()
    st = db["sync"] if source == "google" else db["sources"][source]
    assert st["pendingDeletes"], "the removal was not owed"
    st["pendingDeletes"], st["out"] = [], False         # a pass deleted them at the source; then the switch went off
    store.save(ct.WIDGET_ID, db)
    assert ct.apply_action("restore_contact", {}).get("ok")
    assert [r for r in _held(ct.load_db()["contacts"][0], source) if r] == []


def test_a_restored_row_keeps_the_resources_of_a_source_only_read(ct):
    """A source the store never writes to deleted nothing there: its account stays on the row that comes back."""
    from widgets import store
    db, _ = _fused("fakebook", 2)
    _read(db, "telegram", [_person("telegram", "tg/7", "Persona 1 Apellido", "+34600000001", "")])
    assert len(db["contacts"]) == 1, db["contacts"]
    _owe(db, "fakebook")
    store.save(ct.WIDGET_ID, db)
    ct.apply_action("remove_contact", {"contactId": db["contacts"][0]["id"]})
    db = ct.load_db()
    db["sources"]["fakebook"]["pendingDeletes"] = []      # a pass deleted them at the source
    store.save(ct.WIDGET_ID, db)
    assert ct.apply_action("restore_contact", {}).get("ok")
    row = ct.load_db()["contacts"][0]
    assert _held(row, "telegram") == ["tg/7"], "a source only read lost its account"
    assert [r for r in _held(row, "fakebook") if r] == []
