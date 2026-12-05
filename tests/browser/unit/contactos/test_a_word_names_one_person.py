"""One word names one person (INI-083 H8): `set_alias` never writes a word another row already goes by.

A name on a card is what a send resolves by. A word that is ALREADY another row's name (its own, one another source
gave it, the one its chat shows) would make that name reach two people, and a message could go to the wrong one: the
door refuses it and says whose name it is. A word only LEARNED (his pick of a «which one?») never takes another row's
word from it; his own word for someone moves to the person he now means, as it would in his head.
"""
from __future__ import annotations

import pytest


@pytest.fixture
def card(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.contactos import data as d
    return d


def _add(card, name: str) -> str:
    return card.apply_action("add_contact", {"name": name})["result"]["contact"]["id"]


def _row(card, cid: str) -> dict:
    return next(c for c in card.load_db()["contacts"] if c["id"] == cid)


@pytest.mark.parametrize("source", ["his", "learned"])
@pytest.mark.parametrize("named, word", [("Tony Ferrán", "Antonio Ruiz"), ("Bea Lund", "Grace Hall")])
def test_a_word_that_is_another_rows_name_is_refused(card, source, named, word):
    target, holder = _add(card, named), _add(card, word)
    out = card.apply_action("set_alias", {"contactId": target, "alias": word, "source": source})
    assert out.get("ok") is False and holder in out["error"]
    assert not _row(card, target).get("aliases")
    from widgets import directory
    assert [h["id"] for h in directory.resolve(word, tolerant=False)] == [holder]


@pytest.mark.parametrize("word", ["la jefa", "the boss"])
def test_a_learned_word_never_takes_another_rows_word(card, word):
    a, b = _add(card, "Marta Vidal"), _add(card, "Laura Puig")
    assert card.apply_action("set_alias", {"contactId": a, "alias": word})["ok"]
    out = card.apply_action("set_alias", {"contactId": b, "alias": word, "source": "learned"})
    assert out.get("ok") is False and a in out["error"]
    assert word in _row(card, a)["aliases"] and not _row(card, b).get("aliases")


@pytest.mark.parametrize("word", ["la jefa", "the boss"])
def test_his_own_word_moves_and_a_free_word_lands(card, word):
    a, b = _add(card, "Marta Vidal"), _add(card, "Laura Puig")
    assert card.apply_action("set_alias", {"contactId": a, "alias": word})["ok"]
    assert card.apply_action("set_alias", {"contactId": b, "alias": word})["ok"]
    assert word in _row(card, b)["aliases"] and word not in (_row(card, a).get("aliases") or [])
    assert card.apply_action("set_alias", {"contactId": a, "alias": "Martita", "source": "learned"})["ok"]
    assert _row(card, a)["aliasSources"] == {"Martita": "learned"}
