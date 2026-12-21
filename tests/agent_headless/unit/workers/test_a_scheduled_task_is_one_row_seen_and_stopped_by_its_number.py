"""A scheduled task is ONE row, seen and stopped by its number (INI-090 S1, the oracle F0 and the row type F1).

The class: what the system keeps alive for him on a clock was not always visible, not created by one door, and not
closed with a receipt on its identity. The bike ride measured all three: a «remind me every 2 minutes» was a loose job
the model could not see (no `#n`, nothing in OPEN), its text was an order said verbatim, and «stop it» went by
likeness. Now every timed thing is a task row (`later`): `does` say | act | goal, `mode` scheduled | recurring, a
lifetime only when he names an end (none: it lives on), its `#n` from birth, and its clock DERIVED from the row (the row is the registry). OPEN lists it,
`stop_task #n` / `task_change #n` act on it and answer with a receipt read back from the row and the clock.

Groups (INI-090 S1, Advisor 2 A–N and Advisor 3 O–R), varied by the THING — cadence, kind, language of what is said —
never only the phrase:
  B static        a `say` row rings its sentence as written, keyed (row, revision, instant), with no model
  E see           OPEN lists every live timed row by #n with its cadence, next, and its end when he named one
  F stop          by #n: the row cancelled, its clock out of the scheduler, the receipt ok; a missing #n never «stopped»
  G change        by #n: the SAME row, the new cadence, the old clock silent
  I lifetime      none named: no end, at any cadence (a yearly cron lives on); one named: past it, it ends
  J restart       a clock lost or a fire cut by a crash: rebuilt from the row, never fired twice
  L race          a fire after the stop finds nothing to claim
  Q dated         three days are three rows; «every weekday at 9» is ONE row with `0 9 * * 1-5`
  R board         waiting → Periódicas only; firing → En curso flagged ⏰ with its run number
  A, O, P         a `goal` row's fire: a worker (F2), or the recipe its first run chose, its fallback and keep-warm (F3)
Ratchets: no task clock without its live row after boot; no `goal` reaches the notice door; no recurring row is given
an end he did not name, and the queue's expiry never takes one; a timed row's clock is never mirrored as a reminder row.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from nucleo.circuit import later, ledger
from nucleo.pulse import scheduler

#: the THING varies — cadence, language of what is said — never only the wording
REPEATS = [("every 2m", "Drink some water"), ("cada 5m", "Mira el horno"), ("every 3h", "Water the plants"),
           ("0 9 * * 1-5", "Repasa la agenda del día")]


@pytest.fixture
def heard(monkeypatch):
    """What reaches the notice door: (title, text, key) — the voice and the phone are the door's, not this test's."""
    got = []

    async def _notify(title, text, **kw):
        got.append((title, text, kw.get("key", "")))
        return {"id": len(got), "state": "said", "channel": "voice", "duplicate": False}
    from nucleo.pulse import notices
    monkeypatch.setattr(notices, "notify", _notify)
    return got


def _row(uid: str) -> dict:
    return ledger.store().task_get(uid) or {}


def _job(uid: str) -> str:
    return str((_row(uid).get("schedule") or {}).get("job") or "")


def _jobs() -> set[str]:
    return {str(j["id"]) for j in scheduler.list_jobs(active_only=True)}


def _say(spec: str, what: str, **kw) -> dict:
    got = later.schedule("say", spec, say=what, **kw)
    assert got["ok"], got
    return got


def _stop(which: str):
    from nucleo.conversation_host import acts_tasks
    return acts_tasks.run("stop", {"task": which})


def _change(which: str, **kw):
    from nucleo.conversation_host import acts_tasks
    return acts_tasks.run("change", {"task": which, **kw})


# ── F1 · the row is the registry, its clock derived ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("spec,what", REPEATS)
def test_a_timed_row_has_its_number_no_end_unnamed_and_one_clock_keyed_to_it(spec, what):
    got = _say(spec, what)
    row = _row(got["task"])
    assert row["mode"] == "recurring" and row["state"] == "waiting" and row["num"] == got["num"]
    assert not row["lives_until"] and got["until"] == "", "no end he did not name"
    jobs = [j for j in scheduler.list_jobs() if str(j["id"]) == _job(got["task"])]
    assert jobs and jobs[0]["key"] == f"task:{got['task']}" and jobs[0]["origin"] == later.ORIGIN
    assert not jobs[0]["prompt"], "the clock is an index: the row holds what it says"


def test_a_deleted_clock_is_rebuilt_at_boot_from_the_row():
    got = _say("every 10m", "Stretch your back")
    jid = _job(got["task"])
    scheduler._journal.update(int(jid), status="done", detail=scheduler._journal.get(int(jid))["detail"])   # lost
    assert scheduler.is_pending(jid) is False
    out = later.reconcile()
    assert out["clock"] == 1 and scheduler.is_pending(_job(got["task"])), out
    assert _row(got["task"])["state"] == "waiting" and _row(got["task"])["num"] == got["num"], "the same row"


def test_an_orphan_clock_is_dropped_at_boot():
    orphan = scheduler.once("", "every 5m", name="w_ghost", key="task:later-ghost00", origin=later.ORIGIN)
    assert scheduler.is_pending(orphan["id"])
    assert later.reconcile()["dropped"] == 1 and scheduler.is_pending(orphan["id"]) is False


def test_a_timed_rows_clock_is_never_mirrored_as_a_reminder_row():
    got = _say("every 2m", "Check the oven")
    assert ledger.store().task_get(ledger.scheduled_uid(_job(got["task"]))) is None


# ── B · static: its sentence, as written, keyed (row, revision, instant), with no model ────────────────────────────
@pytest.mark.parametrize("spec,what", REPEATS[:2])
def test_a_say_row_rings_its_sentence_once_per_instant_and_waits_again(heard, spec, what):
    got = _say(spec, what)
    uid = got["task"]
    assert later.claim({"key": _job(uid)})["id"] == uid
    res = asyncio.run(later.fire(uid))
    assert res["ok"] and heard and heard[0][1] == what, heard
    assert heard[0][2].startswith(f"task:{uid}:1:"), "the delivery is keyed (row, revision, instant)"
    row = _row(uid)
    assert row["state"] == "waiting" and later.facts(row)["fire_count"] == 1, "a repetition waits for its next time"
    assert scheduler.is_pending(_job(uid)), "its clock still rings"


def test_a_one_off_say_row_ends_after_it_rings(heard):
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3 * 86400))
    got = _say(at, "Saca la ropa de la lavadora")
    assert got["mode"] == "scheduled"
    asyncio.run(later.fire(got["task"]))
    assert _row(got["task"])["state"] == "done" and heard[0][1] == "Saca la ropa de la lavadora"


def test_a_fire_already_taken_never_rings_twice(heard):
    got = _say("every 2m", "Drink some water")
    ledger.store().task_claim(got["task"], "waiting", "running")      # another fire holds it
    assert asyncio.run(later.fire(got["task"])) == {"ok": False, "error": "taken"} and not heard


# ── E · see: OPEN lists every live timed row by its #n ───────────────────────────────────────────────────────────────
def test_open_lists_every_live_timed_row_by_its_number_with_cadence_next_and_end():
    from nucleo.conversation_host import open_block
    rows = [_say(spec, what) for spec, what in REPEATS[:3]]
    ends = _say("every 4h", "Feed the cat", until="3d")
    text = open_block.text()
    for got in rows:
        line = next((ln for ln in text.splitlines() if ln.startswith(f"#{got['num']} ")), "")
        assert line and "scheduled" in line and "next " in line and "until " not in line, text
    line = next((ln for ln in text.splitlines() if ln.startswith(f"#{ends['num']} ")), "")
    assert "until " in line and "until none" not in line, text
    assert "every 2m" in text or "cada 2m" in text


def test_a_stopped_row_leaves_open():
    from nucleo.conversation_host import open_block
    got = _say("every 5m", "Mira el horno")
    _stop(f"#{got['num']}")
    assert not any(ln.startswith(f"#{got['num']} ") for ln in open_block.text().splitlines())


# ── F · stop by #n, with a receipt read back ───────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("spec,what", REPEATS[:2])
def test_stop_by_number_takes_the_clock_out_and_its_receipt_is_ok(spec, what):
    got = _say(spec, what)
    other = _say("every 3h", "Water the plants")
    jid = _job(got["task"])
    res = _stop(f"#{got['num']}")
    assert res.status == "ok" and res.data["receipt"]["state"] == "cancelled" and res.data["receipt"]["clock"] == "none"
    assert jid not in _jobs(), "the clock is out of list_jobs"
    assert _row(other["task"])["state"] == "waiting" and _job(other["task"]) in _jobs(), "the other one lives"


def test_stopping_a_number_that_is_not_scheduled_never_says_stopped():
    _say("every 5m", "Mira el horno")
    res = _stop("#987")
    assert res.status != "ok" and "stopped" not in res.data and res.data.get("reason") == "not_open"
    assert "#" in res.data.get("open", ""), "it gives OPEN back, so the model can correct itself"


def test_stopping_an_ended_row_is_no_stop():
    got = _say("every 5m", "Mira el horno")
    assert _stop(f"#{got['num']}").status == "ok"
    again = later.stop(got["task"])
    assert not again["ok"] and again["error"] == "not_live"


def test_his_cancel_on_the_board_stops_the_row_and_its_clock():
    from nucleo.dispatch import control
    got = _say("every 2m", "Drink some water")
    jid = _job(got["task"])
    assert control.cancel_row(got["task"]) == "cancelled" and jid not in _jobs()


# ── G · change by #n: the same row, the new cadence, the old clock silent ─────────────────────────────────────────
@pytest.mark.parametrize("new", ["every 5m", "0 18 * * *"])
def test_change_by_number_keeps_the_row_and_silences_the_old_clock(new):
    got = _say("every 10m", "Mira el horno")
    old = _job(got["task"])
    res = _change(f"#{got['num']}", when=new)
    assert res.status == "ok", res.data
    row = _row(got["task"])
    assert row["num"] == got["num"] and later.facts(row)["cadence"] and _job(got["task"]) != old
    assert old not in _jobs() and _job(got["task"]) in _jobs()
    assert row["state"] == "waiting", "the old clock's cancel never took the row"
    assert res.data["receipt"]["clock"] == "ringing" and res.data["receipt"]["rev"] == 2


def test_change_its_end_by_number():
    got = _say("every 10m", "Stretch your back")
    res = _change(f"#{got['num']}", until="5h")
    assert res.status == "ok"
    assert abs(float(_row(got["task"])["lives_until"]) - time.time() - 5 * 3600) < 120


def test_a_fire_of_the_old_revision_is_never_said_as_the_new_one(heard):
    got = _say("every 10m", "Stretch your back")
    _change(f"#{got['num']}", when="every 5m")
    asyncio.run(later.fire(got["task"]))
    assert heard and heard[0][2].startswith(f"task:{got['task']}:2:")


# ── I · lifetime: none unless he names one, at any cadence; a named one ends it ────────────────────────────────────────
@pytest.mark.parametrize("spec", ["every 2m", "cada 30m", "every 2h", "every 1d", "0 9 * * 1", "*/5 * * * *",
                                  "0 9 19 8 *"])
def test_with_no_end_named_it_lives_on_at_any_cadence(spec, heard):
    now = time.time()
    got = later.schedule("say", spec, say="w_ping", now=now)
    row = _row(got["task"])
    assert not row["lives_until"] and got["until"] == ""
    assert "until" not in later.receipt(got["task"]), "the receipt names no end he did not give"
    res = asyncio.run(later.fire(got["task"], now=now + 3 * 365 * 86400))
    assert res.get("error") != "lived_out" and heard, "years on it still rings"


def test_a_yearly_cron_rings_next_on_its_day_and_ends_only_where_he_says():
    import datetime as dt
    now = dt.datetime(2026, 12, 10, 12, 0).timestamp()
    got = later.schedule("say", "0 9 19 8 *", say="Today is my birthday", now=now)
    assert got["next"] == int(dt.datetime(2027, 8, 19, 9, 0).timestamp()) and not _row(got["task"])["lives_until"]
    ends = later.schedule("say", "0 9 19 8 *", say="Renew the passport", until="2030-08-20 00:00", now=now)
    assert _row(ends["task"])["lives_until"] == int(dt.datetime(2030, 8, 20, 0, 0).timestamp())
    assert ends["until"] == "2030-08-20 00:00"


def test_the_queue_expiry_never_takes_a_timed_row():
    from nucleo import queue
    got = _say("every 2m", "Drink some water", until="45m")
    assert queue.expired(time.time() + 86400) == [] and _row(got["task"])["state"] == "waiting"


def test_changing_its_cadence_keeps_no_end_absent():
    got = _say("every 10m", "Stretch your back")
    later.change(got["task"], when="0 9 19 8 *")
    assert not _row(got["task"])["lives_until"]


def test_the_end_he_names_is_kept():
    got = _say("every 2m", "Drink some water", until="45m")
    assert abs(float(_row(got["task"])["lives_until"]) - time.time() - 45 * 60) < 120


def test_past_its_life_it_ends_and_takes_its_clock(heard):
    got = _say("every 2m", "Drink some water", until="2h")
    jid = _job(got["task"])
    res = asyncio.run(later.fire(got["task"], now=time.time() + 3 * 3600))
    assert res["error"] == "lived_out" and not heard
    assert _row(got["task"])["state"] == "done" and jid not in _jobs()


# ── J · restart: nothing lost, nothing twice ─────────────────────────────────────────────────────────────────────────
def test_a_fire_cut_by_a_crash_waits_again_with_its_clock(heard):
    got = _say("every 5m", "Mira el horno")
    ledger.store().task_claim(got["task"], "waiting", "running")        # a crash between the claim and the ring
    later.reconcile()
    assert _row(got["task"])["state"] == "waiting" and scheduler.is_pending(_job(got["task"])) and not heard


# ── L · race: a fire after the stop finds nothing ────────────────────────────────────────────────────────────────────
def test_a_fire_after_the_stop_claims_nothing(heard):
    got = _say("every 2m", "Drink some water")
    jid = _job(got["task"])
    _stop(f"#{got['num']}")
    assert later.claim({"key": jid}) is None
    assert asyncio.run(later.fire(got["task"]))["error"] == "taken" and not heard


# ── Q · dated: three days are three rows; a weekday cadence is one row ──────────────────────────────────────────────
def test_three_dated_runs_are_three_rows_and_every_weekday_is_one():
    days = [time.strftime("%Y-%m-%d 09:00", time.localtime(time.time() + d * 86400)) for d in (3, 5, 8)]
    rows = [_say(d, "Riega las plantas") for d in days]
    assert len({r["task"] for r in rows}) == 3 and all(r["mode"] == "scheduled" for r in rows)
    weekday = _say("0 9 * * 1-5", "Review your calendar")
    assert weekday["mode"] == "recurring" and later.facts(_row(weekday["task"]))["cadence"] == "0 9 * * 1-5"
    assert len([r for r in later.live() if r["mode"] == "recurring"]) == 1


def test_the_same_notice_asked_again_is_one_row_and_another_at_that_minute_is_another():
    """A duplicate is WHAT it says plus its instant (`scheduler.key_for`), never the minute alone: another notice at the
    same minute is his too and is never lost behind an «ok»; the same words asked again (his yes twice, an errand
    relaunched under the same parent) are one row."""
    at = time.strftime("%Y-%m-%d 09:00", time.localtime(time.time() + 4 * 86400))
    first = _say(at, "Renew the insurance")
    other = _say(at, "Llama al veterinario")
    again = later.schedule("say", at, say="  renew the   Insurance ")
    assert not other.get("existed") and other["task"] != first["task"], "another notice at that minute is kept"
    assert again["existed"] and again["task"] == first["task"]
    relaunch = [later.schedule("say", at, say="Water the plants", parent="row-errand9") for _ in range(2)]
    assert relaunch[1]["existed"] and relaunch[1]["task"] == relaunch[0]["task"]
    assert len(later.live()) == 3


# ── R · the board: at rest in Periódicas/Programadas, in En curso only while it fires ───────────────────────────────
def test_the_board_shows_it_at_rest_and_puts_it_in_live_only_while_it_fires():
    got = _say("every 2m", "Drink some water")
    live = [r for r in ledger.board("live") if r.get("id") == got["task"]]
    rec = [r for r in ledger.board("recurring") if r.get("id") == got["task"]]
    assert not live and rec and rec[0]["scheduled"] and rec[0]["num"] == got["num"]
    assert rec[0]["next_run"] and not rec[0]["lives_until"] and rec[0]["does"] == "say"
    ledger.store().task_claim(got["task"], "waiting", "running")
    live = [r for r in ledger.board("live") if r.get("id") == got["task"]]
    assert live and live[0]["scheduled"] is True and live[0]["fire"] == 1


@pytest.mark.parametrize("door", ["unschedule", "cancel"])
def test_a_rows_clock_cancelled_by_any_door_stops_its_row(door):
    """Every door that cancels a job (`unschedule` of the worker and the turn, `/api/cron/remove` and the `cron.cancel`
    door, which are `scheduler.cancel`) reaches a row's clock through its owner: the ROW stops with it — never a row
    left alive with no clock, which boot would ring again."""
    from nucleo.pulse import scheduler_refs
    got = _say("every 10m", "Mira el horno")
    job = _job(got["task"])
    assert (scheduler_refs.unschedule(job)["ok"] if door == "unschedule" else scheduler.cancel(job))
    assert _row(got["task"])["state"] == "cancelled" and scheduler.is_pending(job) is False
    later.reconcile()
    assert scheduler.is_pending(job) is False and not later.live(), "boot rings nothing again"


def test_a_firing_rows_clock_cancelled_stops_it_and_it_never_comes_back_to_rest():
    got = _say("every 10m", "Mira el horno")
    job = _job(got["task"])
    ledger.store().task_claim(got["task"], "waiting", "running")          # mid-fire
    assert scheduler.cancel(job) and _row(got["task"])["state"] == "cancelled"
    later.reconcile()
    assert not later.live() and scheduler.is_pending(job) is False


def test_disarm_with_no_clock_owner_a_cancelled_clock_leaves_its_row_alive(monkeypatch):
    monkeypatch.setattr(scheduler, "CLOCK_OWNERS", ())
    got = _say("every 10m", "Mira el horno")
    scheduler.cancel(_job(got["task"]))
    assert _row(got["task"])["state"] == "waiting", "the owner map is what makes any door reach the row"


def test_a_changed_rows_old_clock_cancelled_leaves_the_row_alive():
    """Only the clock a row NAMES is the row's: the old clock a change replaced goes alone."""
    got = _say("every 10m", "Mira el horno")
    old = _job(got["task"])
    assert later.change(got["task"], when="every 20m")["ok"]
    assert scheduler.is_pending(old) is False and _row(got["task"])["state"] == "waiting"


