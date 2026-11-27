"""Today is one layer of the prompt that only grows at its end, and folds by marks (prompt composer F3, node 13.189).

TIMELINE replaces the window of the last turns (`composer/timeline.py`): what is folded, as ONE system message, then the
turns since the fold point and, between them, the lines of what ended — a task of his (never its #n: OPEN numbers it
while his words may reopen it), an act of ours that changed his data — each in its place, with its clock time. It
folds only for a cause, said on the run's `composed` event: past `timeline_high` the oldest literal turns fold into
episode lines until it is under `timeline_low` (`fold`); after a silence of `session_gap_ms` the session before
folds whole (`session`); a task open again leaves the fold (`reopened`). A line of what ended never becomes an episode,
and a line of ours whose sound is not settled never folds. Case: a group created at 13:51, then hours of other talk,
then «send this to the group from before» — the group's line is still in the prompt.
"""
from __future__ import annotations

import re

from conversation.composer import timeline
from conversation.config import Config
from conversation.ports import Done
from conversation.testing.fakes import NoMemory
from conversation.testing.scripted_model import reply
from nucleo.conversation_host.model import messages
from tests.conversation.unit.convkit import Harness

GROUP = {"at": 50_000, "text": "task done · w_group «w_choco» · «w_created»", "key": "task:t1"}


class _Today(NoMemory):
    def __init__(self, ended=()):
        self.lines = list(ended)

    async def ended(self, account, *, since_ms):
        return [e for e in self.lines if e["at"] >= since_ms]


def _composed(h) -> list[dict]:
    return [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "composed"]


def test_a_task_that_ended_is_its_own_line_in_its_place_and_the_layer_only_grows(store):
    h = Harness(store, grace=False)
    h.conv.memory = _Today([GROUP])
    h.typed("w1", 1000)
    h.at(2000).pump()
    h.typed("w2", 60_000)
    h.at(61_000).pump()
    h.typed("w3", 120_000)
    h.at(121_000).pump()
    today = [(t.role, t.text) for t in h.model.calls[-1].prompt.conversation]
    assert [r for r, _t in today] == ["user", "agent", "system", "user", "agent"]       # the task in its place by time
    assert today[0] == ("user", "[00:00] w1") and today[2] == ("system", "00:00 · task done · w_group «w_choco» · «w_created»")
    assert not any("#" in t for r, t in today if r == "system")                         # never its number
    second, third = (messages(c.prompt) for c in h.model.calls[1:])
    assert third[:len(second) - 2] == second[:len(second) - 2]          # only grows at its end: tail and input move
    assert [g["rebuilt"] for g in _composed(h)][1:] == [{}, {}]      # after the first run's HIM, nothing rewritten


def test_what_was_done_yesterday_is_still_a_line_of_the_layer(store):
    """A task that ended thirty hours ago is still a line of the layer: it reaches back past yesterday, in the genesis
    as in the design, and its token marks bound it, not the clock."""
    from nucleo.conversation_host import config as host_config
    assert host_config.build()[0].timeline_hours == Config().timeline_hours
    h = Harness(store, grace=False)
    h.conv.memory = _Today([GROUP])
    asked = GROUP["at"] + 30 * 3_600_000
    h.typed("w_which_group", asked)
    h.at(asked + 1000).pump()
    assert any("task done · w_group «w_choco» · «w_created»" in t.text for t in h.model.calls[-1].prompt.conversation)


