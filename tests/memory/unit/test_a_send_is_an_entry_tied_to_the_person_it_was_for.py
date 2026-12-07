"""A send is an entry of his memory tied to the PERSON it was for, and its receipt is read against that person
(INI-084 step 1, «a send with a durable recipient»).

The class: memory kept the REQUEST of a send (his words, our «I'll send it»), never what happened to it; the outcome
lived in the card's outbox, which no reader serves by person and which forgets a row after minutes. And the receipt
was settled by its ref alone: whoever the receipt's chat belonged to, the send read «sent» and the directory learned
that chat as a channel of the person of the order — two people mixed. Now the outbox row is a declared record (`send`):
its moment, its people by id (the person of the order and, when the receipt's chat is somebody else's, that person)
and a line that says how it ended; it lasts after the row leaves the outbox. The receipt compares PEOPLE (the order's
contact against the owner of the receipt's chat, by the directory's own verdict), never chats, so an address that
becomes its real key stays the good case.

Varied: the receipt by her address and by a chat the directory holds for another person; a failed send; ES and EN
bodies; the row gone from the outbox; a day question and a person question; a receipt chat nobody holds.
Disarms (seen red): `_reached_other` answering None (the send to the other chat reads «sent» and the directory
learns it for her); `lasts` ignored (the entry goes with its row); `ids` read as names (nobody is tied).
"""
from __future__ import annotations

import time

import pytest

from connectors.messaging import store as msgstore
from memory import api as memory
from nucleo.memory_agent import records
from tests.memory.unit._address_book import add, book  # noqa: F401 — `book` is the fixture
from widgets import directory


def _order(ref: str, cid: str, name: str, to: str, text: str) -> None:
    """The order as the card's queue opens its outbox row (`outbound/queue.py` → `sent.outbox_open`)."""
    from widgets.messages import sent
    records.drain()                                # the engine started: every declared kind is known
    with msgstore.mutating():
        db = msgstore.load()
        sent.outbox_open(db, ref, {"platform": "email", "to": to, "chatId": "", "name": name, "contactId": cid}, text)
        msgstore.save(db)


def _echo(ref: str, chat: str, text: str, *, failed: str = "") -> None:
    """The connector's receipt, through the messaging owner's real appliers."""
    from widgets.mensajeria import owner
    o = owner._Owner.__new__(owner._Owner)
    o._out_sub = o._failed_sub = object()
    ev = {"platform": "email", "chatId": chat, "ref": ref, "to": chat, "body": text, "timestamp": time.time(),
          "messageId": f"sent:{ref}", "chatName": ""}
    o._drain = lambda sub: [{**ev, "reason": failed}] if failed else [ev]
    (o._apply_send_failures if failed else o._apply_outbound)()


def _lines(**kw) -> list[str]:
    return [x["text"] for x in memory.recall(**kw)["lines"]]


def _channels(cid: str) -> list[str]:
    return [str(ch.get("chatId") or "") for c in directory._contacts() if c.get("id") == cid
            for ch in c.get("channels") or []]


@pytest.mark.parametrize("text", ["Yo llevo el postre.", "I'll bring dessert."])
def test_a_send_that_reached_her_is_hers_and_says_it_left(book, text):
    marta = add(book, name="Marta Gil", email="marta.gil@example.com")
    _order("r1", marta, "Marta Gil", "marta.gil@example.com", text)
    _echo("r1", "marta.gil@example.com", text)
    got = _lines(who="Marta Gil")
    assert got == [f"Message to Marta Gil, sent: «{text}»"], got
    assert _lines(on=time.strftime("%Y-%m-%d")) == got, "its moment is today, read in his zone"


def test_a_receipt_from_somebody_elses_chat_is_not_sent_and_teaches_the_directory_nothing(book):
    marta = add(book, name="Marta Gil", email="marta.gil@example.com")
    laia = add(book, name="Laia Pons", email="laia.pons@example.com")
    _order("r1", marta, "Marta Gil", "marta.gil@example.com", "Yo llevo el postre.")
    _echo("r1", "laia.pons@example.com", "Yo llevo el postre.")
    row = next(r for r in msgstore.load()["outbox"] if r["ref"] == "r1")
    assert (row["state"], row["reached"]) == ("other", laia), row
    line = "Message to Marta Gil, it left, but to the chat of Laia Pons, not to Marta Gil: «Yo llevo el postre.»"
    assert _lines(who="Marta Gil") == [line] and _lines(who="Laia Pons") == [line]
    assert "laia.pons@example.com" not in _channels(marta), "her channel was not learned from somebody else's chat"
    from nucleo.request import send_receipt
    from widgets.mensajeria import data as md
    md.view_data()
    state, why = send_receipt.receipt("mensajeria", "r1", None)
    assert state == "failed" and "Laia Pons" in why, (state, why)


def test_a_chat_nobody_holds_is_the_good_case(book):
    marta = add(book, name="Marta Gil", email="marta.gil@example.com")
    _order("r1", marta, "Marta Gil", "marta.gil@example.com", "hola")
    _echo("r1", "chat-5550001", "hola")          # an address that became the platform's own key
    assert next(r for r in msgstore.load()["outbox"] if r["ref"] == "r1")["state"] == "sent"


def test_a_failed_send_says_so_with_its_reason(book):
    marta = add(book, name="Marta Gil", email="marta.gil@example.com")
    _order("r1", marta, "Marta Gil", "marta.gil@example.com", "hola")
    _echo("r1", "marta.gil@example.com", "hola", failed="550 mailbox unavailable")
    assert _lines(who="Marta Gil") == ["Message to Marta Gil, NOT sent (550 mailbox unavailable): «hola»"]


def test_a_send_lasts_after_its_row_leaves_the_outbox(book):
    marta = add(book, name="Marta Gil", email="marta.gil@example.com")
    _order("r1", marta, "Marta Gil", "marta.gil@example.com", "hola")
    _echo("r1", "marta.gil@example.com", "hola")
    records.drain()
    with msgstore.mutating():
        db = msgstore.load()
        db["outbox"] = []
        msgstore.save(db)
    records.drain()
    assert _lines(who="Marta Gil") == ["Message to Marta Gil, sent: «hola»"]


def test_a_person_whose_record_is_gone_is_not_waited_for(book):
    marta = add(book, name="Marta Gil", email="marta.gil@example.com")
    records.drain()
    assert book.apply_action("remove_contact", {"contactId": marta}).get("ok")   # her record goes; her id stays
    _order("r1", marta, "Marta Gil", "marta.gil@example.com", "hola")
    assert records.sync()["pending"] == 0
    assert _lines(on=time.strftime("%Y-%m-%d")) == ["Message to Marta Gil, waiting to leave: «hola»"]
