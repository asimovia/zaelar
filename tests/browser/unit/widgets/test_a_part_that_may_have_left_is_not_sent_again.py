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


def _leaves(store, id, mark):
    return store.outbox.reserve(id, store.outbox.read(id)["digest"], 2) and store.outbox.record(id, mark, 3)


def _recorded(store, order="o1", of=""):
    [id] = _one(store, order, of)
    assert _leaves(store, id, f"<{order}@x>")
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
    assert store.outbox.read(id)["mark"] == "<o1@x>", "it can still be looked for"


def test_an_uncertain_part_is_settled_by_what_is_found_and_never_by_what_is_not(store):
    id = _recorded(store)
    assert store.outbox.settle(id, O.UNCERTAIN, 4, "silence")
    assert not store.outbox.looked(id, None, 5) and store.outbox.read(id)["looked"] is None
    assert not store.outbox.looked(id, False, 6) and (store.outbox.read(id)["state"], store.outbox.read(id)["looked"]) == (O.UNCERTAIN, 6)
    assert store.outbox.looked(id, True, 8) and store.outbox.read(id)["state"] == O.ACCEPTED
    assert not store.outbox.settle(id, O.UNCERTAIN, 9) and not store.outbox.settle(id, O.REJECTED, 9), "a late word does not take it back"
    assert store.outbox.settle(id, O.VERIFIED, 10)


def test_a_refusal_that_comes_late_ends_the_doubt_and_nothing_is_kept(store):
    id = _recorded(store)
    store.outbox.settle(id, O.UNCERTAIN, 4)
    assert store.outbox.settle(id, O.REJECTED, 5, "refused") and store.outbox.read(id)["state"] == O.REJECTED and not store.outbox.again(id, "o2", 6)


@pytest.mark.parametrize("waits", [True, False])
def test_the_mail_of_a_refused_one_is_kept_only_while_its_second_try_waits(store, waits):
    id, new = _unknown(store)
    if not waits:
        store.outbox.cancel(new, 6)
    assert store.outbox.settle(id, O.REJECTED, 7) and _kept(store) == [MAIL if waits else None, None]
    assert not waits or store.outbox.cancel(new, 8) and _kept(store) == [None, None]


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


def test_a_draft_he_did_not_answer_about_gives_way_to_what_it_says_now(store):
    [old] = _one(store, "o1", "d1")
    [new] = _one(store, "o2", "d1", {**BODY, "body": "hi again"})
    assert [store.outbox.read(i)["state"] for i in (old, new)] == [O.CANCELLED, O.PREPARED]
    assert _one(store, "o2", "d1") == [new] and store.outbox.read(new)["state"] == O.PREPARED, "the same order takes nothing back"
    store.outbox.reserve(new, store.outbox.read(new)["digest"], 3)
    assert not _one(store, "o3", "d1") and store.outbox.read(new)["state"] == O.RESERVED, "he said yes to that one"


@pytest.mark.parametrize("end, free", [(O.CANCELLED, True), (O.REJECTED, True), (O.UNCERTAIN, False), (O.ACCEPTED, False)])
def test_sending_again_counts_once_only_if_it_may_have_left(store, end, free):
    id = _recorded(store)
    store.outbox.settle(id, O.UNCERTAIN, 4)
    new = store.outbox.again(id, "o2", 5)
    if end == O.CANCELLED:
        assert store.outbox.cancel(new, 6)
    else:
        assert _leaves(store, new, "<o1@x>") and store.outbox.settle(new, end, 7)
    assert store.outbox.again(id, "o2", 8) == new, "the same order, told twice"
    assert bool(store.outbox.again(id, "o3", 8)) is free


def _twice(store):
    """One that ended unknown, and the one that sends it again."""
    id = _recorded(store, of="d1")
    store.outbox.settle(id, O.UNCERTAIN, 4)
    return id, store.outbox.again(id, "o2", 5)


def test_what_is_sent_again_is_the_same_mail_with_the_same_mark(store):
    id, new = _twice(store)
    assert store.outbox.read(new)["digest"] == store.outbox.read(id)["digest"]
    store.outbox.reserve(new, store.outbox.read(new)["digest"], 6)
    with pytest.raises(ValueError):
        store.outbox.record(new, "<other@x>", 6)
    assert store.outbox.record(new, "<o1@x>", 6)


