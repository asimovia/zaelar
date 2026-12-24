"""Who runs a widget action is read from its manifest: `external.send` ⇒ a task (CRIT-T2e, INI-078, 2026-11-22).

Measured on his engine the night of 2026-11-21: a WhatsApp group was created through a graft in the message owner —
created without asking, told done from a queue receipt, denied by the model, created again. The act leaves the
machine and its end lies outside the call, so it is a TASK: its worker asks at its exit door and verifies its
`done_when`. One reader decides it for every widget (`widgets/actions.classify`); no list of cases.

Read over EVERY widget's manifest and EVERY declared action: the runner is derivable, an act that leaves is a task
with an end state to verify, the two readers of «it leaves» agree, and a declared `playbook` exists. Disarmed: when
`classify` ignores `external.send`, the acts that leave run at the manager again and the class goes red.
"""
from __future__ import annotations

import time

import pytest

from widgets import actions, effects, runtime


def _cases() -> list[tuple[str, str, dict]]:
    out = []
    for man in runtime.catalog():
        wid = str(man.get("id") or "")
        for name, spec in sorted((man.get("actions") or {}).items()):
            if isinstance(spec, dict):
                out.append((wid, name, spec))
    return out


CASES = _cases()


def test_the_catalogue_is_read_whole():
    assert len({w for w, _a, _s in CASES}) >= 10 and any(effects.spec_leaves(s) for _w, _a, s in CASES)


@pytest.mark.parametrize("wid,act,spec", CASES, ids=[f"{w}:{a}" for w, a, _s in CASES])
def test_every_declared_action_has_a_runner_its_manifest_derives(wid, act, spec):
    mode = actions.classify(spec, act)
    assert mode in (actions.FAST, actions.CONFIRM, actions.ESCALATE), mode
    leaves = effects.spec_leaves(spec)
    assert leaves == effects.leaves(wid, act), "the two readers of «it leaves» disagree"
    if leaves:
        assert mode == actions.ESCALATE, f"{wid}:{act} leaves the machine and runs at the manager ({mode})"
        assert spec.get("done_when") or str(spec.get("done_when_unreadable") or "").strip(), \
            f"{wid}:{act} is a task with no end state to verify"
    if mode == actions.ESCALATE and not leaves:
        assert spec.get("escalate") is True, f"{wid}:{act} is a task with no declaration that makes it one"
    if (pb := spec.get("playbook")) is not None:
        from nucleo.workers.prompts import playbook
        assert pb in playbook.NAMES, f"{wid}:{act} declares a playbook nobody has: {pb!r}"


def _incoherent(wid: str, act: str, spec: dict) -> list[str]:
    """What a declaration says that is not true under the rule (the sweep of 22-nov, §2): an act that leaves has ONE
    consent door — its exit's, or a message's owner's, by its event type's level — so it declares no `confirm` and
    carries no friction of its own; it names an event type the one vocabulary declares as leaving (C11), and one that
    acts in his name over other people asks by that type; a road out (`lane`) is declared only by an act that leaves."""
    from nucleo.events import vocabulary as voc
    out = []
    leaves = effects.spec_leaves(spec)
    if leaves:
        if spec.get("confirm") is True or spec.get("irreversible") is True:
            out.append("two consent doors: `confirm` on an act its exit asks for")
        if actions.friction(spec, act) != actions.FAST:
            out.append("a friction of its own in front of its exit door")
        t = voc.of(effects.event_of(wid, act))
        if t is None or t.direction != voc.OUT:
            out.append("it leaves with no leaving event type")
        elif spec.get("on_his_behalf") and not voc.asks_by_itself(t.name):
            out.append("it reaches other people in his name and its type never asks")
        if spec.get("worker") is False:
            out.append("a task whose worker may not run its act")
    elif spec.get("lane"):
        out.append("a road out declared on an act that does not leave")
    return out


@pytest.mark.parametrize("wid,act,spec", CASES, ids=[f"{w}:{a}" for w, a, _s in CASES])
def test_every_declaration_says_what_is_true(wid, act, spec):
    assert not _incoherent(wid, act, spec), f"{wid}:{act}: {_incoherent(wid, act, spec)}"


@pytest.mark.parametrize("wid,act,patch", [
    ("mensajeria", "reply", {"confirm": True}),                                  # I2
    ("agenda", "reply_to_invite", {"consent_class": None}),                         # I3
    ("navegador", "click", {"lane": "browser"}),                                 # I4
    ("mensajeria", "send_to", {"worker": False}),                                # I5
    ("mensajeria", "create_group", {"consent_class": "calendar.rsvp"}),          # I1: a harmless type over people
], ids=["I2", "I3", "I4", "I5", "I1"])
def test_disarmed_each_incoherence_of_the_sweep_is_red_again(monkeypatch, wid, act, patch):
    spec = dict(next(s for w, a, s in CASES if (w, a) == (wid, act)))
    spec.update(patch)
    spec = {k: v for k, v in spec.items() if v is not None}
    if "consent_class" in patch:
        monkeypatch.setattr(effects, "event_of", lambda w, a: str(spec.get("consent_class") or ""))
        if patch["consent_class"] is None:
            spec["effects"] = ["external.send"]
    assert _incoherent(wid, act, spec), f"the disarm of {wid}:{act} stayed green"


def test_disarmed_a_leaving_acts_prose_puts_a_second_door_in_front_of_its_exit(monkeypatch):
    """`friction` reads no irreversibility guess on an act that leaves; disarmed, `send_draft`'s prose asks again.
    (`reply` declares no sentence of its own since V2-965: its one question is the send line, at its exit door.)"""
    send = next(s for w, a, s in CASES if (w, a) == ("mensajeria", "send_draft"))
    assert actions.friction(send, "send_draft") == actions.FAST
    monkeypatch.setattr(actions, "_leaves", lambda spec: False)
    assert actions.friction(send, "send_draft") == actions.CONFIRM


def test_a_leaving_acts_yes_is_its_exit_doors_by_its_type():
    """With no `confirm`, a reply, a send and an invitation to somebody new still ask him — at their one door: the exit
    asks by the declared type (`exit_risk.asks_by_itself`); a message too, a task like any act that leaves."""
    from nucleo.workers import exit_risk
    for w, a, p in (("mensajeria", "reply", {"messageId": "w_m1", "text": "w_hola"}),
                    ("mensajeria", "send_draft", {}), ("mensajeria", "compose", {"to": "w_ana", "text": "w_hi"}),
                    ("agenda", "invite", {"who": "w_stranger@example.com"})):
        assert exit_risk.asks_by_itself(w, a, p), f"{w}:{a}"
    for a in ("reply", "send_draft", "compose"):
        assert exit_risk.family("mensajeria", a) == "send", a
    assert not exit_risk.asks_by_itself("agenda", "reply_to_invite", {"title": "w_sync", "answer": "accepted"})