def test_a_reminder_never_makes_a_failed_errand_done_and_its_relaunch_makes_no_second_one(monkeypatch):
    """«Research X and remind me tomorrow», the research failed: the reminder is one more delivery, never the errand's
    verdict — the circuit still judges it unmet and relaunches it. The worker names the errand's ROW as the reminder's
    parent, so the relaunched worker asking for the same reminder finds it (one row, never two)."""
    from types import SimpleNamespace

    from nucleo import circuit
    from nucleo.acts import errand
    from nucleo.cli import worker_api_schedule
    rec = SimpleNamespace(uid="row-errand1", task_id="w_session1", status="done", handoff="", goal="w_g",
                          kind="generic", trace_id="", result_summary="", done_when={}, depth=0, relay_gen=0,
                          started=time.time() - 5)
    ask = {"when": "every 10m", "say": "Mira el horno"}
    assert asyncio.run(worker_api_schedule.run("schedule", ask, rec))["ok"]
    monkeypatch.setattr(circuit, "verdict_of", lambda r: ("unmet", "w_research_missing"))
    monkeypatch.setattr(circuit, "declined", lambda uid: {})
    launched = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda *a, **k: launched.append(a) or 1)
    assert circuit._close(rec, 3) == "started" and launched, "a reminder is no verdict: the failed research relaunches"
    rec.task_id = "w_session2"
    assert asyncio.run(worker_api_schedule.run("schedule", ask, rec))["ok"]
    mine = [r for r in later.live() if r.get("parent_id") == "row-errand1"]
    assert len(mine) == 1, "the relaunch's same reminder is the same row"


