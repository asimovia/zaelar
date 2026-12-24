"""«Silence the navigation instructions» silences the route, not the agent (operator, 2026-12-22: with the map guiding
full screen, the whole agent went mute; he means what he is looking at).

Two levels. The owner: the map declares the route's own voice (`mute_guidance` / `unmute_guidance`): its turns stop
being said, the route keeps guiding, and the panel shows and reports `muted`. The resolution, once for every widget:
FRONT tells the model his request goes to the widget in front before its own controls or any act of the whole agent.
Disarms: the announcement ignores `muted`; FRONT's line without the agent's controls.
"""
from __future__ import annotations

import pytest

from voice import screens
from widgets import runtime, state, state_render, store, validator_protocol
from tests.browser.unit.widgets.state_card import card_page, mount, push, settle  # noqa: F401
from tests.on_screen import show

DEV = "mobile:nav"


@pytest.fixture
def mapa(tmp_path, monkeypatch):
    from widgets.map import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(data, "_location_on", lambda: True)
    state._reset_for_tests()
    screens._reset_for_tests()
    store.save("map", {**data._load(), "places": []})
    screens.attach(DEV)
    show({DEV: ["map"]})
    yield data
    state._reset_for_tests()
    screens._reset_for_tests()


def test_the_map_declares_its_routes_voice():
    acts = validator_protocol.class_of(runtime.get("map"))
    assert acts.get("mute_guidance") == {"set"} and acts.get("unmute_guidance") == {"set"}, acts


def test_a_muted_route_guides_without_saying_its_turns(mapa, monkeypatch):
    from nucleo.pulse import say_soon
    said = []
    monkeypatch.setattr(say_soon, "notify_soon", lambda text, **k: said.append(text) or True)
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    trip = store.load("map")["guidance"]["trip"]
    turn = {"trip": trip, "route": "r1", "dev": DEV, "text": "w_turn right"}
    assert mapa.apply_action("mute_guidance", {})["muted"] is True
    assert mapa.apply_action("announce", {**turn, "step": 1})["ok"] and said == [], "a muted route said its turn"
    assert store.load("map")["guidance"]["trip"] == trip, "muting stopped the route"
    alert = {**turn, "step": 9, "kind": "alert", "text": "w_car stopped ahead"}
    assert mapa.apply_action("announce", alert)["ok"] and said == ["w_car stopped ahead"], "his silence called an alert"
    assert mapa.apply_action("announce", {**turn, "kind": "w_other"})["error"] == "unknown_kind"
    assert mapa.apply_action("unmute_guidance", {})["muted"] is False
    assert mapa.apply_action("announce", {**turn, "step": 2})["ok"] and said[-1] == "w_turn right"


def test_the_map_declares_which_announcements_its_silence_calls():
    kinds = runtime.get("map")["actions"]["announce"]["kinds"]
    assert kinds == {"guidance": {"silenced_by": "muted"}, "alert": {}, "place": {"silenced_by": "muted"}}, kinds


