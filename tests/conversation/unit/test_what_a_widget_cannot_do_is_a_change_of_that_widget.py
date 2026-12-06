"""INI-083 N7: what one of his widgets cannot do today is a CHANGE of that widget, named by its id — never an action
that is missing, with nowhere to go.

Pass 2 of the navigation fire test (C-8): «pon mis sitios arriba» on his navigation widget was answered as a missing
action («te lo he puesto arriba, pero… no puedo subirla»), offered to support, and no row changed the widget. The
manager sees a card's declared actions only; an undeclared one was refused with the list and nothing else. Now the
refusal (`acts_widget._widget_target`, `no_such_action`) names the call that does it — `start_task` with
`kind: change_card` and THAT widget's id, the same shape as `this_is_a_task` naming `start_task` — and the row it opens
is born with that widget (`acts_life.born_with`, PR 6 of the playbook).

Varied: two widgets (a clock and the agenda), a layout change and a font change, ES and EN words; a DECLARED action
still runs as itself and offers no change. Disarm: drop `change` from the refusal → red.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.conversation_host import acts_tasks, acts_widget, routing
from nucleo.request import kind


@pytest.mark.parametrize("widget, action, words", [
    ("clock", "move_to_top", "pon la hora de Tokio arriba del todo"),
    ("agenda", "bigger_font", "make the font of my agenda bigger"),
])
def test_an_undeclared_action_on_his_widget_names_the_change_of_that_widget(monkeypatch, widget, action, words):
    got = acts_widget._widget_target({"widget": widget, "action": action, "payload": {}})
    assert got.status == "failed" and got.data["reason"] == "no_such_action"
    change = got.data["change"]
    assert change == {"call": "start_task", "kind": kind.CHANGE, "widget": widget}
    from nucleo.acts import errand
    from nucleo.dispatch import confirm
    born = []
    monkeypatch.setitem(routing._last, "said", words)                 # his order of this turn
    monkeypatch.setattr(confirm, "building", lambda wid: "")
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: born.append(context) or 9)
    acts_tasks.run("start", {"request": words, "kind": change["kind"], "widget": change["widget"]})
    assert born and born[0]["widget"] == widget and born[0]["kind"] == "code", born


def test_a_declared_action_is_itself_and_offers_no_change():
    got = acts_widget._widget_target({"widget": "agenda", "action": "add_meeting", "payload": {}})
    assert not (hasattr(got, "data") and isinstance(got.data, dict) and "change" in got.data), got
