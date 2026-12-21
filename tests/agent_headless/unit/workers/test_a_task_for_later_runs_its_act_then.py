"""A task for later runs its act then, approved now, whatever the act is (V2-953 #6, node 2.1894).

The class: «do X at 10:12» was a feature of ONE card — the messaging queue's `not_before` — so a mail, a file or an
agenda change for later had nowhere to wait, and a send for later had its own wake reader and its own list. Now a
scheduled task is the same task row as any other (`mode=scheduled`, `due_at`, its act held on its artefact) with ONE
keyed clock derived from it (`nucleo/circuit/later.py`):

  · the seam: an act cleared to run (no question, or his yes) that carries `run_at` is parked, not run — by both roads;
  · park → a restart → fire: the act runs ONCE, through the exit door, under a record built from the row (C1, C2, C4);
  · an act that would not run as approved is not run and asks nothing that expires: the row needs him (§b);
  · too late → needs him, saying how late; a crash mid-act → needs him at boot, never run again;
  · the row is the registry: a cancelled row takes its clock, a cancelled clock takes its row, boot re-derives (C3);
  · the clock is never a reminder: no mirror row, no notice of its own (C5).
Any act: the same path for a message and for an agenda change. Names are invented.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from nucleo.circuit import later, ledger
from nucleo.cli import worker_api
from nucleo.pulse import scheduler
from nucleo.workers import exit_gate

ACTS = {
    "message": {"widget_id": "mensajeria", "action": "send_to",
                "payload": {"contact": "Quinn Ferrer Soler", "text": "w_bring the keys"}},
    "agenda": {"widget_id": "agenda", "action": "add_meeting",
               "payload": {"title": "w_dentist", "date": "2026-12-03", "time": "10:00"}},
}


@pytest.fixture
def door(monkeypatch):
    """What runs (the act's executor) and what the exit door says, both set by the test."""
    state = {"ran": [], "exit": None, "recs": []}

    async def _exec(action, payload, rec):
        state["ran"].append((action, dict(payload or {})))
        state["recs"].append(rec)
        return {"ok": True}

    def _leave(rec, action, payload):
        state["recs"].append(rec)
        return state["exit"](rec, action, payload) if state["exit"] else None
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    monkeypatch.setattr(exit_gate, "leave", _leave)
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "recount", lambda *a, **k: None)
    monkeypatch.setattr(later, "_say", lambda: _Lines())
    from nucleo.request import send_receipt                 # a send is followed to its receipt, which ends its row

    def _follow(uid, *a, **k):
        state.setdefault("followed", []).append(uid)
        from nucleo import circuit
        circuit.settle(row=uid, state="done", outcome="receipt")
    monkeypatch.setattr(send_receipt, "follow_soon", _follow)
    return state


class _Lines:
    later_why_unasked = "unasked"
    later_why_changed = "changed"
    send_when, send_when_date, day_today, day_tomorrow, day_after_tomorrow, weekdays = " {day} {hm}", " {date} {hm}", "t", "tm", "atm", ()
    later_parked = "parked {what} {when}"
    later_needs_you = "needs you: {what} {when} {why}"
    later_why_late = "late {minutes}"
    later_why_interrupted = "interrupted"


class _Rec:
    def __init__(self, uid="parent-1"):
        self.uid, self.task_id, self.title, self.goal, self.kind = uid, uid, "w_errand", "w_errand", "generic"
        self.surface, self.trace_id, self.mandate = "", "", {}


def _park(act: str, minutes: int = 60) -> str:
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + minutes * 60))
    got, rest = later.parks(_Rec(), "widget_data", {**ACTS[act], later.RUN_AT: at})
    assert got and got.get("ok") and got.get("scheduled"), got
    assert later.RUN_AT not in rest
    return got["result"]["task"]


def _restart() -> None:
    """A new process: nothing of this one survives but the database."""
    import importlib
    importlib.reload(later)


