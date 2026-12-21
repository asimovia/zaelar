"""An id key takes an id; the number a card prints is `pos` (T-conv-design-review §18, §22 — identity standard S1).

The class: an object reference was untyped. A widget's id key took an id, the number its card prints or a name, so a
queue task's «#1» handed to the agenda's `update_task` renamed the agenda's FIRST task (the audited collision), and a
title-made id lied after a rename. Now, through the host's own `call`, the agenda's real door and the one resolver:
  · the audited collision — a reminder's «#n» into the agenda's id key — is refused `untyped`, the rows (ids and
    labels) as data, the agenda row untouched; a bare digit and «4,5,6» the same;
  · an id whose prefix ANOTHER owner registered (a timed row's `sch_…`) is refused `wrong_kind`, naming its owner;
  · the prefix alone never accepts or refuses: a stored id that happens to have the standard form and IS a row of
    the collection is that row;
  · `pos`, the number the card prints, names the row where the action counts its rows, and comes back in the
    receipt with the id and label it hit; where the action does not count (an appointment, a ride) it is `untyped`;
    several places reach the action's plural key or are `untyped`;
  · an integer id (a ride) is identity only: a row's id is accepted, any other number is `untyped`;
  · the new objects are minted (`atk`, `lst`, `pls`, `sch`), never made from a title; a timed row stored before
    the standard (`later-…`) is still its door's.
"""
from __future__ import annotations

import asyncio
import datetime as _dt

import pytest

from memory import db as memdb
from nucleo import runtime_ids

_DAY = (_dt.date.today() + _dt.timedelta(days=5)).isoformat()


@pytest.fixture
def host_without_order(tmp_path, monkeypatch):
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


@pytest.fixture
def tools(host_without_order, monkeypatch):
    from nucleo.request import asked
    # The operator requested the write. This fixture exercises row identity at the real data door.
    monkeypatch.setattr(asked, "read", lambda *a, **k: asked.REQUESTED)
    return host_without_order


def test_a_write_without_an_order_never_reaches_the_data_door(host_without_order, monkeypatch):
    from nucleo.conversation_host import routing
    from nucleo.request import asked
    monkeypatch.setattr(routing, "said", lambda: "")
    before = _tasks()
    result = _agenda(host_without_order, "add_task", {"title": "not requested"})
    assert result.status == "failed" and result.data["reason"] == asked.UNCLEAR
    assert _tasks() == before


def _call(tools, name, args):
    return asyncio.run(tools.call(name, args, effect_id="e1", idempotency_key=None, deadline_mono_ms=10 ** 12))


def _agenda(tools, action, payload, **top):
    return _call(tools, "widget_action", {"widget": "agenda", "action": action, "payload": payload, **top})


def _tasks():
    from widgets.agenda import data
    return [(t["id"], t["title"]) for t in data.load_db().get("tasks", [])]


def _two_tasks(tools):
    for title in ("w_buy bread", "w_buy milk"):
        assert _agenda(tools, "add_task", {"title": title}).status == "ok"
    return _tasks()


@pytest.mark.parametrize("given", ["#1", "1", "1,2"], ids=["queue-handle", "digit", "places"])
def test_a_number_in_an_id_key_is_untyped_and_nothing_changes(tools, given):
    """The audited collision: a reminder's «#n» (the queue's spelling) into the agenda's id key."""
    assert _agenda(tools, "add_reminder", {"notice_at": f"{_DAY} 09:00", "title": "w_call the bank"}).status == "ok"
    before = _two_tasks(tools)
    got = _agenda(tools, "update_task", {"taskId": given, "newTitle": "w_call the insurer"})
    assert got.status == "failed" and got.data["reason"] == "untyped", got
    assert {r["item"] for r in got.data["rows"]} >= {i for i, _ in before}, "the refusal hands back the rows by id"
    assert _tasks() == before


@pytest.mark.parametrize("given", ["#1", "2"], ids=["queue-handle", "digit"])
def test_a_number_in_a_second_id_key_is_untyped_and_nothing_changes(tools, given):
    """The same class one key over: `done {list, all}` names its list in a SECOND id key (the first is `taskId`)."""
    before = _two_tasks(tools)
    assert _agenda(tools, "add_list", {"name": "w_trip"}).status == "ok"
    got = _agenda(tools, "done", {"list": given, "all": True})
    assert got.status == "failed" and got.data["reason"] == "untyped", got
    from widgets.agenda import data
    assert _tasks() == before and all(t.get("status") != "done" for t in data.load_db()["tasks"])