@pytest.mark.parametrize("reminded", [True, False])
def test_a_reminder_is_a_delivery_so_an_errand_that_set_one_is_never_nothing_delivered(monkeypatch, reminded):
    """Measured on a sandbox (EN): a reminder errand opened an empty results sheet, read «nothing delivered», was
    relaunched and its worker set the reminder again in other words — two rows. The reminder it set is a delivery;
    with none (the disarm) the empty sheet still relaunches, as before."""
    from types import SimpleNamespace

    from nucleo import circuit
    from nucleo.acts import errand
    from nucleo.circuit import breadth
    from nucleo.cli import worker_api_schedule
    rec = SimpleNamespace(uid=f"row-rem-{reminded}", task_id="w_s", status="done", handoff="", goal="w_g",
                          kind="generic", trace_id="", result_summary="", done_when={}, depth=0, relay_gen=0,
                          started=time.time() - 5)
    if reminded:
        assert asyncio.run(worker_api_schedule.run("schedule", {"when": "every 30m", "say": "Stretch"}, rec))["ok"]
    monkeypatch.setattr(circuit, "verdict_of", lambda r: ("met", ""))
    monkeypatch.setattr(circuit, "declined", lambda uid: {})
    monkeypatch.setattr(breadth, "another_round", lambda r: "")
    monkeypatch.setattr(breadth, "delivered_nothing", lambda r: breadth.NOTHING_DELIVERED)
    launched = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda *a, **k: launched.append(a) or 1)
    got = circuit._close(rec, 3)
    assert (got != "started" and not launched) if reminded else (got == "started" and launched), got


