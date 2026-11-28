"""ONE inbox of every chat platform, and one conversation per PERSON across them (V2-955 M3).

The operator: a friend who writes on WhatsApp one day and on Telegram the next is ONE thread, every message with its
platform mark, and a reply goes by the platform he picks — the one of the last message unless he picks another.

  · two chats of the SAME single contact fold into one conversation (`p:<contactId>`), their unread summed;
  · a chat two contacts claim, or nobody's, stays its own conversation (`c:<platform>|<chatId>`);
  · a group never folds into a person, even under the person's name;
  · opening either chat shows the whole conversation, oldest first, each message keeping its platform, and the reply
    goes by the platform of the last message;
  · «para ti» is a kind of the one inbox (`show_view {kind: for_you}`), today's triage kept as a filter.
"""
from __future__ import annotations

import time

import pytest

WA, TG = "34600111222@s.whatsapp.net", "7770001"


@pytest.fixture
def world(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    from widgets import directory
    directory._WINDOW.clear(); directory._ASKED.clear()
    from widgets.contactos import data as people
    db = people.load_db()
    db["contacts"].append({"id": "odile", "kind": "person", "name": "Odile Varga", "aliases": [], "channels": [
        {"platform": "whatsapp", "chatId": WA, "handle": "+34600111222"},
        {"platform": "telegram", "chatId": TG, "handle": "@odilev"}]})
    people.store.save(people.WIDGET_ID, db)
    from widgets.mensajeria import data as msgs
    from widgets.messages import thread
    now = time.time()
    mdb = msgs.load_db()
    mdb["platforms"] = {p: {"status": "connected", "reported": True} for p in ("whatsapp", "telegram", "email")}
    mdb["chat_index"] = {
        "whatsapp": {"rows": {WA: {"chatId": WA, "name": "Odile", "kind": "person", "ts": now - 60, "unread": 1,
                                   "preview": "¿a las 7?"},
                              "g1": {"chatId": "g1", "name": "Odile Varga", "kind": "group", "ts": now - 30,
                                     "preview": "foto"}}, "complete": True},
        "telegram": {"rows": {TG: {"chatId": TG, "name": "Odile V", "kind": "person", "ts": now - 3600, "unread": 2,
                                   "preview": "el plano"}}, "complete": True}}
    t = thread._thread(mdb, "telegram", TG)
    t["msgs"] = [{"id": "t1", "dir": "in", "who": "Odile V", "body": "te paso el plano", "ts": now - 3600}]
    w = thread._thread(mdb, "whatsapp", WA)
    w["msgs"] = [{"id": "w1", "dir": "in", "who": "Odile", "body": "¿quedamos a las 7?", "ts": now - 60}]
    msgs.store.save(msgs.WIDGET_ID, mdb)
    yield people, msgs
    directory._WINDOW.clear(); directory._ASKED.clear()


def _row(inbox, key):
    return next((c for c in inbox if c["key"] == key), None)


def test_a_person_on_two_platforms_is_one_conversation(world):
    _people, msgs = world
    inbox = msgs.view_data()["inbox"]
    odile = _row(inbox, "p:odile")
    assert odile, [c["key"] for c in inbox]
    assert odile["platforms"] == ["telegram", "whatsapp"] and odile["unread"] == 3
    assert odile["name"] == "Odile Varga" and odile["last"]["platform"] == "whatsapp"
    assert not _row(inbox, f"c:whatsapp|{WA}") and not _row(inbox, f"c:telegram|{TG}"), "a folded chat is listed twice"


def test_a_group_under_her_name_never_folds_into_her(world):
    _people, msgs = world
    inbox = msgs.view_data()["inbox"]
    group = _row(inbox, "c:whatsapp|g1")
    assert group and group["kind"] == "group" and group["platforms"] == ["whatsapp"]


def test_a_chat_two_contacts_claim_stays_apart(world):
    people, msgs = world
    db = people.load_db()
    db["contacts"].append({"id": "other", "kind": "person", "name": "Odile Brandt", "aliases": [],
                           "channels": [{"platform": "telegram", "chatId": TG}]})
    people.store.save(people.WIDGET_ID, db)
    inbox = msgs.view_data()["inbox"]
    assert _row(inbox, f"c:telegram|{TG}"), "a chat in doubt between two people was folded into one of them"
    assert _row(inbox, "p:odile")["platforms"] == ["whatsapp"]


def test_her_row_opens_the_chat_of_her_last_message_and_shows_the_whole_conversation(world):
    _people, msgs = world
    row = next(c for c in msgs.view_data()["inbox"] if c["key"] == "p:odile")
    assert (row["last"]["platform"], row["last"]["chatId"]) == ("whatsapp", WA), "the row opens where she wrote last"
    out = msgs.apply_action("open", {"platform": row["last"]["platform"], "chatId": row["last"]["chatId"]})
    assert out.get("ok") is not False, out
    view = msgs.view_data()
    bodies = [(m["platform"], m["body"]) for m in view["active_items"]]
    assert bodies == [("telegram", "te paso el plano"), ("whatsapp", "¿quedamos a las 7?")], bodies
    meta = view["thread_meta"]
    assert meta["key"] == "p:odile" and meta["platforms"] == ["telegram", "whatsapp"]
    assert meta["reply_by"] == {"platform": "whatsapp", "chatId": WA}, "the route is the chat open"


def test_picking_her_other_platform_moves_the_route_and_a_reply_with_no_number_leaves_by_it(world):
    """The voice path: her thread open, the route set to Telegram, «dile que sí» (a reply that names no number) leaves
    by Telegram — the route is the open chat, server state, so the voice and the screen read the same one."""
    _people, msgs = world
    msgs.apply_action("open", {"platform": "whatsapp", "chatId": WA})
    msgs.apply_action("open", {"platform": "telegram", "chatId": TG})          # the composer's route chip
    view = msgs.view_data()
    assert view["thread_meta"]["key"] == "p:odile", "picking her other chat keeps her ONE thread"
    assert len(view["active_items"]) == 2
    out = msgs.apply_action("reply", {"text": "sí"})
    assert out.get("ok") is not False, out
    sent = (msgs.load_db().get("pending_reply") or [])[-1]
    assert (sent["platform"], str(sent["chatId"])) == ("telegram", TG), sent


def test_two_numbers_of_one_person_on_one_platform_are_one_conversation_with_two_endpoints(world):
    people, msgs = world
    db = people.load_db()
    odile = next(c for c in db["contacts"] if c["id"] == "odile")
    odile["channels"].append({"platform": "whatsapp", "chatId": "34600999888@s.whatsapp.net"})
    people.store.save(people.WIDGET_ID, db)
    m = msgs.load_db()
    m["chat_index"]["whatsapp"]["rows"]["34600999888@s.whatsapp.net"] = {
        "chatId": "34600999888@s.whatsapp.net", "name": "Odile (trabajo)", "kind": "person", "ts": time.time() - 10}
    msgs.store.save(msgs.WIDGET_ID, m)
    row = next(c for c in msgs.view_data()["inbox"] if c["key"] == "p:odile")
    assert sorted(ch["chatId"] for ch in row["chats"] if ch["platform"] == "whatsapp") == [
        "34600111222@s.whatsapp.net", "34600999888@s.whatsapp.net"], row["chats"]


def test_for_you_is_a_kind_of_the_one_inbox(world):
    _people, msgs = world
    db = msgs.load_db()
    db["items"] = [{"platform": "telegram", "chatId": TG, "messageId": "t2", "from": "Odile V", "body": "urgente",
                    "dirigido_a_mi": True, "urgencia": "alta", "ts": time.time()}]
    msgs.store.save(msgs.WIDGET_ID, db)
    out = msgs.apply_action("show_view", {"platform": "all", "kind": "for_you"})
    assert out.get("ok"), out
    assert out["result"]["kind"] == "for_you" and out["result"]["list"] == ["Odile Varga"], out["result"]


def test_open_by_her_name_and_peek_read_her_whole_conversation(world):
    """The voice reads what the screen shows: `open` by her name opens her ONE thread, and `peek` hands the brain her
    whole conversation across platforms, each message with its platform."""
    _people, msgs = world
    out = msgs.apply_action("open", {"name": "Odile Varga"})
    assert out.get("ok") is not False, out
    view = msgs.view_data()
    assert view["thread_meta"]["key"] == "p:odile" and len(view["active_items"]) == 2
    got = msgs.answer_action("peek", {"name": "Odile Varga"})["result"]
    assert [(m["platform"], m["body"]) for m in got["messages"]] == [
        ("telegram", "te paso el plano"), ("whatsapp", "¿quedamos a las 7?")], got["messages"]
    assert got["platforms"] == ["telegram", "whatsapp"] and got["name"] == "Odile Varga"


def test_what_he_wrote_moves_with_the_route(world):
    """He types with WhatsApp chosen and then picks Telegram: the box keeps his text and files — the draft moves to the
    chat now open and the old chat's is cleared. An empty box after switching is a lost message."""
    _people, msgs = world
    msgs.apply_action("open", {"platform": "whatsapp", "chatId": WA})
    msgs.apply_action("draft", {"text": "voy para allá", "files": ["up_1_plano.pdf"]})
    before = msgs.load_db()["drafts"]
    assert any(d.get("text") == "voy para allá" for d in before.values()), before
    msgs.apply_action("open", {"platform": "telegram", "chatId": TG})              # the route chip
    drafts = msgs.load_db()["drafts"]
    tg = [d for d in drafts.values() if (d.get("target") or {}).get("platform") == "telegram"]
    assert len(tg) == 1 and tg[0]["text"] == "voy para allá" and tg[0]["files"] == ["up_1_plano.pdf"], drafts
    assert not [d for d in drafts.values() if (d.get("target") or {}).get("platform") == "whatsapp"], drafts
    assert f"c:telegram:{TG}" in drafts, list(drafts)
    msgs.apply_action("open", {"platform": "whatsapp", "chatId": "g1"})            # somebody else's chat: nothing moves
    assert f"c:telegram:{TG}" in msgs.load_db()["drafts"]
