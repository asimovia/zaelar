"""A view that cannot see an act's effect cannot deny it (node 4.660, V2-950 F D3).

The after-judgement of `widgets/empty_act.py` turns an `ok` into the `slots_unfilled` refusal when the call filled
none of the act's declared slots and the card's view did not change. An act whose effect is not on the view declares
why (`done_when_unreadable`): there, an unchanged view proves nothing, and refusing it said «I haven't done it» over
an act that had already landed (a reminder created, then denied). Such an act keeps its handler's answer, untouched —
never promoted: its verdict is the circuit's `unverifiable`. An act with a readable end state is still refused, in
the operator's language; an act that declares `fills` is still refused before it runs.
"""
from __future__ import annotations

import asyncio

import pytest

from i18n import langs
from widgets import contract, empty_act, runtime

CARD = {"id": "probe", "actions": {
    "add_note": {"payload": {"text": "the note"}, "done_when_unreadable": "the note lands where no view reads it"},
    "set_label": {"payload": {"label": "the label"}, "done_when": "data.label"},
    "set_count": {"payload": {"count": "how many", "title": "optional"}, "fills": ["count"]},
}}


@pytest.fixture
def card(monkeypatch):
    monkeypatch.setattr(runtime, "get", lambda wid: CARD if str(wid).split("::")[0] == "probe" else None)

    async def view(wid, payload):
        return {"label": "same"}            # the view never changes: nothing it shows moved
    monkeypatch.setattr(empty_act, "_view", view)
    ran = []

    async def act(w, a, p):
        ran.append(a)
        return {"ok": True, "message": "noted"}
    return act, ran


def _run(act, action):
    return asyncio.run(empty_act.run("probe", action, {"zz_not_declared": "x"}, act))


def test_an_act_whose_effect_the_view_cannot_see_keeps_its_answer(card):
    act, ran = card
    res = _run(act, "add_note")
    assert ran == ["add_note"]
    assert res == {"ok": True, "message": "noted"}, res      # the handler's own answer, never refused
    assert "done" not in res                                  # nor promoted: the circuit says `unverifiable`


@pytest.mark.parametrize("code", ["es", "en"])
def test_the_same_call_on_a_readable_end_state_is_refused_in_his_language(card, monkeypatch, code):
    monkeypatch.setattr(langs, "spec", lambda c=None: langs.LANGUAGES[code])
    act, ran = card
    res = _run(act, "set_label")
    assert ran == ["set_label"]
    assert res["ok"] is False and res["error"] == contract.SLOTS_UNFILLED, res
    assert res["message"] == langs.LANGUAGES[code].widget_slots_unfilled and res["message"], res


def test_an_act_that_declares_what_it_fills_is_refused_before_it_runs(card):
    act, ran = card
    res = _run(act, "set_count")
    assert not ran and res["error"] == contract.SLOTS_UNFILLED, res
