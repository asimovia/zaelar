"""L7 · the widget's card a worker reads carries each action's `hint` and `done_when` and the widget's `worker_guide`.

Measured (2026-11-23, the phone session): a worker built a playlist and said «it's playing» on a check that only read
«the list exists» — its card had the actions' descriptions and fields, never the end state the app declares for
them nor the app's recipe for what is built call by call. The card is the declaration alone (`widget_card.card`),
so it carries exactly those three keys from the manifest, unchanged.
"""
from __future__ import annotations

from nucleo.workers import widget_card

MAN = {"title": "w_app", "whenToUse": "w_for", "worker_guide": "w_recipe: search, add, play; done when it sounds",
       "actions": {"play_list": {"desc": "w_desc", "hint": "w_hint", "payload": {"list": "w_field"},
                                 "done_when": {"widget": "w_app", "field": "here.title", "expect": "changed"}},
                   "add": {"desc": "w_add", "payload": {}}}}


def test_the_card_carries_hint_done_when_and_the_guide(monkeypatch):
    monkeypatch.setattr("widgets.runtime.get", lambda wid: MAN if wid == "w_app" else None)
    monkeypatch.setattr("widgets.rows.schema", lambda wid: None)
    monkeypatch.setattr("widgets.effects.leaves", lambda wid, name: False)
    card = widget_card.card("w_app")["result"]
    assert card["worker_guide"] == MAN["worker_guide"]
    play = card["actions"]["play_list"]
    assert play["hint"] == "w_hint" and play["done_when"] == MAN["actions"]["play_list"]["done_when"]
    assert "hint" not in card["actions"]["add"] and "done_when" not in card["actions"]["add"], "only what is declared"
