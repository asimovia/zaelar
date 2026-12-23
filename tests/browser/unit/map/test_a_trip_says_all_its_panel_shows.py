"""A trip says everything its panel shows (operator, 2026-12-22: with the route on, the manager read only the destination
and the turn — not the distance or time left, nor the arrival, though the screen showed them).

The class: what a widget paints and what it declares as its state were two lists, the second short. Now the panel's
trip is ONE object (`guidance.show`): it paints the panel and it is the state the map reports (`state.report`:
destination, the next turn and how far, the road, distance and time left, the arrival), so `read_widget map` carries
what he can ask about. Disarm: the panel's object not reported (the fields rest) → red.
"""
from __future__ import annotations

import pytest

from voice import screens
from widgets import state, state_render, store
from tests.browser.unit.widgets.state_card import card_page, mount, settle  # noqa: F401
from tests.on_screen import show

DEV = "mobile:nav"


@pytest.fixture
def on_screen(tmp_path, monkeypatch):
    from widgets.map import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    screens._reset_for_tests()
    store.save("map", {**data._load(), "places": []})
    screens.attach(DEV)
    show({DEV: ["map"]})
    yield
    state._reset_for_tests()
    screens._reset_for_tests()


def test_read_widget_map_carries_the_distance_and_time_left(on_screen, card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""() => {
      window.fix = null;
      window.__ctx.screen = async () => 'mobile:nav';
      window.__ctx.fullscreen = () => {};
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async () => ({ok:true, distance:2200, duration:1500, steps:[
        {type:'depart', name:'w_Calle Uno', points:[[1,2],[1,2.01]]},
        {type:'turn', modifier:'right', name:'w_Calle Dos', points:[[1,2.01],[1.01,2.01]]},
        {type:'arrive', name:'', points:[[1.01,2.01]]}
      ]});
      window.__mod.render(document.getElementById('w'),
        {places:[], guidance:{name:'w_Zaragoza', lat:2.01, lon:1.01, trip:'a', dev:'mobile:nav'}}, window.__ctx);
    }""")
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2,lon:1,accuracy:4})")
    pg.wait_for_selector(".mapguide[data-phase=guiding]", timeout=2000)
    panel = pg.evaluate("""() => [...document.querySelectorAll('.maparrival b, .maparrival time')]
      .map(e => e.textContent.trim())""")
    settle(pg, "map")
    fields = state_render.read("map", dev=DEV)["surfaces"][0]["fields"]
    assert fields["navigation"] == "guiding" and fields["destination"] == "w_Zaragoza", fields
    assert fields["road"] == "w_Calle Uno" and fields["turn_in"], fields
    assert fields["arrival"] in panel and fields["remaining_time"] in panel and fields["remaining_distance"] in panel, \
        (fields, panel)                      # the state is what the panel shows, one source
    from nucleo.conversation_host import tools_read
    text = tools_read._widget({"widget": "map", "question": "w_how long is left?"}).data["text"]
    assert fields["remaining_time"] in text and fields["remaining_distance"] in text, text
