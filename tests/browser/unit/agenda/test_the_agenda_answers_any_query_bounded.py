"""V2-967 T2 · The agenda answers ANY query through one bounded door, and says how complete the answer is (node 4.852).

The class: a reader answered about the agenda from a bounded or partial read (one collection of a day, the card's
horizon, a first page) and said «none» or «free». Now every `rows.list` answers {rows, n, truncated, more,
range_read, complete, answered}; the agenda's `record` collection is every commitment of a span of days (appointments,
birthdays, timed tasks, series and stretches on each day they fall), read through the widget's `read_rows` seam and
bounded by what its manifest declares (400 days, 40 rows). «Free» is only `complete and n == 0`.

Varied over: the question's words and language (dentist/dentista, inspection/ITV, lunch/comida); an empty range; a
five-year range (clipped); a daily series with no end read over a year (truncated, in time order); a yearly birthday
three years out; a timed stretch Friday→Sunday on each of its days; one occurrence, `from` and `whole` on a yearly
series; another widget declaring a range (the mechanism is generic).
"""
import datetime as _dt

import pytest


def _day(offset: int) -> str:
    return (_dt.date.today() + _dt.timedelta(days=offset)).isoformat()


@pytest.fixture
def ag(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data, gcal
    monkeypatch.setattr(gcal, "svc", lambda: None)
    db = data.load_db()
    nxt = _dt.date.today().year + 1
    db["meetings"] = [
        {"meetingId": "mtg_dent", "title": "Dentista Dr. Ruiz", "date": f"{nxt}-03-10", "startTime": "10:00", "endTime": "10:30"},
        {"meetingId": "mtg_itv", "title": "ITV del coche", "date": f"{nxt}-06-02", "startTime": "09:00", "endTime": "09:30"},
        {"meetingId": "mtg_lunch", "title": "Comida", "date": _day(20), "startTime": "14:00", "endTime": "16:00",
         "attendees": ["padres del colegio"]},
        {"meetingId": "mtg_gym", "title": "Gym", "date": _day(1), "startTime": "07:00", "endTime": "08:00",
         "repeat": {"freq": "daily", "interval": 1, "until": ""}}]
    db["tasks"] = []
    store.save(data.WIDGET_ID, db)
    return data


def _list(where, **kw):
    from widgets import rows
    got = rows.plan("agenda", "list", {"collection": "record", "where": where, **kw})
    assert got["ok"], got
    return got


@pytest.mark.parametrize("terms", [["dentist", "dentista"], ["dentista"], ["Ruiz"]])
def test_a_subject_next_year_is_found_in_any_wording(ag, terms):
    y = _dt.date.today().year + 1
    got = _list({"date>=": f"{y}-01-01", "date<=": f"{y}-12-31", "title|notes|location~": terms})
    assert [r["id"] for r in got["rows"]] == ["mtg_dent"] and got["complete"] and got["n"] == 1
    assert "complete" in got["answered"]


def test_the_inspection_is_found_by_either_word_and_the_lunch_by_who_comes(ag):
    y = _dt.date.today().year + 1
    itv = _list({"date>=": f"{y}-01-01", "date<=": f"{y}-12-31", "title|notes~": ["inspection", "ITV"]})
    assert [r["id"] for r in itv["rows"]] == ["mtg_itv"]
    lunch = _list({"date>=": _day(0), "date<=": _day(180), "title|attendees|notes~": ["lunch", "colegio"]})
    assert [r["id"] for r in lunch["rows"]] == ["mtg_lunch"] and lunch["rows"][0]["kind"] == "appointment"


def test_an_empty_range_is_complete_and_only_then_free(ag):
    got = _list({"date>=": _day(0), "date<=": _day(0)})
    assert got["n"] == 0 and got["complete"] is True and got["range_read"] == {"from": _day(0), "to": _day(0), "clipped": False}


def test_a_five_year_range_is_clipped_and_never_complete(ag):
    got = _list({"date>=": _day(2), "date<=": _day(5 * 365), "title~": "nothing like this"})
    assert got["n"] == 0 and got["complete"] is False and got["range_read"]["clipped"] is True
    assert got["range_read"]["to"] == _day(2 + 399) and "CLIPPED" in got["answered"]


def test_a_daily_series_over_a_year_is_cut_in_time_order_and_says_how_many_more(ag):
    got = _list({"date>=": _day(0), "date<=": _day(364), "title~": "gym"})
    assert got["n"] == 364 and len(got["rows"]) == 40 and got["truncated"] and got["more"] == 324
    assert [r["date"] for r in got["rows"]] == sorted(r["date"] for r in got["rows"]) and not got["complete"]
    assert got["rows"][0]["series"]


def test_a_birthday_forever_is_read_three_years_out_and_its_series_ends_from_a_date(ag):
    today = _dt.date.today()
    first = _dt.date(today.year, 3, 4).isoformat()
    res = ag.apply_action("add_meeting", {"title": "Cumpleaños de Ana", "date": first, "allDay": True,
                                          "repeat": "yearly", "category": "birthday"})
    assert res.get("ok") is not False, res
    out = _list({"date>=": f"{today.year + 3}-01-01", "date<=": f"{today.year + 3}-12-31", "kind": "birthday"})
    assert [(r["date"], r["kind"]) for r in out["rows"]] == [(f"{today.year + 3}-03-04", "birthday")]
    mid = out["rows"][0]["id"]                     # what the query hands back is what an edit names
    one = ag.apply_action("cancel_meeting", {"meetingId": mid, "date": f"{today.year + 2}-03-04"})
    assert one.get("ok") is not False, one
    span = {"date>=": f"{today.year + 1}-01-01", "date<=": f"{today.year + 2}-12-31", "kind": "birthday"}
    assert [r["date"][:4] for r in _list(span)["rows"]] == [str(today.year + 1)]
    cut = ag.apply_action("cancel_meeting", {"meetingId": mid, "from": f"{today.year + 3}-01-01"})
    assert cut.get("ok") is not False, cut
    later = {"date>=": f"{today.year + 3}-01-01", "date<=": f"{today.year + 4}-03-31", "kind": "birthday"}
    assert _list(later)["n"] == 0
    gone = ag.apply_action("cancel_meeting", {"meetingId": mid, "whole": True})
    assert gone.get("ok") is not False, gone
    assert _list({"date>=": f"{today.year + 1}-01-01", "date<=": f"{today.year + 1}-12-31", "kind": "birthday"})["n"] == 0


def test_a_timed_stretch_is_one_row_on_every_day_it_covers(ag):
    d = _dt.date.today() + _dt.timedelta(days=30)
    fri = d + _dt.timedelta(days=(4 - d.weekday()) % 7)
    sun = fri + _dt.timedelta(days=2)
    res = ag.apply_action("add_meeting", {"title": "Weekend trip", "date": fri.isoformat(), "startTime": "18:00",
                                          "endTime": "20:00", "endDate": sun.isoformat()})
    assert res.get("ok") is not False, res
    rows = [m for m in ag.load_db()["meetings"] if m.get("title") == "Weekend trip"]
    assert len(rows) == 1 and rows[0]["endDate"] == sun.isoformat() and "repeat" not in rows[0]
    got = _list({"date>=": fri.isoformat(), "date<=": sun.isoformat(), "title~": "trip"})
    assert [(r["date"], r["startTime"], r["endTime"]) for r in got["rows"]] == [
        (fri.isoformat(), "18:00", "23:59"), ((fri + _dt.timedelta(days=1)).isoformat(), "00:00", "23:59"),
        (sun.isoformat(), "00:00", "20:00")]
    from widgets.agenda import free
    assert free.busy(ag.load_db(), (fri + _dt.timedelta(days=1)).isoformat())


def test_a_timed_task_is_in_the_record_with_its_kind(ag):
    from widgets import store
    db = ag.load_db()
    db["tasks"] = [{"id": "atk1", "title": "Llamar al banco", "date": _day(3), "startTime": "10:00", "status": "todo"}]
    store.save(ag.WIDGET_ID, db)
    got = _list({"date": _day(3)})
    assert [(r["id"], r["kind"]) for r in got["rows"]] == [("mtg_gym", "appointment"), ("atk1", "task")]


def test_another_widget_declaring_a_range_is_read_the_same_way(monkeypatch):
    """The mechanism is the rows door's, not the agenda's: any collection that declares `range` is read by its seam."""
    from widgets import hooks, rows
    spec = {"logs": {"id": "id", "ops": ["list"], "range": {"field": "date", "max_days": 7}, "max_rows": 2}}
    monkeypatch.setattr(rows, "declared", lambda wid: spec if wid == "diary" else {})
    asked = []

    def _call(wid, name, coll, lo, hi, **kw):
        asked.append((wid, name, coll, lo, hi))
        return [{"id": f"d{i}", "date": lo} for i in range(3)]
    monkeypatch.setattr(hooks, "call", _call)
    got = rows.plan("diary", "list", {"collection": "logs", "where": {"date>=": "2030-01-01", "date<=": "2030-01-31"}})
    assert asked == [("diary", "read_rows", "logs", "2030-01-01", "2030-01-07")]
    assert got["n"] == 3 and len(got["rows"]) == 2 and got["more"] == 1 and got["range_read"]["clipped"]
    assert got["complete"] is False


def test_a_range_its_seam_cannot_read_is_refused_never_empty(monkeypatch):
    from widgets import hooks, rows
    monkeypatch.setattr(rows, "declared", lambda wid: {"logs": {"id": "id", "ops": ["list"], "range": {"max_days": 7}}})
    monkeypatch.setattr(hooks, "call", lambda *a, **k: hooks.NONE)
    got = rows.plan("diary", "list", {"collection": "logs", "where": {}})
    assert got["ok"] is False and got["error"] == "unread"


def test_the_manager_reads_the_same_query_through_read_widget(ag):
    from nucleo.conversation_host import tools_read
    y = _dt.date.today().year + 1
    q = {"collection": "record", "where": {"date>=": f"{y}-01-01", "date<=": f"{y}-12-31", "title~": "dentist|dentista".split("|")}}
    res = tools_read._widget({"widget": "agenda", "question": "dentist next year", "query": q})
    assert res.status == "ok" and res.data["n"] == 1 and res.data["complete"] is True
    assert res.data["rows"][0]["id"] == "mtg_dent"
    schema = dict((s.name, s.schema) for s in tools_read.catalog())["read_widget"]
    assert schema["properties"]["query"]["type"] == "object" and schema["required"] == ["widget", "question"]


def test_a_clause_on_a_field_no_row_carries_is_refused_never_a_complete_none(ag):
    """Measured on the real model: `{'start>=': …}` over rows that keep `date` matched nothing and read as «none»."""
    from widgets import rows
    y = _dt.date.today().year + 1
    got = rows.plan("agenda", "list", {"collection": "record", "where": {"start>=": f"{y}-01-01", "title~": "dentista"}})
    assert got["ok"] is False and got["error"] == "unknown_field" and "start" in got["detail"] and "date" in got["fields"]
    raw = rows.plan("agenda", "list", {"collection": "meetings", "where": {"start>=": f"{y}-01-01"}})
    assert raw["ok"] is False and raw["error"] == "unknown_field"


def test_the_read_names_the_collections_a_query_reads_and_takes_the_query_as_a_literal(ag):
    """The model wrote the query as a Python literal and on a collection it guessed: the read says which ones exist and
    what each holds, and the literal is read as the same object."""
    from nucleo.conversation_host import tools_read
    plain = tools_read._widget({"widget": "agenda", "question": "what is there"})
    assert "record" in plain.data["queries"] and "series" in plain.data["queries"]["meetings"]
    y = _dt.date.today().year + 1
    lit = str({"collection": "record", "where": {"date>=": f"{y}-01-01", "date<=": f"{y}-12-31", "title~": "dentista"}})
    got = tools_read._widget({"widget": "agenda", "question": "dentista", "query": lit})
    assert got.status == "ok" and got.data["n"] == 1
    wrong = tools_read._widget({"widget": "agenda", "question": "x", "query": {"collection": "items", "where": {}}})
    assert wrong.status == "failed" and "record" in wrong.data["about"]


def test_from_beside_whole_cuts_the_series_never_removes_it(ag):
    """Measured on the real model: «delete her birthday from 2029 on» came as {whole, from} and every year went."""
    y = _dt.date.today().year
    ag.apply_action("add_meeting", {"title": "Cumpleaños de Ana", "date": f"{y + 1}-03-04", "allDay": True,
                                    "repeat": "yearly", "category": "birthday"})
    mid = next(m["meetingId"] for m in ag.load_db()["meetings"] if "Ana" in m["title"])
    res = ag.apply_action("cancel_meeting", {"meetingId": mid, "whole": True, "from": f"{y + 3}-01-01"})
    assert res.get("ok") is not False, res
    left = [r["date"] for yr in range(y + 1, y + 5)            # a year a read: 400 days is the bound
            for r in _list({"date>=": f"{yr}-01-01", "date<=": f"{yr}-12-31", "kind": "birthday"})["rows"]]
    assert left == [f"{y + 1}-03-04", f"{y + 2}-03-04"]


def test_a_read_by_words_hands_back_the_id_an_edit_names(ag):
    from widgets.agenda import query
    got = query.read_query("dentista Ruiz")
    assert "id=mtg_dent" in got and got.count("id=mtg_dent") == 1


def test_a_rule_sent_to_the_one_off_notice_names_the_act_that_takes_it(ag):
    """Measured on the real model: «Ana's birthday, every year» went to `add_reminder` with `recurrence`, was refused,
    and the rule was dropped for a one-off. The refusal names the act of the same widget that takes it."""
    from widgets import contract
    got = contract.undeclared("agenda", "add_reminder", {"payload": {"title": "", "notice_at": ""}},
                              {"title": "Ana", "recurrence": "yearly"}, field_scope="every act")
    assert got["error"] == "field_unknown" and "add_meeting" in got["detail"]
    assert contract.fold_aliases("agenda", "add_meeting", {"title": "Ana", "recurrence": "yearly"}).get("repeat") == "yearly"


@pytest.mark.parametrize("said", ["birthday", "Birthday", "cumpleaños", "Cumpleaños"])
def test_a_category_in_either_language_lands_as_its_one_declared_value(said):
    """The Advisor's patch-read of #782: `category` is a declared value set and each value's word in each language is in
    the pack (`values.agenda.category`), so «cumpleaños» and «birthday» are one value; one the set lacks is refused."""
    from widgets import field_types
    assert field_types.coerce("agenda", "add_meeting", {"category": said})["category"] == "birthday"
    assert field_types.coerce("agenda", "update_meeting", {"category": "trabajo"})["category"] == "work"
    assert field_types.unknown_value("agenda", "add_meeting", {"category": said}) is None
    # his own word is kept as it came, a free colour with no kind: never refused (a refusal costs him a turn)
    assert field_types.unknown_value("agenda", "add_meeting", {"category": "dentista"}) is None
    assert field_types.coerce("agenda", "add_meeting", {"category": "dentista"})["category"] == "dentista"


def test_a_kind_is_what_the_record_declares_never_a_literal(ag, monkeypatch):
    from widgets import store
    from widgets.agenda import day
    db = ag.load_db()
    db["meetings"].append({"meetingId": "mtg_aniv", "title": "Aniversario", "date": _day(5), "allDay": True,
                           "category": "social"})
    store.save(ag.WIDGET_ID, db)
    assert [r["kind"] for r in _list({"date": _day(5)})["rows"] if r["id"] == "mtg_aniv"] == ["appointment"]
    monkeypatch.setattr(day, "kinds", lambda: {"anniversary": {"category": "social"}})
    assert [r["kind"] for r in _list({"date": _day(5)})["rows"] if r["id"] == "mtg_aniv"] == ["anniversary"]


@pytest.mark.parametrize("rule", ["0 9 4 3 *", "yearly", "every year on March 4"])
def test_a_rule_in_a_day_field_is_refused_naming_where_a_rule_goes(rule):
    """A repetition rule sent in a day field (a cron, a frequency) is refused naming the fields this widget declares
    `rule` — read from the manifest, never a hard-coded action."""
    from widgets import field_types
    detail = field_types.model_form("agenda", "add_reminder", {"title": "x", "when": rule})["detail"]
    assert "`add_meeting.repeat`" in detail


def test_a_date_in_the_wrong_form_is_not_told_about_rules(monkeypatch):
    from widgets import field_types
    assert "repeat" not in field_types.model_form("agenda", "add_reminder", {"title": "x", "date": "2027-03-04"})["detail"]
    assert "repeat" not in field_types.model_form("agenda", "add_reminder", {"title": "x", "when": "2027-03-04 09:00"})["detail"]
    monkeypatch.setattr(field_types, "rule_fields", lambda wid: [])
    assert "repeat" not in field_types.model_form("agenda", "add_reminder", {"title": "x", "when": "0 9 4 3 *"})["detail"]


def test_his_own_category_is_kept_and_reads_back_with_no_kind(ag):
    res = ag.apply_action("add_meeting", {"title": "Revisión", "date": _day(6), "startTime": "10:00",
                                           "category": "dentista"})
    assert (res.get("stored") or {}).get("category") == "dentista", res
    row = [r for r in _list({"date": _day(6)})["rows"] if r.get("title") == "Revisión"]
    assert row and row[0]["kind"] == "appointment" and row[0].get("category") == "dentista"
