"""A question before a deletion names WHAT goes, where, and whether it comes back (V2-953, node 4.707).

His rule: the confirmation says exactly what will happen, to what, and what it implies. Measured by text on a sandbox
(main 831cd3135): «¿Vacío la lista «Ferretería»? Se van sus 4 ítems.» named none of the four nor that `restore` brings
them back; «Voy a borrar 3 citas del 2026-12-03. Es permanente.» named none of the three, said the day as ISO and no
calendar, and said «Es permanente» although the agenda has a bounded trash. Now the list's question lists its rows (`agenda.confirm_values` → `listed`) and says they can be brought
back; the sweep's names its rows, the day in words and the one calendar they go from, and the sweep itself leaves a trash entry so its «I can bring them back» is true. ES and EN, each with a disarm.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from widgets import confirm_gate as gate

DAY = (date.today() + timedelta(days=5)).isoformat()
TITLES = ("Tornillos", "Tacos", "Lija")
EVENTS = ("Dentista", "Taller", "Cena")
WORDS = {"es": ("recupero", "las recupero", "de tu calendario «Personal»"),
         "en": ("bring them back", "bring them back", "from your “Personal” calendar")}


@pytest.fixture(params=("es", "en"))
def agenda(tmp_path, monkeypatch, request):
    monkeypatch.setenv("ZAELAR_LANGUAGE", request.param)
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.agenda import data as ag
    ag.apply_action("add_list", {"name": "Ferretería"})
    for t in TITLES:
        ag.apply_action("add_task", {"title": t, "list": "Ferretería"})
    db = ag.load_db()
    db["meetings"] = [{"id": f"m{i}", "title": t, "date": DAY, "startTime": f"1{i}:00", "googleCalendarId": "cal-p"}
                      for i, t in enumerate(EVENTS)]
    db.setdefault("google", {})["calendars"] = [{"id": "cal-p", "summary": "Personal"}]
    store.save(ag.WIDGET_ID, db)
    return request.param


def test_emptying_a_list_names_its_items_and_that_they_come_back(agenda):
    from widgets.agenda import data as ag, task_read
    lid = task_read.pick_list(ag.load_db(), "Ferretería")[0]["id"]     # the door hands the gate the list's id
    q = gate.own_question("agenda", "clear_list", {"list": lid})
    assert q and "3" in q and all(f"«{t}»" in q for t in TITLES) and WORDS[agenda][0] in q, q


def test_a_days_sweep_names_its_rows_the_day_in_words_and_the_calendar(agenda):
    q = gate.own_question("agenda", "clear_range", {"from": DAY, "to": DAY})
    assert q and all(f"«{t}»" in q for t in EVENTS) and WORDS[agenda][1] in q and WORDS[agenda][2] in q, q
    assert DAY not in q, "the day is said in words, never as ISO"


def test_what_the_sweep_takes_comes_back_as_the_question_says(agenda):
    """«If you change your mind, I can bring them back» is TRUE: the sweep leaves one trash entry and
    `undo_delete_event` puts the day back (the agenda goes direct, a bounded trash undoes it — CRIT-C3)."""
    from widgets.agenda import data as ag
    ag.apply_action("clear_range", {"from": DAY, "to": DAY})
    assert not [m for m in ag.load_db().get("meetings", []) if m.get("date") == DAY]
    ag.apply_action("undo_delete_event", {})
    assert sorted(m["title"] for m in ag.load_db().get("meetings", []) if m.get("date") == DAY) == sorted(EVENTS)


def test_disarm_without_the_names_the_questions_name_nothing(agenda, monkeypatch):
    monkeypatch.setattr(gate, "listed", lambda names, cap=6: "")
    from widgets.agenda import data as ag
    monkeypatch.setattr(ag, "confirm_values", lambda action, payload: {})
    for wid_act, p in ((("agenda", "clear_list"), {"list": "Ferretería"}), (("agenda", "clear_range"), {"from": DAY, "to": DAY})):
        q = gate.own_question(*wid_act, p) or ""
        assert not any(f"«{t}»" in q for t in TITLES + EVENTS), "the test cannot see the names it claims to read"
