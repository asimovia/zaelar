"""Our acts in TIMELINE, each drawn from its receipt in the book (T-conv-design-review §9.2, EFFECTS; CRIT-CT14).

Measured: a change refused for a field name was invisible to the turn after it — the host drew only accepted acts
that wrote a row or his data, as «done · <tool>». Now ONE drawer in the composer reads the gateway's book:
  · every act since the fold point, refused and unknown ones included, with its fields as given, the handle its
    receipt returned and the door's refusal code and field — by declared class, never an act's name (a screen shown,
    a read, a setting, what plays: drawn only when refused or unknown; an act with no class is drawn);
  · its verdict follows the book: an unknown settled later, an act read again as changed since by him;
  · a long value is drawn as its key and length; the newest `effects_max`, nothing older than the fold point;
  · the gateway keeps the receipt's declared fields structured (`kept`), never its prose; a settled row with none
    (from before) is not drawn; the host stamps the handle by one precedence for every door.
"""
from __future__ import annotations

import pytest

from conversation.composer import acts
from conversation.ports import ACT_CLASS, ACT_HANDLE, FIELD, REFUSED, RELIEVED, ToolCall, ToolResult


def _row(i, state, *, tool="t_x", args=None, done=None, kept=None, at=1000):
    d = {"tool": tool, "args": args if args is not None else {"w": "w1"}}
    if done:
        d["done"] = done
    if kept is not None:
        d["kept"] = kept
    return {"id": i, "kind": "effect", "state": state, "updated_ms": at, "data": d}


def _texts(rows, since=0, most=12):
    return [e["text"] for e in acts.lines(rows, since, most)]


def test_a_refused_change_is_drawn_with_its_fields_its_code_and_the_field_it_named():
    row = _row("e1", "rejected", tool="widget_action",
               args={"widget": "w_card", "action": "w_change", "payload": {"w_title": "w9", "id": "#7"}},
               kept={ACT_CLASS: "edit", REFUSED: "field_unknown", FIELD: "w_title"})
    assert _texts([row]) == ["rejected · widget_action · widget: w_card · action: w_change · w_title: w9 · id: #7 · "
                             "refused field_unknown w_title"]


@pytest.mark.parametrize("handle", ["#12", "w_row3"])
def test_a_create_is_drawn_with_the_handle_its_receipt_returned(handle):
    row = _row("e1", "provider_accepted", done="met", kept={ACT_CLASS: "add", ACT_HANDLE: handle})
    assert _texts([row]) == [f"met · t_x · w: w1 · {handle}"]


@pytest.mark.parametrize("cls", ["go", "read", "set", "control"])
def test_a_transient_act_is_drawn_only_when_it_did_not_go(cls):
    went = _row("e1", "provider_accepted", done="met", kept={ACT_CLASS: cls})
    refused = _row("e2", "rejected", kept={ACT_CLASS: cls, REFUSED: "w_code"}, at=2000)
    unknown = _row("e3", "submission_unknown", kept={ACT_CLASS: cls}, at=3000)
    assert _texts([went, refused, unknown]) == ["rejected · t_x · w: w1 · refused w_code", "submission_unknown · t_x · w: w1"]


def test_an_act_with_no_class_is_drawn_and_a_settled_row_from_before_is_not():
    assert _texts([_row("e1", "provider_accepted", done="met", kept={})]) == ["met · t_x · w: w1"]
    assert _texts([_row("e1", "provider_accepted", done="met"), _row("e2", "rejected")]) == []
    assert _texts([_row("e1", "withdrawn"), _row("e2", "claimed", at=2000), _row("e3", "submitting", at=3000)]) \
        == ["withdrawn · t_x · w: w1"]                  # one still in course is OPEN's


@pytest.mark.parametrize("state,done,said", [("provider_accepted", "met", "met"), ("provider_accepted", "started", "started"),
                                             ("provider_accepted", "unmet", "unmet"),
                                             ("provider_accepted", "unverifiable", "unverifiable"),
                                             ("provider_accepted", RELIEVED, RELIEVED),
                                             ("provider_accepted", None, "accepted"), ("unresolved", None, "unresolved")])
