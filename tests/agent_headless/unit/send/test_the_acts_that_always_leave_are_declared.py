"""The messaging acts that queue an order every time they run are DECLARED on the manifest, not named in code (5.77).

The card's read-only veto (`outbound/lane.early`) refuses, before anything is queued, an act that would leave by no
declared lane. Which acts always leave is `"always_leaves": true` on their manifest entry, read by
`widgets.effects.always_leaves` — `compose` and `send_draft` leave too, but only sometimes (a draft may only be saved),
so they do not carry it and are answered later, where they queue.
"""
from __future__ import annotations

import pytest

from connectors import exit as door
from widgets import effects, runtime
from widgets.messages.outbound import lane

DECLARED = sorted(a for a, s in (runtime.get("mensajeria") or {}).get("actions", {}).items()
                  if isinstance(s, dict) and s.get("always_leaves") is True)


def test_the_acts_that_always_leave_are_the_ones_that_queue_every_time():
    assert set(DECLARED) == {"send_to", "forward", "create_group", "leave_group", "add_to_group",
                             "remove_from_group", "edit_group"}, DECLARED  # edit_group: V2-955 M5c-1 (#449)
    assert all(effects.leaves("mensajeria", a) for a in DECLARED), "a mark on an act that never leaves means nothing"


@pytest.mark.parametrize("action", DECLARED)
def test_with_no_lane_each_declared_act_is_refused_before_it_queues(action):
    out = lane.early(action, {"contact": "Odile Varga", "text": "hi"}, card_id="mensajeria")
    assert out and out["ok"] is False and door.is_held(out.get("held")), out


@pytest.mark.parametrize("action", ["compose", "send_draft"])
def test_an_act_that_leaves_only_sometimes_is_not_vetoed_early(action):
    assert effects.leaves("mensajeria", action) and not effects.always_leaves("mensajeria", action)
    assert lane.early(action, {"text": "hi"}, card_id="mensajeria") is None


def test_an_act_by_a_declared_lane_is_never_vetoed(monkeypatch):
    monkeypatch.setenv("ZAELAR_HOLD_OUTBOUND", "all")       # the retired switch: read by nothing
    assert all(lane.early(a, {"contact": "Odile Varga", "stamp": 1, "_lane": door.stamp(door.HAND)}, card_id="mensajeria") is None
               for a in DECLARED)