def test_disarmed_the_acts_that_leave_run_at_the_manager_again(monkeypatch):
    """The test of the class goes red when `classify` stops reading `external.send`."""
    leaving = [(w, a, s) for w, a, s in CASES if effects.spec_leaves(s)]
    monkeypatch.setattr(actions, "_leaves", lambda spec: False)
    assert any(actions.classify(s, a) != actions.ESCALATE for _w, a, s in leaving), "the disarm changed nothing"


def test_a_group_act_asks_his_yes_by_its_type():
    """Creating a group puts the people he named in it: it touches other people, so it asks once at the exit — the
    same threshold as changing who is in one (H1, 22-nov: `standard` let it run unasked)."""
    from nucleo.events import vocabulary as voc
    for t in ("messaging.create_group", "messaging.group_members", "messaging.leave_group"):
        assert voc.asks_by_itself(t), t
    from nucleo.workers import exit_risk
    assert exit_risk.asks_by_itself("mensajeria", "create_group", {"platform": "whatsapp", "name": "w_trip",
                                                                     "members": ["w_ana"]})


def test_a_worker_runs_a_tasks_act_and_never_an_escalation_that_stays_here():
    """The bridge's policy: a task's act is the worker's, never refused — a group asks his yes (genesis `ask`, one
    question with its exit door's); an explicit `escalate` that does not leave stays refused to a worker."""
    from nucleo.cli import worker_policy as wp
    grp = {"widget_id": "mensajeria", "action": "create_group", "payload": {"platform": "whatsapp", "name": "w_trip",
                                                                            "members": ["w_ana"]}}
    assert wp.classify_act("widget_data", grp) == wp.CONFIRM
    nav = [a for w, a, s in CASES if w == "navegador" and s.get("escalate") is True and not effects.spec_leaves(s)]
    if nav:
        assert wp.classify_act("widget_data", {"widget_id": "navegador", "action": nav[0], "payload": {}}) == wp.DENY


def test_the_tasks_worker_reads_the_leaving_acts_own_method_from_its_first_act(monkeypatch):
    """The task the manager opens carries the act as `first_act`; its worker reads the method for ONE act that leaves
    (`send_errand.brief_block`: who each person is by `find_contact`, the act and its fields — never values the
    manager wrote, C16) — never the generic playbook; a message reads the same method (CRIT-T2b)."""
    monkeypatch.setenv("ZAELAR_LANGUAGE", "en")
    from nucleo.request import send_errand
    brief = send_errand.brief_block({"first_act": {"widget": "mensajeria", "action": "create_group"}})
    assert "mensajeria:create_group" in brief and "find_contact" in brief and "members" in brief
    assert "find_contact" in send_errand.brief_block({"first_act": {"widget": "mensajeria", "action": "send_to"}}), \
        "a message is a leaving act like any other: the same method (CRIT-T2b)"
    assert send_errand.brief_block({"first_act": {"widget": "agenda", "action": "add_event"}}) == ""


def test_the_prefix_never_tells_the_model_a_widgets_task_is_held():
    """Measured in the sandbox (2026-11-22): «crea un grupo de WhatsApp…» → «no lo puedo hacer yo», because the prefix
    listed `messaging.create_group` among the acts held now. A widget's act that leaves is a task its door opens: its
    type is not held; one no widget action declares still is."""
    from nucleo.conversation_host import acts, prefix
    held = prefix.held_acts(acts.HostTools().catalog())
    for t in ("messaging.create_group", "messaging.group_members", "messaging.leave_group", "messaging.send_new",
              "messaging.group_edit", "messaging.group_link_revoke"):
        assert t not in held, t
    assert "payment.authorize" in held


# ── the task's act at its exit door: its real lane, an end state that already holds, the act already waiting ──────
LEAVING = [(w, a, s) for w, a, s in CASES if effects.spec_leaves(s)]
LANED = [(w, a, s) for w, a, s in LEAVING if s.get("lane")]


def _rec():
    from types import SimpleNamespace
    uid = _row()
    return SimpleNamespace(task_id=uid, uid=uid, mandate={}, playbook_chosen="errand", heard=[], reading=None, trace_id="", sheet="")


@pytest.fixture
def door(monkeypatch, outbox):
    from nucleo.request import send_receipt
    from nucleo.workers import exit_gate
    from nucleo.workers.prompts import playbook
    from widgets import contract
    monkeypatch.setattr(contract, "would_refuse", lambda *a, **k: None)
    monkeypatch.setattr(send_receipt, "landed", lambda *a, **k: False)
    monkeypatch.setattr(playbook, "continues_as", lambda *a, **k: "")
    return exit_gate


def test_a_declared_lane_is_a_lane():
    from connectors import exit as lanes
    assert LANED, "an act that leaves by its own lane declares it"
    assert all(s["lane"] in lanes.LANES for _w, _a, s in LANED)
    assert {(w, a) for w, a, _s in LANED} >= {("agenda", "invite"), ("agenda", "reply_to_invite")}


@pytest.mark.parametrize("wid,act,spec", LANED, ids=[f"{w}:{a}" for w, a, _s in LANED])
def test_an_act_whose_own_lane_is_not_declared_is_refused_before_he_is_asked(door, monkeypatch, wid, act, spec):
    """An invitation goes by the calendar's lane: the door asks the act's REAL lane first, so a lane no road declares
    is refused before he is asked his yes, never after it."""
    monkeypatch.setattr(__import__("nucleo.workers.exit_risk", fromlist=["x"]), "_done_already", lambda *a: False)
    named = {"who": "Odile Varga", "meeting": "Budget review"}         # a call its question can name (P5b)
    assert not door.gate(_rec(), {"widget_id": wid, "action": act, "payload": named}).refused   # its own lane leaves
    monkeypatch.setattr(door, "_lanes_of", lambda w, a: ("w_nobody",))
    call = {"widget_id": wid, "action": act, "payload": named}
    ex = door.gate(_rec(), call)
    assert ex.refused and "held" in ex.refused and not ex.question, ex
    monkeypatch.setattr(door, "_lanes_of", lambda w, a: ())           # disarmed: only the worker's stamp is asked
    assert not door.gate(_rec(), call).refused


def _is_message(w, a):
    from nucleo.workers import exit_risk
    return exit_risk.family(w, a) == "send"


DEDUPED = [c for c in LEAVING if c[2].get("done_when") and not _is_message(c[0], c[1])]   # a message he repeats is new