def test_past_the_high_mark_the_oldest_turns_fold_and_the_task_stays_its_own_line(store):
    h = Harness(store, grace=False, config=Config(timeline_high=100, timeline_low=60, folded_share_pct=90))
    h.conv.memory = _Today([GROUP])
    h.model.default = lambda ids: [Done(), reply("w_answer " * 8)]
    for n in range(6):
        h.typed(f"w_turn{n} " * 6, 1000 + n * 30_000)
        h.at(2000 + n * 30_000).pump()
    folds = [g["rebuilt"].get("TIMELINE") for g in _composed(h)]
    assert "fold" in folds
    today = h.model.calls[-1].prompt.conversation
    fold = today[0].text
    assert today[0].role == "system" and fold.startswith("TIMELINE · earlier today\n")
    assert re.search(r"\n\w{3} \d\d:\d\d(–\d\d:\d\d)? · \d turns · he: «w_turn\d", fold)   # an episode line, no model
    assert "00:00 · task done · w_group «w_choco» · «w_created»" in fold.splitlines()     # its own line, by its time
    before = messages(h.model.calls[folds.index("fold") - 1].prompt)
    assert messages(h.model.calls[-1].prompt)[0] == before[0]          # a fold never touches the layers above


def test_after_a_long_silence_the_earlier_session_folds_whole():
    cfg = Config()
    turns = [{"role": "user", "text": "w1", "at": 1000, "heard_chars": None},
             {"role": "agent", "text": "w_ok", "at": 2000, "heard_chars": 4, "final": True}]
    entries, until, why = timeline.plan([], 0, turns, [], now_ms=3_600_000, batch_ms=3_600_000, cfg=cfg,
                                        tz_offset_min=0)
    assert why == "session" and until == 2000 and entries[0]["text"].startswith("Thu 00:00 · 1 turns · he: «w1»")


def test_a_line_whose_sound_is_not_settled_never_folds_and_a_reopened_task_leaves_the_fold():
    cfg = Config()
    turns = [{"role": "user", "text": "w1", "at": 1000, "heard_chars": None},
             {"role": "agent", "text": "w_ok", "at": 2000, "heard_chars": None, "final": False}]
    entries, until, why = timeline.plan([], 0, turns, [], now_ms=3_600_000, batch_ms=3_600_000, cfg=cfg,
                                        tz_offset_min=0)
    assert until == 1000 and why == "session"                           # his turn folds; ours waits at the end
    kept = [{"at": 500, "text": "task done · w_group", "key": "task:t1"}]
    entries, _until, why = timeline.plan(kept, 600, [], [], now_ms=700, batch_ms=700, cfg=cfg, tz_offset_min=0)
    assert why == "reopened" and entries == []


def test_what_ended_is_a_task_as_history_and_only_an_act_on_his_data(monkeypatch):
    from memory.api import conv
    from nucleo import queue
    from nucleo.conversation_host import memory_read
    from widgets import effects
    monkeypatch.setattr(queue, "recent", lambda now=None, since=None: [
        {"id": "t1", "num": 7, "state": "done", "finished_at": 5.0, "title": "w_group", "outcome": "w_created"},
        {"id": "t2", "num": 8, "state": "failed", "finished_at": 6.0, "title": "w_send", "outcome": "500 bad-request"}])

    class _Rows:
        def __init__(self, account):
            pass

        def recent(self, table, n):
            act = lambda i, a: (i, {"id": i, "kind": "effect", "state": "provider_accepted", "updated_ms": 7000,
                                    "data": {"tool": "widget_action", "args": {"widget": "agenda", "action": a},
                                             "summary": f"widget_action · agenda · {a}"}})
            return [act("e1", "add_event"), act("e2", "show_week"), act("e3", "pause")]
    monkeypatch.setattr(conv, "Reader", _Rows)
    monkeypatch.setattr(effects, "of", lambda w, a: {"add_event": {"data.write"}, "show_week": {"data.read"},
                                                     "pause": {"data.write", "output.stop"}}.get(a, set()))
    got = memory_read._ended("a", 0)
    assert [g["text"] for g in got] == ["task #7 done · w_group · «w_created»", "task #8 failed · w_send",   # its number: his words reach it by it
                                        "done · widget_action · agenda · add_event"]
    assert [g["key"] for g in got] == ["task:t1", "task:t2", "act:e1"] and got[0]["at"] == 5000


def _ep(at: int, n: int = 40) -> dict:
    return {"at": at, "text": f"Tue 10:{at % 60:02d} · 3 turns · he: «{'w' * n}»", "key": ""}


