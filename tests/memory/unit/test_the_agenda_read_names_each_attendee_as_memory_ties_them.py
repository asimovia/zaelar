"""The agenda's answer names each attendee by the verdict that ties her in memory (INI-084 step 1).

The class: memory tied an appointment to the person behind an attendee the calendar gave as an account nobody would
read as her, and `recall(who=)` found it; the agenda's own read still printed the raw strings and matched a question's
words against them, so «what do I have with her» read «nothing» there and the model believed the card over memory.
Two readers of one row disagreed on who is in it. Now the read says each attendee through the SAME resolver memory's
edge comes from (`record_relations.named`): one row carrying the value → that person's name; anything else → the
value as the source gave it, never a guess.

Varied: an opaque second address of her row; the question by her first name and by her whole name, ES and EN; a day
question that lists the row; an address two rows share and one nobody carries, both shown as given.
Disarms (seen red): `_people` returning the raw attendees; `named` taking the first name of a shared address.
"""
from __future__ import annotations

import pytest

from nucleo.memory_agent import records
from tests.memory.unit._address_book import add, book  # noqa: F401 — `book` is the fixture
from widgets import store
from widgets.agenda import query

SAT = "2027-03-13"


def _agenda(*meetings: dict) -> None:
    store.save("agenda", {"meetings": [dict(m) for m in meetings]})
    records.drain()


@pytest.mark.parametrize("question", ["¿Qué tengo con Marta?", "What do I have with Marta Ibáñez?"])
def test_an_opaque_account_is_read_as_the_person_who_carries_it(book, question):
    add(book, name="Marta Ibáñez", email="marta.ibanez@example.com", emails=["mbx-7731@nordvale.example"])
    _agenda({"meetingId": "m1", "title": "Revisión de diseño", "date": SAT, "startTime": "11:00",
             "attendees": ["mbx-7731@nordvale.example"]})
    got = query.read_query(question)
    assert "Revisión de diseño" in got and "con Marta Ibáñez" in got, got


def test_a_day_lists_each_attendee_by_name(book):
    add(book, name="Marta Ibáñez", email="marta.ibanez@example.com", emails=["mbx-7731@nordvale.example"])
    _agenda({"meetingId": "m1", "title": "Design review", "date": SAT, "startTime": "11:00",
             "attendees": ["mbx-7731@nordvale.example"]})
    got = query.read_query(f"What do I have on {SAT}?")
    assert "con Marta Ibáñez" in got and "mbx-7731" not in got, got


def test_a_shared_or_unknown_address_is_shown_as_given(book):
    add(book, name="Sam Ortiz", email="team@example.com")
    add(book, name="Sam Reyes", email="team@example.com")
    _agenda({"meetingId": "m1", "title": "Standup", "date": SAT, "startTime": "09:00",
             "attendees": ["team@example.com", "nobody@example.com"]})
    got = query.read_query(f"¿Qué tengo el {SAT}?")
    assert "con team@example.com, nobody@example.com" in got and "Sam" not in got, got
