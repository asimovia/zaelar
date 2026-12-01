"""The conversation with a PERSON opens whether or not one exists yet, and an empty one leaves nothing (V2-955 M5c-2c).

`open {contact}` is resolved by the door every send uses, so «which one?», an unknown name and a channel that is
down are said exactly as a send says them. A conversation that exists is opened as any other. One that does not is
only the pointer to what he is looking at: no thread, no row of the list, nothing else in the store — open and back
leave the store as it was. From a group's members page his HAND may name a row by its id; the voice, a worker or
any other road may not, and an id the page does not hold is refused.
"""
from __future__ import annotations

import copy
import json
import pathlib
import time

import pytest

from tests.outbound_lane import his_hand  # noqa: F401 — his hand on the card

ROOT = pathlib.Path(__file__).parents[4]
TG_GROUP = "-100600000311"


@pytest.fixture
def box(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.mensajeria import data as md
    db = md.load_db()
    db.setdefault("platforms", {})["telegram"] = {"status": "connected"}
    db["chat_index"] = {"telegram": {"rows": {
        TG_GROUP: {"chatId": TG_GROUP, "name": "t_trip", "kind": "group", "ts": 2, "membersAt": time.time(),
                   "members": [{"id": "5550002", "name": "w_tavi", "handle": "w_tavi"}]},
        "5550009": {"chatId": "5550009", "name": "w_old friend", "kind": "person", "ts": 1}}}}
    md.store.save(md.WIDGET_ID, db)

    def resolve(p, **how):
        assert how == {"sending": False} and "text" not in p, "the READ half of the send's door: no message invented"
        who = str(p.get("contact") or "")
        if who == "w_ana":
            return {"ok": True, "platform": "telegram", "to": "5550001", "chatId": "5550001", "name": "w_ana", "contactId": "c1"}
        if who == "w_old friend":
            return {"ok": True, "platform": "telegram", "to": "5550009", "chatId": "5550009", "name": "w_old friend", "contactId": "c9"}
        if who == "w_two":
            return {"ok": False, "say": "widgets.messages.refusal_which_person", "candidates": ["w_two a", "w_two b"],
                    "slot": "contact", "error": "two contacts fit"}
        return {"ok": False, "say": "widgets.messages.refusal_unknown_person", "error": f"no tengo a «{who}»"}
    monkeypatch.setattr(md._outbound, "resolve_target", resolve)
    md.view_data()                 # reading the card asks its platforms for their lists once: before any baseline
    return md


def _kept(md):
    """Everything the store holds but the pointer to what he is looking at."""
    db = copy.deepcopy(md.load_db())
    db.pop("active_chat", None)
    db.pop("updated", None)
    return db


def test_a_person_with_no_conversation_opens_empty_and_only_the_pointer_is_written(box):
    before = _kept(box)
    r = box.apply_action("open", {"contact": "w_ana"})
    assert r.get("ok") is not False
    assert r["active_chat"]["chatId"] == "5550001" and r["thread_meta"]["name"] == "w_ana" and r["active_items"] == []
    assert _kept(box) == before, "no thread, no row, nothing but the pointer"
    assert "telegram|5550001" not in (box.load_db().get("threads") or {})
    assert all(c.get("chatId") != "5550001" for c in r.get("inbox") or []), "an empty conversation is not a row of his list"


def test_it_stays_open_until_he_leaves_and_leaving_leaves_the_store_as_it_was(box):
    whole = copy.deepcopy(box.load_db())
    box.apply_action("open", {"contact": "w_ana"})
    assert box.view_data()["active_chat"]["chatId"] == "5550001" and box.view_data()["active_chat"]["chatId"] == "5550001"
    box.apply_action("close", {})
    after = box.load_db()
    for db in (whole, after):
        db.pop("updated", None)
    assert after == whole, "open → back: the inbox and the store are as before"


def test_disarmed_without_the_fresh_mark_the_view_closes_it_by_itself(box):
    box.apply_action("open", {"contact": "w_ana"})
    db = box.load_db()
    db["active_chat"].pop("fresh")
    box.store.save(box.WIDGET_ID, db)
    assert box.view_data().get("active_chat") is None


def test_a_person_with_a_conversation_opens_that_one(box):
    r = box.apply_action("open", {"contact": "w_old friend"})
    assert r["active_chat"]["chatId"] == "5550009" and "fresh" not in box.load_db()["active_chat"]


@pytest.mark.parametrize("who, say", [("w_two", "refusal_which_person"), ("w_nobody", "refusal_unknown_person")])
def test_a_name_that_fits_several_or_nobody_is_said_as_a_send_says_it_and_nothing_opens(box, who, say):
    whole = _kept(box)
    r = box.apply_action("open", {"contact": who})
    assert r["ok"] is False and r["say"].endswith(say) and r["message"]
    assert box.load_db().get("active_chat") is None and _kept(box) == whole


def test_two_namesakes_then_his_answer_opens_that_one_and_no_question_of_a_send_is_left(box, monkeypatch):
    """Through the REAL resolver: `open` asks «which one?» as its own refusal. The send flow's note of who was asked
    about is not left, so his next words can never answer a send nobody ordered — and nothing is queued."""
    from widgets import directory
    from widgets.messages.outbound import targets
    people = [{"id": "c7", "name": "w_two a"}, {"id": "c8", "name": "w_two b"}]
    asked: list = []
    monkeypatch.setattr(box._outbound, "resolve_target", targets.resolve_target)
    monkeypatch.setattr(targets, "_resolve_recipient", lambda who, want="": [c for c in people if who in c["name"]])
    monkeypatch.setattr(targets, "connected_platforms", lambda *a, **k: {"telegram"})
    monkeypatch.setattr(directory, "asked", lambda *a, **k: asked.append(a))
    channel = lambda c, *a, **k: {"platform": "telegram", "handle": "@" + c["id"], "chatId": ""}   # noqa: E731
    monkeypatch.setattr(directory, "channel_for", channel)
    monkeypatch.setattr(directory, "channels", lambda c: [channel(c)])
    whole = _kept(box)
    r = box.apply_action("open", {"contact": "w_two"})
    assert r["ok"] is False and r["say"].endswith("refusal_which_person") and r["candidates"] == ["w_two a", "w_two b"]
    assert asked == [], "an `open` leaves no ask of a send"
    assert box.load_db().get("active_chat") is None and _kept(box) == whole
    opened = box.apply_action("open", {"contact": "w_two b"})
    assert opened.get("ok") is not False and opened["active_chat"]["chatId"] == "@c8" and opened["thread_meta"]["name"] == "w_two b"
    db = box.load_db()
    assert not db.get("pending_send") and not db.get("pending_reply") and not db.get("outbox") and asked == []
    targets.resolve_target({"contact": "w_two", "text": "hola"})
    assert len(asked) == 1, "a SEND still leaves its question: the read half is the only one that does not"


def test_no_message_is_invented_to_look_someone_up():
    src = (ROOT / "widgets" / "mensajeria" / "person.py").read_text()
    assert "sending=False" in src and '"text"' not in src and "·" not in src.split('"""', 2)[2]


def test_what_he_then_sends_is_a_first_message_to_that_person(box):
    from widgets.mensajeria import card_send, person
    box.apply_action("open", {"contact": "w_ana"})
    db = box.load_db()
    target, refusal = card_send.check(db, {"chat": {"platform": "telegram", "chatId": "5550001"}, "text": "hola"})
    assert refusal is None and (target["platform"], str(target["chatId"])) == ("telegram", "5550001")
    assert person.first_send(db, target) == {"platform": "telegram", "to": "5550001", "chatId": "5550001", "name": "w_ana", "contactId": "c1"}
    assert person.first_send(db, {"platform": "telegram", "chatId": "5550009"}) is None, "another chat is an ordinary reply"


# ── a member's row, by his hand only ────────────────────────────────────────────────────────────────────────────

def _in_the_group(md):
    db = md.load_db()
    db["active_chat"] = {"platform": "telegram", "chatId": TG_GROUP, "tab": "members"}
    md.store.save(md.WIDGET_ID, db)


def test_his_hand_opens_the_conversation_with_a_member_of_the_group_he_has_open(box):
    _in_the_group(box)
    r = box.apply_action("open", {"_memberId": "5550002"})
    assert r.get("ok") is not False and r["active_chat"]["chatId"] == "5550002" and r["thread_meta"]["name"] == "w_tavi"


def test_no_other_road_may_name_a_person_by_an_id(box):
    from connectors import exit as door
    from widgets.messages.outbound import lane
    _in_the_group(box)
    for road in (door.WORKER, door.MANDATE):
        token = lane._lane.set(road)
        try:
            r = box.apply_action("open", {"_memberId": "5550002"})
        finally:
            lane._lane.reset(token)
        assert r["ok"] is False and r["message"], road
    assert box.load_db()["active_chat"]["chatId"] == TG_GROUP


@pytest.mark.parametrize("member, in_group", [("5559999", True), ("5550002", False)])
def test_an_id_the_open_groups_page_does_not_hold_is_refused(box, member, in_group):
    if in_group:
        _in_the_group(box)
    r = box.apply_action("open", {"_memberId": member})
    assert r["ok"] is False and r["message"]


def test_the_act_declares_the_person_and_the_screens_call_passes_the_contract():
    from widgets import contract
    man = json.loads((ROOT / "widgets" / "mensajeria" / "manifest.json").read_text())
    assert "contact" in man["actions"]["open"]["payload"] and "_memberId" not in json.dumps(man["actions"]["open"])
    for payload in ({"contact": "w_ana"}, {"_memberId": "5550002"}):
        assert contract.guard("mensajeria", "open", payload) is None


def test_the_words_he_hears_are_in_both_language_packs():
    for lang in ("es", "en"):
        ui = json.loads((ROOT / "i18n" / "genesis" / lang / "ui.json").read_text())
        assert ui.get("widgets.mensajeria.person_not_here"), lang
