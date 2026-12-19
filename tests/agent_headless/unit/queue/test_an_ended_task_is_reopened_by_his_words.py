"""A task that ENDED a moment ago is still listed with what is open, and his words to it bring the SAME task back
(INI-078 #5, commit b).

An ended task is archived in place; for a while — the recent window, a rule with readers (genesis
`tasks.recent_window_min`) — OPEN lists it by its #n with how it ended. His words to it («not these, others») are the
model's `reopen_task(#n)`: the same task is relaunched on its own row by the one continuation door (`task_uid`), and
the queue reopens it at the head of its lane — its sheet, its brief, what it kept. A message that went is not brought
back; a task older than the window is not listed, so no number reaches it.
INI-083 N17/N18: `task_say` NEVER relaunches an ended task (measured: «how did it go?» handed to #n ran it again). It
answers as a find does — how it ended, from the row — with `delivered: false` and the relaunch door named as data
(`relaunch`), never a sentence; several destinations with one ended: that one is `not_taken`. A new ORDER on a widget
whose ended build still holds its draft (`confirm.building`, N12) reopens that row through `start_task`, never as a
say. Disarm: the ARCHIVED branch of `_say_one` back to `_reopen_it` → red; `_start` straight to `_say_one` → red.
"""
from __future__ import annotations

import time

import pytest

from memory import tasks_store as ts
from nucleo import circuit, queue
from nucleo.conversation_host import acts_tasks, open_block


def _ended(title="w_ski boots under 300", outcome="five found", owner="worker"):
    tid = queue.add(owner, title, goal=title)
    queue.signal(tid, "start", by="pulse")
    circuit.settle(row=tid, state="done", outcome=outcome)
    return tid, ts.task_get(tid)["num"]


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    from memory import api as memory
    from nucleo import dispatch
    monkeypatch.setattr(memory, "write", lambda *a, **k: None)
    monkeypatch.setattr(dispatch, "_SESSIONS", {}, raising=False)
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))


def test_a_task_that_ended_a_moment_ago_is_listed_in_OPEN_by_its_number():
    _, n = _ended()
    assert [r["num"] for r in queue.recent()] == [n]
    line = open_block.text().split("\n")[-1]
    assert line.startswith(f"#{n} · worker · ended done (") and "w_ski boots under 300" in line and "«five found»" in line
    later = time.time() + queue.recent_window_s() + 60
    assert queue.recent(later) == [] and open_block.text(later) == "", "past the window it is no longer listed"


def test_his_words_to_it_bring_the_same_task_back_at_the_head_of_its_lane(monkeypatch):
    from nucleo.acts import errand
    from nucleo.circuit import ledger
    from nucleo.conversation_host import routing
    tid, n = _ended()
    other = queue.add("worker", "w_next in line")
    seen = {}

    def escalate(request, context=None):                       # the one errand door: here, only its ledger half
        seen.update(request=request, context=dict(context or {}))

        class Rec:
            task_id, title, kind, surface, sheet, goal = "9", "", "research", "", "", request
        ledger.opened(Rec(), context)
        return 9
    monkeypatch.setattr(errand, "escalate_to_slowbrain", escalate)
    monkeypatch.setitem(routing._last, "said", "w_not these, cheaper ones")
    r = acts_tasks._reopen({"task": f"#{n}"})
    assert r.status == "ok" and r.data == {"task": f"#{n}", "reopened": True, "title": "w_ski boots under 300", "says": "cover"}
    assert seen["context"]["task_uid"] == tid and "w_not these, cheaper ones" in seen["request"], "his own words"
    row = ts.task_get(tid)
    assert (row["state"], row["outcome"], row["finished_at"]) == ("pending", "", None), "the SAME row, reopened"
    assert [r["id"] for r in queue.view()["worker"]["pending"]] == [tid, other], "…at the head of its lane"
    assert queue.recent() == []


