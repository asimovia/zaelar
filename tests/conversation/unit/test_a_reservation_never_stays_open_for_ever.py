"""Nothing stays in OPEN for ever, and what stays says what it is (2026-11-21).

## What was seen

On the operator's engine an act of 18:12 (`contactos.set_auto`) whose door did not answer in 15 s stayed in OPEN as
`[x_…] effect · submission_unknown` for five and a half hours, naming no act: the model read it as «the last send to
Toni, outcome unknown» and refused every message after it. A failed task of the queue sat in OPEN with its raw
«/group → 500 bad-request», read as «groups cannot be made». And his «para, para» of 23:28 was still in the window as
his WORDS at 23:39: the model stopped a group he had just asked for.

## What is pinned here

The clock's turn sweeps the reservations: `claimed` with no run alive → `withdrawn`; an unknown settled by its door's
receipt when the door can tell; past `effect_unknown_ms` → `unresolved`, out of OPEN, owed ONCE as «we don't know
whether X went through», and a late receipt still settles it. An effect's line names its act. A failed task says what
failed and with whom, never its raw reason. A «para» the model answered with a stop is a fact in the window.
"""
from __future__ import annotations

import pytest
from conversation.ports import GO, READ
from conversation.composer import blocks
from conversation.composer.compose import OPEN_STATES, STOPPED_THEN
from conversation.ports import Command, Done, ToolCall
from conversation.testing.scripted_model import reply
from conversation.types import ItemKind
from tests.conversation.unit.convkit import Harness


class _Any(dict):
    def __init__(self, steps):
        super().__init__()
        self.steps = steps

    def get(self, key, default=None):
        return self.steps


def _effects(h: Harness) -> list[dict]:
    return [r for _k, r in h.conv.store.snapshot(h.conv.account).scan("items") if r["kind"] == str(ItemKind.EFFECT)]


def _unknown_act(store, *, presentation=False) -> tuple[Harness, dict]:
    """A run whose act's door never answered: its reservation is left `submission_unknown`."""
    h = Harness(store, grace=False)
    if presentation:
        from dataclasses import replace
        h.tools.specs[:] = [replace(s, act_class=presentation) if s.name == "agenda_add" else s for s in h.tools.specs]
    h.model.script = _Any([[ToolCall("t1", "agenda_add", {"what": "w_dentist", "when": "w_monday"})],
                           [reply("w_done"), Done()]])
    h.tools.raises = {"agenda_add": TimeoutError("the door never answered")}
    h.utter([(["w1"], 0)])
    h.settle()
    (eff,) = _effects(h)
    assert eff["state"] == "submission_unknown"
    return h, eff


def test_an_unknown_past_its_deadline_leaves_open_and_is_owed_once(store):
    h, eff = _unknown_act(store)
    since = eff["updated_ms"]                                                   # when it became unknown
    h.conv.sweep(since + h.conv.cfg.effect_unknown_ms - 1)
    assert _effects(h)[0]["state"] == "submission_unknown"                      # before its deadline: in course
    h.conv.sweep(since + h.conv.cfg.effect_unknown_ms + 1)
    assert _effects(h)[0]["state"] == "unresolved" and "unresolved" not in OPEN_STATES
    owed = [k for k in h.owed.rows if k.startswith("conv:unknown:")]
    assert owed == [f"conv:unknown:{eff['id']}"] and "w_dentist" in h.owed.rows[owed[0]]["text"]
    h.conv.sweep(h.clock.now_ms() + 2 * h.conv.cfg.effect_unknown_ms)
    assert [k for k in h.owed.rows if k.startswith("conv:unknown:")] == owed                # told ONCE


def test_a_late_receipt_still_settles_an_unresolved_act_and_it_is_never_resent(store):
    h, eff = _unknown_act(store)
    h.conv.sweep(h.clock.now_ms() + h.conv.cfg.effect_unknown_ms + 1)
    h.tools.receipt = lambda eid: "provider_accepted" if eid == eff["id"] else None
    h.conv.sweep(h.clock.now_ms() + h.conv.cfg.effect_unknown_ms + 2)
    assert _effects(h)[0]["state"] == "provider_accepted"
    assert [c[0] for c in h.tools.calls].count("agenda_add") == 1


def test_a_door_that_can_tell_settles_an_unknown_before_its_deadline(store):
    h, eff = _unknown_act(store)
    h.tools.receipt = lambda eid: "rejected"
    h.conv.sweep(h.clock.now_ms())
    assert _effects(h)[0]["state"] == "rejected" and not [k for k in h.owed.rows if k.startswith("conv:unknown:")]


def test_a_claim_no_run_will_ever_submit_is_withdrawn(store):
    h = Harness(store, grace=False)
    with h.conv.book.tx() as b:
        b.open(ItemKind.EFFECT, "x_w1", data={"tool": "agenda_add", "args": {}, "run": "run_gone"})
    h.conv.sweep(h.clock.now_ms())
    assert _effects(h)[0]["state"] == "withdrawn"


def test_a_claim_of_the_run_in_course_is_left_to_it(store):
    h = Harness(store, grace=False)
    with h.conv.book.tx() as b:
        b.open(ItemKind.EFFECT, "x_w2", data={"tool": "agenda_add", "args": {}, "run": "run_live"})

    class _Live:
        run_id, requests, parked = "run_live", (), None
    h.conv.current = _Live()
    h.conv.sweep(h.clock.now_ms())
    assert _effects(h)[0]["state"] == "claimed"