@pytest.mark.parametrize("wid,act,spec", DEDUPED, ids=[f"{w}:{a}" for w, a, _s in DEDUPED])
def test_an_act_whose_end_state_already_holds_is_never_done_twice(door, monkeypatch, wid, act, spec):
    """H4 (22-nov): «I want you to create it» created the group a second time. Before acting, the act's own `done_when`
    is read as «already there» (`added` read as `present`); when it holds, nothing is asked and nothing runs."""
    import json
    from nucleo.circuit import spec as _spec, verify
    from nucleo.workers import exit_risk as _er
    monkeypatch.setattr(_er, "elsewhere", lambda *a: ("landed", "#1"))        # THIS act landed (its own test: real outbox rows)
    monkeypatch.setattr(_spec, "render", lambda w, a, p: {"widget": w, "collection": "outbox", "where": {},
                                                          "expect": "added"})
    monkeypatch.setattr(verify, "check", lambda dw, now=None: '"added"' not in json.dumps(dw))
    from nucleo.request import send_receipt
    ends = []
    monkeypatch.setattr(send_receipt, "record_end_state", lambda uid, w, a, p, said="", *, done_when=None:
                        ends.append(done_when))
    ex = door.gate(_rec(), {"widget_id": wid, "action": act, "payload": {}})
    assert ex.refused and "ALREADY DONE" in ex.refused and not ex.question, ex
    # the row's end is the act's own, as it holds — never a goal the model wrote that the circuit would relaunch
    assert ends and ends[0]["expect"] == "present", ends
    monkeypatch.setattr(__import__("nucleo.workers.exit_risk", fromlist=["x"]), "_done_already", lambda *a: None)       # disarmed: it would run again
    assert "ALREADY DONE" not in (door.gate(_rec(), {"widget_id": wid, "action": act, "payload": {}}).refused or "")


ESCALATED = [(w, a, s) for w, a, s in CASES if actions.classify(s, a) == actions.ESCALATE]


@pytest.mark.parametrize("wid,act,spec", ESCALATED, ids=[f"{w}:{a}" for w, a, _s in ESCALATED])
def test_a_tasks_first_act_is_one_its_worker_may_run(monkeypatch, wid, act, spec):
    """An explicit escalation that does not leave (the browser's clicks) opens its task with NO first act — the worker
    does that work by its own tools, and the bridge refuses it the card's act; one that leaves carries it."""
    from nucleo.cli import worker_policy as wp
    from nucleo.conversation_host import acts_tasks
    named = (acts_tasks.errand_context({"request": "w_x", "widget": wid, "action": act}).get("first_act") or {}).get("action")
    assert bool(named) == effects.spec_leaves(spec)
    if named:
        assert wp.classify_act("widget_data", {"widget_id": wid, "action": act, "payload": {}}) != wp.DENY


def test_disarmed_a_first_act_the_worker_is_refused(monkeypatch):
    from nucleo.cli import worker_policy as wp
    nav = [(w, a) for w, a, s in ESCALATED if not effects.spec_leaves(s)]
    assert nav and all(wp.classify_act("widget_data", {"widget_id": w, "action": a, "payload": {}}) == wp.DENY
                       for w, a in nav), "the case the first-act rule exists for"


@pytest.mark.parametrize("wid,act,spec", LEAVING, ids=[f"{w}:{a}" for w, a, _s in LEAVING])
def test_the_act_his_yes_runs_carries_its_lane(door, monkeypatch, wid, act, spec):
    """Measured in the sandbox (2026-11-22): his «sí» ran the retained group act and the card held it as `unlabelled`
    — re-crossed, the door's question gave the call back WITHOUT its lane. His yes runs `on_yes`, stamped."""
    from connectors import exit as lanes
    monkeypatch.setattr(__import__("nucleo.workers.exit_risk", fromlist=["x"]), "_done_already", lambda *a: False)
    ex = door.gate(_rec(), {"widget_id": wid, "action": act, "payload": {}})
    if ex.refused or not ex.question:
        pytest.skip("this call is refused or released here: no question retains it")
    assert "_lane" not in ex.payload.get("payload", {}), "what he is asked keeps the call unstamped (node 5.77)"
    assert lanes.stamped(ex.on_yes.get("payload", {}).get("_lane")) == lanes.WORKER, ex.on_yes



def test_his_yes_runs_the_retained_act_by_its_lane(door, monkeypatch):
    """Through the real re-crossing of his yes (`worker_api_answer._run_retained` → `exit_gate.leave`): what runs carries
    the worker's lane. Disarmed (`on_yes` ignored): it runs unstamped, as the card held it in the sandbox."""
    import asyncio
    from connectors import exit as lanes
    from nucleo.cli import worker_api, worker_api_answer
    monkeypatch.setattr(__import__("nucleo.workers.exit_risk", fromlist=["x"]), "_done_already", lambda *a: False)
    ran = []

    async def _exec(action, payload, rec):
        ran.append(payload)
        return {"ok": False, "error": "w_stop"}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    grp = {"widget_id": "mensajeria", "action": "create_group", "payload": {"platform": "whatsapp", "name": "w_trip",
                                                                            "members": ["w_ana"]}}
    asyncio.run(worker_api_answer._run_retained({"retained": {"action": "widget_data", "payload": grp}}, _rec()))
    assert ran and lanes.stamped(ran[0]["payload"].get("_lane")) == lanes.WORKER, ran


@pytest.mark.parametrize("verdict, ended", [("met", "done"), ("unmet", "failed"), ("unverifiable", None)])
def test_a_task_whose_act_his_yes_ran_is_ended_by_its_receipt(monkeypatch, verdict, ended):
    """Measured in the sandbox (2026-11-22): his yes ran the group act and its receipt landed, but the row had gone back
    to `pending` (as if a worker would start again) and the queue refused to end it there — it stayed «Pensando…» for
    good. A wait his yes answered by running its act RUNS while the receipt is followed, and the receipt ends it."""
    from memory import tasks_store as ts
    from nucleo import circuit, queue
    from nucleo.circuit import waits
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    tid = queue.add("worker", "w_group", goal="w_group")
    queue.signal(tid, "start", by="pulse")
    queue.signal(tid, "wait", by="owner", waiting_for="user_answer", ask_id="a-1", ask="w_q?")
    waits.resumed(tid, followed=True)
    assert ts.task_get(tid)["state"] == queue.RUNNING
    circuit.settle(row=tid, verdict=verdict, outcome="w_receipt")
    state = ts.task_get(tid)["state"]
    assert (state == ended) if ended else state in queue.ARCHIVED, state
    tid2 = queue.add("worker", "w_group2", goal="w_group2")            # disarmed: back to the head of its lane, to be
    queue.signal(tid2, "start", by="pulse")                            # run again by a worker — not followed (since
    queue.signal(tid2, "wait", by="owner", waiting_for="user_answer", ask_id="a-2", ask="w_q?")    # F1 a met receipt
    waits.resumed(tid2)                                                # ends a pending row too, so the receipt is not
    assert ts.task_get(tid2)["state"] == queue.PENDING                 # what tells them apart)


