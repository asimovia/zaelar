"""A reminder is asked for what it lacks, and «set» is said only from its row in the agenda, read back (INI-042 H6).

Measured on a cloud session (2026-11-26): «set a reminder on Monday at five, too» → `add_reminder {notice_at: "… 17:00",
commitment: "Recordatorio"}` — WHAT to remind him of was never said, the model filled a placeholder, the scheduler took
it, the receipt came back `done: unverifiable` (the act declared its effect unreadable) and the turn said «Set for
Monday at five». Asked what it was about, there was nothing he could find in the agenda's list.

Two rules, each on a piece that already existed:
  · the act declares both its required slots (what, when) and the card ASKS for a missing one (`notice._a_add_reminder`,
    the same `asked` door the moment already had) — never a placeholder;
  · the act declares its end state over the agenda's own row (`reminders` = the card's `systemTasks`), rendered by the
    card's `spec_call` with the act's own readers: the receipt is `met` only when that row is read back.
"""
from __future__ import annotations

import datetime as dt
import importlib
import json
import pathlib

import pytest

from widgets.agenda import notice, spec_call as _spec_call_mod

FAR = (dt.date.today() + dt.timedelta(days=40)).isoformat()


def _door(payload, jobs):
    return notice._a_add_reminder("add_reminder", payload, {}, {}), list(jobs.values())


# ── what it lacks is asked ───────────────────────────────────────────────────────────────────────────────────

def test_a_reminder_with_no_what_asks_what_and_schedules_nothing(_scheduler_never_touches_the_live_journal):
    r, jobs = _door({"notice_at": f"{FAR} 17:00"}, _scheduler_never_touches_the_live_journal)
    assert r.get("ok") is False and r.get("verdict") == "asked", r
    assert r.get("say") == "widgets.agenda.notice_what" and not jobs, (r, jobs)


@pytest.mark.parametrize("what", ["Recordatorio", "reminder", "  Aviso. ", "Reminder!"])
def test_a_what_that_is_only_the_notices_own_name_is_asked(what, _scheduler_never_touches_the_live_journal):
    """Measured 3 of 4 on the sandbox (es, en): with no what said, the model wrote the notice's own name as its title."""
    r, jobs = _door({"title": what, "date": FAR, "time": "17:00"}, _scheduler_never_touches_the_live_journal)
    assert r.get("verdict") == "asked" and r.get("say") == "widgets.agenda.notice_what" and not jobs, r


def test_a_what_that_names_more_than_the_notice_is_kept(_scheduler_never_touches_the_live_journal):
    r, jobs = _door({"title": "recordatorio de la ITV", "date": FAR, "time": "17:00"}, _scheduler_never_touches_the_live_journal)
    assert r.get("ok") and jobs, r


def test_disarmed_the_notices_own_name_is_scheduled_again(monkeypatch, _scheduler_never_touches_the_live_journal):
    monkeypatch.setattr(notice, "_NAMES", "agenda.no_such_line")
    r, jobs = _door({"title": "Recordatorio", "date": FAR, "time": "17:00"}, _scheduler_never_touches_the_live_journal)
    assert r.get("ok") and jobs, "the mutation did not land"


def test_a_reminder_with_neither_asks_both_at_once(_scheduler_never_touches_the_live_journal):
    r, jobs = _door({}, _scheduler_never_touches_the_live_journal)
    assert r.get("verdict") == "asked" and r.get("say") == "widgets.agenda.notice_what_when" and not jobs, r


def test_every_question_is_in_both_languages():
    root = pathlib.Path(notice.__file__).resolve().parents[2] / "i18n" / "genesis"
    for code in ("es", "en"):
        ui = json.loads((root / code / "ui.json").read_text(encoding="utf-8"))
        assert all(str(ui.get(k) or "").strip() for k in notice._ASKS.values()), code


# ── «set» only from its row ──────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def agenda_rows(monkeypatch):
    """The agenda's view as the circuit reads it (`nucleo.truth.widget_view`): only its `systemTasks` matter here."""
    from nucleo import truth
    rows: list[dict] = []
    monkeypatch.setattr(truth, "widget_view", lambda wid: {"systemTasks": list(rows)} if wid == "agenda" else None)
    return rows