def test_an_effects_line_names_its_act():
    row = {"id": "x_1", "kind": "effect", "state": "submission_unknown", "data": {
        "tool": "widget_action", "args": {"widget": "w_cards", "action": "w_set_auto", "payload": {"on": True}}}}
    line = blocks._line(row)
    assert "widget_action · w_cards · w_set_auto" in line
    assert blocks.act_summary("agenda_add", {"what": "w_dentist"}) == "agenda_add · w_dentist"


def test_the_reservation_writes_its_act(store):
    h, eff = _unknown_act(store)
    assert eff["data"]["summary"] == "agenda_add · w_dentist · w_monday"


def test_a_stop_he_ordered_stays_marked_as_answered_never_a_standing_order(store):
    h = Harness(store, grace=False)
    calls = iter([[[Command("stop_all", {}), Done()]], [[reply("w_ok"), Done()]]])
    h.model.script = _Any(None)
    h.model.script.get = lambda key, default=None: next(calls)
    h.utter([(["w_stop", "w_stop"], 0)])
    h.settle()
    h.utter([(["w_make", "w_group"], 0)])
    h.settle()
    turns = [t.text.split("] ", 1)[1] for t in h.model.calls[-1].prompt.conversation if t.role == "user"]   # his clock time off
    stopped = [t for t in turns if "w_stop" in t]
    assert stopped and all(t.startswith(STOPPED_THEN) for t in stopped)       # his words, marked answered


def test_an_order_a_stop_answered_keeps_its_words_in_the_window(store):
    """Measured: the 23:39 «Créame un grupo…» was answered with a stop by mistake and carries `reason: stopped` — its
    words must stay (marked), never become «he stopped», which would erase what he asked and state a falsehood."""
    h = Harness(store, grace=False)
    calls = iter([[[Command("stop_all", {}), Done()]], [[reply("w_ok"), Done()]]])
    h.model.script = _Any(None)
    h.model.script.get = lambda key, default=None: next(calls)
    h.utter([(["w_make", "w_group", "w_trip"], 0)])
    h.settle()
    h.utter([(["w_and"], 0)])
    h.settle()
    turns = [t.text.split("] ", 1)[1] for t in h.model.calls[-1].prompt.conversation if t.role == "user"]   # his clock time off
    assert any("w_make w_group w_trip" in t and t.startswith(STOPPED_THEN) for t in turns), turns


def test_a_failed_task_says_what_and_with_whom_never_its_raw_reason():
    from nucleo.conversation_host import open_block
    failed = open_block.ended({"num": 4, "owner": "send", "state": "failed", "title": "✉ create_group · w_ana",
                               "outcome": 'POST /group → 500: {"error":"bad-request"}', "finished_at": 0}, 60)
    assert "create_group · w_ana" in failed and "500" not in failed and "POST" not in failed
    done = open_block.ended({"num": 5, "owner": "send", "state": "done", "title": "✉ create_group · w_ana",
                             "outcome": "sent", "finished_at": 0}, 60)
    assert "«sent»" in done


def test_an_unresolved_act_is_pruned_once_old_like_every_ended_row():
    """Out of OPEN is not out of the store: an `unresolved` row the prune never drops would grow without bound, and the
    clock's turn would scan it (with its door's receipt) for ever. Past the horizon no receipt is awaited any more."""
    from memory import conversation_store as cs
    assert "unresolved" in cs.FINAL["items"]


@pytest.mark.parametrize("kind", [GO, READ])
def test_an_expired_transient_act_leaves_no_spoken_debt(store, kind):
    h, eff = _unknown_act(store, presentation=kind)
    h.tools.specs.clear()  # The original declaration must survive a catalog change.
    h.conv.sweep(eff["updated_ms"] + h.conv.cfg.effect_unknown_ms + 1)
    assert _effects(h)[0]["state"] == "unresolved"
    assert not any(k.startswith("conv:unknown:") for k in h.owed.rows)


def test_the_receipt_words_preserve_the_operated_action(monkeypatch):
    from nucleo import wording
    from nucleo.conversation_host.words import PackWords
    captured = []
    monkeypatch.setattr(wording, "word", lambda fact, **kw: captured.append(fact) or kw["fallback"])
    acts = [{"act": f"{op}_widget", "args": {"widget": "musica"}, "data": {"op": "wipe", "done": "started"}}
            for op in ("close", "show")]
    PackWords().acted(acts * 2, "Play a track", rest="")
    assert captured[0].count("close:") == captured[0].count("show:") == 1 and "wipe" not in captured[0]


def test_a_presentation_answers_from_its_read_result_not_the_operation_label(monkeypatch):
    from nucleo import wording
    from nucleo.conversation_host.words import PackWords
    captured = []
    monkeypatch.setattr(wording, "word", lambda fact, **kw: captured.append(fact) or kw["fallback"])
    def act(name, value):
        return {"act": "widget_action", "args": {"widget": "agenda", "action": name},
                "data": {"done": "met", "result": {"day": value}}}
    PackWords().acted([act("show_day", "2031-02-13")], "When does the trip start?", rest="")
    PackWords().acted([act("add_meeting", "2031-02-15")], "Add the appointment", rest="")
    assert "2031-02-13" in captured[0] and "2031-02-15" not in captured[1]
