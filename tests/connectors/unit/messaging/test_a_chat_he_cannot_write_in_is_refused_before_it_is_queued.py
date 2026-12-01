"""A chat he may not write in says so, and a send to it is refused before it is queued (V2-955 M5a).

A Telegram channel he only reads, a group whose admins alone may send: the platform reports it (`can_write`, with when
it reported it) on the chat's row, the conversation shows the «only the admins can write here» bar instead of a box,
and the exit door refuses a send to it as that fact, before anything is queued. Only a REPORTED `false` refuses, and
only while recent: unknown or old never blocks a legitimate send (the platform's own refusal then comes back as a
failed send). When he becomes an admin, the next report clears it and the send leaves.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import time
from types import SimpleNamespace as NS

import pytest

CH, GR = "-1001234", "120363600112233@g.us"


@pytest.fixture
def card(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    from widgets.mensajeria import data as msgs
    from widgets.messages import thread
    db = msgs.load_db()
    db["platforms"] = {p: {"status": "connected", "reported": True} for p in ("whatsapp", "telegram")}
    db["chat_index"] = {"telegram": {"rows": {CH: {"chatId": CH, "name": "Noticias Tech", "kind": "channel",
                                                   "ts": time.time() - 60}}, "complete": True},
                        "whatsapp": {"rows": {GR: {"chatId": GR, "name": "Vecinos", "kind": "group",
                                                   "ts": time.time() - 30}}, "complete": True}}
    t = thread._thread(db, "telegram", CH)
    t["msgs"] = [{"id": "c1", "dir": "in", "who": "Noticias Tech", "body": "nuevo chip", "ts": time.time() - 60}]
    g = thread._thread(db, "whatsapp", GR)
    g["msgs"] = [{"id": "g1", "dir": "in", "who": "Ana", "body": "hola vecinos", "ts": time.time() - 30}]
    msgs.store.save(msgs.WIDGET_ID, db)
    return msgs


def _report(platform, cid, can_write, at=None):
    from connectors.messaging.store import sync
    sync.add_chats(platform, {"chatId": cid, "chats": [{"chatId": cid, "can_write": can_write,
                                                        "can_write_at": time.time() if at is None else at}]})


def _queued(msgs):
    db = msgs.load_db()
    return (db.get("pending_reply") or []) + (db.get("pending_send") or [])


def test_a_channel_he_only_reads_shows_the_bar_and_refuses_the_send_before_queueing(card):
    _report("telegram", CH, False)
    card.apply_action("open", {"platform": "telegram", "chatId": CH})
    assert card.view_data()["thread_meta"].get("can_write") is False
    out = card.apply_action("reply", {"text": "me apunto"})
    assert out.get("ok") is False and out["error"] == "cannot_write" and out["message"], out
    assert not _queued(card), "a refused send was queued anyway"


def test_he_becomes_admin_and_the_next_report_lets_the_send_leave(card):
    _report("whatsapp", GR, False)
    card.apply_action("open", {"platform": "whatsapp", "chatId": GR})
    assert card.apply_action("reply", {"text": "hola"})["error"] == "cannot_write"
    _report("whatsapp", GR, True)                    # the next open's info answer: he is an admin now
    assert card.view_data()["thread_meta"].get("can_write") is not False
    out = card.apply_action("reply", {"text": "hola"})
    assert out.get("ok") is not False, out
    assert [o["chatId"] for o in _queued(card)] == [GR]


@pytest.mark.parametrize("how", ["unknown", "old"])
def test_an_unknown_or_old_answer_never_blocks_a_send(card, how):
    if how == "old":
        _report("telegram", CH, False, at=time.time() - 3 * 86400)
    card.apply_action("open", {"platform": "telegram", "chatId": CH})
    assert card.view_data()["thread_meta"].get("can_write") is not False
    out = card.apply_action("reply", {"text": "hola"})
    assert out.get("ok") is not False, out
    assert len(_queued(card)) == 1


def test_a_page_that_says_nothing_about_writing_keeps_what_was_reported(card):
    _report("telegram", CH, False)
    from connectors.messaging.store import sync
    sync.add_chats("telegram", {"chats": [{"chatId": CH, "name": "Noticias Tech", "ts": time.time()}]})
    row = card.load_db()["chat_index"]["telegram"]["rows"][CH]
    assert row["can_write"] is False and row["name"] == "Noticias Tech"


@pytest.mark.parametrize("entity, expect", [
    (NS(broadcast=True, creator=False, admin_rights=None, default_banned_rights=None), False),
    (NS(broadcast=True, creator=False, admin_rights=NS(post_messages=True), default_banned_rights=None), True),
    (NS(broadcast=True, creator=True, admin_rights=None, default_banned_rights=None), True),
    (NS(broadcast=False, creator=False, admin_rights=None, banned_rights=None,
        default_banned_rights=NS(send_messages=True)), False),
    (NS(broadcast=False, creator=False, admin_rights=NS(post_messages=False), banned_rights=None,
        default_banned_rights=NS(send_messages=True)), True),
    (NS(broadcast=False, creator=False, admin_rights=None, banned_rights=NS(send_messages=True),
        default_banned_rights=NS(send_messages=False)), False),
    (NS(broadcast=False, creator=False, admin_rights=None, banned_rights=None,
        default_banned_rights=NS(send_messages=False)), True),
    (NS(broadcast=True, left=True, creator=False, admin_rights=None, default_banned_rights=None), False),
    (NS(first_name="Ana", bot=False), None),
])
def test_telegram_says_who_may_write_from_its_own_entity(entity, expect):
    import connectors.telegram.service  # noqa: F401 — the package wires account_ops
    from connectors.telegram.account_ops import can_write
    assert can_write(entity) is expect


@pytest.mark.skipif(not shutil.which("node"), reason="no node to run the bridge's rule")
def test_whatsapp_says_who_may_write_in_an_admins_only_group():
    src = pathlib.Path("connectors/whatsapp/bridge/bridge.js").read_text(encoding="utf-8")
    start = src.index("function mayWrite(")
    mine = src.index("function isMine(")             # shared with the members' `me` mark (V2-955 M5c)
    fn = src[mine:src.index("\n}\n", mine) + 3] + src[start:src.index("\n}\n", start) + 2]
    cases = [
        ({"announce": False, "participants": []}, {"id": "34600111222:7@s.whatsapp.net"}, True),
        ({"announce": True, "participants": [{"id": "34600111222@s.whatsapp.net", "admin": None}]},
         {"id": "34600111222:7@s.whatsapp.net"}, False),
        ({"announce": True, "participants": [{"id": "987654@lid", "admin": "admin"}]},
         {"id": "34600111222:7@s.whatsapp.net", "lid": "987654:7@lid"}, True),
        ({"announce": True, "participants": [{"id": "111@lid", "admin": "admin"}]},
         {"id": "34600111222:7@s.whatsapp.net"}, None),
    ]
    got = json.loads(subprocess.run(["node", "-e", fn + f"\nconsole.log(JSON.stringify({json.dumps(cases)}"
                                     ".map(([m, u]) => mayWrite(m, u))))"],
                                    capture_output=True, text=True, check=True).stdout)
    assert got == [c[2] for c in cases]


def test_a_new_message_to_that_chat_is_refused_at_the_same_door(card):
    """`send_to` and the reply share the one exit door: a new message is not queued either."""
    from widgets.messages import outbound
    _report("telegram", CH, False)
    db = card.load_db()
    with pytest.raises(outbound.Held) as held:
        outbound.enqueue(db, {"platform": "telegram", "chatId": CH, "name": "Noticias Tech"}, "hola",
                         lane="hand")
    assert held.value.why == "cannot_write" and not db.get("pending_send")


# ── V2-955 M5b: a «no» that went stale is read again, and a platform's refusal for rights is recorded ───────────────

def _asks(msgs) -> list:
    return [o for o in msgs.load_db().get("pending_chats") or [] if o.get("chatId") and not o.get("members")]


def test_a_refused_send_says_since_when_and_asks_the_platform_once_to_read_the_rights_again(card):
    """The refusal still answers NOW, with since when the platform's «no» is known; and it asks that chat's rights
    again through the chat-info door — once per chat per interval, so a refused send can never loop on it.
    Disarm: `rights_refused` asking on every refusal → the second assert on the queue goes red."""
    at = time.time() - 3600
    _report("telegram", CH, False, at)
    card.apply_action("open", {"platform": "telegram", "chatId": CH})
    before = len(_asks(card))
    out = card.apply_action("reply", {"text": "me apunto"})
    assert out["error"] == "cannot_write" and out["since"] == at, f"the fact says since when: {out}"
    assert len(_asks(card)) == before + 1 and _asks(card)[-1] == {"platform": "telegram", "chatId": CH}
    again = card.apply_action("reply", {"text": "me apunto"})
    assert again["error"] == "cannot_write" and len(_asks(card)) == before + 1, "asked twice inside its interval"
    assert not _queued(card)
    _report("telegram", CH, True)                    # the re-read answers: he may write now
    assert card.apply_action("reply", {"text": "me apunto"}).get("ok") is not False


def test_a_send_the_platform_refuses_for_rights_makes_the_chat_known_as_one_he_cannot_write_in(card):
    """The connector reports the refusal as a DECLARED reason on the failed order (`code`); the card records it with
    its date and never reads the platform's sentence. Disarm: the owner ignoring `code` → the next send is queued."""
    import queue
    from connectors.messaging import ingest
    from widgets.mensajeria import owner
    card.apply_action("open", {"platform": "whatsapp", "chatId": GR})
    o = owner._Owner()
    o._failed_sub = type("S", (), {"queue": queue.Queue()})()
    o._failed_sub.queue.put({"platform": "whatsapp", "chatId": GR, "reason": "some words of the platform"})
    o._apply_send_failures()
    assert card.apply_action("reply", {"text": "hola"}).get("ok") is not False, "a failure with no declared reason bans nothing"
    o._failed_sub.queue.put({"platform": "whatsapp", "chatId": GR, "reason": "other words", "code": ingest.NO_RIGHTS})
    o._apply_send_failures()
    row = card.load_db()["chat_index"]["whatsapp"]["rows"][GR]
    assert row["can_write"] is False and time.time() - row["can_write_at"] < 5
    assert card.apply_action("reply", {"text": "otra vez"})["error"] == "cannot_write"