def test_another_text_never_leaves_with_that_mark(store):
    _twice(store)
    [changed] = _one(store, "o3", "d2", {**BODY, "body": "something else"})
    store.outbox.reserve(changed, store.outbox.read(changed)["digest"], 6)
    with pytest.raises(ValueError):
        store.outbox.record(changed, "<o1@x>", 6)
    assert store.outbox.read(changed)["state"] == O.RESERVED and store.outbox.record(changed, "<o3@x>", 7)


def test_one_that_no_longer_says_the_same_is_not_sent_again(store):
    id, new = _twice(store)
    store.outbox.reserve(new, store.outbox.read(new)["digest"], 6)
    store.db.execute("UPDATE part SET body=? WHERE id=?", ('{"to": ["ana@example.invalid"], "subject": "hello", "body": "other"}', new))
    with pytest.raises(ValueError):
        store.outbox.record(new, "<o1@x>", 6)


def test_after_one_refused_the_next_carries_the_same_mark(store):
    id, new = _twice(store)
    assert _leaves(store, new, "<o1@x>") and store.outbox.settle(new, O.REJECTED, 6)
    third = store.outbox.again(id, "o3", 7)
    assert _leaves(store, third, "<o1@x>") and store.outbox.settle(third, O.UNCERTAIN, 8)
    assert store.outbox.looked(id, True, 9)
    assert [store.outbox.read(i)["state"] for i in (id, new, third)] == [O.ACCEPTED, O.REJECTED, O.ACCEPTED]


MAIL = b"Message-ID: <o1@x>\r\n\r\nhi\r\n"


def _unknown(store):
    """A mail that left with its bytes kept, ended unknown, and the one that sends it again, with his yes."""
    [id] = _one(store)
    store.outbox.reserve(id, store.outbox.read(id)["digest"], 2)
    assert store.outbox.record(id, "<o1@x>", 3, MAIL) and store.outbox.settle(id, O.UNCERTAIN, 4)
    new = store.outbox.again(id, "o2", 5)
    store.outbox.reserve(new, store.outbox.read(new)["digest"], 6)
    return id, new


def _kept(store):
    return [m for m, in store.db.execute("SELECT mail FROM part ORDER BY rowid")]


def test_what_is_sent_again_is_the_first_byte_by_byte(store):
    id, new = _unknown(store)
    assert store.outbox.leaving(id) is None and store.outbox.leaving(new) == ("<o1@x>", MAIL)
    for other in (MAIL + b"x", None):
        with pytest.raises(ValueError):
            store.outbox.record(new, "<o1@x>", 7, other)
    assert store.outbox.record(new, *store.outbox.leaving(new)[:1], 7, MAIL)


@pytest.mark.parametrize("end, left", [(O.ACCEPTED, [None, None]), (O.REJECTED, [MAIL, None]), (O.UNCERTAIN, [MAIL, None])])
def test_a_mail_is_kept_until_its_end_is_known(store, end, left):
    id, new = _unknown(store)
    assert store.outbox.record(new, "<o1@x>", 7, MAIL) and store.outbox.settle(new, end, 8) and _kept(store) == left
    assert bool(store.outbox.again(id, "o3", 9)) is (end == O.REJECTED)
    assert store.outbox.again(new, "o4", 9) == "", "once: a second try has no second try of its own"


def test_one_on_its_way_keeps_its_mail_whatever_is_looked_for(store):
    [id] = _one(store)
    store.outbox.reserve(id, store.outbox.read(id)["digest"], 2)
    store.outbox.record(id, "<o1@x>", 3, MAIL)
    assert not store.outbox.looked(id, True, 4) and _kept(store) == [MAIL]
    store.outbox.woke(5)
    assert _kept(store) == [MAIL] and store.outbox.looked(id, True, 6) and _kept(store) == [None]


