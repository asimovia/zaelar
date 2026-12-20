"""An entry knows WHEN it happens and WHO is in it, as its piece declares them (INI-084 step 1).

The class: a piece's record reached memory as a line of words, so «what do I have on Tuesday?» and «when do I see
Odile?» were read off a sentence, and a relation hung on a row id that a rewrite threw away. Now a collection declares
its time (`wall` or `instant`) and its people; the one sync places each entry (an interval, edges with who vouches for
them, replaced on every save) and `recall(who=, on=)` reads them. Memory names no piece.

Varied: ES and EN titles; a timed appointment and an all-day one asked from another zone; a contact renamed; an
attendee removed; an exact name, a loose one and an ambiguous one; a weekly series and a series whose piece fails;
a mirror re-import that hands the rows back as new dicts.
Disarms (each seen red): wall time read in his zone; edges not carried on supersede; relations accumulated instead
of replaced; the attendee type walked by the graph; the series hook's failure read as «no occurrence»; a day it
cannot read taken as any day; a person's entries cut before the day is read; a cut left unsaid; entries waiting
on a person starving her out of the batch; v16 deleting the entries' concept edges without keeping them.
"""
from __future__ import annotations

import os
import time

import pytest

from memory import api as memory
from memory import db as memdb
from nucleo.memory_agent import records
from tests.memory.unit._address_book import add, book  # noqa: F401 — `book` is the fixture
from widgets import store

TUE, WED, MON = "2027-03-09", "2027-03-10", "2027-03-08"     # a Tuesday, the next day, the day before


@pytest.fixture
def before_tuesday(monkeypatch):
    """Undated person queries only return upcoming entries. Keep the fixture week ahead."""
    from datetime import date
    from types import SimpleNamespace
    from memory.api import relations
    monkeypatch.setattr(relations, "_time", SimpleNamespace(strftime=date.fromisoformat(MON).strftime))


@pytest.fixture
def zone():
    """Set his zone; restored after."""
    before = os.environ.get("TZ")

    def _set(z: str):
        os.environ["TZ"] = z
        time.tzset()
    yield _set
    if before is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = before
    time.tzset()


def _agenda(*meetings: dict) -> list[dict]:
    store.save("agenda", {"meetings": [dict(m) for m in meetings]})
    records.drain()                                   # every pass a save owes, as the engine's drain runs them
    return store.load("agenda", {}).get("meetings") or []


def _days(got: dict) -> list[str]:
    return [x["day"] for x in got["lines"]]


@pytest.mark.parametrize("title, allday", [("Dentista", "Mercado de abastos"), ("Dentist", "Farmers market")])
def test_a_wall_time_is_the_same_day_from_any_zone(book, zone, title, allday):
    zone("Europe/Madrid")
    _agenda({"title": title, "date": TUE, "startTime": "10:00", "endTime": "11:00"},
            {"title": allday, "date": TUE, "allDay": True})
    zone("America/Los_Angeles")
    got = memory.recall(on=TUE)
    assert sorted(x["text"].split(" · ")[0] for x in got["lines"]) == sorted([title, allday]), got
    assert set(_days(got)) == {TUE}
    assert not memory.recall(on=MON)["lines"] and not memory.recall(on=WED)["lines"]


@pytest.mark.parametrize("title", ["Café con Odile", "Coffee with Odile"])
def test_who_finds_the_appointment_through_a_contact_renamed_since(book, before_tuesday, title):
    cid = add(book, name="Odile Lund")
    _agenda({"title": title, "date": TUE, "startTime": "09:00", "attendees": ["Odile Lund"]})
    got = memory.recall(who="Odile Lund")
    assert [x["text"].split(" · ")[0] for x in got["lines"]] == [title] and got["lines"][0]["by"] == "door"
    assert book.apply_action("update_contact", {"contactId": cid, "name": "Odile Lund-Varga"}).get("ok")
    records.sync()                                    # the contact's entry is rewritten: a new row, same identity
    got = memory.recall(who="Odile Lund-Varga")
    assert [x["text"].split(" · ")[0] for x in got["lines"]] == [title], got


def test_an_attendee_taken_off_loses_the_relation(book, before_tuesday):
    add(book, name="Rowan Pike")
    rows = _agenda({"title": "Catch up", "date": TUE, "startTime": "12:00", "attendees": ["Rowan Pike"]})
    assert memory.recall(who="Rowan Pike")["lines"]
    _agenda({**rows[0], "attendees": []})
    got = memory.recall(who="Rowan Pike")
    assert not got["lines"] and "nothing found" in got["text"], got


