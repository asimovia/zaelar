"""«Nuevo chat» lists HIS CONTACTS as a face of the list, a page at a time, searched on the server (V2-955 M5c-2c-2).

The people are the directory's own, closest first; listed are the ones he can be written to now (a channel on a chat
platform whose link is up) and the rest are one number, never greyed rows. A search or one more page answers with
the face alone, and an act that changes nothing writes nothing. Choosing a person is the existing `open`, by the row
he chose — never his name read again. On his screen a row may carry a handle; what the brain reads of the face is
that it is open, how many and what he searches — never a row.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from tests.outbound_lane import his_hand  # noqa: F401 — his hand on the card

ROOT = pathlib.Path(__file__).parents[4]


def _person(i, platform="telegram"):
    return {"id": f"c{i}", "name": f"w_person {i:02d}", "channels": [{"platform": platform, "handle": f"@w_handle{i:02d}", "chatId": ""}]}


@pytest.fixture
def box(tmp_path, monkeypatch):
    from widgets import directory, store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.mensajeria import data as md
    people = [_person(i) for i in range(60)] + [_person(100 + i, "whatsapp") for i in range(3)] + [{"id": "c200", "name": "w_no channel"}]
    people[7]["name"] = "w_Ánna Roca"
    monkeypatch.setattr(directory, "_contacts", lambda: [dict(c) for c in people])
    from widgets.messages.outbound import targets
    monkeypatch.setattr(targets, "connected_platforms", lambda db=None: {"telegram"})
    seen: list = []

    def resolve(p, **how):
        seen.append((dict(p), how))
        return {"ok": True, "platform": "telegram", "to": "@w_handle07", "chatId": "", "name": "w_Ánna Roca", "contactId": "c7"}
    monkeypatch.setattr(md._outbound, "resolve_target", resolve)
    md.view_data()
    md.seen = seen
    md.tmp = tmp_path
    return md


def _files(md):
    return {f.name: f.read_bytes() for f in pathlib.Path(md.tmp).rglob("*") if f.is_file()}


def test_the_face_is_one_page_of_who_he_can_write_to_now_and_the_rest_are_a_number(box):
    r = box.apply_action("show_view", {"new": "chat"})
    f = r["new_chat"]
    assert f["mode"] == "chat" and len(f["rows"]) == 50 and f["total"] == 60 and f["more"] is True and f["matched"] is None
    assert f["unreachable"] == 4, "three whose only channel is down and one with none: a number, never greyed rows"
    assert set(f["rows"][0]) == {"id", "name", "platforms", "sub"} and f["rows"][0]["platforms"] == ["telegram"]
    assert all(row["id"] not in ("c100", "c200") for row in f["rows"])


def test_a_search_and_one_more_page_answer_with_the_face_alone_and_nothing_changed_writes_nothing(box):
    box.apply_action("show_view", {"new": "chat"})
    r = box.apply_action("show_view", {"search": "anna"})
    assert set(r) == {"ok", "new_chat"}, "the face alone, never the whole card again"
    assert [row["name"] for row in r["new_chat"]["rows"]] == ["w_Ánna Roca"] and r["new_chat"]["matched"] == 1, "accents and case aside"
    before = _files(box)
    again = box.apply_action("show_view", {"search": "anna"})
    assert again["new_chat"]["matched"] == 1 and _files(box) == before
    box.apply_action("show_view", {"search": ""})
    more = box.apply_action("show_view", {"more": True})
    assert len(more["new_chat"]["rows"]) == 60 and more["new_chat"]["more"] is False


def test_choosing_a_person_is_the_existing_open_by_the_row_he_chose(box):
    box.apply_action("show_view", {"new": "chat"})
    r = box.apply_action("open", {"_contactId": "c7"})
    payload, how = box.seen[-1]
    assert payload["contact_id"] == "c7" and how == {"sending": False}, "the row, never his name read again"
    assert r["active_chat"]["chatId"] == "@w_handle07" and r["new_chat"] is None and "picker" not in box.load_db()


def test_opening_any_conversation_leaves_it_and_back_is_his_inbox(box):
    db = box.load_db()
    db["chat_index"] = {"telegram": {"rows": {"5550009": {"chatId": "5550009", "name": "w_old friend", "kind": "person", "ts": 1}}}}
    box.store.save(box.WIDGET_ID, db)
    box.apply_action("show_view", {"new": "chat"})
    box.apply_action("open", {"platform": "telegram", "chatId": "5550009"})
    assert "picker" not in box.load_db()
    back = box.apply_action("close", {})
    assert back.get("new_chat") is None and back.get("active_chat") is None


def test_a_restart_of_the_engine_does_not_leave_it_standing_where_his_inbox_should_be(box, monkeypatch):
    from widgets.mensajeria import picker
    box.apply_action("show_view", {"new": "chat"})
    assert box.view_data()["new_chat"] is not None and box.load_db()["picker"]["run"] == picker.RUN
    monkeypatch.setattr(picker, "RUN", "another run of the engine")
    assert box.view_data()["new_chat"] is None, "the face left open by a run that ended is not shown"
    fresh = box.apply_action("show_view", {"new": "chat"})
    assert fresh["new_chat"]["q"] == "" and box.load_db()["picker"]["run"] == "another run of the engine"


@pytest.mark.parametrize("leave", [{"new": ""}, {"platform": "all"}])
def test_closing_it_or_any_other_list_view_leaves_it(box, leave):
    box.apply_action("show_view", {"new": "chat"})
    r = box.apply_action("show_view", leave)
    assert "picker" not in box.load_db() and not (r.get("new_chat"))


def test_what_the_brain_reads_is_that_it_is_open_and_how_many_never_a_row(box):
    from loguru import logger
    from widgets.mensajeria import picker
    lines: list = []
    sink = logger.add(lambda m: lines.append(str(m)), level="DEBUG")
    try:
        box.apply_action("show_view", {"new": "chat"})
        box.apply_action("show_view", {"search": "anna"})
        box.apply_action("show_view", {"more": True})
        box.read_query("¿qué hay en pantalla?")
    finally:
        logger.remove(sink)
    said_in_logs = "".join(lines)
    assert "w_handle" not in said_in_logs and "Roca" not in said_in_logs and "w_person" not in said_in_logs, "no log line carries a row"
    face = picker.face(box.load_db())
    assert face["rows"][0]["sub"] == "@w_handle07", "on HIS screen: what tells two namesakes apart"
    said = picker.describe(face)
    assert "60" in said and "anna" in said and "w_handle" not in said and "Roca" not in said
    man = json.loads((ROOT / "widgets" / "mensajeria" / "manifest.json").read_text())
    assert set(man["state"]["report"]) == {"thread_open", "screen", "kind", "platform", "folder", "tab"}, "no field of the report can carry a row"
    assert "w_handle" not in json.dumps(box.facts({"platform": "all"}, {}, box.load_db()))


def test_the_list_is_the_directorys_own_and_this_widget_reads_no_other_store():
    src = (ROOT / "widgets" / "mensajeria" / "picker.py").read_text()
    assert "book.people()" in src and ".contactos" not in src and "import contactos" not in src and "load_db" not in src


def test_the_act_declares_the_face_and_what_the_screen_sends_passes_the_contract():
    from widgets import contract
    man = json.loads((ROOT / "widgets" / "mensajeria" / "manifest.json").read_text())
    assert {"new", "search", "more"} <= set(man["actions"]["show_view"]["payload"])
    for act, payload in (("show_view", {"new": "chat"}), ("show_view", {"search": "an"}), ("show_view", {"more": True}),
                         ("show_view", {"new": ""}), ("open", {"_contactId": "c7"})):
        assert contract.guard("mensajeria", act, payload) is None, (act, payload)


# ── what he typed is an address that is no contact ──────────────────────────────────────────────────────────────

def test_an_address_nobody_of_his_has_is_offered_once_per_connected_platform_whose_shape_it_is(box, monkeypatch):
    from widgets.messages.outbound import targets
    monkeypatch.setattr(targets, "connected_platforms", lambda db=None: {"telegram", "whatsapp"})
    box.apply_action("show_view", {"new": "chat"})
    f = box.apply_action("show_view", {"search": "600 111 222"})["new_chat"]
    assert f["rows"] == [] and f["addresses"] == [{"platform": "telegram", "address": "600 111 222"},
                                                  {"platform": "whatsapp", "address": "600 111 222"}]
    handle = box.apply_action("show_view", {"search": "@w_someone"})["new_chat"]
    assert handle["addresses"] == [{"platform": "telegram", "address": "@w_someone"}], "a handle is one platform's shape"
    assert box.apply_action("show_view", {"search": "person 01"})["new_chat"]["addresses"] == [], "a name is a name"
    assert box.apply_action("show_view", {"search": "zzzz"})["new_chat"]["addresses"] == []
    monkeypatch.setattr(targets, "connected_platforms", lambda db=None: {"telegram"})
    assert [a["platform"] for a in box.apply_action("show_view", {"search": "600 111 222"})["new_chat"]["addresses"]] == ["telegram"]


def test_his_hand_opens_the_empty_conversation_by_that_address_and_its_first_message_opens_one(box):
    box.apply_action("show_view", {"new": "chat"})
    r = box.apply_action("open", {"_address": "600 111 222", "platform": "telegram"})
    assert r.get("ok") is not False and r["active_chat"]["chatId"] == "600 111 222" and r["thread_meta"]["name"] == "600 111 222"
    db = box.load_db()
    db.setdefault("platforms", {})["telegram"] = {"status": "connected"}
    box.store.save(box.WIDGET_ID, db)
    sent = box.apply_action("send_draft", {"chat": {"platform": "telegram", "chatId": "600 111 222"}, "text": "hola", "ref": "r1"})
    assert sent.get("ok") is not False
    db = box.load_db()
    assert [(o["to"], o["chatId"]) for o in db["pending_send"]] == [("600 111 222", "")] and not db.get("pending_reply")


@pytest.mark.parametrize("payload", [{"_address": "600 111 222", "platform": "whatsapp"},      # that link is not up
                                     {"_address": "w_not an address", "platform": "telegram"},  # not that platform's shape
                                     {"_address": "600 111 222", "platform": ""}])
def test_an_address_that_is_not_that_platforms_shape_or_whose_link_is_down_is_refused(box, payload):
    r = box.apply_action("open", payload)
    assert r["ok"] is False and r["message"] and box.load_db().get("active_chat") is None


def test_no_other_road_opens_a_conversation_by_an_address(box):
    from connectors import exit as door
    from widgets.messages.outbound import lane
    token = lane._lane.set(door.WORKER)
    try:
        r = box.apply_action("open", {"_address": "600 111 222", "platform": "telegram"})
    finally:
        lane._lane.reset(token)
    assert r["ok"] is False and box.load_db().get("active_chat") is None


def test_the_voices_sends_are_exactly_as_before_the_shapes_were_declared(monkeypatch):
    """Measured before declaring them, and pinned: a number or a handle that is no contact is refused as unknown
    whether or not the channel is named; a mail address is still enough by itself. A shape declared `by_hand_only`
    is never taken from words — so no platform is ever «the first that matches» for one."""
    from widgets import directory
    from widgets.messages import abilities
    from widgets.messages.outbound import targets
    monkeypatch.setattr(directory, "_contacts", lambda: [])
    monkeypatch.setattr(targets, "connected_platforms", lambda db=None: {"whatsapp", "telegram", "email"})
    for payload in ({"contact": "600111222", "text": "llego tarde"}, {"contact": "600111222", "channel": "whatsapp", "text": "llego tarde"},
                    {"contact": "+34 600 111 222", "channel": "telegram", "text": "hola"}, {"contact": "@w_someone", "channel": "telegram", "text": "hola"},
                    {"contact": "@w_someone", "text": "hola"}):
        r = targets.resolve_target(payload)
        assert r["ok"] is False and r["say"] == "widgets.messages.refusal_unknown_person", payload
    mail = targets.resolve_target({"contact": "w_x@example.org", "text": "hola"})
    assert mail["ok"] is True and mail["platform"] == "email"
    assert targets._address_platform("600111222") == "" and targets._address_platform("@w_someone") == ""
    assert abilities.address("whatsapp")[1] is True and abilities.address("telegram")[1] is True and abilities.address("email")[1] is False


def test_disarmed_reading_the_shape_without_its_flag_a_spoken_number_would_leave(monkeypatch):
    from widgets import directory
    from widgets.messages import abilities
    from widgets.messages.outbound import targets
    monkeypatch.setattr(directory, "_contacts", lambda: [])
    monkeypatch.setattr(targets, "connected_platforms", lambda db=None: {"whatsapp", "telegram", "email"})
    real = abilities.address
    monkeypatch.setattr(abilities, "address", lambda p: (real(p)[0], False))
    assert targets.resolve_target({"contact": "600111222", "text": "llego tarde"})["ok"] is True


def test_the_rule_names_no_platform_in_the_widget_or_in_the_send_door():
    for f in ("widgets/mensajeria/picker.py", "widgets/mensajeria/person.py", "widgets/messages/abilities.py", "widgets/mensajeria/js/newchat.js"):
        src = (ROOT / f).read_text().lower()
        assert "whatsapp" not in src and "telegram" not in src, f
    door = (ROOT / "widgets" / "messages" / "outbound" / "targets.py").read_text()
    fn = door[door.index("def _address_platform("):door.index("def _directory(")]
    assert "whatsapp" not in fn.lower() and "telegram" not in fn.lower() and "by_hand_only" in fn


# ── «Nuevo grupo»: after «Crear» he lands in the group, or is back on the face with the reason ──────────────────

def _echo(md, chats=None, failed=None):
    from widgets.mensajeria import owner
    o = owner._Owner.__new__(owner._Owner)
    o._chats_sub = o._failed_sub = object()
    o._drain = lambda sub: [chats] if chats is not None else [failed]
    (o._apply_chats if chats is not None else o._apply_send_failures)()


def _ordered(md, monkeypatch):
    from widgets.mensajeria.actions import groups
    monkeypatch.setattr(groups, "_resolve_members", lambda platform, members, payload: (
        [{"to": f"@w_{m}", "chatId": "", "name": str(m), "contactId": str(m)} for m in members], []))
    md.apply_action("show_view", {"new": "group"})
    r = md.apply_action("create_group", {"platform": "telegram", "name": "w_trip", "members": ["c1", "c2"], "_open": True})
    assert r["ok"] is True, r
    return r["result"]["ref"]


def test_the_echo_of_a_group_made_from_the_face_lands_him_in_its_conversation(box, monkeypatch):
    ref = _ordered(box, monkeypatch)
    waiting = box.view_data()["new_chat"]["creating"]
    assert (waiting["ref"], waiting["state"]) == (ref, "queued") and 0 < waiting["wait_s"] <= 120, "he waits on the face, told for how long at most"
    _echo(box, chats={"platform": "telegram", "chats": [{"chatId": "-100777", "name": "w_trip", "kind": "group", "ts": 9, "ref": ref}]})
    view = box.view_data()
    assert view["active_chat"]["chatId"] == "-100777" and view["new_chat"] is None and "picker" not in box.load_db()
    assert view["group"]["name"] == "w_trip" and view["group"]["tab"] == "chat", "in the new group, on its conversation"


def test_a_group_the_platform_refuses_brings_the_face_back_with_the_reason(box, monkeypatch):
    ref = _ordered(box, monkeypatch)
    _echo(box, failed={"platform": "telegram", "ref": ref, "reason": "Telegram refused to create it"})
    view = box.view_data()
    assert view.get("active_chat") is None and view["new_chat"]["mode"] == "group"
    assert view["new_chat"]["creating"] == {"ref": ref, "state": "failed", "reason": "Telegram refused to create it"}
    again = box.apply_action("show_view", {"new": "group"})
    assert again["new_chat"]["creating"] is None, "opened anew, the face carries no order of before"


def test_the_wait_for_the_group_has_an_end_and_it_is_said_as_unconfirmed_not_as_failed(box, monkeypatch):
    """No echo and no refusal ever comes (the connector down, the order lost): past the outbox's own wait the face
    says nothing confirmed it — a group that may exist is never called a failure — and he is not left waiting."""
    from widgets.messages import sent
    ref = _ordered(box, monkeypatch)
    db = box.load_db()
    next(r for r in db["outbox"] if r["ref"] == ref)["at"] -= sent.OUTBOX_STALE_S + 1
    box.store.save(box.WIDGET_ID, db)
    got = box.view_data()["new_chat"]["creating"]
    assert got == {"ref": ref, "state": "unconfirmed", "reason": ""}
    _echo(box, chats={"platform": "telegram", "chats": [{"chatId": "-100777", "name": "w_trip", "kind": "group", "ts": 9, "ref": ref}]})
    assert box.view_data()["active_chat"]["chatId"] == "-100777", "an echo that comes late still lands him in it"


def test_an_echo_that_is_not_this_faces_order_opens_nothing(box, monkeypatch):
    _ordered(box, monkeypatch)
    _echo(box, chats={"platform": "telegram", "chats": [{"chatId": "-100888", "name": "w_other", "kind": "group", "ts": 9, "ref": "r-else"}]})
    assert box.load_db().get("active_chat") is None and box.view_data()["new_chat"] is not None
    box.apply_action("show_view", {"new": ""})          # he left the face before the echo
    r = box.apply_action("create_group", {"platform": "telegram", "name": "w_voice", "members": ["c1"]})
    _echo(box, chats={"platform": "telegram", "chats": [{"chatId": "-100999", "name": "w_voice", "kind": "group", "ts": 9, "ref": r["result"]["ref"]}]})
    assert box.load_db().get("active_chat") is None, "a group made by voice opens nothing by itself"


def test_the_last_person_the_platform_takes_is_accepted_and_one_more_is_refused(box, monkeypatch):
    """The declared limit counts him: with a limit of three, two people are a group of three (accepted) and three
    are four (refused) — the number the face withholds «Crear» at."""
    from widgets.mensajeria.actions import groups
    from widgets.messages import abilities
    real = abilities.of("telegram")
    monkeypatch.setattr(abilities, "of", lambda platform: {**real, "group": {**real["group"], "max_members": 3}})
    monkeypatch.setattr(groups, "_resolve_members", lambda platform, members, payload: (
        [{"to": f"@w_{m}", "chatId": "", "name": str(m), "contactId": str(m)} for m in members], []))
    ok = box.apply_action("create_group", {"platform": "telegram", "name": "w_three", "members": ["c1", "c2"]})
    no = box.apply_action("create_group", {"platform": "telegram", "name": "w_four", "members": ["c1", "c2", "c3"]})
    assert ok["ok"] is True and no["ok"] is False and no["error"] == "too_many_members" and (no["max"], no["would_be"]) == (3, 4)