def test_a_message_that_went_is_not_brought_back_and_a_number_names_its_row_for_good(monkeypatch):
    """OPEN lists what ended in the last window; the NUMBER names the row whenever it ended (TIMELINE gives it): two
    hours later his words to it still bring the same task back. Disarm: `numbered` reads only what OPEN lists → an
    older row is `not_open` → red."""
    from nucleo.acts import errand
    _, n = _ended("✉ w_ana · «w_late»", "sent", owner="send")
    r = acts_tasks._reopen({"task": f"#{n}"})
    assert r.status == "failed" and r.data["reason"] == "archived" and r.data["outcome"] == "sent"
    tid, old = _ended("w_flights last month")
    ts._db_mod.get_db().execute("UPDATE tasks SET finished_at=? WHERE id=?", (int(time.time() - 2 * 3600), tid))
    assert queue.recent() and tid not in [r["id"] for r in queue.recent()], "OPEN no longer lists it"
    seen = {}
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: seen.update(ctx=context) or 9)
    again = acts_tasks._reopen({"task": f"#{old}"})
    assert again.status == "ok" and again.data["reopened"] is True and seen["ctx"]["task_uid"] == tid
    assert acts_tasks._reopen({"task": "#99999"}).data["reason"] == "not_open", "a number no task has is no task"


def test_a_send_whose_question_expired_comes_back_with_what_it_held_and_his_words(monkeypatch):
    """A message waited for his yes past its deadline and was closed. «I confirm it», routed to it by its #n, brings
    the SAME task back as the send it was (its playbook, read off the row like a resumption), with the call its
    question held in what the worker reads and his sentence on the row — where the exit door will find the words the
    worker cites. Disarm: `on_words` keeps neither → red."""
    from nucleo.acts import errand
    from nucleo.circuit import asker
    from nucleo.conversation_host import routing
    from nucleo.workers import exit_risk, task_record
    tid = queue.add("worker", "w_message for Quinn", goal="w_tell Quinn I am on my way")
    queue.signal(tid, "start", by="pulse")
    assert queue.wrote(tid, "progress", playbook="message")
    call = {"widget_id": "mensajeria", "action": "send_to", "payload": {"contact": "Quinn Ferrer", "text": "w_on my way"}}
    asker.ask(tid, {"ask_id": "q-exp", "question": "w_shall I send it?", "retained": {"action": "widget_data", "payload": call}})
    circuit.settle(row=tid, state="cancelled", outcome="closed: no answer in 10 minutes")
    n = ts.task_get(tid)["num"]
    seen = {}
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: seen.update(
        request=request, context=dict(context or {})) or 9)
    monkeypatch.setitem(routing._last, "said", "ok, I confirm it, send it")
    r = acts_tasks._reopen({"task": f"#{n}"})
    assert r.status == "ok" and r.data["reopened"] is True
    assert r.data["says"] == "cover", "reopening by his words is handing them over: the manager only acknowledges"
    from nucleo.request import send_errand
    step = send_errand.brief_block({"playbook": "message", "send": {"widget": "mensajeria", "action": "send_to"}})
    from nucleo.workers.prompts.catalog import words
    formula = words("confirm_step")
    assert "confirmed_by" in formula and formula in seen["request"] and formula in step, \
        "the note names the confirmation step, in the one wording the worker's method has"
    from nucleo.workers.prompts import build
    prompt = build._build_prompt(seen["request"], "", True, playbook="message", task_context=seen["context"])
    assert prompt.count(formula) == 1
    assert seen["context"]["playbook"] == "message" and seen["context"]["task_uid"] == tid
    assert "Quinn Ferrer" in seen["request"] and "w_on my way" in seen["request"] and "send_to" in seen["request"]
    assert [x["text"] for x in ts.artifact_get(tid, task_record.SAID_SLOT)] == ["ok, I confirm it, send it"]
    assert exit_risk.his_own_words(tid, "I confirm it"), "the sentence the worker will cite is his, on this row"


@pytest.mark.parametrize("code", ["es", "en"])
def test_the_confirmation_step_says_what_counts_and_that_the_order_does_not(code):
    """Measured 2026-11-25 with the real model: told «his words in this task — in the order… — if they confirm it», a
    worker cited the order itself («tell her I am on my way») and the message left with no question. The step names
    the two things that confirm and says the order is not one of them; with neither, the call carries no
    `confirmed_by` and the engine asks. The exit door still checks provenance alone."""
    import json
    from pathlib import Path
    step = json.loads((Path("i18n/genesis") / code / "voice.json").read_text(encoding="utf-8"))["worker_brief"]["confirm_step"]
    assert step.count("confirmed_by") == 2, "when to cite his words, and to call with none otherwise"
    assert "NO" in step or "NOT" in step, "the order is not his confirmation"
    assert "in the order" not in step and "en la orden," not in step, "the order is no place to look for his yes"


