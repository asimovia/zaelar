"""A notice he ASKS for on a Google event rings ONCE, from Google, with the app closed (V2-953 §#3, node 2.1893).

Before: an asked notice was always ours, and Google's default popup rang too — twice, at two times. Now the event goes
up with his minute as its own popup (`meeting_to_event`), and our notice yields to Google ONLY once Google's read
brings that minute back (`googlePopups`) — never on the strength of having asked. Google is never silenced.
"""
from __future__ import annotations

from connectors.calendar import google_calendar as gc

ASKED = {"title": "Dentista", "date": "2099-03-14", "startTime": "10:00", "remindAsked": True,
         "remindAt": "2099-03-14 09:30", "reminder_id": "7", "source": "google", "googleId": "g1"}


def test_his_minute_goes_up_as_the_events_own_popup():
    body = gc.meeting_to_event(ASKED)
    assert body["reminders"] == {"useDefault": False, "overrides": [{"method": "popup", "minutes": 30}]}


def test_an_event_he_asked_nothing_for_keeps_googles_defaults():
    assert "reminders" not in gc.meeting_to_event({k: v for k, v in ASKED.items() if k != "remindAsked"})


def test_googles_read_says_which_popups_it_holds():
    ev = {"reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 30},
                                                           {"method": "email", "minutes": 60}]}}
    assert gc.popup_minutes(ev) == [30] and gc.popup_minutes({"reminders": {"useDefault": True}}) == []


def test_ours_yields_only_once_google_holds_his_minute():
    from widgets.agenda import reminders
    held = {**ASKED, "googlePopups": [30]}
    assert reminders.covered_by("7", {"meetings": [held]}) == "google"
    assert reminders.covered_by("7", {"meetings": [{**ASKED, "googlePopups": []}]}) == "", "not accepted: ours rings"
    assert reminders.covered_by("7", {"meetings": [{**ASKED, "googlePopups": [10]}]}) == "", "another minute: ours"


def test_asking_for_a_notice_sends_it_to_google(monkeypatch):
    from widgets.agenda import gcal, reminders
    sent: list = []
    monkeypatch.setattr(gcal, "patch_google", lambda m, status=None: sent.append(dict(m)) or True)
    monkeypatch.setattr(reminders, "_schedule_reminder", lambda *a, **k: ("7", "2099-03-14 09:30"))
    m = {k: v for k, v in ASKED.items() if k not in ("remindAsked", "remindAt", "reminder_id")}
    assert reminders.ring_as_asked(m, "2099-03-14 09:30", lambda d: d) == ""
    assert sent and sent[-1].get("remindAsked") and gc.meeting_to_event(sent[-1])["reminders"]["overrides"][0]["minutes"] == 30


def test_disarm_ours_yielding_on_the_ask_alone_would_be_wrong(monkeypatch):
    """Disarm: read the ask instead of Google's echo, and a popup Google refused leaves him with no alarm."""
    monkeypatch.setattr(gc, "asked_minutes", lambda m: None)
    assert gc.meeting_to_event(ASKED).get("reminders") is None, "the test cannot see the popup it claims to write"
