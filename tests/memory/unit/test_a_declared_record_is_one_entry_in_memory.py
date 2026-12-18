"""Any piece's records reach memory by DECLARING them, through one sync (INI-084 step 1).

The class: a piece's rows reached his memory only through a mirror written for the address book, and memory knew
that one piece by name (its kind kept out of recall and vectors, its lane). Now a collection declares `record` in
its manifest; the one sync (`nucleo/memory_agent/records.py`) keeps one entry per row, slot `<kind>:<id>`, written
when the piece saves; memory reads the declared KIND from its registry: no vector, its own lane, never his recall.

Varied: a piece the engine never saw (a reading list, in English) indexes by its declaration alone, with no hook.
Guarded: the floor (no number, no address) for every collection; a kind with `:`, a kind two collections declare,
a kind other rows already use, and a hook outside the widget's folder are refused; an entry never reaches HIM nor the
worker's dossier; the rows of a base written before this change ARE its entries (nothing rewritten); a piece that does
not answer keeps its entries; the sync names no widget.
Disarm: the lane condition dropping the registry (`not_entry_sql` → `1=1`), and the HIM/dossier test goes red.
"""
from __future__ import annotations

import asyncio
import pathlib

import pytest

from memory import db as memdb
from memory import record_kinds
from nucleo.memory_agent import records
from tests.memory.unit._address_book import add, book, contact_pills  # noqa: F401 — `book` is the fixture

_TITLE = "The Salt Road of Quillmere"
#: the kind of the piece the engine never saw: one NO real piece declares (stories declares `book` since #810, so a
#: fixture on `book` was refused as a second owner and indexed nothing). The fixture asserts it stays unowned.
KIND = "shelfitem"


def _shelf(record: dict) -> dict:
    return {"id": "reading", "collections": {"books": {"id": "bookId", "record": record}}}


@pytest.fixture
def shelf(book, monkeypatch):
    """The real catalog plus one piece the engine never saw, its rows held here."""
    from widgets import rows, runtime
    real_catalog, real_select, real_held = runtime.catalog, rows.select, rows.held
    owned = {str(((c or {}).get("record") or {}).get("kind") or "") for w in real_catalog()
             for c in ((w or {}).get("collections") or {}).values() if isinstance(c, dict)}
    assert KIND not in owned, ("the never-seen kind must be unowned by the real catalog", owned)
    held = {"decl": {"kind": KIND, "text": ["title", "author", "note"]},
            "books": [{"id": "b1", "title": _TITLE, "author": "Ines Varga", "note": "lent by ines@example.org"}]}
    monkeypatch.setattr(runtime, "catalog", lambda: real_catalog() + [_shelf(held["decl"])])
    monkeypatch.setattr(rows, "select", lambda w, c, where: held[c] if w == "reading" else real_select(w, c, where))
    monkeypatch.setattr(rows, "held", lambda w, c: held[c] if w == "reading" else real_held(w, c))
    return held


def _entry(slot: str) -> dict | None:
    got = memdb.get_db().query("SELECT text, kind FROM memories WHERE valid=1 AND slot=?", (slot,))
    return dict(got[0]) if got else None


def test_a_piece_the_engine_never_saw_indexes_by_its_declaration(shelf):
    assert records.sync()["written"] == 1
    e = _entry(f"{KIND}:b1")
    assert e and _TITLE in e["text"] and "Ines Varga" in e["text"] and e["kind"] == KIND
    assert "@" not in e["text"] and "example.org" not in e["text"]               # the floor, for every collection
    assert records.sync() == {"written": 0, "removed": 0, "pending": 0}
    shelf["books"].clear()
    assert records.sync()["removed"] == 1 and _entry(f"{KIND}:b1") is None


def test_an_entry_never_reaches_his_recall_him_nor_the_dossier(shelf):
    from memory import retriever
    from nucleo.conversation_host import memory_read
    from nucleo.memory_agent import dossier
    records.sync()
    own = retriever.search(_TITLE, lane=retriever.LANE_OWN, limit=10, expand=False)
    assert not [h for h in own if h["kind"] == KIND], own
    assert _TITLE not in memory_read._him(2000).text
    assert _TITLE not in asyncio.run(dossier.compose_context(_TITLE, budget=2000))
    lane = retriever.search(_TITLE, lane=f"record:{KIND}", limit=5, expand=False)
    assert lane and lane[0]["slot"] == f"{KIND}:b1"


@pytest.mark.parametrize("decl, why", [
    ({"kind": "bo:ok", "text": ["title"]}, "one lowercase word"),
    ({"kind": "contact", "text": ["title"]}, "already declared"),
    ({"kind": KIND, "by": "../contactos/record"}, "its own folder"),
])
def test_a_kind_two_owners_would_share_is_refused(shelf, decl, why):
    shelf["decl"] = decl
    records.refused.clear()
    records.sync()
    assert _entry(f"{KIND}:b1") is None and _entry("bo:ok:b1") is None and _entry("contact:b1") is None
    assert why in records.refused.get("reading.books", ""), records.refused


def test_a_kind_rows_of_his_memory_already_use_is_refused(shelf):
    from memory import writer
    writer.insert_memory("a note of his", kind="fact", level="long", slot=f"{KIND}:mine")
    records.refused.clear()
    assert "not its entries" in record_kinds.register(KIND, "reading.books")
    assert records.sync()["written"] == 0


def test_the_rows_of_a_base_written_before_are_its_entries(book, monkeypatch):
    """The address book's lines from before this change ARE its entries: same slot, same text, nothing rewritten."""
    from widgets.contactos import record
    monkeypatch.setattr(records, "touched", lambda widget: None)
    lucia = add(book, name="Lucía Ferrer", group="Curso de guitarra", phone="+34 611 222 333")
    from memory import writer
    from widgets import rows
    old = record.entries(rows.select("contactos", "contacts", None))[0]
    writer.insert_memory(old["text"], kind="contact", level="long", slot=f"contact:{lucia}",
                         meta={"source": "contacts", "contact_id": lucia})
    record_kinds.forget()
    assert records.sync() == {"written": 0, "removed": 0, "pending": 0}
    assert len(contact_pills()) == 1


def test_a_piece_that_does_not_answer_keeps_its_entries(book, monkeypatch):
    add(book, name="Odile Varga")
    assert len(contact_pills()) == 1
    from widgets import hooks
    monkeypatch.setattr(hooks, "call", lambda *a, **k: hooks.NONE)
    assert records.sync() == {"written": 0, "removed": 0, "pending": 0}
    assert len(contact_pills()) == 1


def test_the_sync_names_no_widget():
    """Ratchet: what a piece keeps is declared by the piece; the sync reads declarations and knows no widget."""
    src = pathlib.Path(records.__file__).read_text(encoding="utf-8")
    widgets = pathlib.Path(records.__file__).parents[2] / "widgets"
    named = [d.name for d in widgets.iterdir() if d.is_dir() and not d.name.startswith(("_", "."))
             and (d / "manifest.json").exists() and (f'"{d.name}"' in src or f"'{d.name}'" in src or f"{d.name}." in src)]
    assert named == [], named
