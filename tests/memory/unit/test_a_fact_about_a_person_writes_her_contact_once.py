"""A fact about a person of his book is stamped with her contact; nothing the distiller reads is written on her card.

«Noemí es mi mujer», «mi hermano Pau tiene un taller»: the distiller reads every turn and says WHICH person a pill
names. The memory's writer resolves the name through the contacts resolver and, when exactly ONE contact is that
name, stamps the pill with her id — so `who()` finds her by everything the pill says. Nothing is written on the card:
a relation or another name the distiller reads is its deduction, not his act (INI-083 H8), and a card is what a send
resolves by. Who she is to him enters only by his own turn (`set_alias`). An ambiguous or unknown name stamps
nothing, and nobody is asked.

Two languages on purpose; a deduced name that is another contact's, and one that is nobody's.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from memory import db as memdb
from nucleo.memory_agent import contacts, ingest
from nucleo.memory_agent.processor import distill, distill_prompt
from tests.memory.unit._address_book import add, book  # noqa: F401 — `book` is the fixture


def _write(text: str, person: dict) -> dict:
    asyncio.run(ingest._write_atom({"text": text, "dest": "long", "kind": "fact", "person": person}, raw=text))
    row = memdb.get_db().query_one("SELECT meta FROM memories WHERE text=? ORDER BY id DESC", (text,))
    return json.loads(row["meta"])


def _contact(card, cid: str) -> dict:
    return next(c for c in card.load_db()["contacts"] if c["id"] == cid)


@pytest.mark.parametrize("named, text, relation, described", [
    ("Noemí Soler", "Noemí es su mujer.", "partner", "su mujer"),
    ("Pau Riera", "His brother Pau runs a garage.", "sibling", "his brother"),
])
def test_what_he_said_of_her_stamps_the_pill_and_never_writes_her_card(book, named, text, relation, described):
    from widgets import store
    cid = add(book, name=named)
    add(book, name="Marta Soler")
    rev = store.revision("contactos")
    meta = _write(text, {"name": named.split()[0], "relation": relation})
    assert meta["contact_id"] == cid
    assert store.revision("contactos") == rev, "the distiller's reading is never written on her card"
    assert _contact(book, cid)["relation"] == ""
    assert [w["contact_id"] for w in contacts.who(described)][:1] == [cid], "the stamped pill reaches her"


@pytest.mark.parametrize("named, deduced, other, text", [
    ("Tony Ferrán", "Antonio Ruiz", "Antonio Ruiz", "Cambia el teléfono de Tony."),
    ("Bea Lund", "Beatrice Cole", "", "Bea moved to Leeds."),
])
def test_a_name_the_distiller_deduced_never_reaches_her_card(book, named, deduced, other, text):
    """The distiller reads his turn and can deduce another name for her («Antonio» → «Tony»). A name on a card is
    what a send resolves by, so only his own act (`set_alias`) writes one: the pill is stamped, the card keeps its
    names — and the person the deduced name belongs to keeps it alone."""
    from widgets import directory
    cid = add(book, name=named)
    held = add(book, name=other) if other else ""
    meta = _write(text, {"name": named.split()[0], "relation": "", "known_as": deduced})
    assert meta["contact_id"] == cid
    c = _contact(book, cid)
    assert deduced not in (c.get("aliases") or []) and not c.get("aliasSources")
    if held:
        assert [h["id"] for h in directory.resolve(deduced, tolerant=False)] == [held]


def test_an_ambiguous_or_unknown_name_stamps_nothing_and_asks_nobody(book):
    add(book, name="Marc Puig"), add(book, name="Marc Vidal")
    assert "contact_id" not in _write("Marc es su compañero de trabajo.", {"name": "Marc"})
    assert "contact_id" not in _write("Iris is his cousin.", {"name": "Iris"})


def test_the_distiller_names_only_the_person():
    system = distill_prompt.messages("hola", {})[0]["content"]
    assert "{RELATIONS}" not in system and '"relation"' not in system and "known_as" not in system
    pill = distill._pill({"text": "Su hermana Lucía tiene una floristería.", "dest": "long", "kind": "fact",
                          "person": {"name": "Lucía", "relation": "sibling", "known_as": "Flores"}})
    assert pill["person"] == {"name": "Lucía"}
    assert distill._pill({"text": "Le gusta el pádel.", "dest": "long", "person": "x"})["person"] is None
