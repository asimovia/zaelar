"""An edit Google did not take is offered again on the next sync pass, never dropped in silence.

A new appointment that Google refused stays local, marked `mirrorPending`, and every sync pass offers it again
(V2-880). An EDIT of a row that already lives in Google (moved, renamed) had no such memory: one refusal or a dropped
connection left the two calendars apart for good, and he saw the old hour on his phone. Now `patch_google` marks the
row `patchPending` when Google did not take it and `repush` offers it again on the next pass; once Google takes it the
mark goes. Nothing here touches a real calendar: the Google facade is a double, the people and events are invented.
"""
from __future__ import annotations

import datetime as _dt

import pytest

AHEAD = (_dt.date.today() + _dt.timedelta(days=4)).isoformat()


class _Cal:
    """The calendar facade the agenda reaches (`gcal.svc()`); `refuse` decides the answer to a patch."""

    def __init__(self, refuse=True):
        self.refuse, self.patches = refuse, []

    def connected(self):
        return True

    def patch_event(self, meeting, changes):
        self.patches.append(changes.get("startTime"))
        if self.refuse:
            return {"ok": False, "error": "503 backendError"}
        return {"ok": True, "meeting": {**changes, "source": "google"}}


@pytest.fixture
def gcal(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import gcal as _g
    return _g


def _row():
    return {"title": "Lunch with Odile Varga", "date": AHEAD, "startTime": "14:30", "source": "google",
            "googleId": "evt-1", "googleCalendarId": "primary"}


def test_a_refused_edit_is_marked_and_the_next_pass_sends_it_again(gcal, monkeypatch):
    cal = _Cal(refuse=True)
    monkeypatch.setattr(gcal, "svc", lambda: cal)
    m = _row()
    assert gcal.patch_google(m) is False, "a refusal is not success"
    assert m.get("patchPending") is True, "the row remembers Google does not have this edit"
    db = {"meetings": [m], "google": {}}
    assert gcal.repush(cal, db) is False and cal.patches == ["14:30", "14:30"], "still refused: offered, kept"
    assert db["meetings"][0].get("patchPending") is True
    cal.refuse = False
    assert gcal.repush(cal, db) is True, "Google took it on this pass"
    assert "patchPending" not in db["meetings"][0], "taken: nothing left to offer"
    assert gcal.repush(cal, db) is False and len(cal.patches) == 3, "a settled row is not sent again"


def test_a_dropped_connection_is_an_edit_still_owed(gcal, monkeypatch):
    cal = _Cal(refuse=False)
    cal.patch_event = lambda m, c: (_ for _ in ()).throw(ConnectionError("network unreachable"))
    monkeypatch.setattr(gcal, "svc", lambda: cal)
    m = _row()
    assert gcal.patch_google(m) is False and m.get("patchPending") is True


def test_a_local_row_owes_google_nothing(gcal, monkeypatch):
    cal = _Cal(refuse=True)
    monkeypatch.setattr(gcal, "svc", lambda: cal)
    m = {"title": "Walk", "date": AHEAD, "startTime": "09:00"}
    assert gcal.patch_google(m) is True and "patchPending" not in m and cal.patches == []


def test_a_past_edit_is_history_and_is_not_offered(gcal, monkeypatch):
    cal = _Cal(refuse=False)
    m = {**_row(), "date": (_dt.date.today() - _dt.timedelta(days=2)).isoformat(), "patchPending": True}
    assert gcal.repush(cal, {"meetings": [m], "google": {}}) is False and cal.patches == []