@pytest.mark.parametrize("said", ["retoma la 2", "pick number two back up"])
def test_reopen_task_by_its_number_brings_that_row_back_and_by_words_only_shows_it(monkeypatch, said):
    """INI-083 N10-rest / N17. Pass 4: «Retoma la 2» had no way to the row by its number (`reopen_task` took only a
    query → `nothing_like_it` → a new row); and «¿cómo acabó lo de las gasolineras?» found the row by words, SHOWED its
    result, and the receipt said `reopened`, so the model told him it was running again. Now `task` (#n) goes through
    `numbered` and reopens THAT row; an open one has nothing to reopen; a query only finds, and its receipt says the
    task did not run. Disarm: the `task` branch dropped → no reopen by number (red)."""
    from nucleo.acts import canvas, errand
    from nucleo.conversation_host import routing
    from nucleo.errands import task_recall
    tid, n = _ended()
    seen = {}
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: seen.update(ctx=context) or 9)
    monkeypatch.setitem(routing._last, "said", said)
    r = acts_tasks._reopen({"task": f"#{n}"})
    assert r.status == "ok" and r.data["reopened"] is True and seen["ctx"]["task_uid"] == tid, r.data
    still = queue.add("worker", "w_running one")
    assert acts_tasks._reopen({"task": f"#{ts.task_get(still)['num']}"}).data["reason"] == "still_open"
    assert acts_tasks._reopen({"task": "#99999"}).data["reason"] == "not_open"
    monkeypatch.setattr(task_recall, "voice_turn", lambda q, h: {"show": f"results::{tid}", "id": tid, "title": "w_ski boots"})
    monkeypatch.setattr(canvas, "apply", lambda *a, **k: None)
    seen.clear()
    found = acts_tasks._reopen({"query": "the ski boots"})
    assert found.status == "ok" and "reopened" not in found.data and found.data["note"] == acts_tasks.SHOWN
    assert found.data["ended"] == "five found", "the find carries how the row ended, in the row's own words"
    assert seen == {}, "a find never runs the task again"
    assert acts_tasks._reopen({}).data["reason"] == "task_or_query", "neither: one of the two is required"


def _no_relaunch(monkeypatch):
    from nucleo.acts import errand
    ran = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: ran.append(request) or 9)
    return ran


@pytest.mark.parametrize("said", ["w_how did it go?", "w_¿cómo ha ido?"])
def test_words_handed_to_an_ended_task_tell_how_it_ended_and_relaunch_nothing(monkeypatch, said):
    from nucleo.conversation_host import routing
    ran = _no_relaunch(monkeypatch)
    tid, n = _ended()
    monkeypatch.setitem(routing._last, "said", said)
    r = acts_tasks._say({"task": f"#{n}", "text": said})
    assert r.status == "failed" and r.data["delivered"] is False and r.data["ended"] == "five found", r.data
    assert r.data["relaunch"] == {"act": "reopen_task", "task": f"#{n}"} and "reopened" not in r.data
    assert ran == [] and ts.task_get(tid)["state"] == "done", "nothing ran again: the row stays ended"


def test_several_destinations_with_one_ended_hand_the_open_one_and_leave_the_ended_not_taken(monkeypatch):
    from nucleo.switchboard import act, board
    ran = _no_relaunch(monkeypatch)
    _, ended = _ended()
    live = queue.add("worker", "w_live one", goal="w_live one")
    queue.signal(live, "start", by="pulse")
    monkeypatch.setattr(board, "open_processes", lambda: [{"key": live, "title": "w_live one"}])
    monkeypatch.setattr(act, "deliver", lambda p, said, **k: True)
    m = ts.task_get(live)["num"]
    r = acts_tasks._say({"task": f"#{m} #{ended}"})
    assert r.status == "ok" and r.data["tasks"] == [f"#{m}"], r.data
    assert [x["task"] for x in r.data["not_taken"]] == [f"#{ended}"] and ran == []


def test_a_new_order_on_a_widget_whose_ended_build_holds_its_draft_reopens_that_row(monkeypatch):
    from nucleo.dispatch import confirm
    seen = {}
    from nucleo.acts import errand
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: seen.update(ctx=context) or 9)
    tid, n = _ended("w_expenses widget")
    monkeypatch.setattr(confirm, "building", lambda wid: tid if wid == "w-expenses" else "")
    monkeypatch.setattr(acts_tasks, "errand_context", lambda args: {"widget": "w-expenses"})
    r = acts_tasks._start({"request": "w_add a monthly total", "widget": "w-expenses", "kind": "code"})
    assert r.status == "ok" and r.data["reopened"] is True and seen["ctx"]["task_uid"] == tid, r.data


