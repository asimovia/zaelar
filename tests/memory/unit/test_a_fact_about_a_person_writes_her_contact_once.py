"""What he says about a person of his book is written on her contact ONCE, when the fact is written (V2-854 F3).

«Noemí es mi mujer», «mi hermano Pau tiene un taller que se llama Motos Pau»: the distiller already reads every
turn; it now says WHICH person a pill names and who she is to him (a value of the card's declared `relations`, never
a word list here). The memory's writer resolves the name through the contacts resolver and, when exactly ONE contact
is that name, writes the relation through the card's own door (`set_alias`) and stamps the pill with her contact id.
Never a NAME: what the distiller deduces is not what he said, and a name on a card is what a send resolves by. No model per send, no question to him: an ambiguous or unknown name writes nothing.

Two languages on purpose; a deduced name that is another contact's, and one that is nobody's.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from memory import db as memdb
from nucleo.memory_agent import ingest
from nucleo.memory_agent.processor import distill, distill_prompt
from tests.memory.unit._address_book import add, book  # noqa: F401 — `book` is the fixture


def _write(text: str, person: dict) -> dict:
    asyncio.run(ingest._write_atom({"text": text, "dest": "long", "kind": "fact", "person": person}, raw=text))
    row = memdb.get_db().query_one("SELECT meta FROM memories WHERE text=? ORDER BY id DESC", (text,))
    return json.loads(row["meta"])


def _contact(card, cid: str) -> dict:
    return next(c for c in card.load_db()["contacts"] if c["id"] == cid)


def test_a_relation_he_states_lands_on_the_one_contact_with_that_name(book):
    noemi = add(book, name="Noemí Soler")
    add(book, name="Marta Soler")
    meta = _write("Noemí es su mujer.", {"name": "Noemí", "relation": "partner"})
    assert meta["contact_id"] == noemi
    assert _contact(book, noemi)["relation"] == "partner"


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


def test_said_again_it_writes_nothing_new(book):
    from widgets import store
    noemi = add(book, name="Noemí Soler")
    _write("Noemí es su mujer.", {"name": "Noemí", "relation": "partner"})
    rev = store.revision("contactos")
    _write("Su mujer, Noemí, trabaja en Lleida.", {"name": "Noemí", "relation": "partner"})
    assert store.revision("contactos") == rev
    assert _contact(book, noemi)["relation"] == "partner"


def test_an_ambiguous_or_unknown_name_writes_nothing_and_asks_nobody(book):
    a, b = add(book, name="Marc Puig"), add(book, name="Marc Vidal")
    meta = _write("Marc es su compañero de trabajo.", {"name": "Marc", "relation": "colleague"})
    assert "contact_id" not in meta
    assert _contact(book, a)["relation"] == _contact(book, b)["relation"] == ""
    assert "contact_id" not in _write("Iris is his cousin.", {"name": "Iris", "relation": "family"})


def test_a_relation_outside_the_declared_vocabulary_is_never_written(book):
    jan = add(book, name="Jan Moll")
    meta = _write("Jan es su vecino.", {"name": "Jan", "relation": "neighbour"})
    assert meta["contact_id"] == jan and _contact(book, jan)["relation"] == ""


def test_the_distiller_names_the_person_with_the_cards_vocabulary():
    system = distill_prompt.messages("hola", {})[0]["content"]
    assert "{RELATIONS}" not in system and "partner" in system and "sibling" in system
    pill = distill._pill({"text": "Su hermana Lucía tiene una floristería.", "dest": "long", "kind": "fact",
                          "person": {"name": "Lucía", "relation": "sibling"}})
    assert pill["person"] == {"name": "Lucía", "relation": "sibling"}
    assert distill._pill({"text": "Le gusta el pádel.", "dest": "long", "person": "x"})["person"] is None
