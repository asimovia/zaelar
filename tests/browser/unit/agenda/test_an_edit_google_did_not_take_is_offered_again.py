"""An edit Google did not take is offered again on the next sync pass, never dropped in silence.

A new appointment that Google refused stays local, marked `mirrorPending`, and every sync pass offers it again
(V2-880). An EDIT of a row that already lives in Google (moved, renamed) had no such memory: one refusal or a dropped
connection left the two calendars apart for good, and he saw the old hour on his phone. Now `patch_google` marks the
row `patchPending` when Google did not take it and `repush` offers it again on the next pass; once Google takes it the
mark goes. A row Google refuses again waits a next try that doubles to a ceiling (`gcal.hold`), so a row it will
never take is one ask an hour, not one every 10 s; a 404/410 on the patch settles the row. The background READ holds
the same way after a refused fetch, and honours Google's `Retry-After`. Nothing here touches a real calendar: the
Google facade is a double, the clock is injected, the people and events are invented.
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
    clock = {"t": 1_900_000_000.0}
    from widgets.agenda import mirror as _m
    monkeypatch.setattr(_m, "_now", lambda: clock["t"])
    monkeypatch.setattr(_g, "_READ", {})
    _g.clock = clock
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
    assert gcal.repush(cal, db) is True and cal.patches == ["14:30", "14:30"], "still refused: offered, and it waits"
    assert db["meetings"][0].get("patchPending") is True
    cal.refuse = False
    gcal.clock["t"] += gcal.RETRY_FLOOR_S
    assert gcal.repush(cal, db) is True, "Google took it on this pass"
    assert "patchPending" not in db["meetings"][0], "taken: nothing left to offer"
    assert "retryAt" not in db["meetings"][0] and "retryGap" not in db["meetings"][0], "taken: no wait is owed"
    assert gcal.repush(cal, db) is False and len(cal.patches) == 3, "a settled row is not sent again"


def test_a_row_google_keeps_refusing_waits_longer_each_time_up_to_the_ceiling(gcal, monkeypatch):
    cal = _Cal(refuse=True)
    monkeypatch.setattr(gcal, "svc", lambda: cal)
    db = {"meetings": [{**_row(), "patchPending": True}], "google": {}}
    gcal.repush(cal, db)
    assert len(cal.patches) == 1
    for _ in range(5):
        assert gcal.repush(cal, db) is False, "inside its wait the row is not even looked at"
    assert len(cal.patches) == 1, "a sync pass every 10 s does not resend a refused row"
    gaps = []
    for _ in range(8):
        gcal.clock["t"] = float(db["meetings"][0]["retryAt"])
        gcal.repush(cal, db)
        gaps.append(db["meetings"][0]["retryGap"])
    assert gaps[:3] == [2 * gcal.RETRY_FLOOR_S, 4 * gcal.RETRY_FLOOR_S, 8 * gcal.RETRY_FLOOR_S], gaps
    assert gaps[-1] == gcal.RETRY_CEIL_S and max(gaps) == gcal.RETRY_CEIL_S, "the wait doubles to the ceiling, no further"
    assert len(cal.patches) == 9


def test_a_new_row_google_refused_waits_its_next_try_too(gcal, monkeypatch):
    class _Refuses(_Cal):
        pushes = 0

        def create_event(self, m, cal):
            _Refuses.pushes += 1
            return {"ok": False, "error": "403 forbiddenForNonOrganizer"}
    cal = _Refuses()
    db = {"meetings": [{"title": "Yoga", "date": AHEAD, "startTime": "08:00", "mirrorPending": True}], "google": {}}
    gcal.repush(cal, db)
    gcal.repush(cal, db)
    assert _Refuses.pushes == 1 and db["meetings"][0]["mirrorPending"] is True, "refused once, held, still owed"
    gcal.clock["t"] += gcal.RETRY_FLOOR_S
    gcal.repush(cal, db)
    assert _Refuses.pushes == 2


def test_an_edit_of_an_event_no_longer_in_google_is_settled_not_retried(gcal, monkeypatch):
    cal = _Cal(refuse=False)
    for status in (404, 410):
        cal.patch_event = lambda m, c, st=status: {"ok": False, "status": st, "error": "Not Found"}
        monkeypatch.setattr(gcal, "svc", lambda: cal)
        db = {"meetings": [{**_row(), "patchPending": True}], "google": {}}
        assert gcal.repush(cal, db) is True, "the row changed: it is stored"
        assert "patchPending" not in db["meetings"][0], f"{status}: nothing there to patch, the pull brings the deletion"
        gcal.clock["t"] += gcal.RETRY_CEIL_S
        calls = []
        cal.patch_event = lambda m, c: calls.append(1) or {"ok": True, "meeting": {}}
        assert gcal.repush(cal, db) is False and calls == [], "a settled row is never offered again"


class _Reader:
    """The facade as `gcal.tick` reaches it: `fetch` answers what `answers` holds next."""

    def __init__(self, answers):
        self.answers, self.reads = list(answers), 0

    def connected(self):
        return True

    def fetch(self, db):
        self.reads += 1
        return self.answers.pop(0) if self.answers else {"ok": True, "calendars": [], "pulled": []}

    def merge(self, db, pulled):
        return {"ok": True}


class _Ctx:
    def save(self, db):
        pass


def test_a_refused_read_holds_the_next_read_and_a_good_one_clears_it(gcal, monkeypatch):
    refusal = {"ok": False, "status": 403, "error": "rateLimitExceeded"}
    s = _Reader([refusal, refusal])
    monkeypatch.setattr(gcal, "svc", lambda: s)
    gcal.tick(_Ctx())
    for _ in range(5):
        gcal.tick(_Ctx())
    assert s.reads == 1, "a refused read is not asked again by the next 10 s tick"
    gcal.clock["t"] += gcal.RETRY_FLOOR_S
    gcal.tick(_Ctx())
    assert s.reads == 2 and gcal._READ["retryGap"] == 2 * gcal.RETRY_FLOOR_S, "refused again: it waits twice as long"
    gcal.clock["t"] += 2 * gcal.RETRY_FLOOR_S
    gcal.tick(_Ctx())
    assert s.reads == 3 and gcal._READ == {}, "a good read: no wait is owed"
    gcal.tick(_Ctx())
    assert s.reads == 4, "and the next tick reads at its usual pace"


def test_a_read_waits_what_google_named_when_it_names_more(gcal, monkeypatch):
    s = _Reader([{"ok": False, "status": 429, "error": "quota", "retry_after": 900.0}])
    monkeypatch.setattr(gcal, "svc", lambda: s)
    gcal.tick(_Ctx())
    gcal.clock["t"] += 899
    gcal.tick(_Ctx())
    assert s.reads == 1, "Retry-After is honoured"
    gcal.clock["t"] += 1
    gcal.tick(_Ctx())
    assert s.reads == 2


def test_a_refusal_carries_its_status_and_the_wait_google_named():
    from connectors.calendar import google_calendar as gc

    class _Resp:
        def __init__(self, status, headers):
            self.status_code, self.headers = status, headers

        def json(self):
            return {"error": {"message": "Rate Limit Exceeded", "errors": [{"reason": "rateLimitExceeded"}]}}
    r = gc._refused(_Resp(429, {"retry-after": "120"}))
    assert r["ok"] is False and r["status"] == 429 and r["retry_after"] == 120.0
    assert "retry_after" not in gc._refused(_Resp(503, {})), "no wait named: the caller's own doubling decides"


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


def test_a_read_where_every_calendar_was_refused_is_a_refusal(monkeypatch):
    from connectors.calendar import google_calendar as gc, service

    class _P:
        api_base = "https://calendar.invalid"
    monkeypatch.setattr(service, "_prepared", lambda pid: (_P(), "tok", None))
    monkeypatch.setattr(gc, "list_calendars", lambda *a: {"ok": True, "calendars": [{"id": "a"}, {"id": "b"}]})
    monkeypatch.setattr(gc, "list_events", lambda *a, **k: {"ok": False, "status": 403, "error": "quota",
                                                              "retry_after": 60.0})
    r = service.fetch({"google": {}})
    assert r["ok"] is False and r["status"] == 403 and r["retry_after"] == 60.0, "the tick must see Google refused"
    monkeypatch.setattr(gc, "list_events", lambda c, b, t, cid, **k: (
        {"ok": True, "events": []} if cid == "a" else {"ok": False, "status": 403, "error": "forbidden"}))
    assert service.fetch({"google": {}})["ok"] is True, "one calendar's refusal does not stop the others (V2-557)"