def _refusal(title, legacy=False):
    from nucleo.circuit import asker, ledger
    import asyncio
    from nucleo.cli import worker_api
    uid = queue.add("worker", title, goal=title)
    queue.signal(uid, "start", by="pulse")
    queue.wrote(uid, "progress", playbook="message")
    ledger.card_written(uid, heard="without asking again")
    body = {"contact": "Test Contact", "text": title}
    held = {"action": "widget_data", "payload": {"widget_id": "mensajeria", "action": "send_to", "payload": body}}
    entry = {"ask_id": "first", "retained": held, "declined": True, "answered_at": time.time(),
             "state": "answered", "refused_send" if legacy else "refused_goal": True}
    if legacy:
        ts.artifact_put(uid, asker.ASK_SLOT, entry)  # a pre-claim question
        ts.artifact_put(uid, circuit.DECLINED_SLOT, {"action": "send_to", "at": time.time()})
        queue.signal(uid, "cancelled", by="him")
    else:
        assert asker.ask(uid, {"ask_id": "first", "retained": held, "question": "Send?"}) == "first"
        assert asyncio.run(worker_api.answer("first", "", choice=1, resume=False))
        assert asker.answered(uid)["first"]["declined"]
    return uid, f"#{ts.task_get(uid)['num']}", body


@pytest.mark.parametrize("legacy", [False, True])
def test_explicit_recall_only_a_find_even_without_a_sheet(monkeypatch, legacy):
    import asyncio
    import json
    from memory import api as memory
    from nucleo.acts import errand
    from nucleo.conversation_host import memory_read
    writes = []
    monkeypatch.setattr(memory, "write", lambda *a, **k: writes.append(k))
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda *a, **k: pytest.fail("a find ran"))
    uid, tag, _ = _refusal("w_lighthouse", legacy)
    assert ts.task_get(uid)["state"] == "cancelled"
    assert not queue.recent() and not open_block.text() and not memory_read._ended("", 0)
    assert any(w["meta"]["task_id"] == uid for w in writes if w.get("kind") == "task")
    other, _ = _ended()
    lines = [{"kind": "task", "id": 1}, {"kind": "task", "id": 2}]
    monkeypatch.setattr(memory, "recall", lambda *a, **k: {"lines": lines})
    monkeypatch.setattr(memory, "pill", lambda i: {"meta": json.dumps({"task_id": uid if i == 1 else other})})
    assert asyncio.run(memory_read.MemoryRead().recall("", "lighthouse", k=2)) == lines[1:]
    for args in ({"query": "lighthouse"}, {"query": "lighthouse unrelated", "task": tag}):
        found = acts_tasks._reopen(args)
        assert found.status == "ok" and found.data["task"] == tag and found.data["goal"] == "w_lighthouse"
        assert not found.data.get("reopened") and not found.data.get("shown")
    assert ts.task_get(uid)["state"] == "cancelled"