# ── observability: every step of a timed row leaves its event with the evidence to audit it ─────────────────────────
def test_every_step_of_a_timed_row_emits_its_evidence(heard, monkeypatch):
    seen = []
    import voice.observer as obs
    monkeypatch.setattr(obs, "emit", lambda fam, label, **kw: seen.append((fam, label, kw.get("extra") or {})))
    got = _say("every 2m", "Drink some water")
    uid = got["task"]
    asyncio.run(later.fire(uid))
    later.change(uid, when="every 5m")
    later.stop(uid)
    scheduler.once("", "every 7m", name="w_ghost", key="task:later-ghost02", origin=later.ORIGIN)
    later.reconcile()
    ev = {label: x for fam, label, x in seen if fam == "task" and x.get("cat") == "later"}
    made = ev["⏰ a task is scheduled"]
    assert {made["does"], made["mode"], made["spec"]} == {"say", "recurring", "every 2m"} and made["lives_until"] is None, made
    fired = ev["⏰ a scheduled task fired"]
    assert fired["id"] == uid and fired["rev"] == 1 and fired["instant"] and fired["outcome"] == "ok", fired
    assert {"form", "fallback", "energy"} <= set(fired), "room for F2/F3 in the fire's evidence"
    assert ev["✏️ a scheduled task changed"]["receipt"]["clock"] == "ringing"
    assert ev["⏹ a scheduled task stopped"]["receipt"]["clock"] == "none" and ev["⏹ a scheduled task stopped"]["ok"]
    assert ev["🔧 scheduled clocks reconciled"]["dropped_jobs"], "the orphan it dropped is named"


# ── ratchets ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_ratchet_no_task_clock_without_its_live_row_after_boot():
    _say("every 2m", "Drink some water")
    gone = _say("every 3h", "Water the plants")
    ledger.store().task_patch(gone["task"], state="cancelled")           # ended without its clock being taken
    scheduler.once("", "every 7m", name="w_ghost", key="task:later-ghost01", origin=later.ORIGIN)
    later.reconcile()
    live = {str(r["id"]) for r in later.live()}
    left = [j for j in scheduler.list_jobs() if j.get("origin") == later.ORIGIN and j["key"].split(":", 1)[1] not in live]
    assert left == []


def test_ratchet_no_recurring_row_gets_an_end_he_did_not_name():
    for spec, what in REPEATS:
        _say(spec, what)
    assert not any(r.get("lives_until") for r in later.live() if r["mode"] == "recurring")


def test_ratchet_a_goal_never_reaches_the_notice_door(heard, workers):
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    for _ in range(3):
        asyncio.run(later.fire(got["task"]))
    assert heard == [], "an order to the agent is never said to him as a sentence"


def test_disarm_without_the_claim_a_fire_rings_twice(heard, monkeypatch):
    got = _say("every 2m", "Drink some water")
    monkeypatch.setattr(ledger.store(), "task_claim", lambda *a, **k: True)
    asyncio.run(later.fire(got["task"]))
    asyncio.run(later.fire(got["task"], now=time.time() + 61))
    assert len(heard) == 2, "the test cannot see the claim it relies on"


# ── A · a goal's fire is a worker's (F2) ────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def workers(monkeypatch):
    """The worker door (`errand.escalate_to_slowbrain`) as a recorder: (request, context) per start, its task ids
    1, 2, … — `workers.refuse = True` makes it start nothing (a stopped agent, a refused spawn)."""
    from nucleo.acts import errand

    class _W(list):
        refuse = False
    got = _W()

    def _start(request, *, context=None, task_id=0):
        if got.refuse:
            return 0
        got.append((request, dict(context or {})))
        return 9000 + len(got)
    monkeypatch.setattr(errand, "escalate_to_slowbrain", _start)
    return got


def _worker_row(tid: int, state: str, parent_id: str = "", **more) -> None:
    ledger.store().task_put({"id": ledger.task_uid(tid), "title": "w_run", "goal": "w_run", "kind": "generic",
                             "mode": "now", "state": state, "visible": False, "origin": "cron", "parent_id": parent_id})
    if more:
        ledger.store().task_patch(ledger.task_uid(tid), **more)


def _ends(tid: int, row: str, state: str, outcome: str, verdict: str = "") -> None:
    """The run's worker ends: its row as the circuit leaves it, then `task.ended` (the bus seam) for it."""
    _worker_row(tid, state, parent_id=row, outcome=outcome, **({"verdict": verdict} if verdict else {}))
    later.on_ended({"task_id": ledger.task_uid(tid), "state": state})


@pytest.mark.parametrize("goal", ["w_tell him the gold price", "w_dile el precio del bitcoin"])
def test_a_goal_row_runs_now_and_each_fire_starts_a_worker_from_the_row(heard, workers, goal):
    """A `goal` row's first run is at its creation and every fire after is a worker re-briefed from the row: its goal,
    the run, the last result; the `scheduled_run` playbook; the row as its parent. Its goal is never said to him."""
    from nucleo.workers.prompts import playbook
    got = later.schedule("goal", "every 2m", goal=goal)
    assert len(workers) == 1, "its first run is now"
    _worker_row(9001, "done")
    asyncio.run(later.fire(got["task"]))
    assert len(workers) == 2 and heard == []
    for req, ctx in workers:
        assert req.startswith(goal) and ctx["playbook"] == playbook.SCHEDULED_RUN
        assert ctx["parent_task_uid"] == got["task"]
    assert "SCHEDULED RUN 2" in workers[1][0], "the brief names which run this is"
    assert _row(got["task"])["state"] == "waiting", "a repetition waits for its next time"


def test_a_fire_while_its_last_worker_runs_is_skipped_and_counted(heard, workers):
    got = later.schedule("goal", "every 2m", goal="w_check the oven sensor")
    _worker_row(9001, "running")
    asyncio.run(later.fire(got["task"]))
    runs = ledger.store().artifact_get(got["task"], later.SLOT)["runs"]
    assert len(workers) == 1 and runs["skipped"] == 1 and runs["last_why"] == "skipped_running"
    _worker_row(9001, "done")
    asyncio.run(later.fire(got["task"], now=time.time() + 120))
    assert len(workers) == 2, "its worker ended: the next fire runs"


def test_disarm_with_no_single_flight_a_fire_while_its_worker_runs_starts_a_second(heard, workers, monkeypatch):
    got = later.schedule("goal", "every 2m", goal="w_check the oven sensor")
    _worker_row(9001, "running")
    monkeypatch.setattr(ledger.store(), "DONE_STATES", ("running", *ledger.store().DONE_STATES))
    asyncio.run(later.fire(got["task"]))
    assert len(workers) == 2, "the test cannot see the single flight it relies on"


