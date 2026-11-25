"""A stop ends what a screen REPORTS sounding and what was ORDERED to sound (plan estado-UI N4).

`producers.producing` decided «is it playing?» from the store alone (`active_when` over `view_data()`), while his STOP
read the report (`state_render.stops_now`): two truths. A video the screen reported sounding was left alone because its
store said «paused». Now a live screen's report of a field that declares a `stop` counts (`state_render.sounding`), and
so does a store that still orders it to sound — a «play» the browser keeps silent (autoplay blocked) would sound at his
first tap or reload. Disarmed — `producing` reads `active_when` alone → red.
"""
from __future__ import annotations

import asyncio
import types

import pytest

from voice import screens
from widgets import producers, state, store

PLAYER = {"id": "player0", "screens": "single", "actions": {},
          "runtime": {"output": "audio", "produce": ["play"], "suspend": "pause",
                      "active_when": {"videoId": True, "paused": False}},
          "state": {"order": {"video": "videoId", "paused": "paused"},
                    "report": {"playing": {"type": "bool", "follows": ["!paused", "video"],
                                           "stop": {"act": "pause", "when": True}}}}}
DEV = "desktop:ppp"


@pytest.fixture
def player(monkeypatch):
    from server import canvas_api
    from widgets import runtime
    real_get = runtime.get
    monkeypatch.setattr(runtime, "get", lambda wid: PLAYER if wid == "player0" else real_get(wid))
    monkeypatch.setattr(runtime, "catalog", lambda: [PLAYER])
    monkeypatch.setitem(__import__("sys").modules, "widgets.player0.data", types.ModuleType("widgets.player0.data"))
    ordered = {}

    async def view_data(wid):
        return dict(ordered)
    monkeypatch.setattr(producers, "_view_data", view_data)
    state._reset_for_tests()
    screens._reset_for_tests()
    import widgets.state_api  # noqa: F401 — registers the move listener
    screens.attach(DEV)
    monkeypatch.setattr(canvas_api, "_BY_DEV", {DEV: {"open": ["player0"]}})
    screens.note_playing("player0", DEV)
    yield ordered
    state._reset_for_tests()
    screens._reset_for_tests()


def _order(ordered: dict, **data):
    ordered.clear()
    ordered.update(data)
    store.save("player0", data)
    state.note_save("player0", data)


def _report(n: int, playing: bool):
    return state.report("player0", {"dev": DEV, "mount": "m1", "n": n, "full": True, "ack": state.stamp("player0"),
                                    "patch": {"playing": playing}})


def _producing():
    return asyncio.run(producers.producing())


def test_a_stop_ends_what_the_screen_reports_and_what_was_ordered(player):
    _order(player, videoId="v1", paused=True)
    assert _producing() == [], "nothing ordered, nothing reported, and still something to stop"
    assert _report(1, True)[0] == 200
    assert _producing() == ["player0"], "the store's «paused» beat a screen reporting it sounding"
    _order(player, videoId="v1", paused=False)
    assert _report(2, False)[0] == 200
    assert _producing() == ["player0"], "a «play» the browser keeps silent was left to sound at his first tap"
