"""Every writer of the agenda reads «what» and «when» in ONE shape, and every action says in a few words what it does.

The agenda's writers named the same two things differently — a task's `title`, a notice's `commitment` and
`notice_at` — and each accepted its own hand-written synonyms. The model generalised from the one it knew:
`add_task {text, when}` and `add_reminder {title, date, time}` were refused, and every refusal was another model step.
Now one function (`when.common_shape`) is the card's shape for all of them — `title` (or `text`, `what`, `task`,
`item`, `commitment`), `date` + `time`, or `when` as the whole instant — and each writer declares it. The manager reads
only an action's `hint`, so every action of the card carries one. The rows here are invented.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pytest

DAY = (_dt.date.today() + _dt.timedelta(days=4)).isoformat()
MANIFEST = Path(__file__).resolve().parents[4] / "widgets" / "agenda" / "manifest.json"
WRITERS = ("add_task", "add_meeting", "add_reminder")


@pytest.fixture
def ag(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as _d
    return _d


def _actions() -> dict:
    return json.loads(MANIFEST.read_text())["actions"]


def test_one_function_reads_what_and_when_without_overwriting():
    from widgets.agenda.when import common_shape
    got =common_shape({"text": "buy stamps", "when": f"{DAY} 09:30"})
    assert (got["title"], got["date"], got["time"], got["startTime"]) == ("buy stamps", DAY, "09:30", "09:30")
    got = common_shape({"commitment": "renew the permit", "day": "lunes", "at": "17:00"})
    assert (got["title"], got["date"], got["time"]) == ("renew the permit", "lunes", "17:00")
    kept = common_shape({"title": "Dentist", "text": "something else", "date": DAY, "when": "2030-01-01 08:00"})
    assert (kept["title"], kept["date"]) == ("Dentist", DAY), "what arrived filled is never overwritten"


@pytest.mark.parametrize("name", WRITERS)
def test_every_writer_declares_the_shape(name):
    payload = _actions()[name]["payload"]
    assert "title" in payload and "date" in payload and "when" in payload, name
    assert "time" in payload or "startTime" in payload, name


def test_a_task_said_as_text_and_when_lands_at_the_first_call(ag):
    res = ag.apply_action("add_task", {"text": "call the bank", "when": f"{DAY} 10:15"})
    assert res.get("ok") is not False, res
    t = next(t for t in ag.load_db()["tasks"] if t.get("title") == "call the bank")
    assert (t["date"], t["startTime"]) == (DAY, "10:15")


def test_an_appointment_said_with_when_lands_on_its_day_and_hour(ag):
    res = ag.apply_action("add_meeting", {"title": "Piano lesson", "when": f"{DAY} 18:00"})
    assert res.get("ok") is not False, res
    m = next(m for m in ag.load_db()["meetings"] if m.get("title") == "Piano lesson")
    assert (m["date"], m["startTime"]) == (DAY, "18:00")


@pytest.mark.parametrize("payload", [
    {"title": "water the plants", "date": DAY, "time": "08:00"},
    {"text": "water the plants", "when": f"{DAY} 08:00"},
])
def test_a_reminder_in_the_card_s_shape_lands_at_the_first_call(ag, payload, _scheduler_never_touches_the_live_journal):
    from widgets import contract
    spec = contract._spec("agenda", "add_reminder")
    assert contract.unfilled("agenda", "add_reminder", spec, payload) is None, "its fields are declared: filled"
    res = ag.apply_action("add_reminder", payload)
    assert res.get("ok") is not False and res.get("display") == f"{DAY} 08:00", res
    [job] = _scheduler_never_touches_the_live_journal.values()
    assert job["schedule"] == f"{DAY} 08:00" and "water the plants" in job["prompt"], job


def test_every_agenda_action_says_what_it_does_in_a_few_words():
    from widgets.brief import HINT_MAX
    missing = [n for n, a in _actions().items() if not str(a.get("hint") or "").strip()]
    long = [n for n, a in _actions().items() if len(str(a.get("hint") or "")) > HINT_MAX]
    assert not missing and not long, (missing, long)