@pytest.mark.parametrize("act", sorted(ACTS))
def test_a_parked_act_survives_a_restart_and_runs_once_through_the_door(door, act):
    uid = _park(act)
    row = ledger.store().task_get(uid)
    assert row["mode"] == "scheduled" and row["state"] == "waiting" and row["waiting_for"] == later.TIME
    assert door["ran"] == [], "a task for later must not run now"
    job = str(row["schedule"]["job"])
    assert scheduler.is_pending(job) and (scheduler.list_jobs()[-1].get("origin") == later.ORIGIN)
    _restart()
    assert later.claim({"key": job})["id"] == uid
    res = asyncio.run(later.fire(uid))
    assert res.get("ok") and door["ran"] == [("widget_data", ACTS[act])], door["ran"]
    assert all(r is not None for r in door["recs"]), "the exit door is crossed under a real record (C1)"
    assert asyncio.run(later.fire(uid)) == {"ok": False, "error": "taken"} and len(door["ran"]) == 1   # C4
    assert ledger.store().task_get(uid)["state"] == "done"
    assert (uid in door.get("followed", [])) == (act == "message"), "a send ends by its receipt, any other act at once"


def test_the_seam_is_where_his_yes_runs_too(door):
    """The yes road: a retained call with `run_at` is parked by `_run_retained`, not run."""
    from nucleo.cli.worker_api_retained import _run_retained
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3600))
    res = asyncio.run(_run_retained({"retained": {"action": "widget_data",
                                                  "payload": {**ACTS["message"], later.RUN_AT: at}}}, _Rec()))
    assert res.get("scheduled") and door["ran"] == []


def test_an_act_the_door_refuses_at_its_time_needs_him_and_asks_nothing_that_expires(door, monkeypatch):
    from dataclasses import dataclass
    uid = _park("message")
    asked = []
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (asked.append((a, k)), ("", "ask-1"))[1])

    @dataclass
    class _Ex:
        payload: dict
        refused: str = "the connector is not connected"
        question: str = ""
        on_yes: dict = None
    door["exit"] = lambda rec, action, payload: _Ex(payload)
    res = asyncio.run(later.fire(uid))
    assert res.get("needs_you") and door["ran"] == [] and asked, res
    assert "not connected" in asked[0][0][3] and asked[0][1].get("rec") is not None
    assert ledger.store().task_get(uid)["mode"] == "scheduled", "outside the ask window's sweep (modes=now)"


def test_too_late_needs_him_saying_how_late(door, monkeypatch):
    uid = _park("agenda")
    asked = []
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (asked.append(a), ("", "ask-1"))[1])
    res = asyncio.run(later.fire(uid, now=time.time() + 3600 + later.LATE_S + 600))
    assert res.get("needs_you") and door["ran"] == [] and "late" in asked[0][3]


def test_the_row_is_the_registry(door, monkeypatch):
    from nucleo import circuit
    a, b = _park("message"), _park("agenda")
    ja, jb = (str(ledger.store().task_get(u)["schedule"]["job"]) for u in (a, b))
    circuit.settle(row=a, state="cancelled", outcome="cancelled")
    later.on_ended({"task_id": a})
    assert scheduler.is_pending(ja) is False, "a cancelled row takes its clock"
    scheduler.cancel(jb)
    assert ledger.store().task_get(b)["state"] == "cancelled", "a cancelled clock takes its row"
    c = _park("agenda")
    jc = str(ledger.store().task_get(c)["schedule"]["job"])
    scheduler._journal.update(int(jc), status="done", detail=scheduler._journal.get(int(jc))["detail"])
    asked = []
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (asked.append(a), ("", "ask-1"))[1])
    d = _park("message")
    ledger.store().task_claim(d, "waiting", "running")             # a crash between the claim and the act
    out = later.reconcile()
    assert out["clock"] == 1 and scheduler.is_pending(str(ledger.store().task_get(c)["schedule"]["job"]))
    assert out["needs_you"] == 1 and door["ran"] == [], "a row a crash left running is never run again"


def test_its_clock_is_no_reminder(door):
    uid = _park("message")
    job = str(ledger.store().task_get(uid)["schedule"]["job"])
    assert ledger.store().task_get(ledger.scheduled_uid(job)) is None, "no mirror row: the row is the task's own"


def test_a_time_it_cannot_read_is_refused_and_now_runs_now(door):
    got, _ = later.parks(_Rec(), "widget_data", {**ACTS["message"], later.RUN_AT: "w_someday"})
    assert got and not got.get("ok") and later.RUN_AT in got["error"]
    got, rest = later.parks(_Rec(), "widget_data", dict(ACTS["message"]))
    assert got is None and rest == ACTS["message"]