def test_a_goal_run_whose_worker_cannot_start_is_said_with_the_reason_never_silence(heard, workers):
    """Closed from F1: a `goal` fire with no worker failed silently. Now he hears what and why, once per run."""
    from i18n import langs
    workers.refuse = True
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    asyncio.run(later.fire(got["task"]))
    why = langs.current_language().later_why_not_started
    assert len(heard) == 2 and all(why in h[1] for h in heard), heard
    assert _row(got["task"])["state"] == "waiting"


def test_a_one_off_goal_runs_at_its_time_not_at_its_creation(heard, workers):
    at = time.strftime("%Y-%m-%d 09:00", time.localtime(time.time() + 2 * 86400))
    got = later.schedule("goal", at, goal="w_mira si ha bajado el vuelo")
    assert workers == []
    asyncio.run(later.fire(got["task"]))
    assert len(workers) == 1 and _row(got["task"])["state"] == "running", "it closes when its work ends, not at spawn"
    _ends(9001, got["task"], "done", "w_the flight is 40 cheaper")
    assert _row(got["task"])["state"] == "done" and _row(got["task"])["outcome"] == "w_the flight is 40 cheaper"


def test_the_worker_schedules_a_goal_row_when_each_time_needs_fresh_work(workers):
    from types import SimpleNamespace

    from nucleo.cli import worker_api_schedule
    rec = SimpleNamespace(uid="row-errand-g", task_id="w_s")
    out = asyncio.run(worker_api_schedule.run("schedule", {"when": "every 5m", "goal": "w_the gold price"}, rec))
    assert out["ok"], out
    row = next(r for r in later.live() if r.get("parent_id") == "row-errand-g")
    assert ledger.store().artifact_get(row["id"], later.SLOT)["does"] == "goal" and len(workers) == 1


def test_a_goal_fire_names_its_form_and_its_worker_in_its_evidence(heard, workers, monkeypatch):
    seen = []
    import voice.observer as obs
    monkeypatch.setattr(obs, "emit", lambda fam, label, **kw: seen.append((label, kw.get("extra") or {})))
    got = later.schedule("goal", "every 2m", goal="w_the gold price")
    fired = [x for label, x in seen if label == "⏰ a scheduled task fired"]
    assert fired and fired[0]["form"] == "worker" and fired[0]["worker"] == ledger.task_uid(9001)
    assert fired[0]["first"] is True and "energy" in fired[0] and fired[0]["id"] == got["task"]


def test_the_scheduled_run_playbook_is_named_by_the_engine_and_its_method_is_in_both_languages():
    from i18n import langs
    from nucleo.workers.prompts import playbook
    assert playbook.which(declared=playbook.SCHEDULED_RUN) == playbook.SCHEDULED_RUN
    assert playbook.SCHEDULED_RUN not in playbook.NAMES, "a worker never picks it"
    for code in ("es", "en"):
        wb = langs.words("worker_brief", code) or {}
        assert wb.get("playbook_scheduled_run") and (wb.get("done_when") or {}).get("scheduled_run"), code


# ── ratchet: a clock's text is never an order said to him ──────────────────────────────────────────────────────────
def test_ratchet_no_clock_text_reaching_the_notice_door_starts_with_a_prompt_head(heard, workers):
    """What reaches `notices.notify` from a timed row is a sentence for him, never the agenda's «notify the operator…»
    instruction head (`agenda.notice_prompt`) in any language. Stays at 0."""
    rows = [_say("every 2m", "Drink some water"), later.schedule("goal", "every 2m", goal="w_the gold price")]
    workers.refuse = True
    for r in rows:
        asyncio.run(later.fire(r["task"]))
    assert heard and _ordered(heard) == []


def test_disarm_a_clock_text_wrapped_as_an_order_is_seen_by_the_ratchet(heard):
    from i18n import langs             # the agenda's old wrapper (its `prompt_for` is gone since F4), built by hand
    got = _say("every 2m", langs.words("agenda.notice_prompt").format(what="w_drink some water"))
    asyncio.run(later.fire(got["task"]))
    assert _ordered(heard), "the ratchet cannot see the head it guards against"


def _ordered(heard) -> list:
    """The notices whose text starts with the agenda's instruction head (`agenda.notice_prompt`), any language."""
    from i18n import langs
    heads = {str(langs.words("agenda.notice_prompt", c) or "").split("{what}")[0].split(",")[0].strip().casefold()
             for c in langs.LANGUAGES} - {""}
    assert heads
    return [h for h in heard if any(h[1].casefold().startswith(x) for x in heads)]


# ── O, P · F3: the form its first run chose — a recipe over declared reads, its fallback, keep-warm ───────────────
def _carrying(effect: str = "", only_reads: bool = False) -> tuple[str, str]:
    """A real declared action: one whose effects carry `effect`, or (only_reads) one that only reads."""
    from widgets import effects, runtime
    for w in runtime.catalog():
        for act in ((runtime.get(w["id"]) or {}).get("actions") or {}):
            fx = effects.of(w["id"], act)
            if (fx and fx <= {effects.DATA_READ, effects.OUTPUT_ANSWER}) if only_reads else effect in fx:
                return w["id"], act
    pytest.skip(f"no widget declares an action carrying {effect or 'only reads'}")


_RW, _RA = _carrying(only_reads=True)
PRICE = [{"widget": _RW, "action": _RA, "payload": {"symbol": "BTC-USD"}}]   # a declared read; the source is stubbed


@pytest.fixture
def reads(monkeypatch):
    """The worker's act door as a stub source: each `widget_data` call answers `reads.answer` (a price by default)."""
    from nucleo.cli import worker_api

    class _R(list):
        answer = {"ok": True, "result": {"price": 97012.5, "currency": "USD", "change_pct": -1.2}}

    got = _R()

    async def _exec(action, payload, rec):
        got.append((action, payload))
        return got.answer
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    return got


def _recipe(uid: str, template: str = "BTC: {price} {currency}", steps=None) -> dict:
    return asyncio.run(_lg().choose_form(uid, {"form": "recipe", "why": "w_a declared read answers it",
                                               "steps": steps or PRICE, "template": template}))


@pytest.mark.parametrize("goal,template", [("w_tell him the bitcoin price", "BTC: {price} {currency}"),
                                           ("w_dile el precio del oro", "Oro: {price} {currency} ({change_pct}%)")])
def test_five_fires_of_a_price_cost_one_worker_and_speak_a_number(heard, workers, reads, goal, template):
    got = later.schedule("goal", "every 2m", goal=goal)
    assert _recipe(got["task"], template)["ok"]
    for k in range(5):
        asyncio.run(later.fire(got["task"], now=time.time() + 120 * k))
    assert len(workers) == 1, "its first run chose the recipe: no worker after it"
    assert len(heard) == 5 and all(any(c.isdigit() for c in h[1]) for h in heard), heard


def test_a_broken_source_falls_back_to_a_worker_in_the_same_fire_with_the_failure_in_its_brief(heard, workers, reads):
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    _worker_row(9001, "done")
    assert _recipe(got["task"])["ok"]
    reads.answer = {"ok": False, "error": "w_the price source did not answer"}
    asyncio.run(later.fire(got["task"]))
    assert len(workers) == 2 and "w_the price source did not answer" in workers[1][0], workers
    assert heard == [], "no invented value: the worker answers him"


