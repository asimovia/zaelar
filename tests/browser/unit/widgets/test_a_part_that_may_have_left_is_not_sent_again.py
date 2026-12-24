"""V2-981-T4: the outbox of the host. A part is written down before the network, and leaves once."""
from __future__ import annotations

import itertools

import pytest

from widgets._host import outbox as O
from widgets._host.store import Store

BODY = {"to": ["ana@example.invalid"], "subject": "hello", "body": "hi"}


@pytest.fixture()
def store(tmp_path):
    ids = itertools.count(1)
    s = Store(str(tmp_path / "w.db"), lambda: f"p{next(ids)}")
    yield s
    s.close()


def _one(store, order="o1", of="", body=BODY):
    return store.outbox.prepare("w", order, "send_email", [("send", body)], 1, of)


def _recorded(store, order="o1", of=""):
    [id] = _one(store, order, of)
    assert store.outbox.reserve(id, store.outbox.read(id)["digest"], 2) and store.outbox.record(id, "<m@x>", 3)
    return id


def test_an_order_that_arrives_twice_prepares_once(store):
    assert _one(store) == _one(store) == ["p1"] and _one(store, "o2") == ["p2"]
    two = store.outbox.prepare("w", "o3", "send_email", [("send", BODY), ("send", BODY)], 1)
    assert len(two) == 2, "two equal parts of one order are two"


def test_his_yes_is_for_what_he_was_shown(store):
    [id] = _one(store)
    assert not store.outbox.reserve(id, O.digest("send", {**BODY, "to": ["bo@example.invalid"]}), 2)
    assert not store.outbox.record(id, "<m@x>", 2), "without his yes it does not leave"
    assert store.outbox.reserve(id, O.digest("send", BODY), 2) and not store.outbox.reserve(id, O.digest("send", BODY), 2)


def test_a_part_is_cancelled_or_leaves_never_both(store):
    [id] = _one(store)
    store.outbox.reserve(id, O.digest("send", BODY), 2)
    assert store.outbox.cancel(id, 3) and not store.outbox.record(id, "<m@x>", 4)
    late = _recorded(store, "o2")
    assert not store.outbox.cancel(late, 5) and store.outbox.read(late)["state"] == O.RECORDED
    with pytest.raises(ValueError):
        store.outbox.record(late, "", 5)


def test_a_process_that_died_after_writing_it_down_leaves_it_uncertain(store):
    id, [waits] = _recorded(store), _one(store, "o2")
    assert store.outbox.woke(9) == 1
    assert [store.outbox.read(i)["state"] for i in (id, waits)] == [O.UNCERTAIN, O.PREPARED]
    assert store.outbox.read(id)["mark"] == "<m@x>", "it can still be looked for"


def test_an_uncertain_part_is_settled_by_what_is_found_and_never_by_what_is_not(store):
    id = _recorded(store)
    assert store.outbox.settle(id, O.UNCERTAIN, 4, "silence")
    assert not store.outbox.looked(id, None, 5) and store.outbox.read(id)["looked"] is None
    assert not store.outbox.looked(id, False, 6) and (store.outbox.read(id)["state"], store.outbox.read(id)["looked"]) == (O.UNCERTAIN, 6)
    assert not store.outbox.settle(id, O.REJECTED, 7), "not found proves nothing"
    assert store.outbox.looked(id, True, 8) and store.outbox.read(id)["state"] == O.ACCEPTED
    assert not store.outbox.settle(id, O.UNCERTAIN, 9) and not store.outbox.settle(id, O.REJECTED, 9), "a late word does not take it back"
    assert store.outbox.settle(id, O.VERIFIED, 10)


def test_a_refusal_is_not_an_unknown_end(store):
    id = _recorded(store)
    assert store.outbox.settle(id, O.REJECTED, 4, "nobody") and not store.outbox.again(id, "o2", 5)
    assert store.outbox.read(id)["error"] == "nobody"


def test_only_his_order_sends_an_uncertain_one_again_and_once(store):
    id = _recorded(store)
    assert not store.outbox.again(id, "o2", 4), "it has not ended yet"
    store.outbox.settle(id, O.UNCERTAIN, 4)
    new = store.outbox.again(id, "o2", 5)
    assert store.outbox.read(new)["state"] == O.PREPARED and store.outbox.read(new)["again"] == id
    assert store.outbox.again(id, "o2", 6) == new and not store.outbox.again(id, "o3", 6)
    assert [p["id"] for p in store.outbox.of("w")] == [id, new] and [p["id"] for p in store.outbox.of("w", O.UNCERTAIN)] == [id]


@pytest.mark.parametrize("end, free", [("", False), (O.UNCERTAIN, False), (O.ACCEPTED, False), (O.REJECTED, True)])
def test_a_draft_that_left_or_may_have_left_prepares_no_other(store, end, free):
    id = _recorded(store, of="d1")
    if end:
        store.outbox.settle(id, end, 4)
    assert bool(_one(store, "o2", "d1")) is free
    assert _one(store, "o3", "d2"), "another draft is another matter"


def test_a_file_waits_with_its_part(store):
    file = store.blobs.enter("w", b"x", "pick", 1, type="text/plain")["blob"]
    [id] = _one(store, body={**BODY, "files": [file]})
    assert store.blobs.tidy("w", 100, 10) == 0
    store.outbox.cancel(id, 100)
    assert store.blobs.tidy("w", 105, 10) == 0 and store.blobs.tidy("w", 110, 10) == 1
