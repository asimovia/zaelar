"""An attendee a calendar gives as an ADDRESS is the person of the book that carries it (INI-084 D2).

The class: an appointment's people were read only as names, so an attendee a calendar gives as an address (his base:
every attendee an email) tied no one and `recall(who=)` found nothing. The directory already knows what proves who a
row is (`identity.keys`: its emails, its phones); `contactos/record.resolve` reads a value that IS an account through
those keys — one row carrying it is that person, vouched by our door; rows sharing it name the candidates and tie
nobody; an address nobody carries is counted unresolved, never tied by a guess on its letters.

Varied: an email in another case and with spaces; a second email of the row's list; a phone in another format; an
address two rows share; an address nobody has; ES and EN titles.
Disarms (seen red): `resolve` reading every value as a name; an address several rows share tying the first of them;
the account index rebuilt on every attendee when the book had no store yet.
"""
from __future__ import annotations

import pytest

from memory import api as memory
from nucleo.memory_agent import records
from tests.memory.unit._address_book import add, book  # noqa: F401 — `book` is the fixture
from widgets import store

TUE = "2027-03-09"


def _agenda(*meetings: dict) -> None:
    store.save("agenda", {"meetings": [dict(m) for m in meetings]})
    records.drain()


def _titles(got: dict) -> list[str]:
    return [x["text"].split(" · ")[0] for x in got["lines"]]


@pytest.mark.parametrize("title, given", [("Revisión del contrato", " Odile.Lund@Example.com "),
                                          ("Contract review", "odile.l@work.example")])
def test_an_attendee_given_by_one_of_her_addresses_is_her(book, title, given):
    add(book, name="Odile Lund", email="odile.lund@example.com", emails=["odile.l@work.example"])
    _agenda({"title": title, "date": TUE, "startTime": "10:00", "attendees": [given]})
    got = memory.recall(who="Odile Lund")
    assert _titles(got) == [title] and got["lines"][0]["by"] == "door", got["text"]


def test_an_attendee_given_by_a_phone_in_another_format_is_him(book):
    add(book, name="Rowan Pike", phone="+34 612 345 678")
    _agenda({"title": "Llamada", "date": TUE, "startTime": "12:00", "attendees": ["612345678"]})
    assert _titles(memory.recall(who="Rowan Pike")) == ["Llamada"]


def test_an_address_two_rows_share_ties_nobody_and_one_nobody_has_is_counted(book):
    add(book, name="Sam Ortiz", email="team@example.com")
    add(book, name="Sam Reyes", email="team@example.com")
    _agenda({"title": "Standup", "date": TUE, "startTime": "09:00", "attendees": ["team@example.com"]},
            {"title": "Dentista", "date": TUE, "startTime": "17:00", "attendees": ["nobody@example.com"]})
    assert not memory.recall(who="Sam Ortiz")["lines"]
    got = memory.recall(on=TUE)
    assert got["unresolved"] == 2, got["text"]


def test_a_book_with_no_store_yet_builds_its_account_index_once(book, monkeypatch):
    """The first read of a book with no store writes it: from then on the index is kept by its version, not rebuilt
    for every attendee a pass resolves."""
    from widgets import directory
    from widgets.contactos import record
    record._ACCOUNTS.clear()
    calls = []
    real = directory._contacts
    monkeypatch.setattr(directory, "_contacts", lambda: calls.append(1) or real())
    assert store.version("contactos") is None
    for n in range(20):
        assert record._by_account(f"someone{n}@example.com")["verdict"] == "none"
    assert len(calls) == 1, len(calls)