# ── F2 review: the run's outcome is its worker's, written when it ends ─────────────────────────────────────────────
@pytest.mark.parametrize("state,verdict,ok", [("done", "met", True), ("failed", "", False), ("done", "unmet", False)])
def test_a_runs_outcome_is_its_workers_ending_and_the_next_brief_carries_it(heard, workers, state, verdict, ok):
    got = later.schedule("goal", "every 2m", goal="w_tell him the gold price")
    runs = ledger.store().artifact_get(got["task"], later.SLOT)["runs"]
    assert "last_ok" not in runs and "last_result" not in runs, "a started run has no result yet"
    _ends(9001, got["task"], state, "w_gold is 2650 an ounce", verdict)
    runs = ledger.store().artifact_get(got["task"], later.SLOT)["runs"]
    assert runs["last_ok"] is ok and runs["last_result"] == "w_gold is 2650 an ounce"
    asyncio.run(later.fire(got["task"]))
    assert "last: w_gold is 2650 an ounce" in workers[1][0], workers[1][0]


def test_a_one_off_goal_whose_worker_fails_closes_failed(heard, workers):
    at = time.strftime("%Y-%m-%d 09:00", time.localtime(time.time() + 2 * 86400))
    got = later.schedule("goal", at, goal="w_check the flight")
    asyncio.run(later.fire(got["task"]))
    _ends(9001, got["task"], "failed", "w_the airline site did not answer")
    assert _row(got["task"])["state"] == "failed"


def test_a_skip_keeps_the_last_result(heard, workers):
    got = later.schedule("goal", "every 2m", goal="w_tell him the gold price")
    _ends(9001, got["task"], "done", "w_gold is 2650 an ounce", "met")
    asyncio.run(later.fire(got["task"]))
    _worker_row(9002, "running", parent_id=got["task"])
    asyncio.run(later.fire(got["task"], now=time.time() + 120))
    runs = ledger.store().artifact_get(got["task"], later.SLOT)["runs"]
    assert runs["skipped"] == 1 and runs["last_result"] == "w_gold is 2650 an ounce" and runs["last_ok"] is True


def test_an_ending_that_is_not_the_rows_current_run_writes_nothing(heard, workers):
    got = later.schedule("goal", "every 2m", goal="w_tell him the gold price")
    _ends(9050, got["task"], "done", "w_an old run")
    assert "last_result" not in ledger.store().artifact_get(got["task"], later.SLOT)["runs"]


def test_a_broken_source_with_no_worker_is_said_with_its_reason_never_silence(heard, workers, reads):
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    _worker_row(9001, "done")
    assert _recipe(got["task"])["ok"]
    reads.answer, workers.refuse = {"ok": False, "error": "w_the price source did not answer"}, True
    asyncio.run(later.fire(got["task"]))
    assert len(heard) == 1 and "w_the price source did not answer" in heard[0][1], heard


def test_two_recipe_failures_in_a_row_turn_the_row_to_worker(heard, workers, reads):
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    assert _recipe(got["task"])["ok"]
    reads.answer = {"ok": True, "result": {"currency": "USD"}}            # a slot with no value: never a guess
    for k in range(2):
        _worker_row(9000 + len(workers), "done")
        asyncio.run(later.fire(got["task"], now=time.time() + 120 * k))
    form = ledger.store().artifact_get(got["task"], later.SLOT)["form"]
    assert form["kind"] == "worker" and form["fails"] == 2 and heard == []
    _worker_row(9000 + len(workers), "done")
    asyncio.run(later.fire(got["task"], now=time.time() + 240))
    assert len(reads) == 3, "a worker row runs no recipe"


def _leaving() -> tuple[str, str]:
    from widgets import effects
    return _carrying(effects.EXTERNAL_SEND)


@pytest.mark.parametrize("bad", ["undeclared", "leaves", "writes", "mounts", "starts", "code", "nested", "slot"])
def test_a_recipe_is_data_over_declared_reads_and_fills_its_sentence_or_is_refused(workers, reads, bad):
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    steps, template = [dict(PRICE[0])], "BTC: {price}"
    if bad == "undeclared":
        steps[0]["action"] = "w_buy"
    elif bad == "leaves":
        steps[0]["widget"], steps[0]["action"] = _leaving()
    elif bad in ("writes", "mounts", "starts"):     # a recipe READS: a write, a screen, a sound would repeat each fire
        from widgets import effects
        steps[0]["widget"], steps[0]["action"] = _carrying({"writes": effects.DATA_WRITE, "mounts": effects.PRESENT_MOUNT,
                                                            "starts": effects.OUTPUT_START}[bad])
    elif bad == "code":
        steps[0]["python"] = "import os"
    elif bad == "nested":
        steps[0]["payload"] = {"symbol": {"eval": "x"}}
    else:
        template = "BTC: {w_volume}"
    out = _recipe(got["task"], template, steps)
    assert not out["ok"] and "form" not in ledger.store().artifact_get(got["task"], later.SLOT), out


def test_the_worker_records_its_rows_form_through_its_act(workers, reads):
    from types import SimpleNamespace

    from nucleo.cli import worker_api_schedule
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    _worker_row(9001, "running", parent_id=got["task"])
    rec = SimpleNamespace(uid=ledger.task_uid(9001), task_id="w_s")
    out = asyncio.run(worker_api_schedule.run("schedule_form", {"form": "worker", "why": "w_needs judgement"}, rec))
    assert out["ok"] and ledger.store().artifact_get(got["task"], later.SLOT)["form"]["kind"] == "worker"
    assert "no form yet" in workers[0][0], "its first run is asked to choose"


@pytest.mark.parametrize("spec,warm", [("every 2m", True), ("every 1h", False)])
def test_a_short_cadence_reuses_the_last_runs_session_and_a_long_one_starts_fresh(heard, workers, spec, warm):
    got = later.schedule("goal", spec, goal="w_check the oven sensor")
    _worker_row(9001, "done", session_id="w_sid_1", cwd="/w/cwd")
    asyncio.run(later.fire(got["task"]))
    resume = workers[1][1].get("resume") or {}
    assert (resume.get("native_sid") == "w_sid_1") is warm and ("resume" not in workers[0][1])


def test_keep_warm_with_no_session_left_is_a_fresh_worker(heard, workers):
    got = later.schedule("goal", "every 2m", goal="w_check the oven sensor")
    _worker_row(9001, "done")
    asyncio.run(later.fire(got["task"]))
    assert "resume" not in workers[1][1]


def test_ratchet_every_recipe_step_names_a_declared_read_and_no_row_holds_code(workers, reads):
    from nucleo.circuit import later_goal
    for spec, goal in (("every 2m", "w_tell him the bitcoin price"), ("every 5m", "w_dile el precio del oro")):
        got = later.schedule("goal", spec, goal=goal)
        _recipe(got["task"])
        _recipe(got["task"], steps=[{**PRICE[0], "code": "w_x"}])
    for r in later.live():
        form = (ledger.store().artifact_get(r["id"], later.SLOT) or {}).get("form") or {}
        if form.get("kind") == later_goal.RECIPE:
            assert later_goal._steps_refused(form.get("steps")) == "", form



def _lg():
    from nucleo.circuit import later_goal
    return later_goal


