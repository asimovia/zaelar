"""Settings is left by the order that moves the card: a lens push or a conversation opened (RENDERED).

Settings is a card-only screen (`protocol.card_only`, the ⋯ «Más» mark): his tap opens it, and no act could close it —
`show_view` («vuelve a la lista»), `mail_folder`, `open` all moved the order and the card went on painting and
reporting `screen=settings`. Now the one door every lens change goes through (`selectPlatform`) leaves Settings, and
so does a conversation opened or closed by any order; his own repaint with the same data keeps it open.
Real `widget.js`, the real reporter. Invented people.
Disarms (each seen red): `selectPlatform` keeping Settings → the lens push stays on it; the open-conversation check
removed → `open` stays on it.
"""
from __future__ import annotations

import time

import pytest

from voice import screens
from widgets import state, store
from tests.browser.unit.widgets.state_card import card_page, click, mount, posts, push  # noqa: F401
from tests.on_screen import show

DEV = "desktop:aaa"


@pytest.fixture
def msg(tmp_path, monkeypatch):
    from widgets.mensajeria import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    state._reset_for_tests()
    screens._reset_for_tests()
    now = time.time()
    db = data.load_db()
    db["platforms"] = {"whatsapp": {"status": "connected"}}
    db["threads"] = {"whatsapp|irene": {"name": "Irene Sastre", "isGroup": False, "complete": True, "touched": now,
                                        "msgs": [{"id": "m1", "dir": "in", "who": "Irene Sastre", "body": "hola",
                                                  "ts": now - 60, "read": False}]}}
    db["active_chat"] = None
    store.save("mensajeria", db)
    screens.attach(DEV)
    show({DEV: ["mensajeria"]})
    yield data
    state._reset_for_tests()
    screens._reset_for_tests()


def _screen(page) -> str:
    """The screen the card last reported (a repaint that changes nothing sends nothing: the last word stands)."""
    for body in posts(page):
        page._said = body["patch"].get("screen", getattr(page, "_said", None))
    return page._said


def _in_settings(page, data) -> None:
    mount(page, "mensajeria", {**data.view_data(), "_rev": state.stamp("mensajeria")}, DEV)
    posts(page)
    click(page, ".mxmark[aria-label=Más]")
    assert _screen(page) == "settings" and page.locator(".settings").count() == 1


def _after(page, data, act: str, payload: dict) -> str:
    data.apply_action(act, payload)
    push(page, {**data.view_data(), "_rev": state.stamp("mensajeria")})
    return _screen(page)


def test_a_lens_push_leaves_settings(msg, card_page):
    data = msg
    _in_settings(card_page, data)
    push(card_page, {**data.view_data(), "_rev": state.stamp("mensajeria")})       # a repaint with nothing ordered
    assert _screen(card_page) == "settings", "a plain repaint closed what his hand opened"
    assert _after(card_page, data, "show_view", {"platform": "all"}) == "list"
    assert card_page.locator(".settings").count() == 0


def test_a_conversation_opened_by_an_order_leaves_settings(msg, card_page):
    data = msg
    _in_settings(card_page, data)
    assert _after(card_page, data, "open", {"platform": "whatsapp", "chatId": "irene"}) == "thread"
    assert card_page.locator(".settings").count() == 0
