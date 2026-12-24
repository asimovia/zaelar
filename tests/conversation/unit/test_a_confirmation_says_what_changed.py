"""«Met» alone was worded as whatever the act may mean in the end: a timer just set was told as one that had rung (V2-981-T3).

A receipt that carries what changed (`did`) hands it to whoever words it; one that does not is handed over as it always was.
"""
from __future__ import annotations

import pytest

from nucleo import wording
from nucleo.conversation_host.words import PackWords


@pytest.fixture
def facts(monkeypatch):
    got = []
    monkeypatch.setattr(wording, "word", lambda fact, **_: got.append(fact.rpartition("Facts: ")[2]) or "x")

    def told(widget, action, kind="add", **data):
        PackWords().acted([{"act": "widget_action", "args": {"widget": widget, "action": action},
                            "data": {"done": "met", "act_class": kind, **data}}], "", "")
        return got.pop()
    return told


@pytest.mark.parametrize("widget, action, did", [("timer", "set_timer", "added «pasta»"), ("agenda", "add_meeting", "added «dentist»"),
                                                 ("agenda", "update_meeting", "changed «dentist»")])
def test_what_changed_is_said_and_without_it_nothing_moves(facts, widget, action, did):
    bare = facts(widget, action)
    assert bare.endswith("»: met") and facts(widget, action, did=did) == f"{bare}: {did}"
    assert facts(widget, action, did="") == bare


def test_a_removal_and_one_that_already_was_keep_their_own_words(facts):
    assert facts("agenda", "x", kind="remove", did="removed «dentist»").endswith("»: removed")
    assert facts("agenda", "x", outcome="already", did="added «dentist»").endswith("»: it already was so")
