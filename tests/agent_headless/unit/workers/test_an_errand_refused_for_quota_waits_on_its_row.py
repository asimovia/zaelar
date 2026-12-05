"""An errand the worker chain cannot run waits for the quota ON ITS ROW, and the pulse resumes that row by id.

It used to become a scheduled job carrying the request's text: when the quota came back the text was commissioned
again and was born as a NEW row, while the row he had asked for ended `failed`. Waiting for the quota is a state of
the row (`waiting · quota`, its hour the reset's), the same wait a died worker leaves.
"""
import time

import pytest

from memory import db as memdb
from memory import tasks_store as ts
from nucleo.circuit import ledger
from nucleo.workers import providers, quota_wait, relay
from nucleo.workers.session import SessionRecord

GOAL = "find me a used surfboard near Santander"
UID = "ab12cd-7"


@pytest.fixture
def row(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    now = int(time.time())
    ts.task_put({"id": UID, "goal": GOAL, "kind": "web", "state": "running", "sheet": "s7", "created_at": now,
                 "started_at": now, "session_id": "sid-of-the-tier-that-ran-out"})
    yield UID
    memdb.reset_db()


@pytest.fixture
def asleep(monkeypatch):
    until = time.time() + 3600
    monkeypatch.setattr(providers, "exhausted_until", lambda: until)
    return until


@pytest.fixture
def sent(monkeypatch):
    out = []
    from nucleo.acts import errand
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: out.append((req, context)) or 9)
    return out


def test_a_refused_errand_waits_on_its_row_and_its_ending_promises_it(row, asleep):
    from nucleo.pulse import scheduler
    said = quota_wait.parked_summary(GOAL, {"task_uid": row}, "no relay")
    got = ts.task_get(row)
    assert (got["state"], got["waiting_for"]) == ("waiting", ledger.QUOTA)
    assert got["deadline"] == int(asleep + quota_wait.FIRE_MARGIN_S)
    assert quota_wait.hour(asleep) in said and said != "no relay"
    assert quota_wait.is_parked(row) and not scheduler.pending_carrying("resume_errand"), "a job beside the row"
    assert quota_wait.parked_summary(GOAL, {}, "no relay") == "no relay", "with no row to wait on, the truth"


def test_a_worker_killed_with_no_tier_left_leaves_its_row_waiting_not_failed(row, asleep):
    from nucleo import circuit
    from nucleo.workers import task_record
    rec = SessionRecord(task_id="7", goal=GOAL, kind="web", uid=row, status="error", ok=False)
    rec.provider_down = {"next": ""}
    relay.relay_out_of_fuel(rec, 3)
    assert rec.parked and rec.waiting_on == ledger.QUOTA and rec.result_summary.strip()
    assert circuit.close(rec, 3) == "skipped", "the circuit judged the ending of a session whose task goes on"
    assert not task_record.owes_death_notice(rec)
    ledger.closed(rec)
    assert ts.task_get(row)["state"] == "waiting", "the row he asked for was closed"


def test_at_its_hour_the_pulse_resumes_the_same_row_on_a_new_session(row, asleep, sent, monkeypatch):
    quota_wait.park(GOAL, {"task_uid": row})
    assert ledger.worker_resumes_due(time.time()) == [], "resumed before the reset"
    due = ledger.worker_resumes_due(asleep + quota_wait.FIRE_MARGIN_S + 1)
    assert [r["id"] for r in due] == [row] and ts.task_get(row)["state"] == "running"
    monkeypatch.setattr(providers, "exhausted_until", lambda: 0.0)
    assert quota_wait.resume(due[0]) == 9
    (req, ctx), = sent
    assert req == GOAL and ctx["task_uid"] == row and ctx["src"] == "quota_resume" and ctx["sheet"] == "s7"
    assert ctx["resume"] == {"brief_task": row, "cwd": ""}, "it resumed the session of the provider that ran out"


def test_still_asleep_at_its_hour_the_row_waits_again(row, asleep, sent, monkeypatch):
    quota_wait.park(GOAL, {"task_uid": row})
    due = ledger.worker_resumes_due(asleep + quota_wait.FIRE_MARGIN_S + 1)
    later = asleep + 7200
    monkeypatch.setattr(providers, "exhausted_until", lambda: later)
    assert quota_wait.resume(due[0]) == 0 and not sent
    got = ts.task_get(row)
    assert (got["state"], got["waiting_for"], got["deadline"]) == ("waiting", ledger.QUOTA,
                                                                    int(later + quota_wait.FIRE_MARGIN_S))


def test_a_stop_of_everything_closes_a_row_that_waits_for_the_quota(row, asleep):
    from nucleo.dispatch import soon
    quota_wait.park(GOAL, {"task_uid": row})
    assert row in soon._rows_only_waiting("todo")
    assert soon._rows_only_waiting("the surfboard") == []