@pytest.mark.parametrize("old_card", [False, True])
def test_explicit_recall_new_order_only_resets_authority_on_its_row(monkeypatch, old_card):
    from nucleo.acts import errand
    from nucleo.circuit import ask_trace, asker, ledger
    from nucleo.conversation_host import routing
    from nucleo.dispatch import confirm
    from nucleo.request import asked, send_receipt
    from nucleo.workers import exit_risk
    uid, tag, body = _refusal("w_harbour")
    other, _, second = _refusal("w_ferry")
    confirm.confirmed_on_row(uid)
    send_receipt._mark_landed(uid, "mensajeria", "send_to", dict(body, text="delivered"))
    ts.artifact_put(uid, ask_trace.ANSWERS, [{"text": "old waiver", "at": time.time(), "by": ask_trace.YES,
                                             ask_trace.FOR: {"type": "payment", "ref": "one"}}])
    filed = asker.answered(uid)
    for result in ("done", "unknown", "declined"):
        from nucleo.request.consent_ask import act_terms
        filed[result] = {"question": "", "answer": "", "terms": act_terms("mensajeria", "send_to", dict(body, text=result)), "outcome": result}
    ts.artifact_put(uid, asker.ANSWERED_SLOT, filed)
    seen = []

    def escalate(request, context):
        class Rec:
            task_id, title, kind, surface, sheet, goal = "9", "", "message", "", "", request
        assert not confirm.confirmed(context)
        assert "Test Contact" in request and "confirmed_by" in request
        seen.append(context)
        ledger.opened(Rec(), context)
        return 9

    monkeypatch.setattr(errand, "escalate_to_slowbrain", escalate)
    monkeypatch.setitem(routing._last, "said", "find the harbour message")
    monkeypatch.setattr(asked, "_ask", lambda *a: asked.NOT_REQUESTED)
    assert acts_tasks._reopen({"task": tag}).status == "failed" and not seen
    monkeypatch.setitem(routing._last, "said", "send the harbour message now")
    def read(system, user):
        assert system == asked.INSTRUCTION and tag in user and "w_harbour" in user
        return asked.REQUESTED

    monkeypatch.setattr(asked, "_ask", read)
    assert acts_tasks._reopen({"task": tag}).data["reopened"]
    assert len(seen) == 1 and seen[0]["task_uid"] == uid and ts.task_get(uid)["state"] == "pending"
    assert not confirm.confirmed({"task_uid": uid}) and not circuit.declined(uid)
    assert not exit_risk.his_own_words(uid, "without asking again")
    assert not exit_risk.his_own_words(uid, "old waiver") and exit_risk.his_own_words(uid, "send the harbour message now")
    assert ask_trace.grant(uid, "payment", "one") == ask_trace.NONE
    assert exit_risk.held_exit(uid, "mensajeria", "send_to", body, "") == (False, "")
    for result in ("done", "unknown", "declined"):
        assert exit_risk.held_exit(uid, "mensajeria", "send_to", dict(body, text=result), "")[1]
    assert exit_risk.held_exit(other, "mensajeria", "send_to", second, "")[1]
    from types import SimpleNamespace
    from nucleo.workers import exit_gate
    from widgets import contract
    monkeypatch.setattr(contract, "would_refuse", lambda *a, **k: None)
    rec = SimpleNamespace(task_id="9", uid=uid, playbook_chosen="message", started=time.time(), depth=0,
                          trace_id="", surface="", sheet="", mandate={}, reading=None, heard=[], own_words=True)

    def leave(**fields):
        return exit_gate.leave(rec, "widget_data", {"widget_id": "mensajeria", "action": "send_to",
                                                    "payload": {**body, **fields}})

    monkeypatch.setattr(exit_gate, "his_rule", lambda cls: "ask")
    monkeypatch.setattr(exit_gate, "asks_by_itself", lambda *a: True)
    assert leave(confirmed_by="old waiver").verdict == "ask"
    monkeypatch.setattr(exit_gate, "his_rule", lambda cls: "allow")
    monkeypatch.setattr(exit_gate, "asks_by_itself", lambda *a: False)
    assert leave().verdict == "released"
    assert leave(text="declined").verdict == "refused"
    assert leave(text="delivered").verdict == "refused"
    assert send_receipt.landed(uid, "mensajeria", "send_to", dict(body, text="delivered"))
    assert asker.answered(uid) == filed and ts.artifact_get(uid, circuit.DECLINED_SLOT)
    if old_card:
        ledger.card_written(uid, renewed_ask="first")  # a row saved by the single-id writer
    import asyncio
    from nucleo.cli import worker_api
    queue.signal(uid, "start", by="pulse")
    held = asker.artefact(uid)["retained"]
    assert asker.ask(uid, {"ask_id": "second", "question": "Send?", "retained": held}) == "second"
    assert asyncio.run(worker_api.answer("second", "", choice=1, resume=False))
    assert exit_risk.held_exit(uid, "mensajeria", "send_to", body, "")[1]
    assert ts.task_get(uid)["state"] == "cancelled"
    assert leave().verdict == "refused"
    assert acts_tasks._reopen({"task": tag}).data["reopened"]
    assert leave().verdict == "released"
    assert all(leave(text=text).verdict == "refused" for text in ("declined", "done", "unknown", "delivered"))
    assert set(asker.answered(uid)) == {*filed, "second"}
    confirm.confirmed_on_row(uid)
    assert confirm.confirmed({"task_uid": uid})


