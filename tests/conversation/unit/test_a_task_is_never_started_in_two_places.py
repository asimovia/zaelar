"""A task is never started in two places (C16, CRIT-T2e; operator, 2026-11-22).

Measured on his engine at 20:19: a widget action that leaves became a worker task carrying a payload the manager had
prepared — the manager invented the group names, the worker spent 3.5 min re-deriving them, the exit door refused.
The rule: two paths only — the manager's ONE declared call, or the worker. An action its manifest makes ESCALATE
(`widgets/actions.classify`: it leaves — a message too — or escalates) is WORK: named to the manager without fields;
called anyway, it opens the same task with his words and no payload; the end the exit door writes with the real call
wins; with the question open, his words go to THAT task. Each guard disarmed is seen red.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from widgets import actions, brief, runtime


def _catalogue() -> list[tuple[str, str, dict]]:
    return [(str(m.get("id")), n, s) for m in runtime.catalog() if not runtime.workers_only(m)    # the manager's
            for n, s in sorted((m.get("actions") or {}).items()) if isinstance(s, dict) and s.get("internal") is not True and s.get("row_verb") is not True]


WORK = [(w, a) for w, a, s in _catalogue() if not actions.direct(s, a)]
MESSAGES = [("mensajeria", "reply"), ("mensajeria", "send_to"), ("mensajeria", "send_draft"), ("mensajeria", "forward")]


def _offered_fields() -> dict[str, set[str]]:
    """Every action whose fields the manager is offered (`_payload_keys`, what read_widget gives)."""
    out = {}
    for m in runtime.catalog():
        acts = (runtime.get(str(m.get("id"))) or {}).get("actions") or {}
        keys = brief._payload_keys(acts)
        out[str(m.get("id"))] = {item.split(":", 1)[0].strip() for item in keys.split(" ; ") if item}
    return out


def test_the_manager_is_offered_no_work_action_with_fields():
    """The ratchet: no action its manifest does not declare `direct` — a message included — reaches the manager with
    fields; each is named, marked."""
    assert {("mensajeria", a) for a in ("create_group", "add_to_group", "remove_from_group", "leave_group")} \
        | {("agenda", "invite"), ("agenda", "rsvp_meeting")} | set(MESSAGES) <= set(WORK)
    fields, index = _offered_fields(), " | ".join(brief.index())
    assert not [(w, a) for w, a in WORK if a in fields.get(w, set())], "work offered with fields"
    assert all(f"{a.split('_', 1)[-1]}{brief.WORK}" in index or f"{a}{brief.WORK}" in index for w, a in WORK), index


def test_disarmed_work_is_offered_with_fields_again(monkeypatch):
    monkeypatch.setattr(actions, "direct", lambda spec, name="", acts=None: True)
    assert [(w, a) for w, a in WORK if a in _offered_fields().get(w, set())], "the guard the ratchet exists for"


@pytest.fixture
def door(monkeypatch):
    from conversation.ports import ToolResult
    from nucleo.conversation_host import acts_tasks, routing
    from server import voice_api
    got = {"started": []}
    monkeypatch.setattr(voice_api, "open_instances", lambda: [])
    monkeypatch.setattr(routing, "said", lambda: "w_his words")
    monkeypatch.setattr(acts_tasks, "_start", lambda args: got["started"].append(args) or ToolResult("ok", {"task": 3}))
    return got


def _act(wid, act, payload):
    from nucleo.conversation_host import acts_widget
    return asyncio.run(acts_widget.widget_act({"widget": wid, "action": act, "payload": payload}, "x_1"))


@pytest.mark.parametrize("wid,act", [w for w in WORK if w[0] != "navegador"])
def test_widget_action_on_work_starts_nothing_and_names_the_one_door(door, wid, act):
    """A task is born in ONE place, `start_task`, where the model decides his words are a new task and words the
    request (measured 2026-11-25: called with a task action, the widget door opened a second task for a message whose
    task was already open). Called with work, the widget door starts nothing and names that call."""
    got = _act(wid, act, {"name": "w_invented", "members": ["w_nobody"], "groups": ["w_g"], "n": 9})
    assert got.status == "failed" and got.data["reason"] == "this_is_a_task" and got.data["call"] == "start_task"
    assert (got.data["widget"].split("::")[0], got.data["action"]) == (wid, act) and door["started"] == []


def test_disarmed_work_reaches_the_task_with_the_models_fields(door, monkeypatch):
    """Without the guard the invented names resolve as ids first — the manager has started the work."""
    from widgets import refs
    seen = []
    monkeypatch.setattr(actions, "direct", lambda spec, name="", acts=None: True)
    monkeypatch.setattr(actions, "classify", lambda spec, name="": actions.FAST)
    monkeypatch.setattr(refs, "resolve_ids", lambda b, a, p: seen.append(p) or SimpleNamespace(ok=True, payload=p))
    _act("mensajeria", "create_group", {"name": "w_invented", "members": ["w_nobody"]})
    assert seen and seen[0]["name"] == "w_invented"


@pytest.mark.parametrize("act", [a for _w, a in MESSAGES])
def test_a_message_is_a_task_like_any_act_that_leaves(door, act):
    """«dile a Tony que llego en 10 minutos»: the message act opens the task with his words and its NAME — the worker
    finds the person, asks once at the exit, sends by the card's act and ends on the connector's receipt."""
    from nucleo.conversation_host import acts_tasks
    got = _act("mensajeria", act, {"contact": "w_ana", "n": 1, "text": "w_hello"})
    assert got.data["reason"] == "this_is_a_task" and door["started"] == []
    ctx = acts_tasks.errand_context({"request": "w_tell her I am ten minutes away", "widget": "mensajeria", "action": act})
    assert ctx["first_act"] == {"widget": "mensajeria", "action": act} and ctx["heard"] == "w_his words"


DIRECT = [(w, a) for w, a, s in _catalogue() if actions.direct(s, a)]


def test_start_task_on_a_direct_action_hands_it_back_and_on_work_opens_it(monkeypatch):
    """The mirror (FD-0 P1, 2026-11-25): asked as a task, an action its manifest declares `direct` is no task — the
    door starts nothing and gives it back with its fields to call now; WORK still opens its task. Every manifest's
    every offered action, so one declared later inherits it (measured: searching an email went to a task 17 of 20)."""
    from nucleo.acts import errand
    from nucleo.conversation_host import acts_tasks
    from nucleo.conversation_host import routing
    monkeypatch.setitem(routing._last, "said", "w_his words")           # his order of this turn (the reader: `asked`)
    started = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: started.append(context) or "t-1")
    assert len(DIRECT) >= 100 and WORK
    bounced = {(w, a): acts_tasks._start({"request": "w_his words", "widget": w, "action": a}) for w, a in DIRECT}
    assert not started and all(r.status == "ok" and r.data["runs_as"] == "direct" and r.data["call"] == "widget_action"
                               for r in bounced.values()), "a direct action asked as a task is handed back, never refused"
    assert "q" in bounced[("mensajeria", "search_archive")].data["fields"]
    for w, a in WORK:
        assert acts_tasks._start({"request": "w_his words", "widget": w, "action": a}).status == "ok", (w, a)
    assert acts_tasks._start({"request": "w_find a plumber and book him"}).status == "ok"
    assert len(started) == len(WORK) + 1


def test_disarmed_a_direct_action_asked_as_a_task_starts_a_worker(monkeypatch):
    """With the direct door out of the way, an order HE asked for reaches the worker: the errand door is CALLED (not only
    an `ok` that a refusal or a no-task answer could also carry). His words of this turn are there: with none there is no
    order to start (INI-103-T2)."""
    from nucleo.acts import errand
    from nucleo.conversation_host import acts_tasks, routing
    monkeypatch.setitem(routing._last, "said", "w")                     # his order of this turn
    sent = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: sent.append(request) or "t-1")
    monkeypatch.setattr(acts_tasks, "direct_instead", lambda args: None)
    monkeypatch.setattr("nucleo.request.asked.read", lambda *a, **k: "requested")     # his words asked for the work
    assert acts_tasks._start({"request": "w", "widget": "mensajeria", "action": "search_archive"}).status == "ok"
    assert sent == ["w"]


@pytest.fixture
def row(tmp_path, monkeypatch):
    from memory import db as memdb
    from nucleo import queue
    from nucleo.circuit import spec
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    memdb.reset_db(); memdb.get_db(); spec.reset()
    tid = queue.add("worker", "w_group", goal="w_group")
    queue.signal(tid, "start", by="pulse")
    yield tid
    spec.reset(); memdb.reset_db()


GROUP = {"platform": "whatsapp", "name": "w_trip", "members": ["w_ana"]}
GOAL = {"widget": "contactos", "collection": "groups", "where": {"name": "w_trip"}, "expect": "added"}


def _risk_one(uid, monkeypatch):
    from nucleo import dispatch
    from nucleo.circuit import spec
    from nucleo.request import send_receipt
    rec = SimpleNamespace(uid=uid, task_id="t-9", done_when={}, goal="w_group", trace_id="", sheet="", status="running",
                          session=SimpleNamespace(inject=lambda line: asyncio.sleep(0)))
    spec.born(rec, {"first_act": {"widget": "mensajeria", "action": "create_group"}})     # by NAME: no end yet
    send_receipt.record_end_state(uid, "mensajeria", "create_group", GROUP,
                                  done_when=send_receipt.end_state("mensajeria", "create_group", GROUP))
    monkeypatch.setitem(dispatch._SESSIONS, "t-9", rec)
    spec.session_goal("t-9", GOAL)                                       # the worker's goal, declared after
    monkeypatch.setattr(spec, "infer", lambda goal, **k: asyncio.sleep(0, GOAL))
    asyncio.run(spec._ask_once(rec, {}))                                 # the end inferred at birth, landing late
    return spec.of_task(uid) or {}


def test_the_end_the_exit_door_writes_with_the_real_call_wins(row, monkeypatch):
    got = _risk_one(row, monkeypatch)
    assert got.get("source") == "send" and got["done_when"]["widget"] == "mensajeria", got
    assert got["done_when"]["where"]["name"] == "w_trip"


def test_disarmed_the_inferred_end_or_the_workers_goal_replaces_it(row, monkeypatch):
    from nucleo.circuit import spec
    monkeypatch.setattr(spec, "held_by_its_act", lambda uid: False)
    assert _risk_one(row, monkeypatch).get("source") != "send"


def test_with_the_question_open_his_words_go_to_that_task_and_none_is_born(row, monkeypatch):
    """«¿qué tal va lo del grupo?» or the order again, while its question is open: OPEN lists the task by #n and
    `task_say` delivers his words to THAT process — no second task."""
    from memory import tasks_store as ts
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.switchboard import act, board
    num = ts.task_get(row)["num"]
    p = {"key": row, "dispatch": "", "title": "w_group", "state": board.WAITING, "ask_id": "a-1", "question": "w_q?"}
    monkeypatch.setattr(board, "open_processes", lambda: [p])
    delivered, started = [], []
    monkeypatch.setattr(act, "deliver", lambda pp, text, pick="", **_k: delivered.append((pp["key"], text)) or True)
    monkeypatch.setattr(acts_tasks, "_start", lambda args: started.append(args))
    for said in ("w_how is the group going?", "w_create the group with w_ana"):
        monkeypatch.setattr(routing, "said", lambda s=said: s)
        assert acts_tasks.run("say", {"task": f"#{num}"}).status == "ok"
    assert delivered == [(row, "w_how is the group going?"), (row, "w_create the group with w_ana")] and not started


def test_with_no_process_listed_his_words_go_to_the_tasks_row_never_a_new_task(row, monkeypatch):
    """V2-941 Q4a: an open task no process lists (its question gone, its worker between sessions) takes his words on
    its ROW — never `not_open`, never a second task."""
    from nucleo import dispatch
    from nucleo.conversation_host import acts_tasks
    from nucleo.switchboard import board
    relayed = []
    monkeypatch.setattr(board, "open_processes", lambda: [])
    monkeypatch.setattr(dispatch, "relay_his_words", lambda which, words: relayed.append(which) or True)
    assert acts_tasks.run("say", {"task": "#1"}).status == "ok" and relayed == [row]



def test_by_default_an_action_is_the_workers_and_only_a_declared_direct_one_is_the_managers():
    """Operator, 2026-11-22: «when in doubt, the worker». One call that ends in itself is declared `direct` in its
    manifest; a search outside, a list built from results, a download — and every act that leaves — is work."""
    work = set(WORK)
    for w, a in (("archivos", "torrent_search"),
                 ("archivos", "torrent_download"), ("mensajeria", "send_to"),
                 ("musica", "add_tracks"), ("musica", "add_to_playlist"),
                 ("agenda", "accept_proposal")):          # a list filled call by call; a yes that tells the person
        assert (w, a) in work, f"{w}:{a} is work"
    for w, a in (("timer", "set"), ("musica", "play"), ("musica", "pause"), ("agenda", "add_meeting"),
                 ("agenda", "cancel_meeting"), ("mensajeria", "show_view"), ("youtube", "play"),
                 # operator, 2026-11-23: «a song can be searched directly; music in the music sources, videos in video ones»
                 ("musica", "search"), ("youtube", "search"),
                 # 2026-11-26, the video pass on his phone: one video queued by name, or rows already listed, is one
                 # call that ends in the queue (measured 3 s; as a task it took a worker)
                 ("youtube", "add"), ("youtube", "add_results")):
        assert (w, a) not in work, f"{w}:{a} is one call that ends in itself"
    assert not actions.direct({"direct": True, "effects": ["external.send"]}, "x"), "an act that leaves is never direct"
    assert not actions.direct({}, "x"), "undeclared: the worker's"


OLD = {"refresh": {"desc": "w_refresh"}, "select_day": {"payload": {"day": "x"}}, "wipe": {"confirm": True},
       "send": {"effects": ["external.send"]}, "tick": {"internal": True}}


def test_a_manifest_that_declares_direct_nowhere_is_read_by_the_old_rule():
    """A widget of his written before the key (a fork, `canvas-shows-day`): what does not leave runs at the manager,
    as before; what leaves is still work. One that declares the key anywhere is read by it."""
    assert [n for n, s in OLD.items() if actions.direct(s, n, OLD)] == ["refresh", "select_day", "wipe", "tick"]
    marked = {**OLD, "refresh": {**OLD["refresh"], "direct": True}}
    assert [n for n, s in marked.items() if actions.direct(s, n, marked)] == ["refresh"]


def test_the_migration_marks_what_the_old_rule_ran_and_nothing_else(tmp_path):
    from widgets import mark_direct
    import json as _json
    text = _json.dumps({"id": "w_old", "actions": OLD}, indent=2)
    new, named = mark_direct.marks(text)
    assert named == ["refresh", "select_day", "wipe"], "offered and not leaving: the internal op is not offered"
    acts = _json.loads(new)["actions"]
    assert all(acts[n].get("direct") is True for n in named) and "direct" not in acts["send"]
    assert mark_direct.marks(new) == (new, []), "a manifest that declares the key is left as it is"


def test_the_shortcut_reads_direct_by_the_same_reader(monkeypatch):
    """«pon música» → music → play stays a shortcut because `play` is declared direct; an undeclared act of a widget
    that declares the key is work, and the shortcut refuses it (ONE reader, `actions.direct`)."""
    from nucleo.conversation_host import shortcut
    from nucleo.conversation_host import acts_widget
    acts = {"play": {"direct": True}, "search": {"payload": {"q": "x"}}}
    monkeypatch.setattr(acts_widget, "_offered", lambda w: acts)
    monkeypatch.setattr("widgets.runtime.get", lambda w: {"id": w, "actions": acts})
    assert shortcut.problem("widget_action", {"widget": "musica", "action": "play"}) == ""
    assert "not direct" in shortcut.problem("widget_action", {"widget": "musica", "action": "search"})


#: L3 (search plan, 2026-11-24): the finds that are work, each with its reason. A find the engine answers itself runs at
#: the manager (`direct`); one that asks another agent (up to 100 s) or fills something call by call is a task. This
#: list only shrinks; a find that joins it needs its reason.
#: Empty on 2026-11-24: no work-find declares `output.answer` yet. `archivos:torrent_search` stays work (it commissions
#: a torrent agent of the network, 60–100 s) — pinned by name above; if it ever declares `output.answer`, it joins here.
FINDS_THAT_ARE_WORK: dict[tuple[str, str], str] = {}


def _answers(spec) -> bool:
    from widgets import effects
    return effects.OUTPUT_ANSWER in (spec.get("effects") or []) if isinstance(spec, dict) else False


def test_a_find_the_engine_answers_itself_is_direct():
    """Every act declaring `output.answer` (it exists to answer him) is `direct`, unless it is a listed find that is work."""
    for w, a, s in _catalogue():
        if _answers(s) and (w, a) not in FINDS_THAT_ARE_WORK:
            assert actions.direct(s, a), f"{w}:{a} answers him with what it finds: declare it `direct`, or list it here with why it is work"
    for (w, a), why in FINDS_THAT_ARE_WORK.items():
        assert why and (w, a) in WORK, f"{w}:{a} is listed as work but runs at the manager — take it off the list"


def test_the_find_rail_sees_an_answer_that_is_not_direct():
    """The disarm, kept as a case: an answering act without `direct` is refused."""
    spec = {"effects": ["output.answer"], "desc": "w_find"}
    assert _answers(spec) and not actions.direct(spec, "w_find"), "this is exactly what the rail above refuses"


def test_a_mixed_turn_and_a_later_correction_follow_only_the_models_selected_rows(row, monkeypatch):
    from conversation.ports import Done, ToolCall
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    from tests.conversation.conftest import MemoryStore
    from memory import tasks_store as ts
    from nucleo import dispatch, queue
    from nucleo.conversation_host import acts, routing
    from nucleo.switchboard import board

    other = queue.add("worker", "w_search", goal="w_search")
    queue.signal(other, "start", by="pulse")
    targets = [row, other]
    nums = [f"#{ts.task_get(uid)['num']}" for uid in targets]
    processes = [{"key": uid, "dispatch": uid, "state": board.RUNNING} for uid in targets]
    sent, links = [], []
    from voice import observer
    original = observer.emit

    def observe(kind, label, *a, **k):
        if label == "task input route":
            links.append(k["extra"])
        else:
            original(kind, label, *a, **k)

    monkeypatch.setattr(observer, "emit", observe)
    monkeypatch.setattr(board, "open_processes", lambda: processes)
    monkeypatch.setattr(dispatch, "relay_his_words", lambda uid, words: sent.append((uid, words)) or True)
    monkeypatch.setattr(routing, "_last", {"said": ""})
    monkeypatch.setattr(routing, "_heard_last", lambda: None)
    monkeypatch.setattr("nucleo.conversation_host.shortcut.call", lambda *a: None)
    h = Harness(MemoryStore(), grace=False)
    h.conv.route = routing.HostRoute()
    h.tools.specs.extend(s for s in acts.catalog() if s.name == "task_say")
    h.tools.call = acts.HostTools().call
    rounds = [[ToolCall("a", "task_say", {"task": " ".join(nums), "reads": "changes"})],
              [reply("w1"), Done()], [ToolCall("b", "task_say", {"task": nums[1], "reads": "changes"})],
              [reply("w2"), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 3)]
    h.utter([(["para", "el", "envío"], 600), (["and", "keep", "looking"], 0)])
    h.settle()
    assert sent == [(uid, "para el envío and keep looking") for uid in targets]
    h.typed("correction: solo guitarras", h.clock.mono + 10)
    h.settle()
    assert len(sent) == 3 and sent[-1] == (other, "correction: solo guitarras")
    assert [link["task_id"] for link in links] == [row, other, other]
    first, second, corrected = [link["intervention_id"] for link in links]
    assert first and first == second and corrected and corrected != first
    assert "guitarras" not in str(links) and "looking" not in str(links)