def test_finding_it_accepts_the_two_that_carry_its_mark(store):
    id, new = _twice(store)
    assert _leaves(store, new, "<o1@x>") and store.outbox.settle(new, O.UNCERTAIN, 6)
    other = _recorded(store, "o3")
    store.outbox.settle(other, O.UNCERTAIN, 6)
    assert store.outbox.looked(new, True, 7)
    assert [store.outbox.read(i)["state"] for i in (id, new, other)] == [O.ACCEPTED, O.ACCEPTED, O.UNCERTAIN]


def test_one_that_is_on_its_way_waits_for_its_own_answer(store):
    id, new = _twice(store)
    assert _leaves(store, new, "<o1@x>") and store.outbox.looked(id, True, 6) and not store.outbox.looked(new, True, 6)
    assert store.outbox.read(new)["state"] == O.RECORDED and store.outbox.settle(new, O.REJECTED, 7)


@pytest.mark.parametrize("yes", [False, True])
def test_one_that_was_found_is_not_sent_again_after_all(store, yes):
    id, new = _twice(store)
    if yes:
        store.outbox.reserve(new, store.outbox.read(new)["digest"], 6)
    assert store.outbox.looked(id, True, 7) and store.outbox.read(new)["state"] == O.CANCELLED
    assert not store.outbox.record(new, "<o1@x>", 8)


def test_an_order_that_has_parts_may_also_send_one_again(store):
    id = _recorded(store)
    store.outbox.settle(id, O.UNCERTAIN, 4)
    [other] = _one(store, "o2")
    assert store.outbox.again(id, "o2", 5) not in ("", other)


def test_an_accepted_part_says_who_it_was_refused_for(store):
    id = _recorded(store)
    assert store.outbox.settle(id, O.ACCEPTED, 4, refused=["bo@example.invalid"])
    assert store.outbox.read(id)["refused"] == ["bo@example.invalid"] and store.outbox.read(_recorded(store, "o2"))["refused"] == []


#: the table as the first engine that had one made it
FIRST = """
CREATE TABLE part (id TEXT PRIMARY KEY, inst TEXT NOT NULL, ord TEXT NOT NULL, n INTEGER NOT NULL, act TEXT NOT NULL,
  op TEXT NOT NULL, of TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, mark TEXT NOT NULL,
  error TEXT NOT NULL, looked INTEGER, again TEXT UNIQUE, at INTEGER NOT NULL, UNIQUE (inst, ord, n));
"""


def test_a_store_made_before_the_table_changed_is_brought_up_to_date(tmp_path):
    ids = itertools.count(1)
    path = str(tmp_path / "w.db")
    s = Store(path, lambda: f"p{next(ids)}")
    s.commit("w", "c1", {("notes", "n1"): {"id": "n1", "rev": 1, "text": "mine"}}, [], {"ok": True})
    s.db.executescript(f"DROP TABLE part; {FIRST} PRAGMA user_version=0;")
    s.close()
    made = set()
    for _ in range(2):
        s = Store(path, lambda: f"p{next(ids)}")
        [id] = _one(s)
        made.add(id)
        assert s.outbox.read(id)["refused"] == [] and s.rows("w", "notes")["n1"]["text"] == "mine"
        s.close()
    assert len(made) == 1, "the second time what waits in it is still there"


@pytest.mark.parametrize("had, lacks", [(1, ("mail", "told", "looks", "via")), (2, ("told", "looks", "via")), (3, ("via",))])
def test_a_store_with_parts_in_it_keeps_them_when_the_table_grows(tmp_path, had, lacks):
    """From each shape it had before, with one part whose end is not known: it is still there, and can be sent again."""
    ids = itertools.count(1)
    path = str(tmp_path / "w.db")
    s = Store(path, lambda: f"p{next(ids)}")
    id = _recorded(s)
    s.outbox.settle(id, O.UNCERTAIN, 4)
    before = s.outbox.read(id)
    s.db.executescript("".join(f"ALTER TABLE part DROP COLUMN {c};" for c in lacks) + f" PRAGMA user_version={had};")
    s.close()
    s = Store(path, lambda: f"p{next(ids)}")
    assert s.outbox.read(id) == {**before, "via": "email"}, "all left by the mail then"
    assert s.outbox.read(s.outbox.again(id, "o2", 5))["via"] == "email"
    s.close()