def test_explicit_recall_a_missing_or_ambiguous_search_never_starts_work(monkeypatch):
    from nucleo import jev
    from nucleo.errands import task_recall
    ran = _no_relaunch(monkeypatch)
    monkeypatch.setattr(jev, "select_many_status", lambda *a, **k: ([], "unavailable"))
    monkeypatch.setattr(task_recall, "sheet_named_by", lambda q: None)
    a, _, _ = _refusal("ferry north")
    b, _, _ = _refusal("ferry south")
    assert acts_tasks._reopen({"query": "ferry"}).data["reason"] == "which_one"
    assert acts_tasks._reopen({"query": "airship"}).data == {"reason": "nothing_like_it", "start_it_again": False}
    assert not ran and all(ts.task_get(uid)["state"] == "cancelled" for uid in (a, b))


def test_explicit_recall_a_draft_cancelled_for_another_act_still_reopens_by_widget(monkeypatch):
    from nucleo.dispatch import confirm
    uid = queue.add("worker", "w_expenses", kind="code")
    queue.signal(uid, "start", by="pulse")
    ts.artifact_put(uid, circuit.DECLINED_SLOT, {"send": False, "action": "install", "at": time.time()})
    circuit.settle(row=uid, state="cancelled", by="him", why="said_no")
    assert uid in [r["id"] for r in queue.recent()]
    ran = _no_relaunch(monkeypatch)
    monkeypatch.setattr(confirm, "building", lambda wid: uid)
    monkeypatch.setattr(acts_tasks, "errand_context", lambda args: {"widget": "w-expenses"})
    result = acts_tasks._start({"request": "w_add a monthly total", "widget": "w-expenses", "kind": "code"})
    assert result.data["reopened"] and len(ran) == 1


def test_explicit_recall_a_model_cannot_swap_his_task_number(monkeypatch):
    from nucleo.conversation_host import routing
    from nucleo.request import asked
    ran = _no_relaunch(monkeypatch)
    first, tag, _ = _refusal("ferry north")
    second, wrong, _ = _refusal("ferry south")
    monkeypatch.setitem(routing._last, "said", f"send {tag} now")
    monkeypatch.setattr(asked, "_ask", lambda *a: asked.REQUESTED)
    assert acts_tasks._reopen({"task": wrong}).status == "failed"
    assert not ran and all(ts.task_get(uid)["state"] == "cancelled" for uid in (first, second))


def test_explicit_recall_reads_and_passes_the_whole_order_or_neither(monkeypatch):
    from nucleo.acts import errand
    from nucleo.conversation_host import routing
    from nucleo.request import asked
    from nucleo.workers import task_record
    uid, tag, _ = _refusal("w_harbour")
    judged, launched = [], []
    monkeypatch.setattr(asked, "_ask", lambda system, user: judged.append(user) or asked.REQUESTED)
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context: launched.append(request) or 9)
    order = "send " + "x" * 591 + " now"
    assert len(order) == 600
    monkeypatch.setitem(routing._last, "said", "cancel instead of " + order)
    assert acts_tasks._reopen({"task": tag}).status == "failed"
    assert not judged and not launched and not ts.artifact_get(uid, task_record.SAID_SLOT)
    monkeypatch.setitem(routing._last, "said", order)
    assert acts_tasks._reopen({"task": tag}).data["reopened"]
    assert len(judged) == len(launched) == 1 and order in judged[0] and order in launched[0]
    assert ts.artifact_get(uid, task_record.SAID_SLOT)[-1]["text"] == order


@pytest.mark.parametrize("meta, reason", [("{private", "JSONDecodeError"), ('["private"]', "TypeError"),
                                         ("null", "TypeError")])
def test_unreadable_task_metadata_only_excludes_its_own_line(monkeypatch, caplog, meta, reason):
    import asyncio
    from memory import api as memory
    from nucleo.conversation_host import memory_read
    lines = [{"kind": "task", "id": 4711}, {"kind": "task", "id": 2}]
    monkeypatch.setattr(memory, "recall", lambda *a, **k: {"lines": lines})
    monkeypatch.setattr(memory, "pill", lambda i: {"meta": meta if i == 4711 else "{}"})
    with caplog.at_level("DEBUG", logger=memory_read.logger.name):
        assert asyncio.run(memory_read.MemoryRead().recall("", "query", k=2)) == lines[1:]
    assert [r.getMessage() for r in caplog.records if r.name == memory_read.logger.name] == [
        f"Automatic recall skipped unreadable task metadata ({reason})"]