def test_what_leaves_the_fold_first_is_an_episode_never_the_group_of_this_afternoon():
    cfg = Config(timeline_low=300, folded_share_pct=67)                # room for ~200 tokens of what is folded
    old_task = {"at": 1000, "text": "task done · w_group «w_choco» · «w_created»", "key": "task:t1"}
    entries = [old_task] + [_ep(2000 + i) for i in range(40)]
    turns = [{"role": "user", "text": "w1", "at": 5000, "heard_chars": None}]
    got, _until, why = timeline.plan(entries, 4000, turns, [old_task], now_ms=10 ** 7, batch_ms=10 ** 7, cfg=cfg,
                                     tz_offset_min=0)
    assert why == "session" and got[0] == old_task                   # the oldest line is a task: it stays
    assert len([e for e in got if not e["key"]]) < 40                  # episodes left to make room


def test_an_act_never_leaves_as_reopened_and_nothing_folds_when_what_ended_is_unknown():
    act = {"at": 500, "text": "done · widget_action · agenda · add_task", "key": "act:e1"}
    entries, _until, why = timeline.plan([act], 600, [], [], now_ms=700, batch_ms=700, cfg=Config(), tz_offset_min=0)
    assert why is None and entries == [act]                            # out of the bounded read is no reopening
    turns = [{"role": "user", "text": "w1", "at": 1000, "heard_chars": None}]
    entries, until, why = timeline.plan([], 0, turns, None, now_ms=3_600_000, batch_ms=3_600_000, cfg=Config(),
                                        tz_offset_min=0)
    assert (entries, until, why) == ([], 0, None)                     # its lines would be lost behind the point


def test_past_the_most_literal_turns_the_oldest_fold_before_a_read_could_drop_them():
    cfg = Config(timeline_max_turns=20)
    turns = [{"role": "user", "text": f"w{i}", "at": 1000 + i * 1000, "heard_chars": None} for i in range(25)]
    _entries, until, why = timeline.plan([], 0, turns, [], now_ms=30_000, batch_ms=30_000, cfg=cfg, tz_offset_min=0)
    assert why == "fold" and len([t for t in turns if t["at"] > until]) <= cfg.timeline_max_turns // 2


def _claim(value, ev_id):
    return {"entity": "", "period": "", "metric": "", "direction": "", "value": value, "evidence_id": ev_id}


def test_what_the_engine_put_in_the_prompt_is_evidence_and_our_reply_is_not(store):
    """The operator's decision (2026-11-24): a figure may rest on what the engine put in the prompt from its own stores
    — TIMELINE's line of a task with its time and result, HIM — never on a reply of ours."""
    from nucleo.conversation_host import boot
    h = Harness(store, grace=False)
    h.conv.figures = boot.readers()["figures"]                         # as the host reads them
    h.conv.memory = _Today([{"at": 13 * 3_600_000 + 51 * 60_000, "text": "task done · w_search · «w_rating 4.6»",
                             "key": "task:t2"}])
    rounds = iter([[Done(), reply("w_seven 7.7")],
                   [Done(), reply("w_rated", [_claim(4.6, "TIMELINE"), _claim(13.51, "TIMELINE")])],
                   [Done(), reply("w_said", [_claim(7.7, "TIMELINE")])], [Done(), reply("w_said", [_claim(7.7, "TIMELINE")])]])
    h.model.default = lambda ids: next(rounds)
    for n, t in enumerate((1000, 60_000, 120_000)):
        h.typed(f"w{n}", t)
        h.at(t + 1000).pump()
    said = [o.text for o in h.mouth.orders]
    assert said[1] == "w_rated"                                        # its result and its time back the figures
    assert "w_said" not in said                                        # a figure only our reply said: refused


