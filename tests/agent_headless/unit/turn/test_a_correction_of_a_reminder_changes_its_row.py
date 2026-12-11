"""A correction of what our act just made changes ITS row, by the handle its receipt gave (T-conv-design-review §9.3).

The class: an object one door made could not be amended by the handle its receipt gave. The timed row's change door
took only its clock and its end («no, it was to call the bank» → `nothing_to_change`, then a second reminder), and the
agenda's creates returned no id at all, so EFFECTS drew no handle for a task or an appointment. Now a create's receipt
names what it made (`id`, or the row's #n), the change door takes that handle and the field name the create already
used, lands on the SAME row and never creates. Run through the host's own `call`, the agenda's real door and its ref
resolver underneath:
  · the audited sequence: `add_reminder` → its #n → `task_change {task: #n, title}` → one row, #n kept, its words
    and title the new ones, its revision moved; varied with title and when together;
  · the same for the agenda's own pairs: `add_task` → `update_task {taskId: <its id>}`, `add_meeting` →
    `update_meeting {meetingId: <its id>}`, `add_list` → `rename_list {list: <its id>}` — one row each;
  · refusals, each by its own code and nothing made: a reminder already ringing (`in_course`), a row already
    stopped (`not_live`), a goal or a held act (`not_a_reminder`), nothing to change; the queue's door given an
    agenda id refuses by the row's identity (`not_open`). The agenda's door given a queue «#n» is the identity
    standard's S1 (T-conv-design-review §17–18: a ref of another kind refused `wrong_kind`), not this file's;
  · ratchet: every create of the agenda that makes an object its edit acts name returns `id` in its receipt.
"""
from __future__ import annotations

import asyncio
import datetime as _dt

import pytest

from memory import db as memdb

_DAY = (_dt.date.today() + _dt.timedelta(days=5)).isoformat()
_AT, _AT2 = f"{_DAY} 09:00", f"{_DAY} 18:30"


@pytest.fixture
def tools(tmp_path, monkeypatch):
    from nucleo import circuit
    from nucleo.acts import data_ops, frontend
    from nucleo.conversation_host import acts, acts_widget, route
    from widgets import actions as wactions, store
    from widgets.agenda import data
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "z.db"))
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "widgets")
    memdb.reset_db()
    monkeypatch.setattr(circuit, "receipt_waits", lambda: True)
    monkeypatch.setattr(circuit, "already_so", lambda *a, **k: False)
    monkeypatch.setattr(frontend, "action_mode_now", lambda *a, **k: wactions.FAST)
    monkeypatch.setattr(acts_widget, "on_screen", lambda card: False)
    monkeypatch.setattr(acts_widget, "_mount", lambda *a, **k: None)
    monkeypatch.setattr(acts_widget, "_done", lambda *a, **k: {})
    monkeypatch.setattr(route, "acted", lambda *a, **k: None)

    async def door(card, action, payload, **_kw):        # the agenda's own data door, as shipped
        return data.apply_action(action, payload)
    monkeypatch.setattr(data_ops, "dispatch_and_report", door)
    yield acts.HostTools()
    memdb.reset_db()


def _call(tools, name, args):
    return asyncio.run(tools.call(name, args, effect_id="e1", idempotency_key=None, deadline_mono_ms=10 ** 12))


def _agenda(tools, action, payload):
    return _call(tools, "widget_action", {"widget": "agenda", "action": action, "payload": payload})


def _handle(got) -> str:
    from nucleo.conversation_host.acts import act_handle
    assert got.status == "ok", got
    return act_handle(got.data)


def _reminder(tools, words="w_call the bank") -> str:
    h = _handle(_agenda(tools, "add_reminder", {"notice_at": _AT, "title": words}))
    assert h.startswith("#")
    return h


def _rows():
    from nucleo.circuit import later
    return later.live()


def _said(row):
    from nucleo.circuit import later
    from nucleo.circuit.ledger import store
    art = store().artifact_get(str(row["id"]), later.SLOT) or {}
    return art.get("say"), row.get("title"), int((art.get("runs") or {}).get("rev") or 1)


def _db():
    from widgets.agenda import data
    return data.load_db()


@pytest.mark.parametrize("extra", [{}, {"when": _AT2}], ids=["title", "title+when"])
def test_a_reminder_corrected_by_its_handle_is_the_same_row(tools, extra):
    handle = _reminder(tools)
    [before] = _rows()
    got = _call(tools, "task_change", {"task": handle, "title": "w_call the insurer", **extra})
    assert got.status == "ok" and got.data["changed"] == handle, got
    [after] = _rows()
    assert after["id"] == before["id"] and f"#{after['num']}" == handle
    assert _said(after) == ("w_call the insurer", "w_call the insurer", 2)
    if extra:
        assert (after.get("schedule") or {}).get("next_run") != (before.get("schedule") or {}).get("next_run")


