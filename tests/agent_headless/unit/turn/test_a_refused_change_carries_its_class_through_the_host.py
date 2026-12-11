"""A refused change carries its class through the host's own `call` (T-conv-design-review §9.1, CRIT-CT18).

The rule «a create is never said as a correction» reads the receipts' `act_class`. It holds only if the receipt of a
change that did NOT land carries the class on the real seam. Here the doors are doubled at their bottom, and the
host's `call`, the receipt's `done` and the class stamp run as shipped:
  · a widget change refused by its contract for a field it does not declare (`field_unknown`) → `rejected`, unmet,
    class `edit`; the create that follows → `ok`, class `add`;
  · a timed row's change with nothing to change (`nothing_to_change`) → `failed`, unmet, class `edit` — and
    `went()` reads it as not gone.
Not covered here: an act the manager refuses before it reaches the host (its admission: a voice over it, a repeat,
a budget). That never passes `HostTools.call`, carries no class, and the rule keeps the model's words.
"""
from __future__ import annotations

import asyncio

import pytest

from conversation.manager.failed import went
from conversation.ports import ACT_CLASS, ADD, EDIT


@pytest.fixture
def host(monkeypatch):
    from nucleo import circuit
    from nucleo.acts import data_ops, frontend
    from nucleo.conversation_host import acts, acts_widget, route
    from widgets import actions as wactions
    monkeypatch.setattr(circuit, "receipt_waits", lambda: True)
    monkeypatch.setattr(circuit, "already_so", lambda *a, **k: False)
    monkeypatch.setattr(frontend, "action_mode_now", lambda *a, **k: wactions.FAST)
    monkeypatch.setattr(acts_widget, "on_screen", lambda card: False)
    monkeypatch.setattr(acts_widget, "_mount", lambda *a, **k: None)
    monkeypatch.setattr(acts_widget, "_done", lambda *a, **k: {})
    monkeypatch.setattr(acts_widget, "_widget_target", lambda args: (args["widget"], args["action"], args["payload"]))
    monkeypatch.setattr(route, "acted", lambda *a, **k: None)
    said: dict = {}

    async def door(card, action, payload, **_kw):        # the widget's data door: its contract's answer
        return said.get(action, {"ok": True})
    monkeypatch.setattr(data_ops, "dispatch_and_report", door)
    return acts.HostTools(), said


def _call(tools, name, args):
    return asyncio.run(tools.call(name, args, effect_id="e1", idempotency_key=None, deadline_mono_ms=10 ** 12))


@pytest.mark.parametrize("change,create", [("update_task", "add_task"), ("update_meeting", "add_meeting")])
def test_a_widget_change_refused_for_a_field_is_an_unmet_edit_and_its_create_an_add(host, change, create):
    from widgets.contract import FIELD_UNKNOWN
    tools, said = host
    said[change] = {"ok": False, "error": FIELD_UNKNOWN, "field": "w9"}
    refused = _call(tools, "widget_action", {"widget": "agenda", "action": change, "payload": {"w9": "w1"}})
    assert refused.status == "rejected" and refused.data["done"] == "unmet" and refused.data[ACT_CLASS] == EDIT
    assert not went(refused)
    made = _call(tools, "widget_action", {"widget": "agenda", "action": create, "payload": {"title": "w1"}})
    assert made.status == "ok" and made.data[ACT_CLASS] == ADD and went(made)


def test_a_timed_change_with_nothing_to_change_is_an_unmet_edit(monkeypatch, host):
    from nucleo.circuit import later
    from nucleo.conversation_host import acts_queue
    tools, _said = host
    monkeypatch.setattr(acts_queue, "numbered", lambda which: {"id": "r1", "num": 1})
    monkeypatch.setattr(later, "mine", lambda row: True)
    monkeypatch.setattr(later, "change", lambda uid, **kw: {"ok": False, "error": "nothing_to_change", "task": "w1"})
    got = _call(tools, "task_change", {"task": "#1"})
    assert got.status == "failed" and got.data["reason"] == "nothing_to_change"
    assert got.data["done"] == "unmet" and got.data[ACT_CLASS] == EDIT and not went(got)
