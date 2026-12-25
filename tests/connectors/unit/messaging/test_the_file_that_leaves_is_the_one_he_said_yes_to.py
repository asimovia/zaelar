"""V2-981-T16: a file that changes between his yes and the send does not leave, and he is told. What else moves meanwhile stops nothing.

From the call as his yes keeps it (`confirm_gate.bound`) to the one door out (`connectors/exit`). Nothing leaves: the door's last step is
kept in a list. The people are made up.
"""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from connectors import exit as door
from connectors.messaging import ingest
from tests.outbound_lane import his_hand  # noqa: F401 — the lane of an act of his
from widgets import confirm_gate

CHAT = "34600000001@s.whatsapp.net"


@pytest.fixture
def world(tmp_path, monkeypatch, his_hand):  # noqa: F811
    from nucleo.events import task_event
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.mensajeria import data as md
    folder = store.data_dir("mensajeria")
    os.makedirs(folder, exist_ok=True)
    left, told, failed = [], [], []
    monkeypatch.setattr(door, "_publish", lambda kind, order: left.append((kind, order)))
    monkeypatch.setattr(ingest, "publish_send_failed", lambda o, reason, code="": failed.append((reason, code)))
    monkeypatch.setattr(task_event, "told", lambda text, **kw: told.append(text))
    monkeypatch.setattr(md._outbound, "resolve_target", lambda p: {"ok": True, "platform": "whatsapp", "to": CHAT, "chatId": CHAT,
                                                                 "name": "Ana Prueba", "contactId": "c1"})

    def file(name, data=b"approved"):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)
        return os.path.join(folder, name)
    file("up_a.pdf"), file("up_b.pdf")
    db = md.load_db()
    db["platforms"] = {"whatsapp": {"status": "connected"}}
    db["chat_index"] = {"whatsapp": {"rows": {CHAT: {"chatId": CHAT, "name": "Ana Prueba", "kind": "person"}}}}
    db["items"] = [{"platform": "whatsapp", "chatId": CHAT, "messageId": "m1", "senderId": CHAT, "from": "Ana Prueba", "body": "x",
                    "media": [{"url": "/widgets/mensajeria/asset/up_a.pdf", "type": "document", "name": "up_a.pdf"}]}]
    store.save("mensajeria", db)

    def runs(action, payload):
        """What his yes runs, and what the owner of the card then hands to the door."""
        got = md.apply_action(action, payload)
        assert got.get("ok"), got
        db = md.load_db()
        for slot, kind in (("pending_send", door.SEND), ("pending_reply", door.REPLY), ("pending_group", door.GROUP)):
            for order in db.get(slot) or []:
                door.leave(kind, order)
    yield SimpleNamespace(md=md, file=file, folder=folder, left=left, told=told, failed=failed, runs=runs, store=store)


def _asked(action, payload):
    return confirm_gate.bound("mensajeria", action, payload)


def _draft(world):
    got = world.md.apply_action("draft", {"contact": "Ana", "text": "here", "files": ["up_a.pdf"]})
    assert got["ok"], got


ACTS = [("send_to", {"contact": "Ana", "text": "here", "files": ["up_a.pdf"]}),
        ("send_to", {"contact": "Ana", "text": "here", "attach_from": "m1"}),
        ("send_to", {"sends": [{"contact": "Ana", "text": "one"}, {"contact": "Bo", "text": "two"}], "files": ["up_a.pdf"]}),
        ("forward", {"contact": "Ana", "messageId": "m1"}),
        ("send_draft", {"contact": "Ana"}),
        ("send_draft", {"chat": {"platform": "whatsapp", "chatId": CHAT}, "text": "here", "files": ["up_a.pdf"], "ref": "r1"}),
        ("create_group", {"platform": "whatsapp", "name": "Trip", "members": ["Ana"], "text": "hi", "files": ["up_a.pdf"]})]


@pytest.mark.parametrize("action, payload", ACTS)
@pytest.mark.parametrize("then", ["same", "changed", "gone"])
def test_it_leaves_only_as_it_was_when_he_was_asked(world, monkeypatch, action, payload, then):
    monkeypatch.setattr(world.md._outbound, "just_sent", lambda *a, **k: None)
    if action == "send_draft" and "chat" not in payload:
        _draft(world)
    call = _asked(action, payload)
    if then == "changed":
        world.file("up_a.pdf", b"another")
    if then == "gone":
        os.unlink(os.path.join(world.folder, "up_a.pdf"))
        if "attach_from" in payload or action == "forward":       # there is nothing to send: it is refused before the door
            assert world.md.apply_action(action, call)["error"] == "no_attachment" and world.left == []
            return
    world.runs(action, call)
    n = len(payload.get("sends") or [1])
    if then == "same":
        assert len(world.left) == n and world.failed == [] and world.told == []
        return
    assert world.left == [] and world.failed == [("held:attachment_changed", ingest.FILE_CHANGED)] * n
    assert len(world.told) == (0 if action == "create_group" else n)            # a group's receipt is the one line he hears
    assert all("Ana Prueba" in line and "attachment_changed" not in line for line in world.told)