def test_a_row_that_follows_its_receipt_is_not_ended_by_its_sessions_end(monkeypatch):
    """A send released with no question (his words confirmed it): the worker's session ends seconds later, while the
    connector's receipt is still awaited. The session's end leaves the row to its receipt — it used to close it `done`
    with no outcome. Disarm: `ledger.closed` settles a followed row → `done` before any receipt → red."""
    from types import SimpleNamespace
    from memory import tasks_store as ts
    from nucleo import circuit, queue
    from nucleo.circuit import ledger
    from nucleo.request import send_receipt
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    tid = _followed_row()
    monkeypatch.setattr(send_receipt, "_following", {tid})
    ledger.closed(SimpleNamespace(uid=tid, status="done", waiting_on="", result_summary="", verdict="skipped"))
    assert ts.task_get(tid)["state"] == queue.RUNNING, "the receipt has not landed: the row still follows it"
    circuit.settle(row=tid, verdict="met", outcome="the connector confirmed the send")
    assert ts.task_get(tid)["state"] == "done" and "confirmed" in ts.task_get(tid)["outcome"]


class _Outbox:
    """The messaging card's outbox as the circuit reads it, opened and settled through the card's real `sent` helpers."""

    def __init__(self, monkeypatch):
        from widgets import rows as R
        from widgets.messages import sent as _sent
        self.db: dict = {"outbox": []}
        self._sent = _sent
        monkeypatch.setattr(R, "declared", lambda wid: {"outbox": {"id": "ref", "from": "view"}, "sent": {"id": "id",
                                                        "from": "view"}} if wid == "mensajeria" else {})
        monkeypatch.setattr(R, "_rows", lambda wid, coll: _sent.outbox_view(self.db) if (wid, coll) == (
            "mensajeria", "outbox") else [])

    def landed(self, ref, body, name, kind=""):
        self._sent.outbox_queue(self.db, ref, "whatsapp", "346@s.whatsapp.net", "", body, name=name, kind=kind)
        assert self._sent.outbox_settle(self.db, ref, True)


@pytest.fixture
def outbox(tmp_path, monkeypatch):
    from memory import db as memdb
    from nucleo.circuit import spec
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    memdb.reset_db(); memdb.get_db(); spec.reset()
    yield _Outbox(monkeypatch)
    spec.reset(); memdb.reset_db()


GROUP = {"platform": "whatsapp", "name": "w_trip", "members": ["w_ana"]}
HELLO = {"contact": "w_ana", "text": "w_hello"}


def _row(title="w_task"):
    from nucleo import queue
    tid = queue.add("worker", title, goal=title)
    queue.signal(tid, "start", by="pulse")
    return tid


def _took(uid, act, call):
    """What the yes path leaves on the row, durably: the act's end state before its receipt is followed."""
    from nucleo.request import send_receipt
    send_receipt.record_end_state(uid, "mensajeria", act, call, done_when=send_receipt.end_state("mensajeria", act, call))


@pytest.mark.parametrize("act, call, done", [
    ("create_group", GROUP, True),                                                     # THIS act, landed: done
    ("create_group", {**GROUP, "name": "w_other"}, False),                             # another group
    ("add_to_group", {"group": "w_trip", "members": ["w_marta"]}, False),              # the creation's row is not it
    ("remove_from_group", {"group": "w_trip", "members": ["w_ana"]}, False),
    ("send_to", {"contact": "w_ana", "text": "w_see you"}, False),                     # a message before is not it
    ("send_to", HELLO, False),                                                         # the SAME message again: a new one
    ("forward", {"contact": "w_ana", "n": 1}, False),
])
def test_already_done_is_only_this_very_act_on_real_outbox_rows(outbox, act, call, done):
    """Measured by the auditor with the real `spec.render`/`verify.check`: read as «present», the creation's row met
    `add_to_group`/`remove_from_group` and any message before met `send_to`/`forward` — «ALREADY DONE» for acts that
    never ran. Done only when this very act landed on a durable row (its `landed_acts`); a message he repeats is new."""
    from nucleo.request import send_receipt
    from nucleo.workers import exit_risk
    from nucleo import circuit
    outbox.landed("g-1", "", "w_trip", kind="group")
    send_receipt._mark_landed(one := _row("w_one"), "mensajeria", "create_group", GROUP)
    circuit.settle(row=one, verdict="met", outcome="w_receipt")             # it ended done and met
    outbox.landed("m-1", "w_hello", "w_ana")
    send_receipt._mark_landed(two := _row("w_two"), "mensajeria", "send_to", HELLO)
    circuit.settle(row=two, verdict="met", outcome="w_receipt")
    assert bool(exit_risk._done_already("mensajeria", act, call, _row("w_again"))) is done


def test_a_followed_row_relaunched_after_a_restart_never_repeats_its_act(outbox):
    """The auditor's probe: the engine restarts while the row follows its receipt; `at_boot` relaunches it and its
    worker calls the act again. The row's own durable end state says it was taken out: awaited, then done."""
    from nucleo.workers import exit_risk
    uid = _row("w_group")
    _took(uid, "create_group", GROUP)                                  # his yes ran it; the receipt not in yet
    assert exit_risk._done_already("mensajeria", "create_group", GROUP, uid) == "sent"   # this row: no #n
    outbox.landed("g-1", "", "w_trip", kind="group")                   # the receipt landed
    assert isinstance(exit_risk._done_already("mensajeria", "create_group", GROUP, uid), dict)
    assert exit_risk._done_already("mensajeria", "create_group", {**GROUP, "name": "w_b"}, uid) is None


def test_disarmed_the_row_is_not_read(outbox, monkeypatch):
    from nucleo.workers import exit_risk
    uid = _row("w_group")
    _took(uid, "create_group", GROUP)
    monkeypatch.setattr(exit_risk, "taken", lambda *a: False)       # the row's end state ignored: it runs again
    assert exit_risk._done_already("mensajeria", "create_group", GROUP, uid) is None


def test_disarmed_another_acts_row_reads_as_done(outbox, monkeypatch):
    from nucleo.workers import exit_risk
    outbox.landed("g-1", "", "w_trip", kind="group")
    monkeypatch.setattr(exit_risk, "elsewhere", lambda *a: ("landed", "#1"))     # the identity check skipped
    assert exit_risk._done_already("mensajeria", "add_to_group", {"group": "w_trip", "members": ["w_marta"]})


