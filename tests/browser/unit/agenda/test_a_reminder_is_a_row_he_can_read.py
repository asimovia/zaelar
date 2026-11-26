"""A loose reminder is a ROW of the agenda: read back, named by what it recalls, never made twice.

`add_reminder` put a job on the scheduler and answered only «ok»: the card declared that no clause of it could read the
notice, so every reminder that landed came back `unverifiable` and the agent said «done» over a receipt that proved
nothing. The job does live in the engine, and the card already draws it (`systemTasks`). Now that is the card's
`reminders` collection; the notice is named by what it recalls, the answer is its row, and its `done_when` reads the
row back. The same words at the same instant are one notice: asking again answers the one there, `already`. And a
notice AT the moment of the thing is a notice: only after the thing is refused.

The scheduler is the agenda suite's in-memory double (`conftest.py`); the rows it draws are built from it here. The
errands are invented.
"""
from __future__ import annotations

import datetime as _dt

import pytest

DAY = (_dt.date.today() + _dt.timedelta(days=3)).isoformat()


@pytest.fixture
def jobs(tmp_path, monkeypatch, _scheduler_never_touches_the_live_journal):
    """The suite's scheduler double, readable the two ways the card reads the real one: its pending jobs
    (`pending_carrying`, the twin rule) and the board the calendar draws (`systemTasks`)."""
    from nucleo.pulse import scheduler
    from widgets import store
    from widgets.agenda import data as ag
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    j = _scheduler_never_touches_the_live_journal
    monkeypatch.setattr(scheduler, "pending_carrying", lambda key: [
        {"id": jid, "detail": {"origin": d["origin"], "name": d["name"], "schedule": {"display": d["schedule"]}}}
        for jid, d in j.items()])
    monkeypatch.setattr(ag, "_system_tasks", lambda *a, **k: [
        {"id": jid, "title": d["name"] or d["prompt"], "date": d["schedule"][:10], "startTime": d["schedule"][11:16]}
        for jid, d in j.items() if d["origin"] != "agenda"])
    return j


def _add(payload):
    from widgets.agenda import data as ag
    return ag.apply_action("add_reminder", payload)


def _receipt(payload) -> bool | None:
    """The act's declared end state, rendered over the call and read back from the card."""
    from nucleo.circuit import spec, verify
    dw = spec.render("agenda", "add_reminder", payload)
    assert dw is not None, "add_reminder declares an end state the call can render"
    return verify.check(dw)


# ── F3 · a notice AT the moment of the thing is a notice ───────────────────────────────────────────────────

def test_a_notice_at_the_moment_of_the_thing_is_scheduled():
    from widgets.agenda import notice
    now = _dt.datetime(2026, 11, 20, 9, 0)
    assert notice.bound({"notice_at": "2026-11-23 17:00", "commitment_at": "2026-11-23 17:00"}, now)["verdict"] == "met"
    assert notice.bound({"before": "PT0M", "commitment_at": "2026-11-23 17:00"}, now)["verdict"] == "met"
    assert notice.bound({"notice_at": "2026-11-23 17:01", "commitment_at": "2026-11-23 17:00"}, now)["verdict"] == "asked"


# ── F6(a) / F5 · the notice is a row, and its receipt reads it ─────────────────────────────────────────────

@pytest.mark.parametrize("payload,title", [
    ({"notice_at": f"{DAY} 17:00", "commitment": "check whether the bookshop wrote"}, "check whether the bookshop wrote"),
    ({"title": "mirar si escribió la librería", "date": DAY, "time": "17:00"}, "mirar si escribió la librería"),
    ({"before": "-PT30M", "commitment_at": f"{DAY} 17:30", "commitment": "renew the parking permit"},
     "renew the parking permit"),
])
def test_the_answer_is_the_row_and_the_receipt_reads_it_back(jobs, payload, title):
    res = _add(payload)
    assert res.get("ok") is not False, res
    assert (res["title"], res["date"], res["startTime"]) == (title, DAY, "17:00") and res.get("id"), res
    assert [d["name"] for d in jobs.values()] == [title], "the job is named by what it recalls, not by its instruction"
    assert _receipt(payload) is True, "the reminder is read back from the card: met, never unverifiable"


def test_the_card_lists_its_reminders_with_what_they_recall(jobs):
    from widgets import rows
    _add({"notice_at": f"{DAY} 10:00", "commitment": "call the plumber"})
    _add({"notice_at": f"{DAY} 18:00", "commitment": "water the plants"})
    assert "reminders" in rows.declared("agenda")
    seen = {(r["title"], r["startTime"]) for r in rows._rows("agenda", "reminders")}
    assert seen == {("call the plumber", "10:00"), ("water the plants", "18:00")}


# ── F4 · the same notice is never made twice ───────────────────────────────────────────────────────────────

def test_the_same_words_at_the_same_instant_are_one_notice(jobs):
    first = _add({"notice_at": f"{DAY} 17:00", "commitment": "check whether the bookshop wrote"})
    again = _add({"title": "check whether the bookshop wrote", "date": DAY, "time": "17:00"})
    assert len(jobs) == 1, "asked again, nothing new is scheduled"
    assert again.get("already") is True and again["id"] == first["id"], again
    assert "already" not in first


def test_other_words_at_the_same_instant_are_another_notice(jobs):
    _add({"notice_at": f"{DAY} 17:00", "commitment": "check whether the bookshop wrote"})
    other = _add({"notice_at": f"{DAY} 17:00", "commitment": "take the bins out"})
    assert len(jobs) == 2 and "already" not in other
