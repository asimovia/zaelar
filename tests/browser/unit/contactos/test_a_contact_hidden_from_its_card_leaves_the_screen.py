"""A contact hidden (or deleted) from its own card leaves the screen — the card drops the open contact BEFORE it paints
the answer.

The card's hide button ran the action, re-rendered with the answer, and only THEN forgot the open contact. The answer
still carries the hidden row (`hidden_rows`, so a hide is undoable), so that paint found it and drew its card again,
now offering «Devolver al directorio»: he pressed «Ocultar» and the person stayed on screen. Delete only worked
because a deleted row is in neither pool. Rendered: the real `widget.js`, its real button, the app's real
`apply_action`. Invented people. Disarm: forget the open contact after the paint → the hidden person's card stays.
"""
from __future__ import annotations

import pytest

from widgets import state, store
from tests.browser.unit.widgets.state_card import card_page, mount  # noqa: F401

LUCIA, TOMAS = "Lucía Prados", "Tomás Ibarra"


@pytest.fixture
def d(tmp_path, monkeypatch):
    from widgets.contactos import data as d
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    for name in (LUCIA, TOMAS):
        assert d.apply_action("add_contact", {"name": name}).get("ok") is not False
    yield d
    state._reset_for_tests()


def _open(page, name):
    page.evaluate("(n) => [...document.querySelectorAll('.ctrow')].find(r => r.textContent.includes(n)).click()", name)
    page.wait_for_timeout(150)


def _press(page, label):
    page.evaluate("(t) => [...document.querySelectorAll('.ctdbar .ctdel')].find(b => b.textContent.includes(t)).click()",
                  label)
    page.wait_for_timeout(400)


@pytest.mark.parametrize("button", ["Ocultar", "Borrar"])
def test_a_contact_hidden_from_its_card_leaves_the_screen(d, card_page, button):
    mount(card_page, "contactos", {**d.view_data(), "_rev": state.stamp("contactos")}, "desktop:aaa", act=True)
    _open(card_page, LUCIA)
    assert card_page.locator(".ctdet").count() == 1
    _press(card_page, button)
    if button == "Ocultar":
        assert any(c["name"] == LUCIA and c.get("hidden") for c in d.load_db()["contacts"]), "the hide never ran"
    assert card_page.locator(".ctdet").count() == 0, f"{button}: the card still shows the contact it put away"
    names = card_page.evaluate("() => [...document.querySelectorAll('.ctrow .ctnm')].map(n => n.textContent)")
    assert names == [TOMAS], names


def test_a_contact_brought_back_from_the_hidden_shelf_leaves_the_shelf(d, card_page):
    lucia = next(c["id"] for c in d.load_db()["contacts"] if c["name"] == LUCIA)
    assert d.apply_action("hide_contact", {"contactId": lucia})["ok"]
    assert d.apply_action("show_view", {"hidden": True})["ok"]
    mount(card_page, "contactos", {**d.view_data(), "_rev": state.stamp("contactos")}, "desktop:aaa", act=True)
    _open(card_page, LUCIA)
    _press(card_page, "Devolver")
    assert not any(c.get("hidden") for c in d.load_db()["contacts"])
    assert card_page.locator(".ctdet").count() == 0, "the card still shows the contact it brought back"
