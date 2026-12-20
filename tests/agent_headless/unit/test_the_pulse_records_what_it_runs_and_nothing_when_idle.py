"""The pulse records each thing a beat RUNS, once, and nothing for a beat that runs nothing (operator rule
2026-12-11: maximum observability of the pulse, no event for an empty tick; T-pulse-one-waker).

`nucleo/pulse/ran.run` is the one dispatch point: a due row, owed notices pushed again, a spark, the memory's sleep,
the last told question reminded, «still on it» and the return digest each go through it and leave ONE `pulse · ran`
row naming what ran, for whom, why (due, late, presence, cadence), its outcome and its ms. A quiet beat calls nothing
there and the quiet ticks are no longer summed into a `beat` row.
Disarm: drop the `record` call from `ran.run` → the N-fired case goes red; record a run whose result is empty → the
idle case goes red.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from nucleo.pulse import loop as nloop
from nucleo.pulse import ran, signals

FIELDS = {"what", "whom", "why", "outcome", "ms"}


@pytest.fixture
def rows(monkeypatch):
    out: list[dict] = []
    import voice.observer as obs

    def fake_emit(kind, label, text="", role="", extra=None):
        out.append({"kind": kind, "label": label, "text": text, **(extra or {})})
    monkeypatch.setattr(obs, "emit", fake_emit)
    return out


def _quiet_loop(monkeypatch, **kw) -> nloop.OrchestratorLoop:
    """A real beat whose supervisors of other things (workers, events, errands…) are out of the picture."""
    lp = nloop.OrchestratorLoop(**kw)
    for name in ("_supervise_workers", "_supervise_harness", "_supervise_events", "_supervise_errands",
                 "_supervise_stale_flows", "_report_wake"):
        async def step(now):
            return None
        monkeypatch.setattr(lp, name, step)

    async def after(on_load=False):
        return None
    monkeypatch.setattr(lp, "_after_rung", after)
    for name in ("_supervise_memory", "_maybe_idle_stop", "_supervise_voice_rooms"):
        monkeypatch.setattr(lp, name, lambda now: None)
    monkeypatch.setattr(lp, "_close_idle_session", lambda: None)
    monkeypatch.setattr(lp, "_note_resume", lambda now, mono: None)
    monkeypatch.setattr(lp, "_next_of_the_queue", lambda: None)
    monkeypatch.setattr(lp._gate, "allow", lambda now: False)
    lp._last_consolidate = time.time()
    return lp


def test_an_idle_beat_leaves_no_row(rows, monkeypatch):
    lp = _quiet_loop(monkeypatch)
    from nucleo.pulse import scheduler
    monkeypatch.setattr(scheduler, "due", lambda now: [])
    monkeypatch.setattr(signals, "TICK_MIN_MS", 10 ** 9)
    for _ in range(120):
        asyncio.run(lp.tick())
    assert rows == [], rows


def test_n_rows_fired_are_n_records_each_with_its_fields(rows, monkeypatch):
    said = []

    async def deliver(name, prompt):
        said.append(prompt)
    lp = _quiet_loop(monkeypatch, deliver=deliver)
    now = time.time()
    jobs = [{"id": f"job-{i}", "title": f"j{i}", "detail": {"prompt": f"p{i}", "schedule": {"next_run": t}}}
            for i, t in enumerate((now - 1, now - 2, now - 3600))]
    from nucleo.pulse import scheduler
    monkeypatch.setattr(scheduler, "due", lambda n: jobs if not said else [])
    monkeypatch.setattr(scheduler, "mark_fired", lambda job, n: None)

    async def unrouted(job, name, prompt):
        return False
    monkeypatch.setattr(lp, "_routed", unrouted)
    asyncio.run(lp.tick())
    ran_rows = [r for r in rows if r["label"] == "ran"]
    assert len(ran_rows) == 3 and said == ["p0", "p1", "p2"], rows
    for r, i in zip(ran_rows, range(3)):
        assert FIELDS <= set(r) and r["what"] == "cron" and r["whom"] == f"cron:job-{i}" and r["outcome"] == "notice"
        assert isinstance(r["ms"], int) and r["ms"] >= 0
    assert [r["why"] for r in ran_rows] == ["due", "due", "late"], "an hour after its instant it fired late"
    assert [r["label"] for r in rows if r["kind"] == "pulse" and r["label"] != "tick"] == ["ran"] * 3, "one record per firing"


def test_a_run_that_did_nothing_is_not_recorded_and_a_failure_is(rows):
    async def nothing():
        return 0
    assert asyncio.run(ran.run("retry_owed", "notices", "cadence", nothing, empty=lambda n: not n)) == 0
    assert rows == []

    async def boom():
        raise RuntimeError("x")
    with pytest.raises(RuntimeError):
        asyncio.run(ran.run("spark", "k", "cadence", boom))
    assert rows[0]["outcome"] == "error: RuntimeError" and rows[0]["what"] == "spark"


def test_the_reminder_and_the_return_digest_are_one_record_each(rows, monkeypatch):
    from nucleo import style_policy
    from nucleo.circuit import asked_last
    from nucleo.cli import worker_api_asks
    from nucleo.pulse import ask_remind, notice_return, notices
    from voice import screens

    async def notify(*a, **k):
        return {"id": "n-1", "state": "spoken"}
    monkeypatch.setattr(notices, "notify", notify)
    now = time.time()
    from nucleo.circuit import asker
    from nucleo.circuit import ledger
    monkeypatch.setattr(ledger, "get", lambda uid: dict(state="waiting", waiting_for=ledger.USER_ANSWER, ask_id="a-1"))
    art = {"ask_id": "a-1", "state": "pending"}
    monkeypatch.setattr(asker, "artefact", lambda uid: art)
    monkeypatch.setattr(asker, "keep", lambda uid, a, **kw: art.update(a))
    monkeypatch.setattr(worker_api_asks, "open_asks",
                        lambda: [{**art, "task_id": "t-1", "question": "w_q?", "since": now - 500}])
    monkeypatch.setattr(asked_last, "told_at", lambda ask_id, *, since: now - 100)
    monkeypatch.setattr(style_policy, "remind_after_s", lambda: 90.0)
    monkeypatch.setattr(screens, "open_screens", lambda: ["phone-1"])
    monkeypatch.setattr(screens, "last_input_ms", lambda: round(now * 1000) - 1)
    asyncio.run(ask_remind.beat(now, lambda t, **kw: f"{t}: {kw.get('question')}", since=now - 1))
    asyncio.run(ask_remind.beat(now + 1, lambda t, **kw: t, since=now))          # its round is said: nothing more
    monkeypatch.setattr(notice_return, "parts",
                        lambda since: {"done": ["w_d"], "running": [], "waiting": [], "asks": []})
    asyncio.run(notice_return.tell("phone-1", now - 3600))
    assert [(r["what"], r["whom"], r["why"], r["outcome"]) for r in rows] == [
        ("ask_reminder", "a-1", "presence", "spoken"), ("return_digest", "phone-1", "presence", "spoken")], rows
    assert rows[0]["round"] == 1 and rows[1]["done"] == 1
    assert rows[0]["input_age_ms"] == 1