def test_a_relaunched_row_is_no_longer_followed(outbox):
    """A followed row a restart relaunches is a worker's again: its follow phase and its life are cleared, so the
    expiry of a followed receipt never kills a live worker."""
    from memory import tasks_store as ts
    from nucleo import queue
    tid = _followed_row()
    queue.signal(tid, "back", by="owner")
    row = ts.task_get(tid)
    assert row["phase"] != queue.FOLLOWING and not row["lives_until"], row
    queue.signal(tid, "start", by="pulse")
    assert queue.expired(time.time() + 3600) == [] and ts.task_get(tid)["state"] == "running"


def _followed_row():
    from memory import tasks_store as ts
    from nucleo import queue
    from nucleo.circuit import waits
    tid = queue.add("worker", "w_group", goal="w_group")
    queue.signal(tid, "start", by="pulse")
    queue.signal(tid, "wait", by="owner", waiting_for="user_answer", ask_id="a-1", ask="w_q?")
    waits.resumed(tid, followed=True)
    assert ts.task_get(tid)["state"] == queue.RUNNING and ts.task_get(tid)["lives_until"]
    return tid


def test_a_receipt_watcher_that_breaks_ends_the_row(monkeypatch):
    """A watcher that breaks is a receipt too: the errand goes back to its worker (CRIT-T2f) — and a worker that cannot
    be resumed ends the row `worker_lost` through the one writer, never left RUNNING on the worker's lane for ever."""
    import asyncio
    from memory import tasks_store as ts
    from nucleo.cli import worker_api_resume
    from nucleo.request import errand_end, send_receipt
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda *a, **k: 0)
    tid = _followed_row()
    errand_end.close(tid)                     # its session is over
    monkeypatch.setattr(send_receipt, "_version", lambda wid: (_ for _ in ()).throw(RuntimeError("w_broken")))
    assert asyncio.run(send_receipt.follow(tid, "mensajeria", "create_group", GROUP, {"ok": True}, None)) == "unconfirmed"
    assert ts.task_get(tid)["state"] in ("done", "failed", "cancelled"), ts.task_get(tid)["state"]


def test_a_followed_row_past_its_life_expires_and_a_working_one_does_not(monkeypatch):
    from memory import tasks_store as ts
    from nucleo import queue
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    tid = _followed_row()
    later = float(ts.task_get(tid)["lives_until"]) + 1
    assert [r["id"] for r in queue.expired(later)] == [tid] and ts.task_get(tid)["state"] == "cancelled"
    alive = _followed_row()                                                  # disarmed: a worker took it again
    queue.signal(alive, "progress", by="owner", phase="w_working")
    assert queue.expired(float(ts.task_get(alive)["lives_until"]) + 2) == [] and ts.task_get(alive)["state"] == "running"



@pytest.mark.parametrize("first, then", [
    (("send_to", HELLO), ("send_to", {"contact": "w_ana", "text": "w_other words"})),      # same clause, other text
    (("send_to", HELLO), ("forward", {"contact": "w_ana", "n": 1})),                       # same clause, other act
    (("create_group", GROUP), ("add_to_group", {"group": "w_trip", "members": ["w_marta"]})),
    (("create_group", GROUP), ("remove_from_group", {"group": "w_trip", "members": ["w_ana"]})),
])
def test_another_act_with_the_same_clause_is_never_this_row_done(outbox, first, then):
    """The auditor, by the real door: the group acts share one clause and a message's clause is only its person, so a
    row that took one out read the next as ALREADY DONE. The row names the ACT it took out; another act is not it."""
    from nucleo.workers import exit_risk
    uid = _row("w_task")
    _took(uid, *first)
    outbox.landed("g-1", "", "w_trip", kind="group")
    outbox.landed("m-1", "w_hello", "w_ana")
    assert exit_risk._done_already("mensajeria", then[0], then[1], uid) is None
    assert exit_risk._done_already("mensajeria", first[0], first[1], uid), "and the act it took out is"


def test_disarmed_the_clause_alone_reads_another_act_as_done(outbox, monkeypatch):
    from nucleo.workers import exit_risk
    monkeypatch.setattr(exit_risk, "act_identity", lambda w, a, p: "w_one")         # every act the same: a clause
    uid = _row("w_task")
    _took(uid, "create_group", GROUP)
    outbox.landed("g-1", "", "w_trip", kind="group")
    assert exit_risk._done_already("mensajeria", "add_to_group", {"group": "w_trip", "members": ["w_marta"]}, uid)


def test_an_act_another_task_already_took_out_is_not_run_again_while_its_receipt_is_awaited(outbox):
    """Measured in the sandbox (2026-11-22): his «sí» was taken as a new order — two tasks waited for his yes to the same
    group, and both ran it: two groups. A task whose act another OPEN task of his is following does not run it, and
    says which; once that one ended done and met, it is done there."""
    from memory import tasks_store as ts
    from nucleo import circuit
    from nucleo.workers import exit_risk
    first, second = _followed_row(), _row("w_two")
    _took(first, "create_group", GROUP)                                 # its receipt not in yet
    num = ts.task_get(first)["num"]
    assert exit_risk._done_already("mensajeria", "create_group", GROUP, second) == f"sent by #{num}"
    outbox.landed("g-1", "", "w_trip", kind="group")
    __import__("nucleo.request.send_receipt", fromlist=["x"])._mark_landed(first, "mensajeria", "create_group", GROUP)
    circuit.settle(row=first, verdict="met", outcome="w_receipt")
    got = exit_risk._done_already("mensajeria", "create_group", GROUP, second)
    assert isinstance(got, dict) and got["_by"] == f"#{num}", got
    assert exit_risk._done_already("mensajeria", "send_to", HELLO, second) is None   # a message is never deduplicated


@pytest.mark.parametrize("verdict", ["unmet", "unverifiable"])
def test_a_task_that_failed_or_was_not_confirmed_blocks_no_retry(outbox, verdict):
    """The auditor: create → `settle unmet` → «try again» was refused «ALREADY SENT» for an hour, with nobody following.
    Only an OPEN task following its receipt, or one that ended done and met, is the act taken out."""
    from nucleo import circuit
    from nucleo.workers import exit_risk
    first = _followed_row()
    _took(first, "create_group", GROUP)
    circuit.settle(row=first, verdict=verdict, outcome="w_no")
    assert exit_risk._done_already("mensajeria", "create_group", GROUP, _row("w_retry")) is None


def test_a_restart_follows_a_pending_receipt_again_and_it_ends_the_row(outbox, monkeypatch):
    """After a restart with the receipt pending, `follow` had died with the process and the row's refusal promised «the
    engine tells him the result». At boot the row is followed again from its own end state, and its receipt ends it."""
    import asyncio
    from memory import tasks_store as ts
    from nucleo.queue import boot
    from nucleo.request import send_receipt
    monkeypatch.setattr(send_receipt, "POLL_S", 0.01)
    monkeypatch.setattr(send_receipt, "_say", lambda *a, **k: asyncio.sleep(0))
    tid = _followed_row()
    _took(tid, "create_group", GROUP)
    outbox.landed("g-1", "", "w_trip", kind="group")                   # the receipt came while the engine was down

    async def _boot():
        plan = boot.at_boot(schedule=False)
        await asyncio.gather(*list(send_receipt._tasks))
        return plan
    plan = asyncio.run(_boot())
    assert plan.get("followed") == [tid] and ts.task_get(tid)["state"] == "done", (plan, ts.task_get(tid)["state"])
    again = _followed_row()                                            # disarmed: a row with no end state goes back
    assert boot.at_boot(schedule=False)["back"] == [again]