def test_in_shadow_an_unsourced_figure_goes_out_as_written_and_is_annotated(store):
    """The operator's decision (2026-11-24): the numbers gate no longer holds a reply — off (`claims_block`), each
    figure that matches no evidence is annotated with its source, `ours` when a reply of ours said it, else `none`."""
    from nucleo.conversation_host import boot
    from nucleo.conversation_host import config as host
    assert host.prefs("claims_block", None) is False                   # the declared value, read as the host reads it
    h = Harness(store, grace=False, shadow=True, prefs=host.prefs)
    h.conv.figures = boot.readers()["figures"]
    rounds = iter([[Done(), reply("w_seven 7.7")],
                   [Done(), reply("w_free", [_claim(7.7, "TIMELINE"), _claim(9.9, "TIMELINE")])]])
    h.model.default = lambda ids: next(rounds)
    for n, t in enumerate((1000, 60_000)):
        h.typed(f"w{n}", t)
        h.at(t + 1000).pump()
    assert [o.text for o in h.mouth.orders][-1] == "w_free"            # published as the model wrote it
    noted = [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "claims_unsourced"]
    assert len(noted) == 1 and noted[0]["sources"] == ["ours", "none"]
    assert not [p for k, lab, p in h.tel.events if p.get("command") == "reply_blocked"]     # nothing was held
    assert not [p for k, lab, p in h.tel.events if str(p.get("command", "")).startswith("evidence_")]   # none counted


def test_in_shadow_figures_it_declared_no_claim_for_are_annotated_too(store):
    from conversation.ports import UNCLAIMED
    h = Harness(store, grace=False, shadow=True)
    h.model.default = lambda ids: [Done(), reply("w_tall 330", **{UNCLAIMED: 1})]
    h.typed("w0", 1000)
    h.at(2000).pump()
    noted = [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "claims_unsourced"]
    assert [o.text for o in h.mouth.orders] == ["w_tall 330"] and len(noted) == 1 and noted[0]["unclaimed"] == 1


def test_with_claims_block_on_the_same_figures_hold_the_reply(store):
    from nucleo.conversation_host import boot
    h = Harness(store, grace=False, shadow=True, prefs=lambda key, default: key == "claims_block" or default)
    h.conv.figures = boot.readers()["figures"]
    h.model.default = lambda ids: [Done(), reply("w_free", [_claim(9.9, "TIMELINE")])]
    h.typed("w0", 1000)
    h.at(2000).pump()
    assert "w_free" not in [o.text for o in h.mouth.orders]             # the blocking path, as before the decision
    assert [p for k, lab, p in h.tel.events if p.get("command") == "reply_blocked"]


def test_what_an_episode_quotes_of_our_reply_is_never_evidence():
    turns = [{"role": "user", "text": "w_how many", "at": 1000, "heard_chars": None},
             {"role": "agent", "text": "w_twelve 12", "at": 2000, "heard_chars": 11, "final": True}]
    folded = timeline.episodes(turns, 720_000, 10, 0)
    got = timeline.evidence(folded, 2000, [], [], 3000, Config(), 0)
    assert "12" not in got["text"] + got["his"] and "12" in got["ours"] and "w_how many" in got["his"]


def test_a_figure_from_what_we_answered_in_a_read_episode_is_annotated_ours(monkeypatch):
    """A recall's episode quotes what we answered then; a figure repeated from it is ours, not one from nowhere."""
    from types import SimpleNamespace
    from conversation.manager import claims, ending
    from nucleo.conversation_host import boot
    seen = {}
    monkeypatch.setattr(ending, "_emit", lambda conv, label, r, **kw: seen.update(kw))
    conv = SimpleNamespace(figures=boot.readers()["figures"])
    read = SimpleNamespace(data={"lines": [{"who": "episode", "text": "10:00 · 3 turns · he: «w_hola» · we: «w_son 42»"}]})
    bad = [(claims.Claim("", "", "", "", 42.0, "memory"), "no_match"), (claims.Claim("", "", "", "", 9.0, "memory"), "no_match")]
    claims.annotate(conv, SimpleNamespace(known={}, unclaimed=0), bad, {}, steps=[(None, read)])
    assert seen["sources"] == ["ours", "none"]
