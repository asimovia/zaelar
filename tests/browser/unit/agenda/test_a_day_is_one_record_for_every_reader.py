"""A day is ONE record for every reader: its appointments AND its timed tasks (V2-967).

The agenda keeps a day in two collections: the calendar's `meetings` and the lists' `tasks` that carry an hour. Each
reader of «a day» read one of them: `show_day` answered with the meetings only, `read_query` called a day with no
meeting «LIBRE … the complete record of the day», the prompt's today block said «nada», and finding free time offered
the hour a task already held — while the card on screen placed the task. Now every reader goes through `day.record`,
and only it may say a day is free.

Varied: the question's words and language, a task dated another day, a task in another list beside an appointment,
the day's answer read back as the model's receipt and as the evidence its figures are checked against.
"""
from __future__ import annotations

import datetime as dt
import json

import pytest

TODAY, TOMORROW = dt.date.today().isoformat(), (dt.date.today() + dt.timedelta(days=1)).isoformat()


@pytest.fixture
def ag(tmp_path, monkeypatch):
    """ISOLATED store — never the operator's real agenda."""
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as d
    return d


def _task(ag, title: str, **kw) -> str:
    got = ag.apply_action("add_task", {"title": title, **kw})
    assert got.get("ok") is not False, got
    return next(t["id"] for t in ag.load_db()["tasks"] if t["title"] == title)


@pytest.mark.parametrize("question", ["¿qué tengo hoy en la agenda?", "what do I have today?", "agenda de hoy"])
def test_a_timed_task_is_on_its_day_for_every_reader(ag, question):
    from widgets.agenda import free, query
    tid = _task(ag, "Llamar al fontanero", time="10:00")
    said = query.read_query(question)
    assert "Llamar al fontanero" in said and "10:00" in said and tid in said, said
    assert "LIBRE" not in said, "a day with a timed task was called free"
    [row] = ag.apply_action("show_day", {"day": "hoy"})["result"]["items"]
    assert (row["kind"], row["id"], row["startTime"]) == ("task", tid, "10:00") and tid.startswith("atk"), row
    assert "Llamar al fontanero" in ag.today_line()
    assert [(s, t) for s, _e, t in free.busy(ag.load_db(), TODAY)] == [(600, "Llamar al fontanero")]
    plans = {d["date"]: d["plan"]["blocks"] for d in ag.view_data()["days"]}
    assert [b["taskId"] for b in plans[TODAY] if b.get("taskId")] == [tid]
    assert not [b for b in plans[TOMORROW] if b.get("taskId")], "an undated timed task is today's, not every day's"


def test_a_task_dated_tomorrow_is_tomorrows_only(ag):
    from widgets.agenda import query
    _task(ag, "Recoger el paquete", date=TOMORROW, time="16:30")
    assert "Recoger el paquete" in query.read_query("what's on tomorrow?")
    assert "Recoger el paquete" not in query.read_query("what do I have today?")
    assert ag.apply_action("show_day", {"day": "hoy"})["result"]["items"] == []
    plans = {d["date"]: d["plan"]["blocks"] for d in ag.view_data()["days"]}
    assert not [b for b in plans[TODAY] if b.get("taskId")] and [b for b in plans[TOMORROW] if b.get("taskId")]


def test_an_appointment_and_a_task_of_another_list_are_one_day_in_time_order(ag):
    from widgets.agenda import query
    ag.apply_action("add_list", {"name": "Obra"})
    tid = _task(ag, "Revisar presupuesto", list="Obra", time="09:15")
    ag.apply_action("add_meeting", {"title": "Dentista", "date": TODAY, "startTime": "12:00", "endTime": "12:30"})
    items = ag.apply_action("show_day", {"day": TODAY})["result"]["items"]
    assert [(r["kind"], r["title"]) for r in items] == [("task", "Revisar presupuesto"), ("appointment", "Dentista")]
    mid = next(m["meetingId"] for m in ag.load_db()["meetings"] if m["title"] == "Dentista")
    assert items[0]["list"] == "Obra" and items[0]["id"] == tid and items[1]["id"] == mid, items
    said = query.read_query("qué tengo hoy")
    assert said.index("Revisar presupuesto") < said.index("Dentista") and "(2)" in said, said


def test_a_day_with_neither_is_free_and_says_it_read_both(ag):
    from widgets.agenda import query
    _task(ag, "Comprar pan")                                    # no hour: a checklist item is no part of the day
    said = query.read_query("what do I have today?")
    assert "LIBRE" in said and "tareas" in said, said


def test_the_days_rows_reach_the_model_as_fields_and_back_its_figures(ag):
    """C2: the receipt cut every row past its third level to `str(dict)` — a blob, not fields; and the figures the
    claims checker reads come from that receipt."""
    from nucleo.conversation_host.acts_widget import receipt
    from nucleo.conversation_host.tools_read import _text_evidence
    _task(ag, "Llamar al fontanero", time="10:00")
    for i in range(4):
        ag.apply_action("add_meeting", {"title": f"Reunión {i}", "date": TODAY, "startTime": f"1{i + 1}:00"})
    got = receipt("agenda", ag.apply_action("show_day", {"day": "hoy"}), True)
    rows = got["result"]["items"]
    assert all(isinstance(r, dict) for r in rows if r != "…"), rows
    assert rows[0]["startTime"] == "10:00" and rows[0]["kind"] == "task", rows
    assert "{'" not in json.dumps(got, ensure_ascii=False)
    assert 10.0 in _text_evidence("widget:agenda", got)[0].numbers


def test_show_day_reads_what_its_manifest_declares_and_the_door_folds_its_synonyms(ag):
    """C3: the model's `{date: …}` was refused «it takes {day, anchor}» while the handler read `date` itself."""
    from widgets import contract
    for key in ("date", "view"):
        assert contract.model_keys("agenda", "show_day", {key: "mañana"}) is None, key
        assert contract.fold_aliases("agenda", "show_day", {key: "mañana"})["day"] == "mañana"
    unsaid = ag.apply_action("show_day", {})["view"]["sel"]
    assert ag.apply_action("show_day", {"date": "pasado mañana"})["view"]["sel"] == unsaid, \
        "the handler reads only its declared key; the funnel folds the synonym before it"
