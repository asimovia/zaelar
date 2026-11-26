"""Asked to pause what is paused, the receipt says it ALREADY was (node 2.1835) — never a second «done». Only a state
the act names counts (a field that `is` a value, present, absent): a change or a row is always made by the act."""
from __future__ import annotations

import pytest

from nucleo import circuit
from nucleo.circuit import spec, verify

STATE = {"widget": "player", "field": "report.playing", "is": "false"}


@pytest.mark.parametrize("tpl,now,want", [
    (STATE, True, True),                                                     # paused before the pause
    (STATE, False, False),                                                   # it was playing: the act did it
    (STATE, None, False),                                                    # unreadable is not «already»
    ({"widget": "player", "field": "title", "expect": "changed"}, True, False),      # a change is always made
    ({"widget": "notes", "collection": "items", "expect": "added"}, True, False),    # a row is always made
    ({"all": [STATE, {"widget": "player", "field": "title", "expect": "absent"}]}, True, True),
    (None, True, False),                                                     # nothing declared
])
def test_already_so(monkeypatch, tpl, now, want):
    monkeypatch.setattr(spec, "template_of", lambda wid, action: tpl)
    monkeypatch.setattr(verify, "check", lambda dw, now_=None: now)
    assert circuit.already_so("player", "pause") is want


def test_an_instance_card_is_never_assumed(monkeypatch):
    monkeypatch.setattr(spec, "template_of", lambda wid, action: STATE)
    monkeypatch.setattr(verify, "check", lambda dw, now_=None: True)
    assert circuit.already_so("player::x1", "pause") is False