def test_disarm_a_fire_without_the_claim_runs_twice(door, monkeypatch):
    uid = _park("agenda")
    monkeypatch.setattr(ledger.store(), "task_claim", lambda *a, **k: True)
    asyncio.run(later.fire(uid))
    ledger.store().task_patch(uid, state="waiting")
    asyncio.run(later.fire(uid))
    assert len(door["ran"]) == 2, "the test cannot see the claim it relies on"


def test_the_seam_is_where_an_act_with_no_question_runs(door, monkeypatch):
    """The no-question road: an act the bridge would run now, with `run_at`, is parked by `worker_act`."""
    from nucleo.cli import worker_policy
    monkeypatch.setattr(worker_api, "classify_act", lambda *a, **k: worker_policy.ALLOW)
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3600))
    res = asyncio.run(worker_api._one_act(_Rec(), "widget_data", {**ACTS["agenda"], later.RUN_AT: at}))
    assert res.get("scheduled") and door["ran"] == [], res
    res = asyncio.run(worker_api._one_act(_Rec(), "widget_data", dict(ACTS["agenda"])))
    assert door["ran"] == [("widget_data", ACTS["agenda"])], "with no time it runs now"


def test_a_time_written_in_the_cards_payload_is_the_calls():
    """The worker's `@act.json` carries `run_at` inside the payload: it is lifted to the envelope before any door, so no
    card sees a field it does not declare."""
    got, bad = later.lift("widget_data", {**ACTS["agenda"], "payload": {**ACTS["agenda"]["payload"], later.RUN_AT: "2h"}})
    assert bad is None and later.RUN_AT not in got["payload"] and got["payload"] == ACTS["agenda"]["payload"]
    two_h = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 7200))
    assert got[later.RUN_AT] == two_h, "a relative time becomes its ONE absolute instant, read once"


@pytest.mark.parametrize("when", [" tomorrow at 10:12", ""])
def test_any_acts_question_says_when_even_with_no_slot_for_it(monkeypatch, when):
    """A card's own question with no `{when}` blank still says when a call for later runs (V2-953 #6) — and a call
    for now says nothing (the disarm: the same sentence, no time)."""
    from widgets import confirm_gate, runtime
    monkeypatch.setattr(runtime, "get", lambda wid: {"actions": {"w_act": {}}})
    monkeypatch.setattr(confirm_gate, "_confirm_q", lambda *a: "Shall I move «{item}»?")
    monkeypatch.setattr(confirm_gate, "facts", lambda *a: {"item": "w_dentist", "when": when})
    assert confirm_gate.own_question("w_card", "w_act", {}) == f"Shall I move «w_dentist»{when}?"



@pytest.mark.parametrize("raw", ["w_someday", "{past}", "{far}"])
def test_a_time_it_cannot_keep_refuses_the_act_and_never_runs_it_now(door, monkeypatch, raw):
    """Unreadable, past (today's date written for «tomorrow at 10») or beyond 30 days: refused back to the worker
    BEFORE any question — an irreversible act is never asked about, nor done now in its place."""
    from nucleo.cli import worker_policy
    from nucleo.request import consent_ask
    asked = []
    monkeypatch.setattr(worker_api, "classify_act", lambda *a, **k: worker_policy.CONFIRM)
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (asked.append(a), ("", "ask-1"))[1])
    raw = raw.format(past=time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - 3600)),
                     far=time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 40 * 86400)))
    res = asyncio.run(worker_api._one_act(_Rec(), "widget_data", {**ACTS["message"], later.RUN_AT: raw}))
    assert not res.get("ok") and later.RUN_AT in res["error"] and door["ran"] == [] and asked == [], res


def test_a_time_that_has_passed_is_refused_and_only_the_present_minute_is_now(monkeypatch):
    from nucleo.pulse import scheduler as _s
    now = time.time()
    for ago, want in ((3600, "past"), (30, "")):
        monkeypatch.setattr(_s, "parse_schedule", lambda raw, now=None, _t=now - ago: {"type": "once", "next_run": _t})
        assert later.when({later.RUN_AT: "w_t"}, now=now) == (0.0, "", want), ago