def test_a_message_that_comes_in_while_he_answers_stops_nothing(world):
    call = _asked("send_to", ACTS[0][1])
    db = world.md.load_db()
    db["items"].insert(0, {**db["items"][0], "messageId": "m2", "body": "and this?", "media": []})
    db["active_chat"] = {"platform": "whatsapp", "chatId": "another"}
    world.store.save("mensajeria", db)
    world.runs("send_to", call)
    assert len(world.left) == 1 and world.told == []


@pytest.mark.parametrize("why", ["not there", "cannot be read"])
def test_one_that_could_not_be_read_when_he_was_asked_does_not_leave_later(world, monkeypatch, why):
    from connectors.messaging.store import media
    payload = {"contact": "Ana", "text": "here", "files": ["up_a.pdf", "up_c.pdf"]}
    real = media.attachment_ref

    def unread(*a):
        raise OSError("busy")
    if why == "cannot be read":
        world.file("up_c.pdf")
        monkeypatch.setattr(media, "attachment_ref", unread)
    call = _asked("send_to", payload)
    monkeypatch.setattr(media, "attachment_ref", real)
    world.file("up_c.pdf")
    world.runs("send_to", call)
    assert world.left == [] and len(world.told) == 1


def test_a_draft_that_got_a_file_after_his_yes_does_not_take_it(world):
    assert world.md.apply_action("draft", {"contact": "Ana", "text": "here"})["ok"]
    call = _asked("send_draft", {"contact": "Ana"})
    _draft(world)
    world.runs("send_draft", call)
    assert world.left == [] and len(world.told) == 1


def test_the_first_message_he_writes_to_a_person_from_the_screen(world):
    db = world.md.load_db()
    db["items"] = []
    db["active_chat"] = {"platform": "whatsapp", "chatId": CHAT, "fresh": {"to": CHAT, "name": "Ana Prueba"}}
    world.store.save("mensajeria", db)
    call = _asked("send_draft", ACTS[5][1])
    world.file("up_a.pdf", b"another")
    world.runs("send_draft", call)
    assert world.left == [] and len(world.told) == 1 and len(world.failed) == 1


def test_with_no_file_nothing_is_looked_at(world):
    world.runs("send_to", _asked("send_to", {"contact": "Ana", "text": "here"}))
    assert len(world.left) == 1 and "_file_ref" not in world.left[0][1]


def test_asked_again_it_keeps_what_he_was_shown_and_says_a_file_named_twice_once(world):
    payload = {**ACTS[0][1], "files": ["up_a.pdf", "up_a.pdf"]}
    call = _asked("send_to", payload)
    world.file("up_a.pdf", b"another")
    assert _asked("send_to", call) == call
    world.file("up_a.pdf")
    world.runs("send_to", call)
    assert len(world.left) == 1


def test_reviewed_again_later_it_is_still_the_file_of_his_yes(world):
    """The exit reads the whole delivery again when it runs; that reading says nothing of the earlier one, and does not replace it."""
    from widgets import hooks
    call = _asked("send_to", ACTS[0][1])
    fresh = hooks.call("mensajeria", "bound", "send_to", dict(ACTS[0][1]), review=True, strict=True, wait=2)
    world.file("up_a.pdf", b"another")
    late = hooks.call("mensajeria", "bound", "send_to", dict(call), review=True, strict=True, wait=2)
    assert "_files" not in late and late["_delivery"] != fresh["_delivery"]
    world.runs("send_to", {**call, **late})
    assert world.left == [] and len(world.told) == 1


def test_what_he_leaves_for_later_by_his_hand_keeps_the_file_of_then(world, monkeypatch):
    from nucleo.circuit import later
    from widgets import server_api
    kept = []
    monkeypatch.setattr(later, "parks", lambda rec, action, call, **kw: (kept.append(call) or {"ok": True}, call))
    _, payload = ACTS[5]
    assert server_api._later_by_hand("mensajeria", "send_draft", {**payload, later.RUN_AT: "2031-01-01 10:00"}) == {"ok": True}
    [call] = kept
    assert call[later.RUN_AT] == "2031-01-01 10:00" and later.RUN_AT not in call["payload"]
    world.file("up_a.pdf", b"another")
    world.runs("send_draft", call["payload"])
    assert world.left == [] and len(world.told) == 1
