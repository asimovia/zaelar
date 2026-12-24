"""V2-980-T11 — the agenda's acts were renamed; what his stores kept under a former name is brought up to date once.

Rewritten through each store's own door: his rules (scope and exceptions) and the acts kept for later, also a row
that fell due and waits for him. The agenda stays CLOSED for any act that changes something until its own store
carries the mark: a «never» of his under a former scope fails closed, never open. A new agenda with nothing to
rewrite is marked on its first pass and never closed. The same function runs the other way before an older image.
A former name is refused at every door (`unknown_action`): nothing runs without the class and the rules of its
current name."""
from __future__ import annotations

import time

import pytest

from memory import db as memdb


@pytest.fixture(autouse=True)
def _fresh(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "z.db"))
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "widgets")
    memdb.reset_db()
    from rules import store as rs
    rs._reset_for_tests()
    yield
    memdb.reset_db()


def _rule(rid, scope, exc=()):
    from rules import store as rs
    rs.put({"id": rid, "scope": scope, "kind": "policy", "key": "consent", "value": "never", "except": list(exc),
            "source": "user", "text": "nunca borres citas", "created_at": time.time(), "active": True,
            "until": None, "origin": ""})


def _kept(uid, act, state="waiting"):
    from memory import tasks_store as ts
    from nucleo.circuit import later
    ts.task_put({"id": uid, "goal": "borrar el dentista", "state": state, "kind": "act", "mode": "scheduled",
                 "origin": later.ORIGIN, "created_at": int(time.time())})
    ts.artifact_put(uid, later.SLOT, {"does": "act", "at": time.time() - 60, "retained": {
        "action": "widget_data", "payload": {"widget_id": "agenda", "action": act, "payload": {"meetingId": "m1"}}}})


def _kept_act(uid):
    from memory import tasks_store as ts
    from nucleo.circuit import later
    return ts.artifact_get(uid, later.SLOT)["retained"]["payload"]["action"]


def _scopes():
    from rules import store as rs
    return sorted((r["scope"], tuple(r["except"])) for r in rs.rows())


def _old_world():
    _rule("r1", "widget:agenda/cancel_meeting")
    _rule("r2", "widget:agenda", exc=["widget:agenda/restore_meeting", "widget:agenda/show_day"])
    _rule("r3", "widget:contactos/delete_contact")
    _kept("sch_1", "cancel_meeting")
    _kept("sch_2", "move_meeting", state="running")        # one cut mid-act, and one past due waiting for him
    _kept("sch_3", "add_task")


def test_his_rules_and_the_kept_acts_take_the_current_names_and_the_agenda_is_marked():
    from widgets.agenda import data, names
    _old_world()
    got = data.on_start()
    assert got["rules"] == 2 and got["kept"] == 2 and got["marked"], got
    assert _scopes() == [("widget:agenda", ("widget:agenda/restore_event", "widget:agenda/show_day")),
                         ("widget:agenda/delete_event", ()), ("widget:contactos/delete_contact", ())]
    assert [_kept_act(u) for u in ("sch_1", "sch_2", "sch_3")] == ["delete_event", "move_event", "add_task"]
    assert names.marked(data.load_db())
    assert data.on_start() == {"marked": True}, "a second start rewrites nothing"


def test_the_way_back_restores_every_former_name_and_removes_the_mark():
    from widgets.agenda import data, names
    _old_world()
    data.on_start()
    assert names.back() == {"rules": 2, "kept": 2}
    assert _scopes()[0] == ("widget:agenda", ("widget:agenda/restore_meeting", "widget:agenda/show_day"))
    assert _kept_act("sch_1") == "cancel_meeting" and not names.marked(data.load_db())


def test_unmarked_with_something_to_rewrite_a_change_does_not_run_and_he_is_told_to_ask_again():
    from widgets import store
    from widgets.agenda import data
    data.apply_action("show_day", {"day": "today"})               # a read runs while closed
    _old_world()
    before = store.load("agenda", {}).get("meetings")
    r = data.apply_action("add_event", {"title": "Dentista", "date": "2099-01-05", "startTime": "10:00"})
    assert r.get("ok") is False and r["error"] == "agenda_starting" and r["outcome"] == "not_run", r
    assert r["message"], "the sentence he hears is said in his language"
    assert store.load("agenda", {}).get("meetings") == before, "nothing was written"
    assert _scopes()[1] == ("widget:agenda/delete_event", ()), "the refusal brought his rules up to date"
    again = data.apply_action("add_event", {"title": "Dentista", "date": "2099-01-05", "startTime": "10:00"})
    assert again.get("ok") is not False, again


def test_a_new_agenda_with_nothing_to_rewrite_is_marked_on_its_first_act_and_runs_it():
    from widgets.agenda import data, names
    r = data.apply_action("add_event", {"title": "Dentista", "date": "2099-01-05", "startTime": "10:00"})
    assert r.get("ok") is not False, r
    assert names.marked(data.load_db())


def test_a_rewrite_that_fails_leaves_the_agenda_reading_only_and_says_so(monkeypatch):
    from widgets.agenda import data, names
    def broken(back=False):
        raise OSError("disk")
    monkeypatch.setattr(names, "migrate", broken)
    r = data.apply_action("add_event", {"title": "Dentista", "date": "2099-01-05", "startTime": "10:00"})
    assert r["error"] == "agenda_read_only" and r["message"], r
    assert not names.marked(data.load_db())
    assert data.apply_action("show_day", {"day": "today"}).get("ok") is not False, "it still reads"


@pytest.mark.parametrize("former", ["cancel_meeting", "add_meeting", "restore", "restore_meeting"])
def test_a_former_name_is_refused_at_the_door(former):
    import asyncio
    from widgets import contract, server_api
    from widgets.agenda import data
    data.on_start()
    r = asyncio.run(server_api._dispatch("agenda", former, {"meetingId": "m1"}))
    assert r.get("ok") is False and r["error"] == contract.ACT_UNKNOWN, r


def test_a_python_caller_s_former_name_runs_as_its_new_one():
    from widgets.agenda import data
    data.on_start()
    r = data.apply_action("add_meeting", {"title": "Dentista", "date": "2099-01-05", "startTime": "10:00"})
    assert r.get("ok") is not False, r
    mine = [m for m in data.load_db().get("meetings") or [] if m.get("title") == "Dentista"]
    assert len(mine) == 1
    r = data.apply_action("cancel_meeting", {"meetingId": mine[0]["meetingId"], "date": "2099-01-05"})
    assert r.get("ok") is not False, r
    assert not [m for m in data.load_db().get("meetings") or [] if m.get("title") == "Dentista"]


def test_the_table_names_only_acts_the_manifest_declares_and_no_former_one():
    import json
    import pathlib
    from widgets.agenda import names
    acts = json.loads((pathlib.Path(names.__file__).parent / "manifest.json").read_text())["actions"]
    assert set(names.RENAMED.values()) <= set(acts) and not set(names.RENAMED) & set(acts)
