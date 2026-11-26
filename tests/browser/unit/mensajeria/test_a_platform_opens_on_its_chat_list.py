"""A messaging platform opens on its CHAT LIST, the first screen of the real app (widgets/mensajeria/chatlist.py).

Entering WhatsApp or Telegram showed only what triage kept, so an account with a hundred conversations and
nothing unread opened on an empty card. The list is now its own thing: the connector hands pages of chats over
`msg.chats`, the widget keeps them in `chat_index`, shows what moved in the recent window and walks back a page
at a time, and a chat opened from it fetches its own messages.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pytest

from connectors.messaging import store as msgstore
from widgets import store as wstore
from widgets.mensajeria import chatlist, data


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    from nucleo import consent
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    consent._reset_for_tests()
    db = data.load_db()
    db.setdefault("platforms", {})["telegram"] = {"status": "connected"}
    db["platforms"]["whatsapp"] = {"status": "connected"}
    wstore.save("mensajeria", db)
    yield
    consent._reset_for_tests()


def _page(platform, rows, *, before=None, next_before=None, complete=False):
    msgstore.add_chats(platform, {"chats": rows, "before": before, "nextBefore": next_before,
                                  "complete": complete})


def _chat(cid, hours_ago, **kw):
    return {"chatId": cid, "name": kw.pop("name", cid), "kind": kw.pop("kind", "person"),
            "ts": time.time() - hours_ago * 3600, "unread": kw.pop("unread", 0), **kw}


def _asks(platform="telegram"):
    """Reading the card asks every connected platform (`chatlist.refresh`); these cases follow one platform."""
    return [o for o in data.load_db().get("pending_chats") or [] if o.get("platform") == platform]


def test_entering_a_platform_asks_its_first_page_once():
    data.apply_action("show_view", {"platform": "telegram"})
    assert _asks() == [{"platform": "telegram", "before": None, "limit": chatlist.PAGE}]
    data.apply_action("show_view", {"platform": "telegram"})
    assert len(_asks()) == 1, "an ask still in flight must not be queued twice"
    data.apply_action("show_view", {"platform": "email"})
    assert len(_asks()) == 1, "email has no chat list"


def test_the_list_shows_the_recent_window_newest_first_and_never_an_empty_screen():
    rows = [_chat(f"c{i}", hours_ago=i * 10) for i in range(30)]          # c0..c7 inside 72 h
    _page("telegram", rows, next_before=rows[-1]["ts"])
    v = data.view_data()["chat_list"]["telegram"]
    ids = [r["chatId"] for r in v["rows"]]
    assert ids == [f"c{i}" for i in range(chatlist.MIN_SHOWN)], "8 recent ones, topped up to MIN_SHOWN"
    assert v["more"] and not v["complete"]

    _page("whatsapp", [_chat("old", hours_ago=500)], complete=True)
    w = data.view_data()["chat_list"]["whatsapp"]
    assert [r["chatId"] for r in w["rows"]] == ["old"], "a quiet week still shows the latest chats"
    assert not w["more"]


def test_load_more_walks_back_and_asks_the_connector_when_the_index_runs_short():
    rows = [_chat(f"c{i}", hours_ago=100 + i) for i in range(25)]
    _page("telegram", rows, next_before=rows[-1]["ts"])
    data.apply_action("show_view", {"platform": "telegram"})          # answered just now: no refresh ask
    assert _asks() == []
    r = data.apply_action("chats_more", {"platform": "telegram"})
    assert r["ok"] and len(data.view_data()["chat_list"]["telegram"]["rows"]) == 25
    assert _asks() == [{"platform": "telegram", "before": rows[-1]["ts"], "limit": chatlist.PAGE}], \
        "fewer than a page left in the index: the next page is asked with the connector's cursor"


def test_refreshing_the_first_page_keeps_the_deeper_cursor():
    first = [_chat(f"a{i}", hours_ago=i) for i in range(20)]
    _page("telegram", first, next_before=first[-1]["ts"])
    second = [_chat(f"b{i}", hours_ago=100 + i) for i in range(20)]
    _page("telegram", second, before=first[-1]["ts"], next_before=second[-1]["ts"])
    _page("telegram", first[:5], next_before=first[4]["ts"])            # entering again refreshed page one
    idx = data.load_db()["chat_index"]["telegram"]
    assert idx["cursor"] == second[-1]["ts"]
    _page("telegram", [], before=second[-1]["ts"], complete=True)
    assert data.load_db()["chat_index"]["telegram"]["complete"]
    assert data.apply_action("chats_more", {"platform": "telegram"})["result"]["asked"] is False


def test_live_conversations_and_the_inbox_move_the_rows():
    _page("whatsapp", [_chat("111", hours_ago=50, name="Ana", preview="viejo")])
    db = data.load_db()
    now = time.time()
    db["threads"] = {"whatsapp|111": {"name": "Ana", "msgs": [
        {"id": "m1", "dir": "in", "who": "Ana", "body": "¿quedamos?", "ts": now - 60, "read": False}]}}
    db["items"] = [{"platform": "whatsapp", "chatId": "111", "messageId": "m1", "from": "Ana",
                    "body": "¿quedamos?", "dirigido_a_mi": True}]
    wstore.save("mensajeria", db)
    row = data.view_data()["chat_list"]["whatsapp"]["rows"][0]
    assert row["preview"] == "¿quedamos?" and row["ts"] >= now - 61
    assert row["pending"] == 1 and row["forMe"]


def test_a_chat_opened_from_the_list_fetches_its_messages_and_stays_open_meanwhile():
    _page("whatsapp", [_chat("555@s.whatsapp.net", hours_ago=2, name="Luis", lastId="ABC", fromMe=False)])
    r = data.apply_action("open", {"platform": "whatsapp", "chatId": "555@s.whatsapp.net"})
    assert r["active_chat"] == {"platform": "whatsapp", "chatId": "555@s.whatsapp.net"}
    db = data.load_db()
    assert db["threads"]["whatsapp|555@s.whatsapp.net"]["name"] == "Luis"
    ask = db["pending_history"][-1]
    assert ask["beforeId"] == "ABC" and ask["includeAnchor"] and ask["beforeFromMe"] is False
    again = data.view_data()
    assert again["active_chat"], "an empty thread waiting for its messages must not auto-close"
    assert again["opening"]

    db = data.load_db()
    db["opening"]["at"] = time.time() - 3600
    wstore.save("mensajeria", db)
    later = data.view_data()
    assert later["active_chat"] and not later["opening"], (
        "once the wait is over, a conversation on his list with no messages yet stays open: he leaves it, not the clock")


def test_a_read_on_the_phone_zeroes_the_counter():
    _page("whatsapp", [_chat("777", hours_ago=1, unread=4)])
    msgstore.apply_external_read("whatsapp", "777")
    assert data.view_data()["chat_list"]["whatsapp"]["rows"][0]["unread"] == 0


def test_the_archive_fills_in_what_the_connector_can_no_longer_list():
    """WhatsApp tells a linked device its chats once, at pairing; every chat the archive already holds is a
    conversation the list can still show, with its last message — and a row the app sent wins over it."""
    from connectors.messaging import archive
    archive.reset()
    now = time.time()
    archive.record("whatsapp", "999@s.whatsapp.net", [
        {"messageId": "o1", "body": "lo de siempre", "ts": now - 900 * 3600},
        {"messageId": "o2", "body": "¿y el barco?", "ts": now - 800 * 3600}], direction="in", chat_name="Pepe")
    archive.record("whatsapp", "555@s.whatsapp.net", [
        {"messageId": "p1", "body": "archivo", "ts": now - 5 * 3600}], direction="in", chat_name="Luis viejo")
    _page("whatsapp", [_chat("555@s.whatsapp.net", hours_ago=1, name="Luis", preview="nuevo")])
    rows = {r["chatId"]: r for r in data.view_data()["chat_list"]["whatsapp"]["rows"]}
    assert rows["999@s.whatsapp.net"]["preview"] == "¿y el barco?" and rows["999@s.whatsapp.net"]["name"] == "Pepe"
    assert rows["555@s.whatsapp.net"]["name"] == "Luis" and rows["555@s.whatsapp.net"]["preview"] == "nuevo"
    archive.reset()


def test_the_kind_filter_is_show_view_and_answers_with_the_rows_it_shows():
    """«enséñame los grupos» on the chat list: the chips' filter is `show_view {kind}`, so it works by voice too, with
    the card closed, and its answer names the rows the filter shows."""
    _page("whatsapp", [_chat("a", 1, name="Marta"), _chat("g", 2, name="Viaje", kind="group"),
                       _chat("h", 3, name="Cena", kind="group", unread=2)], complete=True)
    data.view_data()
    out = data.apply_action("show_view", {"platform": "whatsapp", "kind": "group"})
    assert out.get("ok") and out["result"]["kind"] == "group" and out["result"]["list"] == ["Viaje", "Cena"]
    assert data.load_db()["view"]["kind"] == "group" and data.load_db()["view"]["platform"] == "whatsapp"
    out = data.apply_action("show_view", {"kind": "unread"})                  # only a kind: the list on screen
    assert out.get("ok") and out["result"]["platform"] == "whatsapp" and out["result"]["list"] == ["Cena"]
    assert data.answer_action("show_view", {"platform": "whatsapp", "kind": "group"})["result"]["list_count"] == 2
    for bad in ({"platform": "whatsapp", "kind": "channel"}, {"platform": "email", "kind": "group"}):
        assert data.apply_action("show_view", bad).get("ok") is False
        assert data.answer_action("show_view", bad).get("ok") is False, "the answer and the act read one rule"


@pytest.mark.parametrize("word,kind,shown", [("chats", "all", ["Marta", "Viaje"]), ("Grupos", "group", ["Viaje"]),
                                             ("groups", "group", ["Viaje"]), ("no leídos", "unread", ["Viaje"])])
def test_a_word_the_manifest_declares_for_a_kind_is_that_kind(word, kind, shown):
    """The model asked for the whole chat list as `kind: "chats"` — the screen's own name — and the order was refused
    over vocabulary, three times in a row. Each kind carries its aliases in the manifest's `show_view {kind}` text
    (`widgets.enums`, one declaration for the model and the card): a declared word is its kind, for the act and for the
    answer; a word nobody declared is still refused, with the kinds it may use. Disarm: `_declared_kind` → "" → red."""
    _page("whatsapp", [_chat("a", 1, name="Marta"), _chat("g", 2, name="Viaje", kind="group", unread=1)], complete=True)
    data.view_data()
    out = data.apply_action("show_view", {"platform": "whatsapp", "kind": word})
    assert out.get("ok") and out["result"]["kind"] == kind and out["result"]["list"] == shown, out
    assert data.answer_action("show_view", {"platform": "whatsapp", "kind": word})["result"]["kind"] == kind
    bad = data.apply_action("show_view", {"platform": "whatsapp", "kind": "favourites"})
    assert bad.get("ok") is False and "all | unread | person | group" in bad["error"]


@pytest.fixture
def tokyo():
    """His zone is the process's (`config/settings`): the test pins one that is not UTC and gives the machine's back."""
    import os
    before = os.environ.get("TZ")
    os.environ["TZ"] = "Asia/Tokyo"
    time.tzset()
    yield timezone(timedelta(hours=9))
    os.environ.pop("TZ", None) if before is None else os.environ.__setitem__("TZ", before)
    time.tzset()


def test_a_chat_an_order_of_his_created_says_so_with_when(tokyo):
    """The connector's echo of a create order marks its chat row `created`. The mark outlives the list's later pages;
    the kind's answer names those chats with when, in HIS zone, and a read of the card lists them whatever words asked.
    Disarm: `created` out of the row's kept fields → red."""
    made = time.time() - 20 * 3600
    _page("whatsapp", [_chat("a", 1, name="Marta"), _chat("g1", 5, name="Viaje", kind="group"),
                       _chat("g2", 20, name="Proyecto Faro", kind="group", created=made, ref="r1")], complete=True)
    _page("whatsapp", [_chat("g2", 20, name="Proyecto Faro", kind="group")], complete=True)     # a later page of the list
    data.view_data()
    out = data.apply_action("show_view", {"platform": "whatsapp", "kind": "group"})
    when = datetime.fromtimestamp(made, tz=tokyo).strftime("%Y-%m-%d %H:%M")
    assert out["result"]["list"] == ["Viaje", "Proyecto Faro"]
    assert out["result"]["created_for_him"] == [{"name": "Proyecto Faro", "created": when}]
    lines = chatlist.answer(data.load_db(), [], str.lower)
    assert len(lines) == 1 and "«Proyecto Faro»" in lines[0] and f"you created it at his request on {when}" in lines[0], lines
    assert "created_for_him" not in data.apply_action("show_view", {"platform": "whatsapp", "kind": "person"})["result"]


