"""The messages card reports the mail folder and the group tab it shows, in the words its targets declare (RENDERED).

`mail_folder` and `open {tab}` changed the screen and nothing could confirm it: the card reported the folder by the
mailbox's own name («[Gmail]/Enviados») while the `folder` target names it by role («sent»), and it reported a group
open with no word for which of its tabs. Now the report says the folder by its role (else its name) and the group's
tab, the order's facts say the same, and each target's declared `done_when` is read true from the screen's report.
Real `widget.js`, the real reporter and door, the real verifier. Invented people.
Disarms (each seen red): the report's folder back to the mailbox name; the report without `tab`.
"""
from __future__ import annotations

import json
import pathlib
import time

from nucleo.circuit import verify
from voice import screens
from widgets import state, store
from tests.browser.unit.widgets.state_card import card_page, deliver, mount, posts, push  # noqa: F401
from tests.on_screen import show

import pytest

ENGINE = pathlib.Path(__file__).resolve().parents[4]
DEV = "desktop:aaa"
TARGETS = json.loads((ENGINE / "widgets/mensajeria/manifest.json").read_text())["protocol"]["targets"]


@pytest.fixture
def msg(tmp_path, monkeypatch):
    from widgets.mensajeria import data
    from connectors.messaging import store as msgstore
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    state._reset_for_tests()
    screens._reset_for_tests()
    import widgets.state_api  # noqa: F401 — the move listener
    db = data.load_db()
    db["platforms"] = {"whatsapp": {"status": "connected"}, "email": {"status": "connected"}}
    db.setdefault("mailbox", {})["folders"] = [{"name": "INBOX", "role": "inbox", "label": "INBOX"},
                                               {"name": "[Gmail]/Enviados", "role": "sent", "label": "Enviados"},
                                               {"name": "Facturas", "role": "", "label": "Facturas"}]
    store.save("mensajeria", db)
    msgstore.add_chats("whatsapp", {"chats": [{"chatId": "g1@g.us", "name": "Lighthouse trip", "kind": "group",
                                               "ts": time.time()}], "before": None})
    screens.attach(DEV)
    show({DEV: ["mensajeria"]})
    yield data
    state._reset_for_tests()
    screens._reset_for_tests()


def _shown(page, data) -> dict:
    push(page, {**data.view_data(), "_rev": state.stamp("mensajeria")})
    sent = posts(page)
    deliver("mensajeria", sent)
    return sent[-1]["patch"]


def _met(target: str, **args) -> bool | None:
    raw = json.dumps(TARGETS[target]["done_when"])
    for k, v in args.items():
        raw = raw.replace("{" + k + "}", v)
    return verify.check(json.loads(raw))


def test_the_folder_on_screen_is_reported_as_the_folder_target_names_it(msg, card_page):
    data = msg
    mount(card_page, "mensajeria", {**data.view_data(), "_rev": state.stamp("mensajeria")}, DEV)
    deliver("mensajeria", posts(card_page))
    for said, word in (("sent", "sent"), ("Enviados", "sent"), ("Facturas", "Facturas"), ("inbox", "inbox")):
        data.apply_action("mail_folder", {"folder": said})
        rep = _shown(card_page, data)
        assert rep["folder"] == word, f"«{said}» shown, reported as {rep['folder']!r}"
        assert _met("folder", folder=word) is True, f"the folder target's done_when not read true for {word!r}"


def test_the_group_tab_on_screen_is_reported_and_confirms_the_group_tab_target(msg, card_page):
    data = msg
    mount(card_page, "mensajeria", {**data.view_data(), "_rev": state.stamp("mensajeria")}, DEV)
    deliver("mensajeria", posts(card_page))
    data.apply_action("open", {"platform": "whatsapp", "chatId": "g1@g.us"})
    assert _shown(card_page, data)["tab"] == "chat"
    for tab in ("members", "files", "chat"):
        data.apply_action("open", {"tab": tab})
        rep = _shown(card_page, data)
        assert (rep["screen"], rep.get("tab")) == ("group", tab), rep
        assert _met("group_tab", tab=tab) is True, f"the group_tab target's done_when not read true for {tab!r}"
        other = "files" if tab != "files" else "members"
        assert _met("group_tab", tab=other) is False, f"{other!r} read as shown while {tab!r} is"


def test_an_inbox_category_is_not_reported_as_the_inbox(msg, card_page):
    """Promotions open: «open the inbox» is NOT met (it read as done before acting, and when the act failed); the
    Inbox as it opens (the provider's first category) is. Disarm (seen red): `shown_as` back to the role alone."""
    data = msg
    db = data.load_db()
    db["mailbox"]["categories"] = [{"key": "primary", "unread": 0}, {"key": "promotions", "unread": 0}]
    store.save("mensajeria", db)
    mount(card_page, "mensajeria", {**data.view_data(), "_rev": state.stamp("mensajeria")}, DEV)
    deliver("mensajeria", posts(card_page))
    data.apply_action("mail_folder", {"folder": "promotions"})
    rep = _shown(card_page, data)
    assert (rep["screen"], rep["folder"]) == ("mail", "promotions"), rep
    assert _met("folder", folder="inbox") is False, "Promotions on screen read as the inbox"
    data.apply_action("mail_folder", {"folder": "inbox"})
    rep = _shown(card_page, data)
    assert rep["folder"] == "inbox", rep
    assert _met("folder", folder="inbox") is True, "the Inbox on screen not read as the inbox"
