"""Two writers of the ONE messaging store, interleaved, lose neither change (V2-955 M2a-2).

Both message cards' owners and every connector write `widgets/_data/mensajeria` from outside a card's action. `load`
and `save` are each atomic, and that is not enough: a writer that loads, waits, and saves erases what another writer
saved in between. Every read-modify-write of the store runs under its one `mutating` door — an action holds it (the
server's widget door), a connector's write takes it (`connectors/messaging/store._locked`), and the owner's own
load … save blocks take it (`msgstore.mutating()`).
"""
from __future__ import annotations

import threading
import time

import pytest


@pytest.fixture(autouse=True)
def _fresh_store():
    from connectors.messaging import store as msgstore
    msgstore.save(msgstore._empty())


def _slow_writer(started: threading.Event, order: dict) -> None:
    """A card's action: load, change, a pause, save — all under the store's door, as the server runs it."""
    from connectors.messaging import store as msgstore
    with msgstore.mutating():
        db = msgstore.load()
        db.setdefault("pending_send", []).append(order)
        started.set()
        time.sleep(0.25)
        msgstore.save(db)


def _interleave(connector_write) -> dict:
    from connectors.messaging import store as msgstore
    started = threading.Event()
    order = {"ref": "s1-rowan", "platform": "telegram", "chatId": "42", "text": "see you at 4"}
    t = threading.Thread(target=_slow_writer, args=(started, order))
    t.start()
    assert started.wait(5)
    connector_write()               # a connector reports while the action is between its load and its save
    t.join(5)
    return msgstore.load()


def test_a_connector_report_during_an_action_keeps_both():
    from connectors.messaging import store as msgstore
    db = _interleave(lambda: msgstore.set_platform_status("telegram", "connected"))
    assert [o.get("ref") for o in db.get("pending_send") or []] == ["s1-rowan"], "the action's order was lost"
    assert db["platforms"]["telegram"]["status"] == "connected", "the connector's report was lost"


def test_a_drain_during_an_action_waits_for_it():
    from connectors.messaging import store as msgstore
    taken: list = []
    db = _interleave(lambda: taken.extend(msgstore.take_pending_send()))
    assert [o.get("ref") for o in taken] == ["s1-rowan"], "the drain ran inside the action and missed its order"
    assert not db.get("pending_send"), "the drained order came back"


def test_every_connector_write_of_the_store_is_behind_the_door():
    from connectors.messaging import store as msgstore
    for name in ("set_platform_status", "clear", "add_chats", "add_history", "apply_external_read", "drop_chats",
                 "drop_message", "record_outbound", "requeue_pending_read", "take_control", "take_pending_chats",
                 "take_pending_disposal", "take_pending_fetch", "take_pending_group", "take_pending_group_leave",
                 "take_pending_history", "take_pending_read", "take_pending_reply", "take_pending_send",
                 "take_pending_unread"):
        assert hasattr(getattr(msgstore, name), "__wrapped__"), f"{name} writes the store outside its door"
