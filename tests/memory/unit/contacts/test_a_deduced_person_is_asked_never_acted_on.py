"""What his memory deduced never settles who an act goes to (INI-084, the hard rule «deduced never authorizes»).

Measured by the memory oracle (`actions.py`, 4/8): a send for «my sister», where his sister was known only from a
pill the distiller wrote and stamped with her contact, reached the worker as ONE person with «one person → use that
name». The door is `find_contact`: when no row carries his word, the people memory points at come back as
`match: "deduced"`, a question naming them even when there is only one. Once he names her so himself (`set_alias`,
his own turn) his word is on her row and the next lookup finds her by it: no second question.

ES and EN; a relation and a description. Invented people only.
Disarm: the memory fallback leaving `match` empty (the old «one person → use that name»), and this goes red.
"""
from __future__ import annotations

import pytest

from memory import db as memdb
from memory import embeddings as mememb

CASES = {
    "es": {"word": "mi hermana", "says": "Marta es su hermana.",
           "described": "la del curso de cerámica", "met": "Conoció a Inés Coll en el curso de cerámica."},
    "en": {"word": "my sister", "says": "Marta is his sister.",
           "described": "the woman from the pottery course", "met": "He met Ines Coll at the pottery course."},
}


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    mememb.reset()
    memdb.reset_db()
    memdb.get_db()
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "widgets"))
    from widgets.contactos import data as card
    yield card
    memdb.reset_db()
    mememb.reset()


def _add(card, name: str) -> str:
    return card.apply_action("add_contact", {"name": name, "kind": "person"})["result"]["contact"]["id"]


def _deduced(text: str, cid: str) -> None:
    """A pill as the distiller writes it: path llm, his voice as source, stamped with the one contact it named."""
    from memory import writer
    writer.insert_memory(text, kind="fact", level="long", meta={"source": "voice", "path": "llm", "contact_id": cid})


def _find(word: str) -> dict:
    from nucleo.request.send_contact import find_contact
    return find_contact(word)["result"]


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_person_known_only_by_a_deduction_is_asked_about(sandbox, lang):
    c = CASES[lang]
    marta = _add(sandbox, "Marta Ruiz")
    _deduced(c["says"], marta)
    got = _find(c["word"])
    assert got["match"] == "deduced" and [p["contact_id"] for p in got["people"]] == [marta], got
    assert "ask him" in got["note"] and "use that name" not in got["note"]


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_description_reached_through_memory_is_asked_about(sandbox, lang):
    c = CASES[lang]
    ines = _add(sandbox, "Inés Coll")
    _deduced(c["met"], ines)
    got = _find(c["described"])
    assert got.get("match") == "deduced" and len(got["people"]) == 1, got


@pytest.mark.parametrize("lang", ["es", "en"])
def test_once_he_names_her_himself_the_next_lookup_does_not_ask(sandbox, lang):
    c = CASES[lang]
    marta = _add(sandbox, "Marta Ruiz")
    _deduced(c["says"], marta)
    assert _find(c["word"])["match"] == "deduced"
    sandbox.apply_action("set_alias", {"contactId": marta, "alias": c["word"]})   # his answer, his own turn
    got = _find(c["word"])
    assert got["match"] == "one" and got["people"][0]["id"] == marta, got