def test_an_exit_question_declares_its_two_answers_and_OPEN_lists_them(outbox, monkeypatch):
    """Measured in the sandbox (2026-11-22): OPEN showed «#1 · worker · waiting · … · ASKED: «shall I create the group?»»
    with no answers — unlike every other yes/no question (C13: «answers: yes / no») — and his «sí» was taken as the
    order again. The exit door's question declares its two answers like the others; OPEN says them."""
    import asyncio
    from nucleo.cli import worker_api
    from nucleo.conversation_host import open_block
    from nucleo.request import consent_ask
    from nucleo.workers import exit_gate
    monkeypatch.setenv("ZAELAR_LANGUAGE", "en")
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))
    monkeypatch.setattr("widgets.messages.outbound.resolve_target",
                        lambda call: {"ok": True, "to": "member", "name": call["contact"]})
    uid = _row("w_group")
    rec = type("R", (), {"task_id": uid, "uid": uid, "mandate": {}, "heard": [], "reading": None, "trace_id": "",
                          "surface": "", "sheet": "", "playbook_chosen": "errand"})()

    monkeypatch.setattr(exit_gate, "leave", lambda r, a, p: exit_gate.Exit(p, question="w_shall I create the group?"))
    monkeypatch.setattr("nucleo.wording.word_soon", lambda fact, **k: asyncio.sleep(0, k.get("fallback")))
    got = asyncio.run(worker_api._one_act(rec, "widget_data", {"widget_id": "mensajeria", "action": "create_group",
                                                                "payload": GROUP}))
    assert got.get("status") == "pending", got
    yes, no = consent_ask.yes_no()
    line = open_block.text()
    assert "w_shall I create the group?" in line and f"answers: {yes} / {no}" in line, line


def test_a_second_task_for_an_act_being_done_ends_saying_where(outbox, door, monkeypatch):
    """The refusal names the task that did it, and the second task has an ending of its own («already being done in
    #n»), never left for the circuit to relaunch."""
    from memory import tasks_store as ts
    first, second = _followed_row(), _row("w_two")
    _took(first, "create_group", GROUP)
    num = ts.task_get(first)["num"]
    rec = type("R", (), {"task_id": second, "uid": second, "mandate": {}, "playbook_chosen": "errand"})()
    ex = door.gate(rec, {"widget_id": "mensajeria", "action": "create_group", "payload": GROUP})
    assert ex.refused and f"#{num}" in ex.refused and "this task" not in ex.refused, ex.refused
    row = ts.task_get(second)
    assert row["state"] == "cancelled" and f"#{num}" in str(row["outcome"]), row


def test_after_a_restart_the_receipt_is_followed_with_the_acts_own_call_and_ref(outbox, monkeypatch):
    """`follow_again` once passed an empty call and result: the order's `ref` was lost (a failed receipt read as «no
    receipt» ten minutes later) and `landed_acts` kept an empty identity. The row's end state keeps both."""
    from nucleo.request import send_receipt
    seen = []
    monkeypatch.setattr(send_receipt, "follow_soon", lambda *a: seen.append(a))
    tid = _followed_row()
    send_receipt.record_end_state(tid, "mensajeria", "create_group", {**GROUP, "_lane": "w_stamp"},
                                  done_when=send_receipt.end_state("mensajeria", "create_group", GROUP),
                                  result={"ok": True, "result": {"ref": "w_ref-1"}})
    assert send_receipt.follow_again(tid)
    _uid, wid, act, call, result, _dw = seen[0]
    assert (wid, act, call, result) == ("mensajeria", "create_group", GROUP, {"ref": "w_ref-1"}), seen[0]


def test_an_order_with_its_own_row_is_read_off_that_row_alone(outbox, monkeypatch):
    """The order's `ref` is found however many doors wrapped the card's answer — never a row of its view — and with
    it the receipt is THAT row: another message to the same person that lands meanwhile is not this order sent, and a
    name he spells his way never keeps a sent order unconfirmed. The row's end state is the same row (what `verify`,
    the close and a restart read). Disarm: `receipt` reads the declared clause first → the other message reads as this
    order sent → red."""
    from memory import tasks_store as ts  # noqa: F401
    from nucleo.circuit import spec, verify
    from nucleo.request import send_receipt
    monkeypatch.setattr(verify, "card_view", lambda wid: {"outbox": outbox._sent.outbox_view(outbox.db)})
    answer = {"ok": True, "result": {"widget": "mensajeria", "action": "send_to", "data": {
        "ok": True, "result": {"ref": "w_ref-2"}, "outbox": [{"ref": "w_ref-1"}]}}}
    assert send_receipt._ref_of(answer) == "w_ref-2"
    assert send_receipt._ref_of({"ok": True, "outbox": [{"ref": "w_ref-1"}]}) == "", "a row of the view is not the order"
    his_way = {"contact": "w_anna", "text": "w_hello"}                       # he spells her name his way
    dw = send_receipt.end_state("mensajeria", "send_to", HELLO)              # the clause by her name, before the act
    outbox._sent.outbox_queue(outbox.db, "w_ref-2", "whatsapp", "346@s.whatsapp.net", "", "w_hello", name="w_ana")
    outbox.landed("w_ref-1", "w_other", "w_ana")                             # ANOTHER message to her lands meanwhile
    assert verify.check(dw) is True, "the clause by name is met by the other row"
    assert send_receipt.receipt("mensajeria", "w_ref-2", dw) == ("", ""), "its own row is still queued"
    tid = _followed_row()
    send_receipt.record_end_state(tid, "mensajeria", "send_to", his_way, result=answer,
                                  done_when=send_receipt.end_state("mensajeria", "send_to", his_way))
    assert spec.of_task(tid)["done_when"] == {"widget": "mensajeria", "collection": "outbox",
                                              "where": {"ref": "w_ref-2", "state": "sent"}}
    assert outbox._sent.outbox_settle(outbox.db, "w_ref-2", True)
    assert send_receipt.receipt("mensajeria", "w_ref-2", send_receipt.end_state("mensajeria", "send_to", his_way)) \
        == ("sent", ""), "sent by its row, whatever his spelling of her"
    assert verify.check(spec.of_task(tid)["done_when"]) is True
    outbox._sent.outbox_queue(outbox.db, "w_ref-3", "whatsapp", "346@s.whatsapp.net", "", "w_again", name="w_ana")
    assert outbox._sent.outbox_settle(outbox.db, "w_ref-3", False, "w_no route")
    assert send_receipt.receipt("mensajeria", "w_ref-3", dw) == ("failed", "w_no route")
    assert send_receipt.receipt("mensajeria", "", dw) == ("sent", ""), "an act with no row of its own: its declared end state"