def _receipt(payload, wait_s=0.0):
    from nucleo import circuit
    from nucleo.circuit import spec
    dw = spec.render("agenda", "add_reminder", payload)
    return circuit.receipt_done({"done_when": dw} if dw else None, True, wait_s=wait_s)


PAYLOAD = {"title": "ask the bookshop about my book", "date": FAR, "time": "17:00"}
ROW = {"id": "j9", "title": "ask the bookshop about my book", "date": FAR, "startTime": "17:00"}


def test_its_receipt_is_met_when_the_agendas_row_is_there(agenda_rows):
    agenda_rows.append(dict(ROW))
    assert _receipt(PAYLOAD).get("done") == "met"


@pytest.mark.parametrize("when, day, hour", [("mañana 10:00", 1, "10:00"), (f"{FAR}T17:00:00", None, "17:00")])
def test_a_when_owes_the_row_the_card_reads_it_as(when, day, hour, agenda_rows, monkeypatch):
    """Measured on the sandbox: `{text, when: "mañana 10:00"}` landed (the card reads `when` as its day and hour,
    `series.normalize`) and its receipt was `unverifiable`: the end state read `when` another way, so nothing was read.
    «mañana» is the day after the agenda's clock (`past._clock`), set here on a year's last evening."""
    from widgets.agenda import past
    now = dt.datetime(2026, 12, 31, 22, 0)
    monkeypatch.setattr(past, "_clock", lambda: now)
    date = (now.date() + dt.timedelta(days=day)).isoformat() if day else FAR
    agenda_rows.append({"id": "j7", "title": "call the plumber", "date": date, "startTime": hour})
    assert _receipt({"text": "call the plumber", "when": when}).get("done") == "met"


def test_its_receipt_is_not_met_when_the_row_is_not_in_the_agenda(agenda_rows):
    agenda_rows.append({**ROW, "title": "something else"})
    assert _receipt(PAYLOAD).get("done") not in ("met", "unverifiable"), "the scheduler's ok is no proof"


def test_disarmed_the_end_state_is_unverifiable_again(agenda_rows):
    """Without the card's `spec_call` rendering the act's day, hour and name, nothing is read: «set» would be unchecked."""
    src = pathlib.Path(_spec_call_mod.__file__)
    original = src.read_text(encoding="utf-8")
    branch = '    if action == "add_reminder":\n        return action, _the_notice(p)\n'
    assert branch in original, "the notice's end state is no longer rendered where this disarm expects it"
    data = importlib.import_module("widgets.agenda.data")
    try:
        src.write_text(original.replace(branch, ""), encoding="utf-8")
        importlib.reload(_spec_call_mod)
        importlib.reload(data)
        agenda_rows.append(dict(ROW))
        assert _receipt(PAYLOAD).get("done") == "unverifiable", "the mutation did not land"
    finally:
        src.write_text(original, encoding="utf-8")
        for pyc in (src.parent / "__pycache__").glob("spec_call.*.pyc"):
            pyc.unlink()
        importlib.reload(_spec_call_mod)
        importlib.reload(data)


def test_disarmed_a_missing_what_is_scheduled_again(_scheduler_never_touches_the_live_journal):
    src = pathlib.Path(notice.__file__)
    original = src.read_text(encoding="utf-8")
    check = "    no_what, no_when = not _what(p), "
    assert check in original, "the door no longer checks what the notice says where this disarm expects it"
    try:
        src.write_text(original.replace(check, "    no_what, no_when = False, "), encoding="utf-8")
        mutated = importlib.reload(notice)
        r = mutated._a_add_reminder("add_reminder", {"notice_at": f"{FAR} 17:00"}, {}, {})
        # the row door refuses an empty «what» too (INI-090 S1 F4), so nothing rings — but he is no longer ASKED it:
        assert r.get("ok") is False and r.get("verdict") != "asked" and not r.get("say"), "the mutation did not land"
    finally:
        src.write_text(original, encoding="utf-8")
        for pyc in (src.parent / "__pycache__").glob("notice.*.pyc"):
            pyc.unlink()
        importlib.reload(notice)
