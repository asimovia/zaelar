"""Every writer of the agenda reads «what» and «when» in ONE shape, and every action says in a few words what it does.

The agenda's writers named the same two things differently — a task's `title`, a notice's `commitment` and
`notice_at` — and each accepted its own hand-written synonyms. The model generalised from the one it knew:
`add_task {text, when}` and `add_reminder {title, date, time}` were refused, and every refusal was another model step.
The shape is made of pieces that already existed, with no word table of its own: «what» is each writer's declared
`text_field` (`title`), filled by the door's fold (`contract.fold_aliases`, as `server_api` runs it); «when» is the
card's field normaliser (`series.normalize`), which every writer now passes through and which reads `when` as the
whole instant for a writer that declares it. The manager reads only an action's `hint`, so every action of the card
carries one. The rows here are invented.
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


def _call(ag, action, payload):
    """The call as the act door runs it: the model's synonyms folded onto the manifest (`server_api`), then the card."""
    from widgets import contract
    return ag.apply_action(action, contract.fold_aliases("agenda", action, payload))


def test_when_is_the_whole_instant_and_never_overwrites():
    from widgets.agenda import series
    got = series.normalize({"when": f"{DAY} 09:30"}, instant=True)
    assert (got["date"], got["startTime"]) == (DAY, "09:30") and "when" not in got
    got = series.normalize({"when": "lunes 17:00"}, instant=True)
    assert (got["date"], got["startTime"]) == ("lunes", "17:00")
    assert series.normalize({"when": f"{DAY}"}, instant=True)["date"] == DAY
    kept = series.normalize({"date": DAY, "when": "2030-01-01 08:00"}, instant=True)
    assert kept["date"] == DAY, "what arrived filled is never overwritten"
    assert "date" not in series.normalize({"when": f"{DAY} 09:30"}), "only a writer that declares `when` reads it"


@pytest.mark.parametrize("name", WRITERS)
def test_every_writer_declares_the_shape(name):
    spec = _actions()[name]
    payload = spec["payload"]
    assert spec.get("text_field") == "title", f"{name}: «what» is its declared text field"
    assert "title" in payload and "date" in payload and "when" in payload, name
    assert "time" in payload or "startTime" in payload, name


def test_a_task_said_as_text_and_when_lands_at_the_first_call(ag):
    res = _call(ag, "add_task", {"text": "call the bank", "when": f"{DAY} 10:15"})
    assert res.get("ok") is not False, res
    t = next(t for t in ag.load_db()["tasks"] if t.get("title") == "call the bank")
    assert (t["date"], t["startTime"]) == (DAY, "10:15")


def test_an_appointment_said_with_when_lands_on_its_day_and_hour(ag):
    res = _call(ag, "add_meeting", {"title": "Piano lesson", "when": f"{DAY} 18:00"})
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
    res = _call(ag, "add_reminder", payload)
    assert res.get("ok") is not False and res.get("display") == f"{DAY} 08:00", res
    [job] = _scheduler_never_touches_the_live_journal.values()
    assert job["schedule"] == f"{DAY} 08:00" and "water the plants" in job["prompt"], job


def test_every_agenda_action_says_what_it_does_in_a_few_words():
    from widgets.brief import HINT_MAX
    missing = [n for n, a in _actions().items() if not str(a.get("hint") or "").strip()]
    long = [n for n, a in _actions().items() if len(str(a.get("hint") or "")) > HINT_MAX]
    assert not missing and not long, (missing, long)