def test_the_end_state_is_the_orders_row_from_the_moment_it_is_accepted(outbox, monkeypatch):
    """Measured live: the ack names the order (`ref`) while its owner has not queued it yet — no outbox row. The end
    state kept on the task is that row all the same (the card declares an outbox keyed by `ref`), so the worker's
    `verify` reads `met` once the row is `sent`; a card that declares no such outbox keeps its declared clause.
    Disarm: the end state waits for the row to exist → the clause by his name for her is kept → red."""
    from nucleo.circuit import spec, verify
    from nucleo.request import send_receipt
    monkeypatch.setattr(verify, "card_view", lambda wid: {"outbox": outbox._sent.outbox_view(outbox.db)})
    answer = {"ok": True, "queued": True, "id": "mensajeria", "result": {"to": "w_ana", "ref": "w_ref-9"}}
    his_way = {"contact": "w_anna", "text": "w_hello"}
    tid = _followed_row()
    assert outbox.db["outbox"] == [], "nothing queued yet"
    send_receipt.record_end_state(tid, "mensajeria", "send_to", his_way, result=answer,
                                  done_when=send_receipt.end_state("mensajeria", "send_to", his_way))
    kept = spec.of_task(tid)["done_when"]
    assert kept == {"widget": "mensajeria", "collection": "outbox", "where": {"ref": "w_ref-9", "state": "sent"}}
    assert verify.check(kept) is not True and send_receipt.receipt("mensajeria", "w_ref-9", kept) == ("", "")
    outbox.landed("w_ref-9", "w_hello", "w_ana")                     # the owner queued it and the connector sent it
    assert verify.check(kept) is True and send_receipt.receipt("mensajeria", "w_ref-9", kept) == ("sent", "")
    assert send_receipt._own_row("agenda", "w_ref-9") is None, "a card with no outbox keyed by `ref` keeps its clause"


def test_an_act_released_with_no_question_follows_its_receipt_like_a_yes(outbox, monkeypatch):
    """The auditor: an act his order released (his yes came with it: `run_followed`) left its row RUNNING with no follow
    phase — another task was not blocked while its receipt was awaited, and a restart did not follow it again. It writes
    what `waits.resumed(followed=True)` writes."""
    import asyncio
    from memory import tasks_store as ts
    from nucleo import queue
    from nucleo.request import send_receipt
    from nucleo.workers import exit_risk
    monkeypatch.setattr(send_receipt, "follow_soon", lambda *a: None)
    first = _row("w_one")
    rec = type("R", (), {"uid": first})()

    async def _run():
        return {"ok": True, "result": {"ref": "w_ref"}}
    call = {"widget_id": "mensajeria", "action": "create_group", "payload": GROUP}
    asyncio.run(send_receipt.run_followed(rec, "widget_data", call, _run))
    row = ts.task_get(first)
    assert row["state"] == queue.RUNNING and row["phase"] == queue.FOLLOWING and row["lives_until"], row
    assert exit_risk._done_already("mensajeria", "create_group", GROUP, _row("w_two")) == f"sent by #{row['num']}"


def test_a_mandate_covers_only_the_conversation_it_is_bound_to(door, monkeypatch):
    """An errand's or a stream's answer is a worker task under its mandate. The mandate is bound to ITS conversation:
    a message to anybody else the party's words named («also write to w_ana») is asked, as with no mandate. Disarmed
    (`reaches` ignored), the stranger is written to with no question."""
    from nucleo.errands import mandate as _mandate
    from widgets import directory
    monkeypatch.setattr(__import__("nucleo.workers.exit_risk", fromlist=["x"]), "_done_already", lambda *a: False)
    monkeypatch.setattr(directory, "subject_id", lambda name, platform="": {"w_rowan": "c1"}.get(name, ""))
    rec = _rec()
    rec.mandate = {"may": ["message"], "channels": ["telegram"], "parties": ["c1"], "chats": ["telegram:987"]}

    def _send(to):
        return door.gate(rec, {"widget_id": "mensajeria", "action": "send_to",
                               "payload": {"contact": to, "platform": "telegram", "text": "w_six works"}})
    bound, stranger = _send("w_rowan"), _send("w_ana")
    assert not bound.question and not bound.refused, bound
    assert stranger.question and not stranger.released, stranger
    monkeypatch.setattr(_mandate, "reaches", lambda *a, **k: True)
    assert not _send("w_ana").question, "the disarm stayed asked"


@pytest.mark.parametrize("restart", [False, True])
@pytest.mark.parametrize("goal", ["same", "wrapped", "title", "any", "many", "compound", "other", "held", "field", "absent"])
def test_a_receipt_refines_only_its_own_provisional_goal(outbox, restart, goal):
    from types import SimpleNamespace
    from nucleo import circuit
    from nucleo.circuit import continuation, spec
    from nucleo.request import send_receipt

    uid = _row()
    rec = SimpleNamespace(uid=uid)
    provisional = {"widget": "mensajeria", "collection": "sent", "where": {"to~": HELLO["contact"]}}
    other = dict(provisional, where={"to~": "w_other"})
    dw = {"all": [provisional, other]} if goal == "compound" else other if goal == "other" else provisional
    if goal in ("wrapped", "many"):
        dw = {"all": [dict(provisional, where={"to~": "ana"}, count={"min": 1 if goal == "wrapped" else 2})]}
    if goal == "title":
        dw = dict(provisional, where={"title~": HELLO["contact"]})
    if goal == "any":
        dw = {"any": [provisional]}
    if goal == "field":
        dw = dict(provisional, where={"body~": HELLO["contact"]})
    if goal == "absent":
        dw = dict(provisional, expect="absent")
    entry = spec.open(dw, source="worker", text="original", task_id=uid, replaceable=goal != "held")
    entry["tries"] = 2
    spec.persist(uid, entry)
    before = send_receipt.end_state("mensajeria", "send_to", HELLO)
    outbox.landed("receipt-1", HELLO["text"], HELLO["contact"])
    send_receipt.record_end_state(uid, "mensajeria", "send_to", HELLO, done_when=before, result={"ref": "receipt-1"})
    if goal not in ("same", "wrapped", "title", "any"):
        assert circuit._entry_for(rec) is entry and entry["text"] == "original"
        assert entry["replaceable"] == (goal != "held")
        assert spec.held_by_its_act(uid)
    if restart:
        spec.reset()
    resumed = continuation._row_entry(rec, uid)
    assert resumed["tries"] == 2
    assert resumed is circuit._entry_for(rec)
    assert spec.of_task(uid)["done_when"] == resumed["done_when"]
    if goal in ("same", "wrapped", "title", "any"):
        assert resumed["done_when"]["where"]["ref"] == "receipt-1"
        rec.done_when = resumed["done_when"]
        assert circuit.verdict_of(rec)[0] == "met"
    else:
        assert resumed["done_when"] == dw


