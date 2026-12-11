"""The per-turn bench rebuilds what the model read (T-conv-design-review §15, forced history): a recorded `prompt`
becomes a case whose facts this tree's composer draws back into the same blocks — OPEN past its cap included — and
a first decision is scored by identity: the made object's handle, silence on his turn, fields against the schema."""
from __future__ import annotations

import re

from tests.conversation.benchmarks import flashbrain_bench as fb
from tests.conversation.benchmarks import turn_bench as tb

_ROWS = "\n".join(f"[r_{k}] request · open" for k in range(8))
STATE = ("HIM\nprefers short answers\n\nNOW Fri 2026-12-11 10:00 Europe/Madrid (UTC+01:00) · lang: es\n\n"
         f"OPEN\n{_ROWS}\n(+2 more open)\n\nDAYS\nmon: gym")


def ev(t, kind, label, **p):
    return {"t": t, "kind": kind, "label": label, "p": p}


def _session():
    return [
        ev(100, "conv_effect", "claimed", refs={"req": "r0", "effect": "e1"}, tool="add_reminder", args={"text": "x"}),
        ev(150, "conv_effect", "receipt", refs={"effect": "e1"}, done="met", result={"num": 7}),
        ev(1000, "conv_run", "input", refs={"run": "a", "req": "r1"},
           entries=[{"iv": "iv1", "channel": "text", "t": 1000, "tag": "amends iv0"}], text=["make it nine"]),
        ev(1001, "conv_run", "prompt", refs={"run": "a", "req": "r1"}, state=STATE,
           conversation=[{"role": "user", "text": "make it nine"}], prefix_hash="p"),
        ev(1200, "conv_effect", "claimed", refs={"req": "r1", "effect": "e2"}, tool="update_task", args={"id": "#7"}),
        ev(1300, "conv_effect", "receipt", refs={"effect": "e2"}, done="met", result={}),
        ev(1400, "conv_run", "command", refs={"run": "a"}, command="reply"),
    ]


def _parts(state):
    return sorted(b for b in re.split(r"\n\n(?=[A-Z][A-Z ]*(?:\n| ))", state) if b.strip() and not b.startswith("NOW"))


def test_a_recorded_prompt_comes_back_block_for_block(monkeypatch):
    monkeypatch.setattr(fb, "classes", lambda: {"add_reminder": {"add"}, "update_task": {"edit"}})
    [case] = tb.build(_session(), "s1")
    assert case["expect"]["handle"] == "#7" and case["expect"]["owed"] and case["expect"]["answer"]
    assert [x["amends"] for x in case["entries"]] == ["iv0"]
    assert [x["action"] for x in case["effects"]] == ["add_reminder"]       # only what came before the turn
    p = tb.forced(case, "P")
    assert _parts("\n\n".join((p.him, p.state))) == _parts(STATE)             # the overflow count included


def test_the_first_decision_is_scored_by_identity(monkeypatch):
    monkeypatch.setattr(fb, "classes", lambda: {"add_reminder": {"add"}, "update_task": {"edit"}})
    [case] = tb.build(_session(), "s1")
    specs = {"update_task": {"properties": {"id": {}}, "required": ["id"]}}
    good = tb.score(case, [("lookup", {}), ("update_task", {"id": "#7"}), ("reply", {})], {"lookup"}, specs)
    assert good["handle_used"] and good["owed_left"] is False and not good["silent"]
    assert good["reads"] == 1 and good["field_errors"] == []
    bad = tb.score(case, [("update_task", {"title": "nine"}), ("no_reply", {})], set(), specs)
    assert bad["handle_used"] is False and bad["silent"] and bad["owed_left"]
    assert bad["field_errors"] == ["required_missing"]


def test_the_handle_counts_by_value_never_as_digits_inside_another_value():
    for args in ({"id": 7}, {"id": "7"}, {"task": "#7"}, {"payload": {"ref": 7}}, {"note": "move #7 to nine"}):
        assert tb.names(args, "#7"), args
    for args in ({"at": "17:00"}, {"date": "2026-12-07"}, {"amount": 70}, {"note": "#70"}, {"done": True}):
        assert not tb.names(args, "#7"), args
    assert tb.names({"row": "t_ab12"}, "t_ab12") and not tb.names({"row": "t_ab123"}, "t_ab12")


def _drawn_case(off=60):
    """A recorded TIMELINE as the tree draws it: a fold, his turns with their clock, ours, a task's line and an act's
    line drawn by the host — 10:00 local is 09:00 UTC at +01:00."""
    t0 = 1_765_443_600_000                                   # 2025-12-11 09:00:00 UTC
    timeline = [{"role": "system", "text": "TIMELINE · earlier today\nThu 08:00 · 1 turns · he: «w0»\n08:30 · task #3 done · w1"},
                {"role": "user", "text": "[09:58] w2"}, {"role": "agent", "text": "w3"},
                {"role": "system", "text": "09:58 · done · widget_action · agenda · add_task"},
                {"role": "system", "text": "09:59 · task #4 failed · w4"},
                {"role": "user", "text": "[10:00] w5"}]
    return {"t_ms": t0 + 60_000, "now": {"offset_min": off}, "timeline": timeline}


def test_the_old_drawing_reproduces_the_recorded_timeline():
    case = _drawn_case()
    assert [(t.role, t.text) for t in tb.redraw(case)] == [(t["role"], t["text"]) for t in case["timeline"]]


def test_the_receipts_take_the_place_of_the_hosts_act_lines():
    case = _drawn_case()
    f = tb.timeline_facts(case)
    act = {"at": f["ended"][0]["at"], "text": "ours · w9", "key": "act:e1"}
    got = [t.text for t in tb.redraw(case, acts=[act])]
    assert "09:58 · ours · w9" in got and not any("done · widget_action" in t for t in got)
    assert got.index("09:58 · ours · w9") == 3 and "09:59 · task #4 failed · w4" in got