def test_an_agenda_task_corrected_by_its_handle_is_the_same_row(tools):
    handle = _handle(_agenda(tools, "add_task", {"title": "w_buy bread"}))
    got = _agenda(tools, "update_task", {"taskId": handle, "newTitle": "w_buy milk"})
    assert got.status == "ok", got
    assert [(t["id"], t["title"]) for t in _db()["tasks"]] == [(handle, "w_buy milk")]


def test_an_appointment_corrected_by_its_handle_is_the_same_row(tools):
    handle = _handle(_agenda(tools, "add_meeting", {"title": "w_dentist", "date": _DAY, "startTime": "10:00"}))
    got = _agenda(tools, "update_meeting", {"meetingId": handle, "newTitle": "w_dentist check"})
    assert got.status == "ok", got
    assert [(m.get("meetingId"), m["title"]) for m in _db()["meetings"]] == [(handle, "w_dentist check")]


def test_a_list_renamed_by_its_handle_is_the_same_list(tools):
    handle = _handle(_agenda(tools, "add_list", {"name": "w_trip"}))
    got = _agenda(tools, "rename_list", {"list": handle, "newName": "w_trip north"})
    assert got.status == "ok", got
    assert [(l["id"], l["name"]) for l in _db()["taskLists"] if l["id"] == handle] == [(handle, "w_trip north")]


def test_a_reminder_already_ringing_is_in_course_and_kept(tools, monkeypatch):
    from nucleo.circuit import later
    from nucleo.circuit.ledger import store
    handle = _reminder(tools)
    [row] = _rows()
    store().task_patch(str(row["id"]), state="running")
    got = _call(tools, "task_change", {"task": handle, "title": "w_other"})
    assert got.status == "failed" and got.data["reason"] == "in_course"
    assert _said(later.live()[0])[0] == "w_call the bank" and len(_rows()) == 1


def test_a_row_already_stopped_is_not_live_and_nothing_is_made(tools):
    handle = _reminder(tools)
    assert _call(tools, "stop_task", {"task": handle}).status == "ok"
    got = _call(tools, "task_change", {"task": handle, "title": "w_other"})
    assert got.status == "failed" and not _rows()


def test_nothing_to_change_is_still_refused_and_the_row_kept(tools):
    handle = _reminder(tools)
    got = _call(tools, "task_change", {"task": handle})
    assert got.status == "failed" and got.data["reason"] == "nothing_to_change"
    assert _said(_rows()[0])[0] == "w_call the bank"


@pytest.mark.parametrize("does", ["act", "goal"])
def test_what_a_held_act_or_a_goal_does_is_not_rewritten_here(tools, does):
    from nucleo.circuit import later
    from nucleo.circuit.ledger import store
    handle = _reminder(tools)
    [row] = _rows()
    art = store().artifact_get(str(row["id"]), later.SLOT)
    store().artifact_put(str(row["id"]), later.SLOT, {**art, "does": does})
    got = _call(tools, "task_change", {"task": handle, "title": "w_other"})
    assert got.status == "failed" and got.data["reason"] == "not_a_reminder" and len(_rows()) == 1


def test_the_queues_door_given_an_agenda_id_refuses_and_makes_nothing(tools):
    _reminder(tools)
    task = _handle(_agenda(tools, "add_task", {"title": "w_buy bread"}))
    got = _call(tools, "task_change", {"task": task, "title": "w_other"})
    assert got.status == "failed" and got.data["reason"] == "not_open"
    assert [t["title"] for t in _db()["tasks"]] == ["w_buy bread"] and len(_rows()) == 1
    assert _said(_rows()[0])[0] == "w_call the bank"


#: the agenda's creates that make an object its edit acts name, with the call that makes one; `invite` adds guests
#: to an appointment that already has its id (and sends mail), so it makes no object of its own
CREATES = {"add_task": {"title": "w_t"}, "add_meeting": {"title": "w_m", "date": _DAY, "startTime": "10:00"},
           "add_list": {"name": "w_l"}, "add_reminder": {"notice_at": _AT, "title": "w_r"}}


def test_ratchet_every_agenda_create_names_what_it_made(tools):
    import json
    import pathlib
    from widgets import validator_protocol as vp
    man = json.loads((pathlib.Path(__file__).resolve().parents[4] / "widgets/agenda/manifest.json").read_text())
    adds = {a for a, k in vp.class_of(man).items() if k == {"add"}} - {"invite"}
    assert adds == set(CREATES), "a new create of the agenda: add its call here, and its receipt names what it made"
    gaps = [a for a, p in CREATES.items() if not _handle(_agenda(tools, a, p))]
    assert gaps == []
