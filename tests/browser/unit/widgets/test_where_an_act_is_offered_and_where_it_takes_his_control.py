"""V2-980-T3: where an action is OFFERED (`on`) and where it TAKES the agent's own control (`takes_control`) are two
declarations. The map offers «mute the directions» on every screen, but takes his bare «mute» only while it guides a
route; with no route that word stays his agent's. `"takes_control": "<act>"` keeps today's meaning: taken wherever
the act is offered. The validator refuses a control's screen the widget never reports, or one where the act is not
offered."""
from __future__ import annotations

import json
import pathlib

import pytest

from widgets import actions, brief, runtime, validator, validator_actions

MAP = pathlib.Path(__file__).resolve().parents[4] / "widgets" / "map"


def _man(**ctl) -> dict:
    return {"state": {"report": {"screen": {"type": "enum:places|route"}}},
            "actions": {"hush": {"desc": "x", "payload": {}, "done_when_unreadable": "a test action, nothing to read",
                                 **ctl}}}


def test_the_maps_voice_is_offered_everywhere_and_takes_his_mute_on_its_route_only():
    acts = runtime.get("map")["actions"]
    for screen in ("places", "route"):
        offered = brief._offered_action_names(acts, screen=screen)
        assert {"mute_guidance", "unmute_guidance"} <= set(offered), (screen, offered)
    assert actions.taken_controls("map", "places") == {}, "with no route, his bare «mute» is his agent's"
    assert actions.taken_controls("map", "route") == {"mute": "mute_guidance", "unmute": "unmute_guidance"}


def test_the_short_form_takes_the_control_wherever_the_act_is_offered(monkeypatch):
    monkeypatch.setattr(runtime, "get", lambda wid: _man(takes_control="mute") if wid == "w" else None)
    assert actions.control_of({"takes_control": "mute"}) == ("mute", None)
    assert actions.taken_controls("w", "places") == actions.taken_controls("w", "route") == {"mute": "hush"}
    monkeypatch.setattr(runtime, "get", lambda wid: _man(takes_control="mute", on=["route"]))
    assert actions.taken_controls("w", "places") == {}, "not offered there: nothing taken"


@pytest.mark.parametrize("ctl, on, bad", [
    ({"control": "mute", "on": ["route"]}, None, False),
    ({"control": "mute", "on": ["route"]}, ["route"], False),
    ({"control": "mute", "on": ["garage"]}, None, True),       # a screen the widget never reports
    ({"control": "mute", "on": ["route"]}, ["places"], True),  # a screen where the act is not offered
    ({"control": "mute"}, None, True),                         # the long form names its screens
    ({"on": ["route"]}, None, True),                           # and its control
])
def test_the_validator_refuses_a_control_taken_where_it_cannot_be(ctl, on, bad):
    man = _man(takes_control=ctl, **({"on": on} if on else {}))
    got = validator_actions._validate_controls(man)
    assert bool(got) is bad, got


def test_the_map_as_shipped_passes_the_validator():
    man = json.loads((MAP / "manifest.json").read_text())
    assert validator_actions._validate_controls(man) is None
    assert validator.static_problem(str(MAP), "map") is None
