"""V2-965 P2 · the agenda's row acts name their row by the id its collection declares (CRIT-K74).

The class: `collections.meetings.id` was `meetingId` and the code read it, but every meeting act declared `ref: title`,
so a worker holding the id got `field_unknown` and a voice reference went through a tolerant TITLE matcher — the path
that once cancelled 100 events. Now every act on an existing appointment, task, list or project declares its
collection's id as its `ref`; a title or «the second one» is only an alias the door resolves to the id against
`ref_index`; several appointments are ONE act (`meetingIds`) asked as ONE question that names each of them, and one
unknown id refuses the whole batch.

Disarm (seen red): `sweep.radius` answering 1 for a batch (the batch runs FAST, nothing asked); the unknown-id
refusal taken out of `sweep.cancel_meeting` and `data.would_refuse` (the two known ids go).
"""
from __future__ import annotations

import json
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(HERE, "..", "..", "..", "..", "widgets", "agenda", "manifest.json")
ROWS = [("Dentist", "2099-09-16", "17:00"), ("Piano", "2099-09-17", "10:00"), ("Haircut", "2099-09-18", "12:30"),
        ("Insurance", "2099-09-19", "09:00")]


@pytest.fixture
def agenda(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as ag, gcal
    monkeypatch.setattr(gcal, "svc", lambda: None)
    monkeypatch.setattr(gcal, "delete_google", lambda m: True)
    db = ag.load_db()
    db["meetings"] = [{"title": t, "date": d, "startTime": h, "endTime": h} for t, d, h in ROWS]
    store.save(ag.WIDGET_ID, db)                       # the store mints each row its `meetingId`
    return ag


def _ids(ag) -> dict[str, str]:
    return {m["title"]: m["meetingId"] for m in ag.load_db()["meetings"]}


def _titles(ag) -> list[str]:
    return sorted(m["title"] for m in ag.load_db()["meetings"])


def test_every_row_act_refs_a_declared_collection_id():
    man = json.load(open(MANIFEST, encoding="utf-8"))
    ids = {c["id"] for c in man["collections"].values() if isinstance(c, dict) and c.get("id")}
    for name, spec in man["actions"].items():
        ref = spec.get("ref")
        key = ref.get("key") if isinstance(ref, dict) else ref
        if key and not (isinstance(ref, dict) and ref.get("open")):
            assert key in ids, f"{name}: its ref `{key}` is no collection's id"
        assert not {"n", "index"} & set(spec.get("payload") or {}), f"{name} declares a place"
    for name in ("cancel_meeting", "open_meeting", "move_meeting", "update_meeting", "rsvp_meeting", "set_reminder",
                 "dedupe_meetings"):
        spec = man["actions"][name]
        assert spec["ref"]["key"] == "meetingId" and "title" not in spec["payload"], name
    # an invitation's target is WHO gets it (outside the agenda: `open`); its meeting, when named, is by its id
    assert man["actions"]["invite"]["ref"] == {"key": "who", "open": True}
    assert "meetingId" in man["actions"]["invite"]["payload"] and "meeting" not in man["actions"]["invite"]["payload"]
    for name in ("done", "drop", "snooze", "not_now", "update_task", "delete_task"):
        assert man["actions"][name]["ref"]["key"] == "taskId" and "task" not in man["actions"][name]["payload"], name


def test_an_act_by_id_lands_on_that_row(agenda):
    ids = _ids(agenda)
    res = agenda.apply_action("move_meeting", {"meetingId": ids["Piano"], "newTime": "11:00"})
    assert res.get("ok") is not False, res
    row = next(m for m in agenda.load_db()["meetings"] if m["meetingId"] == ids["Piano"])
    assert row["startTime"] == "11:00"
    w = agenda.load_db()["writes"][-1]
    assert w["action"] == "move_meeting" and w["askedId"] == ids["Piano"]   # the end state reads the call's own id


def test_an_unknown_id_is_refused_and_nothing_moves(agenda):
    before = agenda.load_db()["meetings"]
    res = agenda.apply_action("move_meeting", {"meetingId": "nope", "newTime": "11:00"})
    assert res.get("ok") is False
    assert agenda.load_db()["meetings"] == before


def test_a_place_or_a_title_said_by_voice_resolves_to_the_id(agenda):
    from widgets import refs
    ids = _ids(agenda)
    got = refs.resolve("agenda", "cancel_meeting", "Haircut", {})
    assert got.ok and got.payload == {"meetingId": ids["Haircut"]}, (got.needs, got.payload)
    got = refs.resolve("agenda", "open_meeting", "", {"meetingId": "Piano"})
    assert got.ok and got.payload["meetingId"] == ids["Piano"]
    # meetings are not numbered on screen: «the second one» names no appointment (positional: false)
    assert not refs.resolve("agenda", "cancel_meeting", "2", {}).ok
    # tasks ARE numbered: «la 1» of the list he sees is that task's id
    assert agenda.apply_action("add_task", {"title": "pan"}).get("ok") is not False
    tid = next(t["id"] for t in agenda.load_db()["tasks"] if t["title"] == "pan")
    got = refs.resolve("agenda", "delete_task", "", {"taskId": "pan"})
    assert got.ok and got.payload["taskId"] == tid


def test_a_batch_of_three_is_one_question_naming_each_and_nothing_goes_before_the_yes(agenda):
    from nucleo.acts import frontend
    from widgets import actions, confirm_gate
    ids = _ids(agenda)
    batch = {"meetingIds": [ids["Dentist"], ids["Piano"], ids["Haircut"]]}
    assert frontend.action_mode_now("agenda", "cancel_meeting", batch) == actions.CONFIRM
    d = confirm_gate.decide("agenda", "cancel_meeting", batch)
    assert d["kind"] == "ask" and d["n"] == 3, d
    for t in ("Dentist", "Piano", "Haircut"):
        assert t in d["question"], d["question"]
    assert "Insurance" not in d["question"]
    assert _titles(agenda) == sorted(t for t, _d, _h in ROWS)         # asked: nothing cancelled yet
    res = agenda.apply_action("cancel_meeting", batch)                # his yes runs the one act it asked
    assert res.get("ok") is True and res["result"]["removed"] == 3
    assert _titles(agenda) == ["Insurance"]
    from nucleo.circuit import spec as _spec                          # its end state reads every id of the batch
    where = _spec._fill(_spec.template_of("agenda", "cancel_meeting"), batch)["where"]
    entries = [w for w in agenda.load_db()["writes"] if w["action"] == "cancel_meeting"]
    assert where["askedIds"] == ", ".join(batch["meetingIds"]) and entries
    assert all(w["askedIds"] == where["askedIds"] for w in entries) and {w["askedId"] for w in entries} == set(batch["meetingIds"])


def test_one_named_appointment_runs_without_a_question(agenda):
    """One clear appointment is cancelled at once, by voice and by a worker: `restore_meeting` undoes it (golden rule
    3, ask only in doubt). Only a batch asks — the radius, not the act's name."""
    from nucleo.acts import frontend
    from nucleo.cli import worker_policy as wp
    from widgets import actions
    ids = _ids(agenda)
    assert frontend.action_mode_now("agenda", "cancel_meeting", {"meetingId": ids["Piano"]}) == actions.FAST
    door = lambda p: wp.classify_act("widget_data", {"widget_id": "agenda", "action": "cancel_meeting", "payload": p})
    assert door({"meetingId": ids["Piano"]}) == wp.ALLOW
    assert door({"meetingIds": [ids["Piano"], ids["Dentist"]]}) == wp.CONFIRM


def test_an_id_names_its_appointment_with_every_identical_copy(agenda):
    """Eleven copies of one «Dentist» are one appointment (`ref_index` publishes the group as one row): its id takes
    them all, one entry in the end state per id named, and nothing asked. Keeping one is `dedupe_meetings`."""
    from widgets import store
    db = agenda.load_db()
    db["meetings"] += [{"title": "Dentist", "date": "2099-09-16", "startTime": "17:00", "endTime": "17:00"}
                       for _ in range(2)]
    store.save(agenda.WIDGET_ID, db)
    one = next(m["meetingId"] for m in agenda.load_db()["meetings"] if m["title"] == "Dentist")
    res = agenda.apply_action("cancel_meeting", {"meetingId": one})
    assert res.get("ok") is True and res["result"]["removed"] == 3
    assert "Dentist" not in _titles(agenda)


def test_one_unknown_id_refuses_the_whole_batch(agenda):
    from widgets import confirm_gate
    ids = _ids(agenda)
    batch = {"meetingIds": [ids["Dentist"], "nope", ids["Haircut"]]}
    assert confirm_gate.decide("agenda", "cancel_meeting", batch)["kind"] == "which"   # never asked: «which?», no row
    res = agenda.apply_action("cancel_meeting", batch)
    assert res.get("ok") is False and res.get("unknown") == ["nope"]
    assert _titles(agenda) == sorted(t for t, _d, _h in ROWS)


def test_the_sweeps_keep_their_own_questions():
    from widgets import actions, runtime
    acts = runtime.get("agenda")["actions"]
    for name in ("dedupe_meetings", "clear_range", "clear_all", "clear_list", "delete_list", "drop_project"):
        assert actions.classify(acts[name], name) == actions.CONFIRM, name