@pytest.mark.parametrize("act, payload", [("add_task", {"title": "w_buy oil", "list": "#1"}),
                                          ("update_task", {"newList": "2"})], ids=["add_task.list", "update_task.newList"])
def test_a_number_in_the_agendas_own_list_key_is_untyped_and_nothing_changes(tools, act, payload):
    """The agenda's own list resolver (`task_read.pick_list`), behind keys the generic door does not type: a number
    there is no list — refused `untyped` with the lists by id, nothing written; the list goes by its id or name."""
    before = _two_tasks(tools)
    assert _agenda(tools, "add_list", {"name": "w_trip"}).status == "ok"
    payload = {**payload, **({"taskId": before[0][0]} if act == "update_task" else {})}
    got = _agenda(tools, act, payload)
    assert got.status != "ok" and "untyped" in str(got.data), got
    assert _tasks() == before
    from widgets.agenda import data
    assert all(t["listId"] == "general" for t in data.load_db()["tasks"])


def test_an_id_of_another_owners_kind_is_wrong_kind(tools):
    before = _two_tasks(tools)
    from nucleo.circuit import later
    got = _agenda(tools, "update_task", {"taskId": later.new_uid(), "newTitle": "w_x"})
    assert got.status == "failed" and got.data["reason"] == "wrong_kind", got
    assert got.data["kind"] == runtime_ids.registered()["sch"] and _tasks() == before


def test_a_stored_id_of_the_standard_form_that_is_a_row_is_that_row(tools):
    """The prefix alone never decides: a row of the collection is accepted whatever its id looks like."""
    from widgets.agenda import data
    _two_tasks(tools)
    db = data.load_db()
    db["tasks"][0]["id"] = "sch_abcdefgh"                # a pre-standard id that happens to read as a timed row's
    data.store.save(data.WIDGET_ID, db)
    got = _agenda(tools, "update_task", {"taskId": "sch_abcdefgh", "newTitle": "w_renamed"})
    assert got.status == "ok", got
    assert ("sch_abcdefgh", "w_renamed") in _tasks()


def test_pos_names_the_printed_row_and_the_receipt_says_which(tools):
    (first, _), (second, _) = _two_tasks(tools)
    got = _agenda(tools, "update_task", {"newTitle": "w_buy oat milk"}, pos=2)
    assert got.status == "ok", got
    assert got.data["rows"] == [{"id": second, "label": "w_buy milk"}]
    assert _tasks() == [(first, "w_buy bread"), (second, "w_buy oat milk")]


def test_pos_where_the_action_does_not_count_its_rows_is_untyped(tools):
    assert _agenda(tools, "add_meeting", {"title": "w_dentist", "date": _DAY, "startTime": "10:00"}).status == "ok"
    got = _agenda(tools, "update_meeting", {"newTitle": "w_x"}, pos=1)
    assert got.status == "failed" and got.data["reason"] == "untyped", got


@pytest.fixture
def rows(monkeypatch):
    """The resolver alone, over the real manifests, with the rows a card publishes given."""
    from widgets import refs
    published: list[dict] = []
    monkeypatch.setattr(refs, "_ref_index", lambda wid: list(published))
    monkeypatch.setattr(refs, "_exposes_ref_index", lambda wid: True)
    return published


def test_several_places_reach_the_plural_key_or_are_untyped(rows):
    from widgets import refs
    rows += [{"id": v, "label": f"w_video {v}", "field": "videoId", "no": n} for n, v in enumerate(("vA", "vB", "vC"), 1)]
    got = refs.resolve_ids("youtube", "remove", {}, [1, 3])
    assert got.ok and got.payload.get("videoIds") == ["vA", "vC"] and "videoId" not in got.payload, got.payload
    assert refs.resolve_ids("youtube", "play_item", {}, [1, 3]).needs == refs.UNTYPED
    for row in rows:
        row.pop("no")                                    # rows that print no number: a place names nothing
    assert refs.resolve_ids("youtube", "remove", {}, [1]).needs == refs.UNTYPED


