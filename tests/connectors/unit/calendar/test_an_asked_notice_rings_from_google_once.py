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


class _Google:
    """Google as the agenda's mirror sees it: it takes the body `meeting_to_event` builds and echoes the event back."""

    def __init__(self):
        self.bodies: list = []

    def patch_event(self, meeting, changes):
        body = gc.meeting_to_event(changes)
        self.bodies.append(body)
        ev = {"id": meeting.get("googleId"), "summary": changes.get("title"),
              "start": {"dateTime": f"{changes['date']}T{changes['startTime']}:00+01:00"},
              "end": {"dateTime": f"{changes['date']}T{changes['startTime']}:00+01:00"},
              "reminders": body.get("reminders") or {"useDefault": True}}
        return {"ok": True, "meeting": gc.event_to_meeting(ev, "primary")}


def test_a_notice_he_takes_back_comes_off_google_too(monkeypatch):
    """Point 1 of the NO-GO: the popup WE put there is taken back off when the notice is no longer asked."""
    from widgets.agenda import mirror, reminders
    g = _Google()
    monkeypatch.setattr("widgets.agenda.gcal.svc", lambda: g)
    m = dict(ASKED)
    assert mirror.patch_google(m) and m.get("remindInGoogle") == 30 and m.get("googlePopups") == [30]
    assert reminders.covered_by("7", {"meetings": [m]}) == "google", "the echo is what lets Google ring it"
    m.pop("remindAsked")
    assert mirror.patch_google(m) and g.bodies[-1]["reminders"] == {"useDefault": True}
    assert "remindInGoogle" not in m and m.get("googlePopups") == []


def test_a_popup_he_set_in_google_himself_is_never_reset_by_us():
    """Only OUR popup is taken back: an event whose own popups he set in Google is patched without `reminders`."""
    assert "reminders" not in gc.meeting_to_event({**{k: v for k, v in ASKED.items() if k != "remindAsked"},
                                                   "googlePopups": [15]})


def test_disarm_without_taking_our_popup_back_google_keeps_ringing(monkeypatch):
    from widgets.agenda import mirror
    g = _Google()
    monkeypatch.setattr("widgets.agenda.gcal.svc", lambda: g)
    real = gc.meeting_to_event
    monkeypatch.setattr(gc, "meeting_to_event",
                        lambda m: real({k: v for k, v in m.items() if k != "remindInGoogle"}))
    m = dict(ASKED)
    mirror.patch_google(m)
    m.pop("remindAsked")
    mirror.patch_google(m)
    assert "reminders" not in g.bodies[-1], "the test cannot see the reset it claims to send"


def test_every_notice_of_a_day_is_owed_to_google_not_sent_under_the_lock(tmp_path, monkeypatch):
    """Point 3: «avísame de todo lo del jueves» marks each Google row owed (`patchPending`); the sync pass sends them."""
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as ag, gcal
    sent: list = []
    monkeypatch.setattr(gcal, "patch_google", lambda m, status=None: sent.append(m) or True)
    db = ag.load_db()
    db["meetings"] = [{**{k: v for k, v in ASKED.items() if k not in ("remindAsked", "remindAt", "reminder_id")},
                       "id": f"m{i}", "googleId": f"g{i}", "startTime": f"1{i}:00"} for i in range(3)]
    store.save(ag.WIDGET_ID, db)
    ag.apply_action("set_reminder", {"date": "2099-03-14"})
    rows = ag.load_db()["meetings"]
    assert not sent and all(r.get("remindAsked") and r.get("patchPending") for r in rows)
