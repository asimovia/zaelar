"""A reference that carries its DAY («Piano de Abril del martes 2026-10-13») names that occurrence (V2-781).

Measured in `agenda-everyday-edits__es` (2026-10-10): «el piano del martes que viene pásalo al miércoles, solo esa
semana» → move_meeting {title: "Piano - Abril del martes 2026-10-13", newDate: …} with no `date` — the whole SERIES
moved to Wednesdays, and «Hecho.»; «el martes 20 de octubre no hay clase de piano» → cancel_meeting {title: "Piano -
Abril del martes 20 de octubre de 2026"} matched nothing («No he entendido cuál quitar»). The model put the day in
the title; the agenda reads it out of there. Since V2-965 the act reads only `meetingId`: the reference goes through
the door (`refs.resolve_ids`), which resolves the row to its id and keeps the day the words carried as `date`.
"""
from __future__ import annotations

import datetime as dt

from tests.agent_headless.unit.test_the_everyday_agenda_edits import TUE, _isolated, _piano  # noqa: F401
from widgets.agenda import data as agenda


def _named(action: str, words: str, payload: dict) -> dict:
    """The caller's two calls through the door (INI-083 H5): his words give back the row with the day they carried;
    the second call names that row by its `item` (its id), and the act runs on the id and that day."""
    from widgets import refs
    r = refs.resolve("agenda", action, words, dict(payload))
    if not r.ok:
        assert len(r.rows) == 1, r.rows
        r = refs.resolve("agenda", action, r.rows[0]["item"], dict(r.payload))
    assert r.ok and r.payload.get("meetingId"), (r.needs, r.payload)
    return agenda.apply_action(action, r.payload)


def _days():
    return sorted(m["date"] for m in agenda.view_data()["meetings"] if m["title"] == "Piano de Abril")


def test_a_move_whose_title_carries_an_iso_day_moves_only_that_day():
    _piano()
    wk2 = TUE + dt.timedelta(weeks=1)
    _named("move_meeting", f"Piano de Abril del martes {wk2.isoformat()}",
           {"newDate": (wk2 + dt.timedelta(days=1)).isoformat()})
    days = _days()
    assert wk2.isoformat() not in days and (wk2 + dt.timedelta(days=1)).isoformat() in days
    assert (TUE + dt.timedelta(weeks=3)).isoformat() in days, "the rest of the series stays on Tuesdays"


def test_a_cancel_whose_title_carries_a_named_day_finds_the_appointment():
    _piano()
    wk3 = TUE + dt.timedelta(weeks=2)
    months = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
              "noviembre", "diciembre"]
    words = f"Piano de Abril del martes {wk3.day} de {months[wk3.month - 1]} de {wk3.year}"
    res = _named("cancel_meeting", words, {"date": wk3.isoformat()})
    assert res.get("ok") is not False, res
    assert wk3.isoformat() not in _days() and (TUE + dt.timedelta(weeks=3)).isoformat() in _days()