def test_disarm_the_recipe_door_unchecked_lets_code_in_and_the_ratchet_sees_it(monkeypatch, workers, reads):
    lg = _lg()
    real = lg._steps_refused
    monkeypatch.setattr(lg, "_steps_refused", lambda steps: "")
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    assert _recipe(got["task"], steps=[{**PRICE[0], "code": "w_x"}])["ok"]
    form = ledger.store().artifact_get(got["task"], later.SLOT)["form"]
    assert real(form["steps"]) != "", "the ratchet reads what the unchecked door let in"


# ── F3 review: a recipe step crosses the worker act's whole door, and one slot has one source ─────────────────────
@pytest.mark.parametrize("pol", ["confirm", "deny"])
def test_a_recipe_step_the_policy_would_not_allow_is_refused_and_asks_nothing(monkeypatch, heard, workers, reads, pol):
    from nucleo.cli import worker_api
    monkeypatch.setattr(worker_api, "classify_act", lambda a, p, r: getattr(worker_api, pol.upper()))
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    out = _recipe(got["task"])
    assert not out["ok"] and "never asks" in out["error"] and reads == [] and heard == [], out


def test_a_recipe_fire_crosses_the_whole_act_door_each_time(monkeypatch, heard, workers, reads):
    from nucleo.cli import worker_api
    crossed, real = [], worker_api._one_act

    async def _door(rec, action, payload):
        crossed.append((action, payload["action"]))
        return await real(rec, action, payload)
    monkeypatch.setattr(worker_api, "_one_act", _door)
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    assert _recipe(got["task"])["ok"]
    asyncio.run(later.fire(got["task"]))
    assert crossed == [("widget_data", _RA)] * 2 and len(reads) == 2 and len(heard) == 1


def test_a_policy_that_changes_after_the_recipe_falls_back_on_the_next_fire(monkeypatch, heard, workers, reads):
    from nucleo.cli import worker_api
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    _worker_row(9001, "done")
    assert _recipe(got["task"])["ok"]
    monkeypatch.setattr(worker_api, "classify_act", lambda a, p, r: worker_api.DENY)
    asyncio.run(later.fire(got["task"]))
    assert len(reads) == 1 and len(workers) == 2 and "never asks" in workers[1][0] and heard == []


def test_a_slot_two_steps_fill_is_refused(workers, reads):
    got = later.schedule("goal", "every 2m", goal="w_tell him the bitcoin price")
    out = _recipe(got["task"], "BTC: {price}", [PRICE[0], {**PRICE[0], "payload": {"symbol": "w_ETH-USD"}}])
    assert not out["ok"] and "two steps" in out["error"], out



@pytest.mark.parametrize("event", ["end", "lost", "other", "same"])
def test_a_retry_needs_the_requested_lifetime_and_a_live_clock(event):
    end = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 86400))
    uid = _say("every 1h", "Water the plants", until=end)["task"]
    jid = int(_job(uid))
    detail = scheduler._journal.get(jid)["detail"]
    if event == "lost":
        scheduler._journal.update(jid, status="done", detail=detail)
    if event == "other":
        scheduler._journal.update(jid, status="pending", detail={**detail, "schedule": scheduler.parse_schedule("every 3h")})
    got = later.schedule("say", "every 1h", say="Water the plants", until="" if event == "end" else end)
    assert len(later.live()) == 1
    if event == "same":
        assert got["ok"] and got["existed"] and got["until"] == end and got["mode"] == "recurring"
    else:
        assert not got["ok"] and got["error"]


@pytest.mark.parametrize("event", ["new_end", "new_clock"])
def test_a_timed_receipt_requires_the_written_properties(monkeypatch, event):
    from nucleo.circuit import waits
    parked = waits.parked

    def write(task, schedule, *args, **kw):
        if event.endswith("end") and "lives_until" in kw:
            kw["lives_until"] = None
        if event.endswith("clock") and "job" in schedule:
            return False
        return parked(task, schedule, *args, **kw)
    monkeypatch.setattr(waits, "parked", write)
    got = later.schedule("say", "every 20m", say="Check the oven", until="2h")
    assert not got["ok"] and got["error"]
    assert not later.live() and not _jobs()


def test_a_clock_whose_display_survives_a_time_change_is_not_a_receipt():
    first = _say("3h", "Check the oven")
    uid = first["task"]
    jid = int(_job(uid))
    detail = scheduler._journal.get(jid)["detail"]
    detail["schedule"]["next_run"] += 7200
    scheduler._journal.update(jid, status="pending", detail=detail)
    got = later.schedule("say", ledger.store().artifact_get(uid, later.SLOT)["when"], say="Check the oven")
    assert not got["ok"] and len(later.live()) == 1


def test_withdrawing_one_failed_clock_does_not_cancel_a_numeric_title():
    first = scheduler.once("w_first", "2h", key="w_key")
    other = scheduler.create("w_other", "4h", name=str(first["id"]))
    assert scheduler.cancel(str(first["id"]), key="w_key")
    assert scheduler.is_pending(other["id"])


def test_a_retry_never_silently_keeps_another_late_policy():
    first = _say("3h", "Check the oven", if_late="run")
    spec = ledger.store().artifact_get(first["task"], later.SLOT)["when"]
    got = later.schedule("say", spec, say="Check the oven", if_late="drop")
    assert not got["ok"] and len(later.live()) == 1


def test_a_stale_row_cannot_cancel_another_tasks_clock():
    from nucleo.circuit import waits
    first = _say("every 1h", "Check the oven")["task"]
    other = _say("every 2h", "Water the plants")["task"]
    job = _job(other)
    waits.parked(first, {**_row(first)["schedule"], "job": int(job)})
    later.stop(first)
    assert scheduler.is_pending(job) and _row(other)["state"] == "waiting"


def test_a_migrated_relative_clock_matches_its_absolute_minute():
    from nucleo.circuit import later_migrate
    job = scheduler.create("Water the plants", "3h")
    uid = later_migrate.adopt(scheduler._journal.get(job["id"]), time.time())
    spec = ledger.store().artifact_get(uid, later.SLOT)["when"]
    got = later.schedule("say", spec, say="Water the plants")
    assert got["ok"] and got["existed"] and got["task"] == uid
    assert got["next"] == job["schedule"]["next_run"] and len(later.live()) == 1


def test_a_changed_instant_is_the_only_one_that_can_answer_a_retry():
    first = _say("2h", "Water the plants")
    uid = first["task"]
    assert later.change(uid, when="5h")["ok"]
    art = ledger.store().artifact_get(uid, later.SLOT)
    assert art["at"] == _row(uid)["due_at"] == _row(uid)["schedule"]["next_run"]
    assert _say(art["when"], "Water the plants")["task"] == uid
    assert _say("2h", "Water the plants")["task"] != uid


