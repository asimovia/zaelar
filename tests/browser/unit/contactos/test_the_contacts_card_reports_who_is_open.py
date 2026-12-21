"""The contacts card says WHOSE card is open on each screen — never the last order (V2-884 step 3, contactos).

A shared app: the computer can hold one person's card open while the phone reads the list. The brain could only read
the last push (`view.sel`) and speak it as what was on screen. Now the card says `selected` (the name it shows, "" =
none) after every paint, with the revision it applied; an order that moves the view (`show_contact`, a filter) leaves
it `?ordered` on every screen until each acks it. The rendered card (the real `widget.js`, the real reporter) feeds the
real door. Invented people. Disarms (named in the test): the card that never reports → a line nothing confirms; a field
that follows no order → an order reads as confirmed.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from voice import screens
from widgets import state, state_decl, state_render, store
from tests.browser.unit.widgets.state_card import card_page, deliver, mount, posts, push, settle  # noqa: F401
from tests.on_screen import show, unconfirmed

ENGINE = pathlib.Path(__file__).resolve().parents[4]
PAIRS = [("desktop:aaa", "mobile:bbb"), ("desktop:aaa", "desktop:bbb")]
LUCIA, TOMAS = "Lucía Prados", "Tomás Ibarra"


@pytest.fixture
def ct(tmp_path, monkeypatch):
    from server import canvas_api
    from widgets.contactos import data as d
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    screens._reset_for_tests()
    import widgets.state_api  # noqa: F401 — the move listener
    for name in (LUCIA, TOMAS):
        assert d.apply_action("add_contact", {"name": name}).get("ok") is not False

    def on(a, b):
        for dev in (a, b):
            screens.attach(dev)
        show({a: ["contactos"], b: ["contactos"]})
    yield d, on
    state._reset_for_tests()
    screens._reset_for_tests()


def _id(d, name):
    return next(c["id"] for c in d.load_db()["contacts"] if c["name"] == name)


def _say(dev, n, full=False, **fields):
    fields = {"screen": "contact" if fields.get("selected") else "list", **fields}   # the screen it drew, beside
    return state.report("contactos", {"dev": dev, "mount": "m1", "n": n, "full": full or n == 1, "patch": fields,
                                      "ack": state.stamp("contactos")})[0]


def test_contactos_declares_its_state_and_it_is_shared():
    man = json.loads((ENGINE / "widgets/contactos/manifest.json").read_text())
    assert man["screens"] == "shared" and state_decl.problem(man) is None
    assert "adopt" not in json.dumps(man["state"]), "a shared app never adopts (C10 A3)"


@pytest.mark.parametrize("a,b", PAIRS)
def test_two_screens_each_says_whose_card_is_open(ct, a, b):
    d, on = ct
    on(a, b)
    assert unconfirmed(state_render.clause("contactos"))
    assert _say(a, 1, selected=LUCIA) == 200 and _say(b, 1, selected="") == 200
    assert state_render.clause("contactos", dev=a).endswith(f': selected="{LUCIA}", screen=contact')
    assert state_render.clause("contactos", dev=b).endswith(": at rest"), "no card open must read as rest"
    from widgets import read as widget_read
    assert f'selected="{LUCIA}"' in widget_read.read("contactos")
    assert d.apply_action("show_contact", {"contactId": _id(d, TOMAS)}).get("ok") is True
    for dev in (a, b):
        assert "selected=?ordered" in state_render.clause("contactos", dev=dev), \
            f"show_contact read as confirmed on {dev}"
    assert _say(a, 2, full=True, selected=TOMAS) == 200
    assert state_render.clause("contactos", dev=a).endswith(f': selected="{TOMAS}", screen=contact')
    assert "selected=?ordered" in state_render.clause("contactos", dev=b), "one screen's ack confirmed the other"


def test_the_rendered_card_says_who_is_open_through_the_door(ct, card_page):
    d, on = ct
    a, b = PAIRS[0]
    on(a, b)
    data = {**d.view_data(), "_rev": state.stamp("contactos")}
    mount(card_page, "contactos", data, a)
    sent = posts(card_page)
    assert len(sent) == 1 and sent[0]["full"] and sent[0]["ack"] == data["_rev"] and sent[0]["patch"] == {"selected": "", "screen": "list", "selected_id": "", "visible_ids": [_id(d,LUCIA), _id(d,TOMAS)]}
    deliver("contactos", sent)
    assert state_render.clause("contactos", dev=a).endswith(": visible_ids=2 rows")

    card_page.evaluate("(n) => [...document.querySelectorAll('.ctrow')].find(r => r.textContent.includes(n)).click()",
                       LUCIA)
    card_page.wait_for_timeout(200)
    sent = posts(card_page)
    assert len(sent) == 1 and not sent[0]["full"] and sent[0]["patch"] == {"selected": LUCIA, "screen": "contact", "selected_id": _id(d, LUCIA)}, sent
    deliver("contactos", sent)

    d.apply_action("show_contact", {"contactId": _id(d, TOMAS)})                       # the voice
    pushed = {**d.view_data(), "_rev": state.stamp("contactos")}
    push(card_page, pushed)
    sent = posts(card_page)
    assert sent and sent[-1]["full"] and sent[-1]["ack"] == pushed["_rev"] and sent[-1]["patch"] == {"selected": TOMAS, "screen": "contact", "selected_id": _id(d, TOMAS)}
    deliver("contactos", sent)
    assert state_render.clause("contactos", dev=a).endswith(
        f': selected_id="{_id(d, TOMAS)}", selected="{TOMAS}", screen=contact')
    after = state_render.clause("contactos", dev=a)                       # the dust settles (step-5 audit P1-1)
    settle(card_page, "contactos")
    assert state_render.clause("contactos", dev=a) == after, "a previous paint spoke after the last one"


@pytest.mark.parametrize("target", ["contact", "members"])
def test_only_the_requested_row_confirms_the_view(ct, card_page, target):
    from nucleo.circuit import spec, verify
    from widgets import runtime

    d, on = ct
    dev, other = PAIRS[0]
    on(dev, other)
    db = d.load_db()
    first, second = db["contacts"][:2]
    first["name"] = second["name"] = "Example"
    if target == "contact":
        assert spec.render("contactos", "show_contact_members", {"contactId": first["id"]}) is None
    if target == "members":
        for row in (first, second):
            row.update(kind="group", members=[])
    first["aliases"] = ["ExampleAlias"]
    db["merged"] = {"c900": {"into": first["id"]}}
    store.save("contactos", db)
    via = runtime.get("contactos")["protocol"]["targets"][target]
    action = via["via"]
    payload = {via["args"]["id"]: first["id"]}
    goal = spec.render("contactos", action, payload)
    assert goal == spec._fill(via["done_when"], payload)
    from nucleo.conversation_host import acts_widget
    resolved = acts_widget._widget_target({"widget": "contactos", "action": action,
                                          "payload": {"contactId": "ExampleAlias"}})
    assert spec.render(*resolved) == goal
    assert goal and "Example" not in json.dumps(goal)
    assert spec.render("contactos", action, {"contactId": "c900"}) == goal
    d.apply_action(action, {"contactId": second["id"]})
    mount(card_page, "contactos", {**d.view_data(), "_rev": state.stamp("contactos")}, dev)
    deliver("contactos", posts(card_page))
    assert verify.check(goal) is False
    assert d.apply_action(action, {"contactId": "c900"})["ok"]
    assert verify.check(goal) is None
    push(card_page, {**d.view_data(), "_rev": state.stamp("contactos")})
    deliver("contactos", posts(card_page))
    assert verify.check(goal) is True


def test_an_unnamed_row_keeps_its_label_and_is_distinct_from_no_selection(ct, card_page):
    d, on = ct
    dev, other = PAIRS[0]
    on(dev, other)
    db = d.load_db()
    db["contacts"][0].update(id="none", name="")
    store.save("contactos", db)
    assert d.apply_action("show_contact", {"contactId": "none"})["ok"]
    mount(card_page, "contactos", {**d.view_data(), "_rev": state.stamp("contactos")}, dev)
    assert posts(card_page)[-1]["patch"] == {"screen": "contact", "selected": "none", "selected_id": "none"}


def test_a_filtered_directory_uses_the_printed_order_of_this_screen(ct, card_page, monkeypatch):
    from widgets import refs
    d, on = ct
    dev, other = PAIRS[0]
    on(dev, other)
    first, second = _id(d, LUCIA), _id(d, TOMAS)
    mount(card_page, "contactos", {**d.view_data(), "_rev": state.stamp("contactos")}, dev)
    deliver("contactos", posts(card_page))
    card_page.locator(".ctsearch input").fill("Ibarra")
    card_page.wait_for_timeout(180)
    sent = posts(card_page)
    assert sent[-1]["patch"]["visible_ids"] == [second] and "Ibarra" not in json.dumps(sent)
    deliver("contactos", sent)
    assert _say(other, 1, visible_ids=[first, second]) == 200
    for screen, expected in ((dev, second), (other, first)):
        monkeypatch.setattr(screens, "current", lambda: screen)
        got = refs.resolve_ids("contactos", "show_contact", {}, pos=1)
        assert got.ok and got.payload["contactId"] == expected
    monkeypatch.setattr(screens, "current", lambda: dev)
    assert not refs.resolve_ids("contactos", "show_contact", {}, pos=2).ok
    card_page.locator(".ctsearch input").fill("w_nothing")
    card_page.wait_for_timeout(180)
    deliver("contactos", posts(card_page))
    assert not refs.resolve_ids("contactos", "show_contact", {}, pos=1).ok


def test_invalid_or_duplicate_positions_do_not_reuse_the_previous_order(ct, monkeypatch):
    from widgets import refs
    d, on = ct
    dev, other = PAIRS[0]
    on(dev, other)
    monkeypatch.setattr(screens, "current", lambda: dev)
    row = _id(d, TOMAS)
    assert _say(dev, 1, visible_ids=[row]) == 200
    assert refs.resolve_ids("contactos", "show_contact", {}, pos=1).ok
    for n, ids in enumerate(([row, row], [row, " "], list(map(str, range(121)))), 2):
        assert _say(dev, n, visible_ids=ids) == 200
        assert not refs.resolve_ids("contactos", "show_contact", {}, pos=1).ok


def test_a_removed_contact_does_not_transfer_its_position(ct, monkeypatch):
    from widgets import refs
    d, on = ct
    dev, other = PAIRS[0]
    on(dev, other)
    monkeypatch.setattr(screens, "current", lambda: dev)
    rows = [_id(d, LUCIA), _id(d, TOMAS)]
    assert _say(dev, 1, visible_ids=rows) == 200
    db = d.load_db()
    db["contacts"] = [c for c in db["contacts"] if c["id"] != rows[1]]
    store.save("contactos", db)
    assert not refs.resolve_ids("contactos", "show_contact", {}, pos=2).ok