def _exit(question="", payload=None):
    from dataclasses import dataclass, field

    @dataclass
    class _Ex:
        payload: dict
        refused: str = ""
        question: str = ""
        on_yes: dict = field(default_factory=dict)
    return lambda rec, action, p: _Ex(payload if payload is not None else p, question=question)


@pytest.mark.parametrize("approved,question,moved,needs", [
    ("pass", "w_shall I?", None, True),          # no question then, the door asks now: he never said yes to this
    ("asked", "w_shall I?", {"w": "other"}, True),   # his yes, but the call the door yields now is another
    ("asked", "w_shall I?", None, False),        # his yes, the same call: it runs
    ("pass", "", None, False),                   # no question then or now: it runs
])
def test_at_its_time_only_what_he_approved_runs(door, monkeypatch, approved, question, moved, needs):
    uid = _park("message")
    art = ledger.store().artifact_get(uid, later.SLOT)
    ledger.store().artifact_put(uid, later.SLOT, {**art, "approved": approved})
    asked = []
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (asked.append(a), ("", "ask-1"))[1])
    door["exit"] = _exit(question, moved)
    res = asyncio.run(later.fire(uid))
    assert bool(res.get("needs_you")) == needs and (door["ran"] == []) == needs, (res, door["ran"])


def test_a_recount_that_moved_asks_once(door, monkeypatch):
    uid = _park("agenda")
    from nucleo.request import consent_ask
    asked = []
    monkeypatch.setattr(consent_ask, "recount", lambda *a, **k: {"outcome": "asked_again", "ask_id": "r1", "question": "w_q"})
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (asked.append(a), ("", "ask-2"))[1])
    res = asyncio.run(later.fire(uid))
    assert res.get("outcome") == "asked_again" and asked == [], "the recount's own question, never a second one"


def test_needs_you_waits_for_his_answer_holds_no_time_and_a_restart_asks_once(door, monkeypatch):
    uid = _park("message")
    ledger.store().task_claim(uid, "waiting", "running")          # a crash mid-act
    calls = []
    from nucleo.request import consent_ask
    real = consent_ask.ask_consent
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (calls.append(a), real(*a, **k))[1])
    later.reconcile()
    row = ledger.store().task_get(uid)
    assert row["state"] == "waiting" and row["waiting_for"] == "user_answer", row
    assert later.RUN_AT not in (calls[0][2] or {}), "his yes runs it now: the held call carries no time"
    later.reconcile()
    assert len(calls) == 1, "a restart does not ask again"


def test_refusal_scope_of_a_parked_act_ends_its_clock(door, monkeypatch):
    from unittest.mock import Mock
    from nucleo.cli import worker_api_resume
    from nucleo.circuit import later_rows
    resume = Mock()
    monkeypatch.setattr(worker_api_resume, "resume_soon", resume)
    monkeypatch.setattr(worker_api, "_ACTS", {})
    uid = _park("agenda")
    result = asyncio.run(later.fire(uid, now=time.time() + 3600 + later.LATE_S + 600))
    assert asyncio.run(worker_api.answer(result["ask_id"], "No", choice=1))
    receipt = later_rows.receipt(uid)
    assert receipt["state"] == "cancelled" and receipt["clock"] == "none"
    assert not door["ran"]
    resume.assert_not_called()


def test_an_unclaimed_task_clock_says_nothing_and_a_task_clock_fires_with_the_agent_off(door, monkeypatch):
    from nucleo import runstate
    from nucleo.pulse import due as _due
    uid = _park("agenda")
    job = int(ledger.store().task_get(uid)["schedule"]["job"])
    said, routed = [], []

    class _P(_due.DuePulse):
        _deliver = None
        async def _deliver_notice(self, *a, **k):
            said.append(a)
        async def _routed(self, job, name, prompt):
            routed.append(job["id"])
            return False                              # nobody claims it
        def _can_push(self):
            return False
        async def _retry_owed(self, now):
            pass
    monkeypatch.setattr(runstate, "stopped", lambda: True)
    asyncio.run(_P()._fire_due(time.time() + 7200))
    assert routed == [job], "with ⏻ off the task's clock still fires (routed to its row)"
    assert said == [], "a task's clock nobody claims is never a reminder"


