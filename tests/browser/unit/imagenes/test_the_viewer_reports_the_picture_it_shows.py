"""The image viewer says which picture each screen shows and whether its slideshow runs (V2-884 C8 step 5).

The slideshow advances on its own (each screen arms its own shot of `next`), so «which one is on screen now?» is a
screen's answer, not the store's. The card says `shown` (1-based, 0 = none), its `title` and `slideshow` after every
paint; `select`/`next`/`previous` and a new set are `?ordered` on each screen until it acks. Two screen pairs; the
rendered card through the real reporter into the real door. Invented pictures. Disarms (named in the test): the card
that never reports → a line nothing confirms; `shown` following only the index → a new set reads as the old picture.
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
PICS = [{"title": "Faro al amanecer", "url": "/widgets/imagenes/asset/a.png", "site": "example.test"},
        {"title": "Puerto de noche", "url": "/widgets/imagenes/asset/b.png", "site": "example.test"},
        {"title": "Playa vacía", "url": "/widgets/imagenes/asset/c.png", "site": "example.test"}]


@pytest.fixture
def viewer(tmp_path, monkeypatch):
    from server import canvas_api
    from widgets.imagenes import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    screens._reset_for_tests()
    store.save("imagenes", {**data._load(), "title": "Costa", "items": PICS, "i": 0, "set_seq": 1})

    def on(a, b):
        for d in (a, b):
            screens.attach(d)
        show({a: ["imagenes"], b: ["imagenes"]})
    yield data, on
    state._reset_for_tests()
    screens._reset_for_tests()


def _say(dev, n, full=False, **fields):
    return state.report("imagenes", {"dev": dev, "mount": "m1", "n": n, "full": full or n == 1, "patch": fields,
                                     "ack": state.stamp("imagenes")})[0]


def test_the_viewer_declares_its_state_and_it_is_shared():
    man = json.loads((ENGINE / "widgets/imagenes/manifest.json").read_text())
    assert man["screens"] == "shared" and state_decl.problem(man) is None and "adopt" not in json.dumps(man["state"])


@pytest.mark.parametrize("a,b", PAIRS)
def test_two_screens_each_its_picture_and_a_move_waits_for_each_ack(viewer, a, b):
    data, on = viewer
    on(a, b)
    assert unconfirmed(state_render.clause("imagenes"))
    assert _say(a, 1, shown=1, title=PICS[0]["title"], slideshow=False) == 200
    assert _say(b, 1, shown=3, title=PICS[2]["title"], slideshow=True) == 200
    assert state_render.clause("imagenes", dev=a).endswith(f': shown=1, title="{PICS[0]["title"]}"')
    assert state_render.clause("imagenes", dev=b).endswith(f': shown=3, title="{PICS[2]["title"]}", slideshow (stop: slideshow_stop)')
    assert data.apply_action("next", {}).get("ok") is not False
    for d in (a, b):
        assert "shown=?ordered" in state_render.clause("imagenes", dev=d), f"next read as shown on {d}"
    assert _say(a, 2, full=True, shown=2, title=PICS[1]["title"], slideshow=False) == 200
    assert "?ordered" not in state_render.clause("imagenes", dev=a)
    assert "shown=?ordered" in state_render.clause("imagenes", dev=b), "one screen's ack confirmed the other"
    db = data._load(); db.update(items=PICS[::-1], i=1, set_seq=2); store.save("imagenes", db)   # a new set, same index
    assert "shown=?ordered" in state_render.clause("imagenes", dev=a), "a new set read as the old picture"


def test_the_rendered_viewer_says_its_picture_through_the_door(viewer, card_page):
    data, on = viewer
    a, b = PAIRS[0]
    on(a, b)
    mount(card_page, "imagenes", {**data.view_data(), "_rev": state.stamp("imagenes")}, a)
    sent = posts(card_page)
    assert sent and sent[0]["full"] and sent[0]["patch"] == {"shown": 1, "title": PICS[0]["title"], "slideshow": False}
    deliver("imagenes", sent)
    data.apply_action("select", {"url": PICS[2]["url"]})
    push(card_page, {**data.view_data(), "_rev": state.stamp("imagenes")})
    deliver("imagenes", posts(card_page))
    assert state_render.clause("imagenes", dev=a).endswith(f': shown=3, title="{PICS[2]["title"]}"'), \
        state_render.clause("imagenes", dev=a)
    after = state_render.clause("imagenes", dev=a)                       # the dust settles (step-5 audit P1-1)
    settle(card_page, "imagenes")
    assert state_render.clause("imagenes", dev=a) == after, "a previous paint spoke after the last one"


def test_the_slideshow_is_what_this_screen_runs(viewer, card_page):
    """Step-5 audit P3: `slideshow` said the ORDER (`auto`), but the next shot is armed only while the agent runs — with
    it stopped the line said `slideshow` over a still picture. The card says what it armed."""
    data, on = viewer
    a, b = PAIRS[0]
    on(a, b)
    db = data._load(); db.update(auto=True, every_s=30); store.save("imagenes", db)
    mount(card_page, "imagenes", {**data.view_data(), "_rev": state.stamp("imagenes")}, a)
    settle(card_page, "imagenes")
    assert state_render.clause("imagenes", dev=a).endswith(", slideshow (stop: slideshow_stop)"), state_render.clause("imagenes", dev=a)
    card_page.evaluate("() => { window.__ctx.running = false; }")                    # the agent stopped
    push(card_page, {**data.view_data(), "_rev": state.stamp("imagenes")})
    settle(card_page, "imagenes")
    assert "slideshow" not in state_render.clause("imagenes", dev=a), state_render.clause("imagenes", dev=a)


def test_select_twice_needs_the_requested_picture_on_this_screen(viewer):
    from nucleo.circuit import spec, verify
    data, on = viewer
    a, b = PAIRS[0]
    on(a, b)
    screens.begin_turn(a)
    payload = {"url": PICS[1]["url"]}
    goal = spec.render("imagenes", "select", payload)
    assert data.apply_action("select", payload)["ok"]
    assert _say(b, 1, shown=2) == 200 and verify.check(goal) is not True
    assert _say(a, 1, shown=1) == 200 and verify.check(goal) is not True
    assert _say(a, 2, shown=2) == 200 and verify.check(goal) is True
    again = spec.render("imagenes", "select", payload)
    assert data.apply_action("select", payload)["ok"] and verify.check(again) is True
    store.save("imagenes", {**data._load(), "items": list(reversed(PICS[:2])), "set_seq": 2})
    assert _say(a, 3, shown=2) == 200 and verify.check(again) is not True


def test_clear_then_add_never_reuses_a_selection(viewer):
    from nucleo.circuit import spec, verify
    data, on = viewer
    a, b = PAIRS[0]
    on(a, b)
    screens.begin_turn(a)
    old = spec.render("imagenes", "select", {"url": PICS[0]["url"]})
    assert _say(a, 1, shown=1) == 200 and verify.check(old) is True
    assert data.apply_action("clear")["ok"]
    assert verify.check(old) is not True
    assert data.apply_action("add", {"items": [PICS[1]]})["ok"]
    new = spec.render("imagenes", "select", {"url": PICS[1]["url"]})
    assert verify.check(new) is not True
    assert _say(a, 2, full=True, shown=1) == 200
    assert verify.check(old) is not True and verify.check(new) is True