def test_the_verdict_is_the_books_in_the_receipts_own_words(state, done, said):
    assert _texts([_row("e1", state, done=done, kept={})]) == [f"{said} · t_x · w: w1"]


def test_a_long_value_is_its_key_and_length_and_the_bound_keeps_the_newest_since_the_fold():
    assert acts.fields({"w_body": "w " * 40, "w_short": "w1"}) == ["w_body: <79 chars>", "w_short: w1"]
    rows = [_row(f"e{k}", "provider_accepted", done="met", kept={}, args={"n": k}, at=1000 + k) for k in range(6)]
    assert _texts(rows, since=1001, most=3) == [f"met · t_x · n: {k}" for k in (3, 4, 5)]


# ── the book: what the gateway keeps, and a later reading ────────────────────────────────────────────────────────


def test_the_gateway_keeps_the_receipts_declared_fields_never_its_prose():
    from conversation.gateway.dispatch import _kept
    data = {ACT_CLASS: "edit", ACT_HANDLE: "#7", REFUSED: "field_unknown", FIELD: "w_title", "say": "w_prose",
            "error": "field_unknown"}
    assert _kept(data) == {ACT_CLASS: "edit", ACT_HANDLE: "#7", REFUSED: "field_unknown", FIELD: "w_title"}
    assert _kept("w_text") == {} and _kept({"say": "w_prose"}) == {}


def test_an_act_read_again_is_drawn_as_it_reads_now(store):
    from tests.conversation.unit.convkit import Harness
    from conversation.ports import Command, Done
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult("ok", {"done": "met", ACT_CLASS: "add", ACT_HANDLE: "#4"},
                                               receipt={"delivered": True})
    h.model.default = lambda ids: [ToolCall("c1", "agenda_add", {"w": "w1"}), Done()] if len(h.model.calls) == 1 \
        else [Command("reply", {"work": "conversation", "text": "w_ok"}), Done()]
    h.typed("w1 w2", 10)
    h.settle(3000)
    [row] = [r for _k, r in store.view(h.conv.account).recent("items", 50, ("effect",))]
    assert row["data"]["kept"] == {ACT_CLASS: "add", ACT_HANDLE: "#4"}
    assert _texts([row]) == ["accepted · agenda_add · w: w1 · #4"]     # the package's own config declares no verdicts
    with h.conv.book.tx() as b:
        assert b.reread(row["id"], RELIEVED) and not b.reread(row["id"], RELIEVED)
    [again] = [r for _k, r in store.view(h.conv.account).recent("items", 50, ("effect",))]
    assert again["state"] == row["state"] and again["updated_ms"] == row["updated_ms"]
    assert _texts([again]) == ["relieved · agenda_add · w: w1 · #4"]


def test_the_prompt_draws_our_acts_in_timeline_by_time(store):
    from tests.conversation.unit.convkit import Harness
    from conversation.ports import Command, Done
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult("failed", {"error": "field_unknown", "field": "w_when",
                                                          ACT_CLASS: "add", REFUSED: "field_unknown"})
    h.model.default = lambda ids: [ToolCall("c1", "agenda_add", {"w_when": "w9"}), Done()] \
        if len(h.model.calls) == 1 else [Command("reply", {"work": "conversation", "text": "w_ok"}), Done()]
    h.typed("w1 w2", 10)
    h.settle(3000)
    h.model.default = lambda ids: [Command("reply", {"work": "conversation", "text": "w_ok2"}), Done()]
    h.typed("w3", 5000)
    h.settle(9000)
    texts = [t.text for t in h.model.calls[-1].prompt.conversation]
    line = next(t for t in texts if "agenda_add" in t)
    assert line.endswith("rejected · agenda_add · w_when: w9 · refused field_unknown w_when")
    assert texts.index(line) > texts.index("[00:00] w1 w2")     # in its place by time: after the words that asked it