def test_a_loose_match_is_deduced_and_an_ambiguous_one_ties_nobody(book, before_tuesday):
    add(book, name="Quinn Ashdown")
    add(book, name="Sam Ortiz")
    add(book, name="Sam Reyes")
    _agenda({"title": "Revisión", "date": TUE, "startTime": "16:00", "attendees": ["Quin Ashdown"]},
            {"title": "Planning", "date": WED, "startTime": "10:00", "attendees": ["Sam"]})
    loose = memory.recall(who="Quinn Ashdown")
    assert [x["by"] for x in loose["lines"]] == ["deduced"] and "by deduced" in loose["text"], loose
    ambiguous = memory.recall(who="Sam")
    assert not ambiguous["lines"] and set(ambiguous["candidates"]) == {"Sam Ortiz", "Sam Reyes"}, ambiguous
    assert memory.recall(on=WED)["unresolved"] == 1                   # said on the answer it is in, never tied to both
    assert not memory.recall(who="Sam Ortiz")["lines"]


def test_a_series_answers_the_day_it_falls_on_and_says_when_it_could_not_check(book, monkeypatch):
    _agenda({"title": "Pilates", "date": "2027-03-02", "startTime": "19:00", "endTime": "20:00",
             "repeat": {"freq": "weekly", "interval": 1, "days": [1], "until": "", "skip": []}})
    assert _days(memory.recall(on=TUE)) == [TUE]
    assert not memory.recall(on=WED)["lines"]
    from widgets.agenda import record as agenda_record

    def broken(row, start, end):
        raise RuntimeError("the piece failed")
    monkeypatch.setattr(agenda_record, "occurs", broken)
    got = memory.recall(on=TUE)
    assert not got["lines"] and got["unchecked"] == 1 and "series not checked" in got["text"], got


def test_the_graph_never_walks_a_relation(book):
    from memory import graph_ppr
    add(book, name="Ines Varga")
    _agenda({"title": "Lunch", "date": TUE, "startTime": "13:00", "attendees": ["Ines Varga"]})
    db = memdb.get_db()
    appt = db.query_one("SELECT id FROM memories WHERE valid=1 AND kind='appointment'")["id"]
    person = db.query_one("SELECT id FROM memories WHERE valid=1 AND kind='contact'")["id"]
    assert db.query_one("SELECT COUNT(*) AS n FROM edges WHERE type='attendee'")["n"] == 1
    assert appt not in graph_ppr.personalized_pagerank({person: 1.0})
    assert person not in graph_ppr.personalized_pagerank({appt: 1.0})


def test_ids_are_minted_once_and_a_reimport_keeps_them(book):
    rows = _agenda({"title": "Reunión", "date": TUE, "startTime": "10:00",
                    "googleCalendarId": "a", "googleId": "g1", "source": "google"},
                   {"title": "Dentist", "date": WED})
    ids = {r["title"]: r["meetingId"] for r in rows}
    assert all(ids.values()) and len(set(ids.values())) == 2
    again = _agenda(*({k: v for k, v in r.items() if k != "meetingId"} if r.get("googleId") else r for r in rows))
    assert {r["title"]: r["meetingId"] for r in again} == ids          # the mirror's rows come back as new dicts
    again = _agenda(*again)
    assert {r["title"]: r["meetingId"] for r in again} == ids and len(again) == 2
    from widgets import mint
    assert mint.backfill() == 0                                         # idempotent: nothing left to fill


def test_memory_and_the_sync_name_no_piece():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[3]
    for f in ("memory/api/relations.py", "memory/intervals.py", "memory/edges.py",
              "nucleo/memory_agent/record_relations.py", "nucleo/memory_agent/records.py"):
        text = (root / f).read_text(encoding="utf-8").lower()
        assert "agenda" not in text and "contactos" not in text and "meeting" not in text, f


def test_a_day_is_found_among_many_earlier_entries(book, monkeypatch):
    from memory.api import relations
    monkeypatch.setattr(relations, "SERIES_MAX", 0)
    earlier = [{"title": f"Gym {i}", "date": f"2027-02-{i + 1:02d}", "startTime": "07:00"} for i in range(25)]
    _agenda(*earlier, {"title": "Médico", "date": TUE, "startTime": "09:00"})
    assert [x["day"] for x in relations.read(on=TUE, k=1)["lines"]] == [TUE]


def test_an_entry_hangs_no_concept_of_its_own(book):
    _agenda({"title": "Yoga en el parque", "date": TUE, "startTime": "08:00"})
    db = memdb.get_db()
    assert db.query_one("SELECT COUNT(*) AS n FROM memories WHERE kind='concept'")["n"] == 0
    assert db.query_one("SELECT COUNT(*) AS n FROM edges WHERE type='about'")["n"] == 0


