"""A word on a card that is ANOTHER person's name today is shown for him to decide — never removed for him (INI-083 H8
n1).

Before one word named one person (#568), the memory's distiller wrote aliases it had deduced, and `aliasSources =
"learned"` cannot tell those from his pick of a «which one?». What is already written is not cleaned behind his back:
`naming_actions.held_words` lists every word of a row that is another row's name, the card's data carries it
(`aliasHeldBy`), the card marks that chip with its declared line, and he removes it with the `set_alias remove` that
exists. Nothing else changes.

Disarms (each turns this red): drop `aliasHeldBy` from the view → the card has nothing to mark; read only learned
words → his own stale word is never shown; remove the word while listing → his card loses it without his word.
"""
from __future__ import annotations

import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[4]


@pytest.fixture
def card(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.contactos import data as d
    return d


def _add(card, name: str) -> str:
    return card.apply_action("add_contact", {"name": name})["result"]["contact"]["id"]


def _written_before_the_gate(card, cid: str, word: str, source: str) -> None:
    db = card.load_db()
    row = next(c for c in db["contacts"] if c["id"] == cid)
    row["aliases"] = list(row.get("aliases") or []) + [word]
    if source == "learned":
        row["aliasSources"] = {**(row.get("aliasSources") or {}), word: "learned"}
    card.store.save(card.WIDGET_ID, db)


@pytest.mark.parametrize("source", ["learned", "his"])
@pytest.mark.parametrize("named, other, word", [("Tony Baker", "Anthony Cruz", "Anthony Cruz"),
                                                ("Toni Vidal", "Antonio Ruiz", "Antonio Ruiz")])
def test_a_stale_word_is_listed_on_its_card_and_kept(card, source, named, other, word):
    target, holder = _add(card, named), _add(card, other)
    _written_before_the_gate(card, target, word, source)
    held = card.view_data()["aliasHeldBy"]
    assert held == {target: {word: {"id": holder, "name": other}}}
    row = next(c for c in card.load_db()["contacts"] if c["id"] == target)
    assert word in row["aliases"]                                   # listed, never removed for him


@pytest.mark.parametrize("word", ["la jefa", "the boss"])
def test_a_word_that_names_nobody_else_is_not_listed(card, word):
    a = _add(card, "Marta Vidal")
    _add(card, "Laura Puig")
    assert card.apply_action("set_alias", {"contactId": a, "alias": word})["ok"]
    assert card.view_data()["aliasHeldBy"] == {}


def test_he_decides_with_the_remove_that_exists(card):
    target, _holder = _add(card, "Tony Baker"), _add(card, "Anthony Cruz")
    _written_before_the_gate(card, target, "Anthony Cruz", "learned")
    assert card.apply_action("set_alias", {"contactId": target, "alias": "Anthony Cruz", "remove": True})["ok"]
    assert card.view_data()["aliasHeldBy"] == {}


def test_the_card_marks_it_with_its_declared_line_in_each_language():
    js = (ROOT / "widgets/contactos/js/people.js").read_text(encoding="utf-8")
    assert "data.aliasHeldBy" in js and 'tt("alias_held_hint", {name: h.name}' in js
    for code in ("es", "en"):
        pack = json.loads((ROOT / f"i18n/genesis/{code}/ui.json").read_text(encoding="utf-8"))
        assert "{name}" in pack["widgets.contactos.alias_held_hint"]