# ── the host's stamp: one precedence for every door ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize("data,handle", [({"num": 9, "row": "w_r", "id": "w_i"}, "#9"), ({"row": "w_r", "id": "w_i"}, "w_r"),
                                         ({"id": "w_i"}, "w_i"), ({"receipt": {"num": "#3"}}, "#3"),
                                         ({"receipt": {"row": "w_r"}}, "w_r"), ({"w": "w1"}, ""), ({"id": True}, ""),
                                         ({"task": "#97", "id": "w_i"}, "#97"), ({"task": "w_name", "row": "w_r"}, "w_r")])
def test_the_host_reads_the_handle_by_one_precedence(data, handle):
    from nucleo.conversation_host.acts import act_handle
    assert act_handle(data) == handle


def test_the_host_stamps_a_refusals_code_and_never_one_on_an_act_that_went(monkeypatch):
    from nucleo import circuit
    from nucleo.conversation_host.acts import _classed
    monkeypatch.setattr(circuit, "receipt_waits", lambda: True)
    refused = _classed("task_change", {}, ToolResult("failed", {"reason": "nothing_to_change"}))
    assert refused.data[REFUSED] == "nothing_to_change" and refused.data[ACT_CLASS] == "edit"
    went = _classed("task_change", {}, ToolResult("ok", {"changed": "w1", "receipt": {"num": 4}}))
    assert REFUSED not in went.data and went.data[ACT_HANDLE] == "#4"


def test_a_line_that_reads_its_act_again_keeps_the_reading_in_the_book(store):
    """The re-read a line already does (`Tools.attest`) is written on the act's row: the next TIMELINE draws the act
    as it reads now, never as it was when it went."""
    from tests.conversation.unit.convkit import Harness
    from conversation.ports import Command, Done

    class _Now(dict):
        def get(self, key, default=None):
            return RELIEVED
    h = Harness(store, grace=False)
    h.tools.now = _Now()
    h.tools.answers["agenda_add"] = ToolResult("ok", {"done": "met", ACT_CLASS: "add"}, receipt={"delivered": True})
    h.model.default = lambda ids: [ToolCall("c1", "agenda_add", {"w": "w1"}), Done()] if len(h.model.calls) == 1 \
        else [Command("reply", {"work": "conversation", "text": "w_ok"}), Done()]
    h.typed("w1 w2", 10)
    h.settle(3000)
    [row] = [r for _k, r in store.view(h.conv.account).recent("items", 50, ("effect",))]
    assert row["data"]["done"] == RELIEVED and _texts([row]) == ["relieved · agenda_add · w: w1"]


@pytest.mark.parametrize("act", ["show_widget", "close_widget", "fullscreen_widget", "arrange_canvas", "show_panel"])
def test_a_screen_act_declares_its_class_and_never_takes_a_creates_place(monkeypatch, act):
    """The screen's acts declare `go` in their owner (`declared.json`): more of them than `effects_max` after a create
    leave the create's line and its handle in TIMELINE; a refused one is drawn."""
    from nucleo import circuit
    from nucleo.conversation_host.acts import _classed, act_class
    monkeypatch.setattr(circuit, "receipt_waits", lambda: True)
    assert act_class(act, {}) == "go" and act_class("task_change", {}) == "edit"

    def book(k, got, at):
        state = "provider_accepted" if got.status == "ok" else "rejected"
        return {"id": f"e{k}", "kind": "effect", "state": state, "updated_ms": at,
                "data": {"tool": act if k else "agenda_add", "args": {"w": "w1"}, "done": got.data.get("done"),
                         "kept": {x: v for x, v in got.data.items() if x in (ACT_CLASS, ACT_HANDLE, REFUSED)}}}
    made = book(0, ToolResult("ok", {"done": "met", ACT_CLASS: "add", ACT_HANDLE: "#5"}), 1000)
    shown = [book(k, _classed(act, {}, ToolResult("ok", {"done": "met"})), 1000 + k) for k in range(1, 16)]
    refused = book(16, _classed(act, {}, ToolResult("rejected", {"error": "w_code"})), 2000)
    assert _texts([made, *shown, refused], most=3) == ["met · agenda_add · w: w1 · #5",
                                                      f"rejected · {act} · w: w1 · refused w_code"]
