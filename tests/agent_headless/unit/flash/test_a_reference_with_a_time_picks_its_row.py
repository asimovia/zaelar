"""Two rows with the same name: the caller tells them apart, never a token of the reference (INI-083 H5).

Demo run 2026-09-26: «Move it 30 minutes later» → `move_meeting` with the item «Catch up with Oscar tomorrow September
27 at 16:15», over two «Catch up with Oscar» at 15:30 and 16:15. The resolver used to read the hour out of the words
against each row's hint. Now the two homonyms go back to the calling model with their hints, and it calls again with
the row's `item` — it read the hour he said; the door only checks that the item is a row.
"""

from widgets import refs

ROWS = [{"id": "m1", "label": "Catch up with Oscar", "field": "title", "hint": "cita 2026-09-27 15:30"},
        {"id": "m2", "label": "Catch up with Oscar", "field": "title", "hint": "cita 2026-09-27 16:15"},
        {"id": "m3", "label": "Dentist", "field": "title", "hint": "cita 2026-09-29 17:00"}]


def _resolve(monkeypatch, ref):
    monkeypatch.setattr(refs, "_ref_index", lambda wid: ROWS)
    monkeypatch.setattr(refs, "id_field_for_action", lambda wid, a: "title", raising=False)
    return refs.resolve("agenda", "move_meeting", ref, {})


def test_homonyms_go_back_to_the_caller_with_their_hints(monkeypatch):
    for ref in ("Catch up with Oscar", "Catch up with Oscar tomorrow September 27 at 16:15"):
        r = _resolve(monkeypatch, ref)
        assert not r.ok and [x["item"] for x in r.rows][:2] == ["m1", "m2"], (ref, r.rows)
        assert {x["hint"] for x in r.rows[:2]} == {"cita 2026-09-27 15:30", "cita 2026-09-27 16:15"}


def test_the_item_it_calls_again_with_is_the_row(monkeypatch):
    r = _resolve(monkeypatch, "m2")
    assert r.ok and r.payload.get("title") == "m2"
