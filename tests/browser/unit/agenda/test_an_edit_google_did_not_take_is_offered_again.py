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
            return {"ok": False, "status": 503, "error": "503 backendError"}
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


class _ReadAndPatch(_Reader):
    """The read is refused; the patch answers what `patch_ok` says."""

    def __init__(self, answers, patch_ok=False):
        super().__init__(answers)
        self.patch_ok, self.patches = patch_ok, 0

    def patch_event(self, meeting, changes):
        self.patches += 1
        return {"ok": True, "meeting": {**changes}} if self.patch_ok else {"ok": False, "status": 503, "error": "x"}


def _store_rows(rows):
    from widgets import store
    from widgets.agenda import data as ag
    db = ag.load_db()
    db["meetings"] = rows
    store.save(ag.WIDGET_ID, db)


def _stored():
    from widgets.agenda import data as ag
    return ag.load_db()["meetings"]


def test_the_writes_go_on_while_the_read_waits(gcal, monkeypatch):
    refusal = {"ok": False, "status": 403, "error": "calendar not readable"}
    s = _ReadAndPatch([refusal] * 9, patch_ok=True)
    monkeypatch.setattr(gcal, "svc", lambda: s)
    _store_rows([{**_row(), "patchPending": True}])
    gcal.tick(_Ctx())
    assert s.reads == 1 and s.patches == 1, "a refused read does not stop the edit Google still owes us"
    s.patch_ok = False
    _store_rows([{**_row(), "patchPending": True}])
    gcal.tick(_Ctx())
    assert s.reads == 1 and s.patches == 2, "while the read waits, the rows are still offered on their own wait"


def test_a_reconnect_clears_the_read_s_wait(gcal, monkeypatch):
    class _Linked:
        def sync(self, db):
            return {"ok": False, "error": "nothing to read"}
    monkeypatch.setattr(gcal, "svc", lambda: _Linked())
    gcal.hold(gcal._READ)
    assert not gcal.due(gcal._READ)
    gcal.on_calendar_connected()
    assert gcal.due(gcal._READ) and gcal._READ == {}, "a new link reads at once, not after an old account's wait"


def test_the_wait_is_bookkeeping_the_model_never_reads(gcal):
    from widgets.agenda import details
    seen = details.as_seen({**_row(), "patchPending": True, "retryAt": 1_900_000_060.0, "retryGap": 60})
    assert "retryAt" not in seen and "retryGap" not in seen, seen
    assert seen.get("patchPending") is True, "that Google does not have it yet stays visible"


def test_a_wait_google_names_never_passes_the_ceiling(gcal):
    st: dict = {}
    gcal.hold(st, 10 ** 6)
    assert st["retryAt"] - gcal.clock["t"] == gcal.RETRY_CEIL_S


def test_no_answer_from_google_is_not_a_refusal(gcal, monkeypatch):
    s = _Reader([{"ok": False, "error": "no pude hablar con Google Calendar: network unreachable"}] * 3)
    monkeypatch.setattr(gcal, "svc", lambda: s)
    for _ in range(3):
        gcal.tick(_Ctx())
        assert gcal._READ["retryAt"] - gcal.clock["t"] == gcal.RETRY_NO_ANSWER_S, "a short fixed retry"
        assert "retryGap" not in gcal._READ, "the doubling is not lengthened by a missing network"
        gcal.clock["t"] += gcal.RETRY_NO_ANSWER_S
    cal = _Cal(refuse=False)
    cal.patch_event = lambda m, c: (_ for _ in ()).throw(ConnectionError("network unreachable"))
    db = {"meetings": [{**_row(), "patchPending": True}], "google": {}}
    monkeypatch.setattr(gcal, "svc", lambda: cal)
    gcal.repush(cal, db)
    gcal.clock["t"] += gcal.RETRY_NO_ANSWER_S
    gcal.repush(cal, db)
    assert db["meetings"][0]["retryAt"] - gcal.clock["t"] == gcal.RETRY_NO_ANSWER_S and "retryGap" not in db["meetings"][0]


@pytest.mark.parametrize("action,payload", [
    ("update_meeting", {"title": "Lunch with Odile Varga", "notes": "bring the plans"}),
    ("move_meeting", {"title": "Lunch with Odile Varga", "newTime": "15:00"}),
])
def test_an_edit_google_did_not_take_is_said_in_the_answer(gcal, monkeypatch, action, payload):
    from widgets.agenda import data as ag
    cal = _Cal(refuse=True)
    monkeypatch.setattr(gcal, "svc", lambda: cal)
    _store_rows([_row()])
    from tests.browser.unit.agenda.door import said
    res = said(action, payload)                       # his words → the row's id, as the door hands it over
    assert cal.patches, "the edit went to Google"
    assert res.get("mirror", {}).get("mirrored") is False and res["mirror"]["offer"] == "reconnect_calendar", res
    assert str(res.get("message") or "").strip(), "said, never silent"
    cal.refuse = False
    _store_rows([_row()])
    assert "mirror" not in said(action, payload), "taken: nothing to say"


def test_a_row_whose_answer_carries_no_status_was_never_answered(gcal, monkeypatch):
    """The connector answers a network failure as `{ok: False}` with no `status`: that is no answer from Google, so the
    row is tried again after the short fixed wait and its doubling does not grow — only an HTTP status is a refusal."""
    cal = _Cal(refuse=False)
    cal.patch_event = lambda m, c: {"ok": False, "error": "could not reach Google Calendar: network unreachable"}
    monkeypatch.setattr(gcal, "svc", lambda: cal)
    db = {"meetings": [{**_row(), "patchPending": True}], "google": {}}
    gcal.repush(cal, db)
    row = db["meetings"][0]
    assert row["retryAt"] - gcal.clock["t"] == gcal.RETRY_NO_ANSWER_S and "retryGap" not in row, row

    class _Creates(_Cal):
        def __init__(self, answer):
            super().__init__()
            self.answer = answer

        def create_event(self, m, c):
            return dict(self.answer)
    for answer, doubles in (({"ok": False, "error": "network unreachable"}, False),
                            ({"ok": False, "status": 403, "error": "forbidden"}, True)):
        db = {"meetings": [{"title": "Yoga", "date": AHEAD, "startTime": "08:00", "mirrorPending": True}], "google": {}}
        gcal.repush(_Creates(answer), db)
        assert ("retryGap" in db["meetings"][0]) is doubles, (answer, db["meetings"][0])