@pytest.mark.parametrize("event", ["lost", "payload", "stopped", "wrong_clock"])
def test_a_timed_edit_never_replaces_a_concurrent_write(monkeypatch, event):
    from nucleo.circuit import waits, later_rows
    uid = _say("every 10m", "Water the plants")["task"]
    old, parked = _row(uid), waits.parked
    before = ledger.store().artifact_get(uid, later.SLOT)
    winner = {**before, "say": "Another reminder"} if event == "payload" else before
    if event == "wrong_clock":
        clock = later_rows.clock
        monkeypatch.setattr(later_rows, "clock", lambda uid, spec, title: clock(uid, "every 45m", title))

    def write(task, schedule, *args, **kw):
        if event == "lost":
            return False
        if event == "payload":
            ledger.store().artifact_put(uid, later.SLOT, winner)
        if event == "stopped":
            later.stop(uid)
        return parked(task, schedule, *args, **kw)
    monkeypatch.setattr(waits, "parked", write)
    got = later.change(uid, when="every 20m", until="2h", title="Check the oven")
    assert not got["ok"] and got["error"]
    assert _row(uid)["schedule"] == old["schedule"]
    assert ledger.store().artifact_get(uid, later.SLOT) == winner
    assert _jobs() == (set() if event == "stopped" else {str(old["schedule"]["job"])})


def test_an_edit_without_a_new_time_preserves_the_clock():
    uid = _say("every 10m", "Water the plants")["task"]
    at = _row(uid)["due_at"]
    assert later.change(uid, title="Check the oven", now=at - 300)["ok"]
    assert _row(uid)["due_at"] == at
    assert ledger.store().artifact_get(uid, later.SLOT)["say"] == "Check the oven"


def test_an_end_cannot_be_applied_to_a_one_off():
    uid = _say("3h", "Water the plants")["task"]
    assert not later.change(uid, until="2h")["ok"]


def test_a_title_edit_cannot_undo_a_new_end_between_reads(monkeypatch):
    uid = _say("every 1h", "Check the oven")["task"]
    store = ledger.store()
    read = store.artifact_get

    def during(task, slot):
        monkeypatch.setattr(store, "artifact_get", read)
        assert later.change(uid, until="6h")["ok"]
        return read(task, slot)
    monkeypatch.setattr(store, "artifact_get", during)
    got = later.change(uid, title="Check the timer")
    assert not got["ok"] and _row(uid)["lives_until"]
    assert _row(uid)["title"] == "Check the oven"


@pytest.mark.parametrize("move", [False, True])
def test_an_edit_checks_the_clock_even_outside_the_journal_page(monkeypatch, move):
    uid = _say("every 1h", "Check the oven")["task"]
    old = _job(uid)
    monkeypatch.setattr(scheduler._journal, "list_entries", lambda **kw: [])
    got = later.change(uid, when="every 2h" if move else "", title="Water the plants")
    assert got["ok"] and got["clock"] == "ringing"
    assert scheduler.is_pending(old) is (not move)
    assert got["next"] != "none" and later.facts(_row(uid))["next_run"] == _row(uid)["due_at"]


def test_an_edit_does_not_confirm_two_ringing_clocks(monkeypatch):
    uid = _say("every 1h", "Check the oven")["task"]
    monkeypatch.setattr(scheduler, "cancel", lambda *a, **kw: False)
    got = later.change(uid, when="every 2h")
    assert not got["ok"] and got["error"]


def test_a_retry_must_finish_retiring_the_previous_clock(monkeypatch):
    uid = _say("every 1h", "Check the oven")["task"]
    old, cancel = _job(uid), scheduler.cancel
    monkeypatch.setattr(scheduler, "cancel", lambda *a, **kw: False)
    assert not later.change(uid, when="every 2h")["ok"]
    assert not later.change(uid, when="every 2h")["ok"]
    assert not later.schedule("say", "every 2h", say="Check the oven")["ok"]
    monkeypatch.setattr(scheduler, "cancel", cancel)
    assert later.change(uid, when="every 2h")["ok"]
    assert not scheduler.is_pending(old) and _jobs() == {_job(uid)}


@pytest.mark.parametrize("recover", [True, False])
def test_stop_includes_a_clock_still_awaiting_retirement(monkeypatch, recover):
    uid = _say("every 1h", "Check the oven")["task"]
    old, cancel = _job(uid), scheduler.cancel
    monkeypatch.setattr(scheduler, "cancel", lambda ref, **kw: False if ref == old else cancel(ref, **kw))
    assert not later.change(uid, when="every 2h")["ok"]
    if recover:
        monkeypatch.setattr(scheduler, "cancel", cancel)
    assert later.stop(uid)["ok"] is recover
    assert _jobs() == (set() if recover else {old})


@pytest.mark.parametrize("event", ["replaced", "boot", "waiting_elsewhere", "at_claim", "current", "loop_replaced", "loop_current"])
def test_the_clock_is_still_the_owner_when_the_deferred_fire_takes_the_row(monkeypatch, heard, event):
    from nucleo import dispatch
    monkeypatch.setattr(dispatch, "_LOOP", None)
    uid = _say("every 1h", "Check the oven")["task"]
    ev = {"key": _job(uid)}
    row = later.claim(ev)
    store = ledger.store()
    claim = store.task_claim

    def change_first(*args, **kwargs):
        monkeypatch.setattr(store, "task_claim", claim)
        assert later.change(uid, when="every 3h")["ok"]
        return claim(*args, **kwargs)

    async def deliver():
        if event.startswith("loop_"):
            monkeypatch.setattr(dispatch, "_LOOP", asyncio.get_running_loop())
        later.on_claimed(row, {} if event == "boot" else ev, time.time())
        if event in ("replaced", "boot", "loop_replaced"):
            assert later.change(uid, when="every 2h")["ok"]
        elif event == "waiting_elsewhere":
            store.task_patch(uid, waiting_for="user_answer")
        elif event == "at_claim":
            monkeypatch.setattr(store, "task_claim", change_first)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
    asyncio.run(deliver())
    count = int(event in ("current", "loop_current"))
    assert len(heard) == later.facts(_row(uid))["fire_count"] == count
    assert _row(uid)["state"] == "waiting"
    if event != "waiting_elsewhere":
        assert later.claim({"key": _job(uid)})["id"] == uid


def test_an_edit_during_delivery_cannot_be_undone_by_the_firing_task(monkeypatch):
    from nucleo.pulse import notices
    uid = _say("every 1h", "Water the plants")["task"]
    old = _job(uid)
    attempts = []

    async def notify(*a, **kw):
        attempts.append(later.change(uid, when="every 3h"))
        return {"id": 1, "state": "said", "channel": "voice"}
    monkeypatch.setattr(notices, "notify", notify)
    asyncio.run(later.fire(uid))
    assert attempts[0].get("error") == "in_course" and _job(uid) == old
    assert later.change(uid, when="every 3h")["ok"]
    assert _job(uid) != old and later.facts(_row(uid))["fire_count"] == 1


@pytest.mark.parametrize("event", ["before", "save", "receipt"])
def test_an_edit_needs_the_clock_wait_from_read_to_receipt(monkeypatch, event):
    from nucleo.circuit import waits
    uid = _say("every 1h", "Water the plants")["task"]
    old, parked = _job(uid), waits.parked

    def change_wait():
        ledger.store().task_patch(uid, waiting_for="user_answer")

    def write(*args, **kw):
        if event == "save":
            change_wait()
        result = parked(*args, **kw)
        if event == "receipt":
            change_wait()
        return result
    monkeypatch.setattr(waits, "parked", write)
    if event == "before":
        change_wait()
    got = later.change(uid, when="every 3h")
    assert not got["ok"] and got["error"]
    assert _row(uid)["waiting_for"] == "user_answer"
    if event != "receipt":
        assert _jobs() == {old} and _job(uid) == old