def test_with_nothing_to_say_or_push_a_reminder_is_not_consumed(door, monkeypatch):
    """⏻ off and no device: a REMINDER waits as it always did (pending, overdue) — only a task's clock fires."""
    from nucleo import runstate
    from nucleo.pulse import due as _due
    rid = scheduler.create("w_call the garage", time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3600)))["id"]

    class _P(_due.DuePulse):
        _deliver = None
        async def _deliver_notice(self, *a, **k):
            raise AssertionError("nothing may be said with the agent off and no device")
        async def _routed(self, job, name, prompt):
            return False
        def _can_push(self):
            return False
        async def _retry_owed(self, now):
            raise AssertionError("nothing owed is pushed with no device")
    monkeypatch.setattr(runstate, "stopped", lambda: True)
    asyncio.run(_P()._fire_due(time.time() + 7200))
    assert scheduler.is_pending(rid) is True, "the reminder stays pending for when he is back"


def test_his_yes_said_twice_parks_one_task(door):
    """Measured on a sandbox: the question shown again and a second «yes» parked the same send twice — two messages."""
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3600))
    one, _ = later.parks(_Rec(), "widget_data", {**ACTS["message"], later.RUN_AT: at})
    two, _ = later.parks(_Rec(), "widget_data", {**ACTS["message"], later.RUN_AT: at})
    assert two.get("existed") and two["result"]["task"] == one["result"]["task"] and two.get("say"), two
    assert len(later._rows()) == 1


def test_the_manager_never_does_now_an_act_he_wants_later():
    """Measured on a sandbox: «in two minutes add the dentist to my calendar» — a direct act — was done at once. An act
    with `run_at` at the manager's door is a task (its worker parks it), never run now."""
    from nucleo.conversation_host import acts_widget
    got = asyncio.run(acts_widget.widget_act({"widget": "agenda", "action": "add_meeting", "run_at": "2h",
                                              "payload": {"title": "w_dentist", "date": "2026-12-03", "time": "10:00"}},
                                             None))
    assert got.status != "ok" or "task" in str(got.data).lower(), got


def test_a_task_that_kept_its_act_for_later_is_met_never_relaunched(door, monkeypatch):
    """Measured on a sandbox: the worker's row was judged by its act's end state («the message sent», «the meeting in
    the agenda») right after parking it — unmet → relaunched → parked again, or the meeting added at once."""
    from nucleo import circuit
    _park("agenda")                                         # parked by the request row `parent-1`
    rec = type("R", (), {"uid": "parent-1", "status": "done", "handoff": "", "task_id": "1", "goal": "w_g", "kind": "generic",
                         "trace_id": "", "result_summary": "w_kept", "done_when": {}, "depth": 0, "relay_gen": 0})()
    monkeypatch.setattr(circuit, "verdict_of", lambda r: ("unmet", "agenda.meetings[title~=w_dentist]"))
    monkeypatch.setattr(circuit, "declined", lambda uid: {})
    launched = []
    from nucleo.acts import errand
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda *a, **k: launched.append(a) or 1)
    rec.started = time.time() - 5
    assert circuit._close(rec, 3) == "met" and launched == [], "its delivery is the park"
    rec.started, rec.goal_retried = time.time() + 60, False      # a later run of the same task: his NEW words
    assert circuit._close(rec, 3) == "started" and launched, "an earlier park is not this run's work"


def test_disarm_a_task_with_no_park_and_its_end_state_unmet_still_relaunches(door, monkeypatch):
    """The park is the only thing that makes an unmet end state «met»: a task that parked nothing relaunches as before."""
    from nucleo import circuit
    from nucleo.acts import errand
    rec = type("R", (), {"uid": "w_no_park", "status": "done", "handoff": "", "task_id": "2", "goal": "w_g",
                         "kind": "generic", "trace_id": "", "result_summary": "", "done_when": {}, "depth": 0,
                         "relay_gen": 0, "started": time.time() - 5})()
    monkeypatch.setattr(circuit, "verdict_of", lambda r: ("unmet", "w_missing"))
    monkeypatch.setattr(circuit, "declined", lambda uid: {})
    launched = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda *a, **k: launched.append(a) or 1)
    assert circuit._close(rec, 3) == "started" and launched