def test_v16_drops_the_concept_edges_an_entry_got_before_and_what_it_once_kept_is_gone(book):
    add(book, name="Lucía Prado")
    records.sync()
    db = memdb.get_db()
    person = db.query_one("SELECT id FROM memories WHERE valid=1 AND kind='contact'")["id"]
    hub = db.execute("INSERT INTO memories (level, kind, text, created, updated) VALUES ('long','concept','amigos',0,0)")
    hub = db.query_one("SELECT id FROM memories WHERE kind='concept'")["id"]
    db.execute("INSERT INTO edges (from_id, to_id, type) VALUES (?,?,'about'), (?,?,'about')", (person, hub, hub, person))
    db.execute("CREATE TABLE edges_v16_about (from_id INTEGER, to_id INTEGER, type TEXT, weight REAL)")  # kept by v16
    db.execute("PRAGMA user_version=15")
    memdb.reset_db()
    db = memdb.get_db()
    assert db.query_one("PRAGMA user_version")[0] == 16
    assert db.query_one("SELECT COUNT(*) AS n FROM edges WHERE type='about'")["n"] == 0
    assert not db.query_one("SELECT 1 FROM sqlite_master WHERE name='edges_v16_about'"), "step 1 is done: it goes"


@pytest.mark.parametrize("on", ["el martes", "2027-02-30", "next tuesday"])
def test_a_day_it_cannot_read_is_said_never_read_as_any_day(book, on):
    _agenda({"title": "Médico", "date": TUE, "startTime": "09:00"})
    got = memory.recall(on=on)
    assert not got["lines"] and "not a day" in got["text"], got


def test_someone_with_three_hundred_appointments_is_read_from_today_and_any_cut_said(book):
    """R1: a person's entries were cut to the oldest before the day was read, so her latest day said «nothing». With no
    day, her entries are read from today on, nearest first, and the cut says where the rest fall — a day eleven days
    ahead was hidden behind the newest twenty and read as «nothing that day» (INI-084 T13m)."""
    from datetime import date, timedelta
    add(book, name="Vera Holm")
    today = date.today()
    days = [(today + timedelta(days=i - 100)).isoformat() for i in range(300)]
    _agenda(*({"title": f"Session {i}", "date": d, "startTime": "10:00", "attendees": ["Vera Holm"]}
              for i, d in enumerate(days)))
    got = memory.recall(who="Vera Holm", on=days[-1])
    assert [x["text"].split(" · ")[0] for x in got["lines"]] == ["Session 299"], got["text"][-300:]
    anyday = memory.recall(who="Vera Holm")
    shown = [x["day"] for x in anyday["lines"]]
    assert shown[0] == today.isoformat() and shown == sorted(shown), shown[:3]           # nearest first, none past
    assert (anyday["shown"], anyday["total"]) == (len(shown), 200)                       # the count as a datum (O3)
    assert f"the other {200 - len(shown)} fall after {shown[-1]}" in anyday["text"]      # where the rest falls…
    assert "100 more fall before today" in anyday["text"], anyday["text"][-300:]          # …and the past, by on=
    assert anyday["text"].startswith("(his entries with Vera Holm")                      # whose its lines are
    from nucleo.conversation_host import tools_read
    data = tools_read._recall({"query": "", "who": "Vera Holm"}).data
    assert data["total"] == 200 and data["shown"] == len(data["lines"])               # …and what the model reads:
    assert data["with"] == "Vera Holm" and data["before"] == 100                        # whose, and the past left out


@pytest.mark.parametrize("title", ["Firma del contrato", "Contract signing"])
def test_an_appointment_saved_a_moment_ago_is_read_by_who_and_on(book, title):
    """A who/on read runs the refresh the entries' writer set, like any read of a record lane: a meeting and a contact
    saved now, with no pass of the sync in between, are read at once (not after the next REM or start)."""
    _agenda()
    add(book, name="Odile Lund")
    store.save("agenda", {"meetings": [{"title": title, "date": TUE, "startTime": "12:00", "attendees": ["Odile Lund"]}]})
    assert [x["text"].split(" · ")[0] for x in memory.recall(who="Odile", on=TUE)["lines"]] == [title]
    assert [x["text"].split(" · ")[0] for x in memory.recall(on=TUE)["lines"]] == [title]


def test_an_entry_with_her_and_no_day_is_read_last_never_dropped(book, before_tuesday):
    """A row with her and no day has no `starts`: the from-today bound must not drop it uncounted (#636 R1)."""
    add(book, name="Iris Vale")
    _agenda({"title": "Call Iris", "date": "", "startTime": "", "attendees": ["Iris Vale"]},
            {"title": "Review with Iris", "date": TUE, "startTime": "10:00", "attendees": ["Iris Vale"]})
    got = memory.recall(who="Iris Vale")
    assert [x["text"].split(" · ")[0] for x in got["lines"]] == ["Review with Iris", "Call Iris"], got["text"]
    assert not got.get("before"), got


def test_no_id_carries_from_an_incomplete_or_ambiguous_mirror(book):
    event = {"title": "Lecture", "date": TUE, "googleId": "g1", "source": "google"}
    old = _agenda(dict(event))[0]["meetingId"]
    assert _agenda(dict(event))[0]["meetingId"] != old
    event["googleCalendarId"] = "a"
    single = _agenda(dict(event))[0]["meetingId"]
    twins = _agenda(dict(event), dict(event))
    assert single not in {r["meetingId"] for r in twins}
    assert _agenda(dict(event))[0]["meetingId"] not in {r["meetingId"] for r in twins}