def test_an_integer_id_is_identity_only(rows):
    """A ride's id is a number: a ride's id is that ride, any other number names nothing, and a place is untyped."""
    from widgets import refs
    rows += [{"id": "12", "label": "w_coast ride", "field": "ride"}, {"id": "3", "label": "w_hill ride", "field": "ride"}]
    assert refs.resolve_ids("cycling", "ride_detail", {"ride": "3"}).payload["ride"] == "3"
    assert refs.resolve_ids("cycling", "ride_detail", {"ride": "2"}).needs == refs.UNTYPED
    assert refs.resolve_ids("cycling", "ride_detail", {}, 1).needs == refs.UNTYPED


def test_new_objects_are_minted_never_made_from_their_title(tools):
    task = _agenda(tools, "add_task", {"title": "w_buy bread"}).data
    lst = _agenda(tools, "add_list", {"name": "w_trip"}).data
    assert runtime_ids.kind_of(task["task"]) == "atk" and runtime_ids.kind_of(lst["list"]) == "lst"
    from widgets.musica import data as music
    pl, made = music._find_or_create_playlist({"playlists": [{"id": "road-songs", "name": "w_old"}]}, "w_road songs")
    assert made and runtime_ids.kind_of(pl["id"]) == "pls"


def test_a_timed_row_is_minted_once_and_both_forms_are_its_doors():
    from nucleo.circuit import later
    uid = later.new_uid()
    assert runtime_ids.kind_of(uid) == "sch" and later.is_timed(uid) and later.is_timed("later-0a1b2c3d4e")
    assert not later.is_timed("q-1765000000-abc123") and not later.is_timed("tsk_abcdefgh")


def test_a_new_segment_is_minted_and_a_stored_one_keeps_its_integer():
    """Segments: a new one is `seg_…` (never the next integer); a stored integer id and a minted one both resolve by
    identity, through the one resolver every segment act uses; a number that is no segment's id names nothing."""
    from widgets.cycling import data as cy
    db = {"segments": [{"id": 2, "name": "w_old climb"}], "next_id": {"segment": 3}}
    new = {"id": runtime_ids.new_id("seg", {s["id"] for s in db["segments"]}), "name": "w_new climb"}
    db["segments"].append(new)
    assert cy.resolve_segment(db, "2")["name"] == "w_old climb" and cy.resolve_segment(db, 2)["name"] == "w_old climb"
    assert cy.resolve_segment(db, new["id"])["name"] == "w_new climb"
    assert cy.resolve_segment(db, "3") is None


def test_the_segment_door_mints_its_id_and_writes_every_field(monkeypatch):
    """Through the door (`create_segment`), the store and the ride's geometry doubled: the new segment is `seg_…` and
    carries every field the door wrote before the standard — only its id changed."""
    from widgets.cycling import data as cy, segment_actions as sa
    db, geo = {"segments": [{"id": 2, "name": "w_old climb"}]}, {
        "distance_m": 900.0, "start_lat": 1.0, "start_lng": 2.0, "end_lat": 1.1, "end_lng": 2.1, "polyline": "w_p",
        "ele_gain_m": 40.0, "ride": 7}
    monkeypatch.setattr(cy, "_load", lambda: db)
    monkeypatch.setattr(cy, "_save", lambda d: None)
    monkeypatch.setattr(sa, "_geometry", lambda d, p: (geo, {}))
    monkeypatch.setattr(sa, "_ranked", lambda d, seg, before: {})
    monkeypatch.setattr(sa, "_ui", lambda *a, **k: None)
    got = sa.a_create_segment("create_segment", {"name": "w_new climb", "ride": 7, "from_km": 1, "to_km": 2})
    assert got["ok"] and got["distance_m"] == 900.0, got
    new = db["segments"][-1]
    assert runtime_ids.kind_of(new["id"]) == "seg" and new["id"] == got["segment"]
    assert set(new) == {"id", "name", "distance_m", "start_lat", "start_lng", "end_lat", "end_lng", "polyline",
                        "ele_gain_m", "pr_time_sec", "pr_session_id", "pr_at", "attempts", "source", "created_at", "ride"}


def test_integer_ids_never_also_offer_a_position():
    """The protocol validator refuses a collection whose ids are counters (`legacy: <counter>`) and that declares
    `named_by: number`: «3» would be both row 3 and the third row. Every shipped manifest passes."""
    import glob
    import json
    from widgets import validator_protocol as v
    assert not [f for f in glob.glob("widgets/*/manifest.json") if v.problem(json.load(open(f)))]
    m = json.load(open("widgets/cycling/manifest.json"))
    m["protocol"]["collections"]["segments"]["named_by"].append("number")
    assert "integer ids never also offer a position" in (v.problem(m) or "")