def test_only_the_newest_chats_he_had_created_are_named():
    """Months of groups: an answer names the newest `CREATED_SHOWN`, newest first — never every group of his life."""
    now = time.time()
    _page("telegram", [_chat(f"g{i}", 200 + i, name=f"w_group{i}", kind="group", created=now - i * 86400)
                       for i in range(chatlist.CREATED_SHOWN + 4)], complete=True)
    newest = [f"w_group{i}" for i in range(chatlist.CREATED_SHOWN)]
    got = chatlist.of_kind(data.load_db(), "telegram", "group")
    assert [c["name"] for c in got["created_for_him"]] == newest
    lines = chatlist.answer(data.load_db(), [], str.lower)
    assert len(lines) == chatlist.CREATED_SHOWN and all(any(f"«{n}»" in line for line in lines) for n in newest)


def test_every_kind_the_list_filters_by_is_declared_once_with_its_words():
    """The kinds the card filters by, the kinds the manifest's text offers the model and the protocol's `list` target
    are one set: a kind added to one and not the others is a word the model may write and the card refuses."""
    from widgets import enums, runtime
    m = runtime.get("mensajeria")
    declared = enums.values(m["actions"]["show_view"]["payload"]["kind"])
    assert set(declared) == {k for kinds in chatlist.KINDS.values() for k in kinds}
    assert declared == m["protocol"]["targets"]["list"]["values"]


@pytest.mark.parametrize("named", ["Proyecto Faro", "proyecto faro"])
def test_a_group_entered_by_name_stays_open_with_no_messages_until_he_leaves_it(named):
    """«Entra en el grupo» (2026-11-25): a group created today, nothing said in it yet. It opens, and it is still open
    long after the loading wait — he leaves it (`close`), never the clock. Disarm: the old 45 s auto-close → red."""
    _page("whatsapp", [_chat("120363@g.us", hours_ago=1, name="Proyecto Faro", kind="group")])
    r = data.apply_action("open", {"name": named})
    here = lambda a: bool(a) and (a["platform"], a["chatId"]) == ("whatsapp", "120363@g.us")  # noqa: E731
    assert r.get("ok") is not False and here(r["active_chat"])
    db = data.load_db()
    db["opening"]["at"] = time.time() - 3600
    wstore.save("mensajeria", db)
    assert here(data.view_data()["active_chat"]), "an hour later the group he entered is still open"
    data.apply_action("close", {})
    assert data.view_data()["active_chat"] is None