def test_the_panel_shows_and_reports_muted(mapa, card_page):
    pg = card_page
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""() => {
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.taps = [];
      window.__ctx.action = async (a) => (window.taps.push(a), {ok:true, distance:220, duration:60, steps:[
        {type:'depart', name:'Road', points:[[1,2],[1,2.001]]},
        {type:'turn', modifier:'right', name:'Park', points:[[1,2.001],[1.001,2.001]]},
        {type:'arrive', name:'', points:[[1.001,2.001]]}]});
    }""")
    push(pg, {**mapa.view_data(), "_rev": state.stamp("map")})
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2,lon:1,accuracy:4})")
    settle(pg, "map")
    assert state_render.read("map", dev=DEV)["surfaces"][0]["fields"]["muted"] is False
    pg.click(".mapvoice")                                       # his tap: the same door as his words
    pg.wait_for_function("() => window.taps.includes('mute_guidance')", timeout=2000)
    mapa.apply_action("mute_guidance", {})
    push(pg, {**mapa.view_data(), "_rev": state.stamp("map")})
    settle(pg, "map")
    assert pg.evaluate("() => document.querySelector('.mapguide').dataset.muted") == "true"
    assert pg.evaluate("() => document.querySelector('.mapvoice').textContent") == "🔇"
    fields = state_render.read("map", dev=DEV)["surfaces"][0]["fields"]
    assert fields["muted"] is True and fields["navigation"] == "guiding", fields
    assert fields["screen"] == "route", "a trip on the panel is the route's screen, where its voice is offered"


def test_front_puts_the_widget_in_front_before_the_agents_own_controls(monkeypatch):
    from nucleo.conversation_host import memory_read
    monkeypatch.setattr(memory_read, "front_card", lambda: "map")
    monkeypatch.setattr(memory_read, "widget_facts", lambda wid, **k: {"actions": ["mute_guidance"], "fields": "",
                                                                       "holds": ""})
    line = memory_read._front()
    assert "before your own controls" in line and "any act of the whole agent" in line, line


def test_the_maps_voice_takes_the_agents_own_mute_and_unmute():
    from widgets import actions
    both = {"mute": "mute_guidance", "unmute": "unmute_guidance"}
    assert actions.taken_controls("map", "route") == actions.taken_controls("map") == both
    assert actions.taken_controls("map", "places") == {}, "with no route its voice is not offered: his agent's"
    assert actions.taken_controls("") == {}


def test_every_control_a_widget_takes_is_one_of_the_agents_own():
    """A `takes_control` names an act of `agent_controls` (`self_controls.ACTS`): a misspelt one takes nothing."""
    from nucleo.acts import self_controls
    from widgets import runtime
    taken = {(w, n, s["takes_control"]) for w in (c["id"] for c in runtime.catalog()) for n, s in
             ((runtime.get(w) or {}).get("actions") or {}).items() if isinstance(s, dict) and "takes_control" in s}
    assert taken and all(c in self_controls.ACTS for _w, _n, c in taken), taken


@pytest.mark.parametrize("front, act, ready", [("map", "unmute", False), ("map", "mute", False),
                                               ("map", "volume_up", True), ("", "unmute", True)])
def test_a_control_the_widget_in_front_takes_is_never_a_shortcut_of_the_agent(monkeypatch, front, act, ready):
    """«Vuelve a hablar» over the map in front is the model's (FRONT names the map's voice), never the agent's unmute
    taken verbatim; a control the map does not take, or no widget in front, stays the shortcut it was."""
    from nucleo.conversation_host import memory_read, shortcut
    monkeypatch.setattr(memory_read, "front_card", lambda: front)
    monkeypatch.setattr(memory_read, "reported_screen", lambda wid: "route")
    assert shortcut.ready("agent_controls", {"act": act}, ["map"] if front else []) is ready


def test_over_the_map_with_no_route_his_unmute_is_the_agents(monkeypatch):
    from nucleo.conversation_host import memory_read, shortcut
    monkeypatch.setattr(memory_read, "front_card", lambda: "map")
    monkeypatch.setattr(memory_read, "reported_screen", lambda wid: "places")
    assert shortcut.ready("agent_controls", {"act": "unmute"}, ["map"]) is True


def test_front_names_the_widgets_action_that_is_his_own_control(monkeypatch):
    from nucleo.conversation_host import memory_read
    monkeypatch.setattr(memory_read, "front_card", lambda: "map")
    monkeypatch.setattr(memory_read, "reported_screen", lambda wid: "route")
    monkeypatch.setattr(memory_read, "widget_facts", lambda wid, **k: {
        "actions": ["mute_guidance", "unmute_guidance"], "fields": "", "holds": ""})
    line = memory_read._front()
    assert "your own control «unmute» is unmute_guidance here" in line and "«mute» is mute_guidance" in line, line