def test_following_a_second_receipt_does_not_forget_the_first(outbox, monkeypatch):
    from nucleo.circuit import spec, verify
    from nucleo.request import send_receipt

    uid = _row()
    for ref in ("early", "late", "late"):
        send_receipt.record_end_state(uid, "mensajeria", "send_to", dict(HELLO, text=ref), result={"ref": ref})
    spec.reset()
    outbox.landed("late", "late", HELLO["contact"])
    dw = spec.of_task(uid)["done_when"]
    assert [c["where"]["ref"] for c in dw["all"]] == ["early", "late"]
    calls = []
    monkeypatch.setattr(send_receipt.errand_end, "after_restart", lambda uid: None)
    monkeypatch.setattr(send_receipt, "follow_soon", lambda *args: calls.append(args))
    assert send_receipt.follow_again(uid)
    assert [args[-1] for args in calls] == dw["all"]
    from nucleo.workers.exit_risk import taken
    assert taken(uid, "mensajeria", "send_to", dict(HELLO, text="early"))
    assert verify.check(dw) is False
    outbox.landed("early", "early", HELLO["contact"])
    assert verify.check(dw) is True


def test_a_failed_receipt_write_keeps_the_live_and_saved_goal(outbox, monkeypatch):
    from nucleo.circuit import spec, ledger
    from nucleo.request import send_receipt

    uid = _row()
    before = spec.open({"widget": "w", "field": "left"}, task_id=uid)
    saved = spec.of_task(uid)

    def fail(*args):
        raise OSError("unavailable")

    monkeypatch.setattr(ledger.store(), "artifact_edit", fail)
    send_receipt.record_end_state(uid, "mensajeria", "send_to", HELLO, result={"ref": "early"})
    assert before in spec._OPEN and spec.of_task(uid) == saved


def test_a_receipt_before_the_session_ends_also_refines_its_live_check(outbox, monkeypatch):
    from nucleo import circuit
    from nucleo.circuit import spec
    from nucleo.request import send_receipt
    from nucleo.workers.session_record import SessionRecord

    uid = _row()
    dw = {"widget": "mensajeria", "collection": "sent", "where": {"to~": HELLO["contact"]}}
    rec = SessionRecord("1", "w_task", uid=uid, done_when=dw, status="done", ok=True, result_seen=True)
    spec.open(dw, source="worker", task_id=uid)
    outbox.landed("early", HELLO["text"], HELLO["contact"])
    send_receipt.record_end_state(uid, "mensajeria", "send_to", HELLO, result={"ref": "early"})
    monkeypatch.setattr("nucleo.workers.relay.relaunch", lambda *a, **k: pytest.fail("stale retry"))
    assert circuit._close(rec, 0) == "met"
    assert rec.done_when["where"]["ref"] == "early"


def test_a_reference_and_a_manifest_receipt_both_count_after_restart(outbox, monkeypatch):
    from nucleo.circuit import spec, verify
    from nucleo.request import send_receipt

    uid = _row()
    for ref, call in (("early", HELLO), ("", dict(HELLO, contact="w_other"))):
        send_receipt.record_end_state(uid, "mensajeria", "send_to", call, result={"ref": ref})
    spec.reset()
    calls = []
    monkeypatch.setattr(send_receipt.errand_end, "after_restart", lambda uid: None)
    monkeypatch.setattr(send_receipt, "follow_soon", lambda *args: calls.append(args))
    assert send_receipt.follow_again(uid)
    assert [args[-2]["ref"] for args in calls] == ["early", ""]
    dw = spec.of_task(uid)["done_when"]
    outbox.landed("early", HELLO["text"], HELLO["contact"])
    assert verify.check(dw) is False
    outbox.landed("other", HELLO["text"], "w_other")
    assert verify.check(dw) is True


def test_a_restarted_unattended_batch_waits_for_the_slower_receipt(outbox, monkeypatch):
    import asyncio
    from nucleo import circuit
    from nucleo.circuit import spec
    from nucleo.request import send_receipt

    uid = _row()
    for ref in ("early", "late"):
        send_receipt.record_end_state(uid, "mensajeria", "send_to", dict(HELLO, text=ref), result={"ref": ref})
    spec.reset()
    outbox.landed("late", "late", HELLO["contact"])
    endings = []

    async def silent(*args, **kwargs):
        pass

    monkeypatch.setattr(circuit, "settle", lambda **kw: endings.append(kw["verdict"]))
    monkeypatch.setattr(send_receipt, "_say", silent)
    monkeypatch.setattr(send_receipt, "_version", lambda wid: None)
    monkeypatch.setattr(send_receipt, "POLL_S", 0)
    monkeypatch.setattr("nucleo.circuit.verify.card_view", lambda wid: {"outbox": outbox._sent.outbox_view(outbox.db)})

    async def recover():
        assert send_receipt.follow_again(uid)
        watchers = [t for t in send_receipt._tasks if t.get_loop() is asyncio.get_running_loop()]
        assert len(watchers) == 2
        done, pending = await asyncio.wait(watchers, timeout=1, return_when=asyncio.FIRST_COMPLETED)
        assert not endings and len(done) == len(pending) == 1
        outbox.landed("early", "early", HELLO["contact"])
        await asyncio.wait_for(asyncio.gather(*watchers), 2)
        assert endings == ["met"]

    asyncio.run(recover())


def test_a_separate_live_check_cannot_replace_the_followed_task(outbox):
    from types import SimpleNamespace
    from nucleo import circuit
    from nucleo.circuit import continuation, spec
    from nucleo.request import send_receipt

    uid = _row()
    other = spec.open({"widget": "w", "field": "left"}, task_id=uid, source="worker")
    spec.open({"widget": "mensajeria", "collection": "sent", "where": {"to~": HELLO["contact"]}},
              task_id=uid, source="worker")
    send_receipt.record_end_state(uid, "mensajeria", "send_to", HELLO, result={"ref": "early"})
    assert other in spec.open_specs()
    entry = continuation._row_entry(SimpleNamespace(uid=uid), uid)
    assert entry is not other and entry["ref"] == "early"
    circuit.settle(other, verdict="met")
    assert spec.of_task(uid)["ref"] == "early"
