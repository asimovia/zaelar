"""A group's people from the screen, and how many a group holds as DECLARED data (V2-955 M5c-2b).

`group.max_members` is declared per platform in its catalogue entry with its source (the platform's own help pages,
URL and date): creating a group over it, or adding people past it, is refused as a fact with its number before
anything is queued — and a platform that declares none refuses nothing here. From the screen the group is named by
its id and a person by the id of their row on the group's members page: a name is never matched again, and an id the
page does not hold is refused. The outbox row of a people change carries the chat, so the Info face follows it.
"""
from __future__ import annotations

import json
import pathlib
import re
import time

import pytest

from tests.outbound_lane import his_hand  # noqa: F401 — his hand on the card

ROOT = pathlib.Path(__file__).parents[4]
WA = "120363600000020@g.us"
LID = "10000000000001@lid"


@pytest.fixture
def box(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.mensajeria import data as md
    db = md.load_db()
    db["chat_index"] = {"whatsapp": {"rows": {WA: {
        "chatId": WA, "name": "w_trip", "kind": "group", "ts": 1, "membersAt": time.time(), "membersTotal": 3,
        "members": [{"id": "5550001@lid", "name": "w_quinn", "phone": "34600000101"},
                    {"id": "5550002@lid", "name": "w_tavi", "phone": "34600000102"}]}}}}
    md.store.save(md.WIDGET_ID, db)
    monkeypatch.setattr(md._outbound, "resolve_target",
                        lambda p: {"ok": True, "to": LID, "chatId": LID, "name": str(p.get("contact")), "contactId": "c1"})
    return md


@pytest.mark.parametrize("platform, top, url, sentence", [
    ("whatsapp", 1025, "https://faq.whatsapp.com/1088878800305460", "Support two to 1,025 participants (including the group creator) per group."),
    ("telegram", 200000, "https://core.telegram.org/api/channel", "can support up to 200,000 members each."),
])
def test_each_platform_declares_how_many_a_group_holds_with_the_pages_own_sentence_its_url_and_date(platform, top, url, sentence):
    a = json.loads((ROOT / "connectors" / "catalog" / f"{platform}.json").read_text())["abilities"]
    assert a["group"]["max_members"] == top
    assert url in a["_group"] and sentence in a["_group"] and re.search(r"page read 20\d\d-\d\d-\d\d", a["_group"]), a["_group"]


def test_telegrams_figure_is_of_the_kind_of_group_this_connector_creates():
    note = json.loads((ROOT / "connectors" / "catalog" / "telegram.json").read_text())["abilities"]["_group"]
    assert "SUPERGROUP" in note and "megagroup" in note
    assert "megagroup=True" in (ROOT / "connectors" / "telegram" / "account_ops.py").read_text()


def test_no_number_of_people_is_written_in_the_cards_code():
    for f in ("groups.py", "group_edit.py", "group_info.py", "actions/groups.py", "js/groupinfo.js", "js/chats.js"):
        src = (ROOT / "widgets" / "mensajeria" / f).read_text()
        assert not re.search(r"\b(1[,.]?02[45]|200[,.]?000)\b", src), f


def test_creating_a_group_over_the_limit_is_refused_as_a_fact_before_anything_is_queued(box, monkeypatch):
    from widgets.messages import abilities
    monkeypatch.setattr(abilities, "of", lambda platform: {"group": {"max_members": 3}})
    r = box.apply_action("create_group", {"platform": "whatsapp", "name": "w_big", "members": ["w_a", "w_b", "w_c"]})
    assert r["ok"] is False and r["error"] == "too_many_members" and r["max"] == 3 and r["would_be"] == 4 and r["message"]
    assert not box.load_db().get("pending_group") and not box.load_db().get("outbox")
    assert box.apply_action("create_group", {"platform": "whatsapp", "name": "w_ok", "members": ["w_a", "w_b"]})["ok"] is True


def test_adding_people_past_the_limit_is_refused_and_removing_never_is(box, monkeypatch):
    from widgets.messages import abilities
    monkeypatch.setattr(abilities, "of", lambda platform: {"group": {"max_members": 3}})
    r = box.apply_action("add_to_group", {"group": "w_trip", "_chatId": WA, "members": ["w_ana"]})
    assert r["ok"] is False and r["error"] == "too_many_members" and r["would_be"] == 4
    assert not box.load_db().get("pending_group")
    assert box.apply_action("remove_from_group", {"group": "w_trip", "_chatId": WA, "_member_ids": ["5550002@lid"]})["ok"] is True


def test_a_platform_that_declares_no_limit_or_a_group_of_unknown_size_refuses_nothing_here(box, monkeypatch):
    from widgets.mensajeria import groups
    from widgets.messages import abilities
    top = abilities.of("whatsapp")["group"]["max_members"]
    assert groups.over_limit("whatsapp", top) is None and groups.over_limit("whatsapp", top + 1)["max"] == top
    monkeypatch.setattr(abilities, "of", lambda platform: {"group": {}})
    assert groups.over_limit("whatsapp", 10 ** 9) is None
    monkeypatch.setattr(abilities, "of", lambda platform: {"group": {"max_members": 3}})
    db = box.load_db()
    db["chat_index"]["whatsapp"]["rows"][WA].pop("membersTotal")
    box.store.save(box.WIDGET_ID, db)
    assert box.apply_action("add_to_group", {"group": "w_trip", "_chatId": WA, "members": ["w_ana"]})["ok"] is True, "unknown: the platform answers"


def test_from_the_screen_the_group_and_the_person_are_named_by_id(box):
    r = box.apply_action("remove_from_group", {"group": "w_trip", "_chatId": WA, "_member_ids": ["5550002@lid"]})
    assert r["ok"] is True and r["result"]["members"] == ["w_tavi"], r
    order = box.load_db()["pending_group"][-1]
    assert order["op"] == "remove" and order["chatId"] == WA
    assert order["members"] == [{"to": "34600000102", "chatId": "5550002@lid", "name": "w_tavi", "contactId": ""}]
    row = box.load_db()["outbox"][-1]
    assert (row["kind"], row["chatId"]) == ("group", WA), "the Info face follows this change by its chat"


@pytest.mark.parametrize("payload, why", [({"group": "w_trip", "_chatId": WA, "_member_ids": ["5559999@lid"]}, "5559999@lid"),
                                          ({"group": "w_trip", "_chatId": "5550001@s.whatsapp.net", "_member_ids": ["5550002@lid"]}, "not the group named"),
                                          ({"group": "w_trip", "_chatId": WA}, "members")])
def test_an_id_the_page_does_not_hold_or_a_chat_that_is_no_group_of_his_is_refused(box, payload, why):
    from widgets import contract
    r = box.apply_action("remove_from_group", payload)
    assert r["ok"] is False and why in r["error"] and not box.load_db().get("pending_group")
    assert why in contract.would_refuse("mensajeria", "remove_from_group", payload)["error"]


def test_what_the_screen_sends_for_a_people_change_passes_the_servers_own_contract():
    from widgets import contract
    for act, payload in (("remove_from_group", {"group": "w_trip", "_chatId": WA, "platform": "whatsapp", "_member_ids": ["5550002@lid"]}),
                         ("add_to_group", {"group": "w_trip", "_chatId": WA, "platform": "whatsapp", "members": ["w_ana"]})):
        assert contract.guard("mensajeria", act, payload) is None, (act, contract.guard("mensajeria", act, payload))


def test_removing_is_admin_only_as_declared_and_adding_is_the_platforms_to_answer(box):
    from widgets.messages import abilities
    assert "remove" in abilities.of("whatsapp")["group"]["admin_only"] and "add" not in abilities.of("whatsapp")["group"]["admin_only"]
    db = box.load_db()
    db["chat_index"]["whatsapp"]["rows"][WA]["members"].append({"id": "9@lid", "name": "me", "admin": "", "me": True})
    box.store.save(box.WIDGET_ID, db)
    r = box.apply_action("remove_from_group", {"group": "w_trip", "_chatId": WA, "_member_ids": ["5550002@lid"]})
    assert r["ok"] is False and r["error"] == "not_admin" and not box.load_db().get("pending_group")
    assert box.apply_action("add_to_group", {"group": "w_trip", "_chatId": WA, "members": ["w_ana"]})["ok"] is True


def test_groups_that_share_a_name_are_asked_which_for_a_people_change_too(box):
    db = box.load_db()
    twin = "120363700000002@g.us"
    db["chat_index"]["whatsapp"]["rows"][twin] = {"chatId": twin, "name": "w_trip", "kind": "group", "ts": 2}
    box.store.save(box.WIDGET_ID, db)
    r = box.apply_action("remove_from_group", {"group": "w_trip", "members": ["w_ana"]})
    assert r["ok"] is False and r.get("asks") == "which" and len(r["candidates"]) == 2


def test_the_sheet_asks_the_removes_own_question_naming_the_person_as_found(box):
    db = box.load_db()
    db["active_chat"] = {"platform": "whatsapp", "chatId": WA, "tab": "members"}
    box.store.save(box.WIDGET_ID, db)
    q = box.apply_action("open", {"tab": "info", "ask": {"act": "remove_from_group",
                                                          "payload": {"group": "w_trip", "_chatId": WA, "_member_ids": ["5550002@lid"]}}})["group_ask"]["question"]
    assert "w_tavi" in q and "w_trip" in q
