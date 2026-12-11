"""V2-710 · «Simplify to one» keeps one. It was not a misunderstanding — the action did not exist.

## The session

`7a22136c`, 2026-09-16:

    i=159/175  he      «Okay. I see two. Items today at the same time.»
    i=208      zaelar  «You're right — there are two entries at 11:30 today, both the Tax Agency
                        appointment… They're duplicates of the same appointment. Would you like me to
                        remove one of them?»
    i=217      he      «Yes, please. Simplify to one.»
    i=239      engine  cancel_meeting {"title": "Cita Agencia Tributaria - certificado de persona jurídica"}
    i=263      he      «Okay. I said simplify to one, not delete both.»
    i=374-378  he      «I did tell you to join them to one. The smart move would have been deleting one of
                        those. But you just did delete the two of them.»

## Nothing misread him

`sweep.cancel_meeting` then removed every identical copy on purpose (eleven copies of one «Dentist» read as a sync
artifact). Since V2-965 every act names its rows by `meetingId`: cancelling one id takes that row only, and folding
copies is `dedupe_meetings`' alone — named by one copy's id, or by nothing for a whole sweep.

The model had no other action to reach for. The gap was in the VOCABULARY: the agenda could cancel an
appointment and it could clear a range, and it had no way to say **leave one**. So this adds the one action
that was missing, and the two share the definition of a duplicate (title + day + hour) so they can never
disagree about what one is.
"""
from __future__ import annotations

import copy
import json
import pathlib

import pytest

from widgets import contract, refs, runtime, store
from widgets.agenda import sweep

ENGINE = pathlib.Path(__file__).resolve().parents[4]

#: His calendar at i=159, plus a triple so «keep one» can be told from «keep some».
FIXTURE = {
    "mission": "", "projects": [], "tasks": [], "ideas": [], "recurring": [],
    "user": {"workStart": "09:00", "workEnd": "18:00", "lunchStart": "13:00", "lunchEnd": "14:00",
             "energy": "medium", "wantsExercise": False, "notes": ""},
    "meetings": [
        {"title": "Cita Agencia Tributaria - certificado de persona jurídica", "date": "2026-09-16",
         "startTime": "11:30"},
        {"title": "Cita Agencia Tributaria - certificado de persona jurídica", "date": "2026-09-16",
         "startTime": "11:30"},
        {"title": "Dentist", "date": "2026-09-17", "startTime": "17:00"},
        {"title": "New", "date": "2026-09-18", "startTime": "10:00"},
        {"title": "New", "date": "2026-09-18", "startTime": "10:00"},
        {"title": "New", "date": "2026-09-18", "startTime": "10:00"},
    ],
}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """The store in a throwaway directory AND the Google connector stubbed. `delete_google` talks to his
    REAL calendar and `store.DATA_DIR` does not isolate it — measured the hard way, 29 junk events."""
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sweep.gcal, "delete_google", lambda m: True)
    from widgets.agenda import data as agenda_data
    monkeypatch.setattr(agenda_data, "_cancel_reminder", lambda m: None)
    store.save("agenda", copy.deepcopy(FIXTURE))
    yield


def _stored() -> dict:
    """The fixture as the store keeps it: every row minted its `meetingId`."""
    return store.load("agenda")


def _id(db, word: str) -> str:
    return next(m["meetingId"] for m in db["meetings"] if word in m["title"])


def _rows(db):
    return sorted((m["title"][:12], m["date"], m.get("startTime", "")) for m in db["meetings"])


# ── 1 · his order ───────────────────────────────────────────────────────────────────────────────────────

def test_simplify_to_one_keeps_one():
    db = _stored()
    res, stuck = sweep.dedupe_meetings(db, {"meetingId": _id(db, "Agencia")})
    assert res["ok"] and res["removed"] == 1 and not stuck
    assert sum(1 for m in db["meetings"] if "Agencia" in m["title"]) == 1, "one survives, and exactly one"
    assert len(db["meetings"]) == 5, "and nothing else was touched"


def test_it_removes_by_IDENTITY_not_by_value():
    """The first version of this used `m not in gone`, and identical copies are EQUAL dicts — so the list
    comprehension dropped the very row the action exists to keep. Caught by running it: three «New» rows
    collapsed to zero instead of one."""
    db = copy.deepcopy(FIXTURE)
    res, _ = sweep.dedupe_meetings(db, {})
    assert res["removed"] == 3 and res["kept"] == 3
    assert _rows(db) == [("Cita Agencia", "2026-09-16", "11:30"),
                         ("Dentist", "2026-09-17", "17:00"),
                         ("New", "2026-09-18", "10:00")]


def test_a_day_can_be_narrowed():
    db = copy.deepcopy(FIXTURE)
    res, _ = sweep.dedupe_meetings(db, {"date": "2026-09-18"})
    assert res["removed"] == 2
    assert sum(1 for m in db["meetings"] if "Agencia" in m["title"]) == 2, "the other day is untouched"


def test_nothing_to_collapse_touches_nothing_and_SAYS_so():
    db = _stored()
    res, _ = sweep.dedupe_meetings(db, {"meetingId": _id(db, "Dentist")})
    assert res["ok"] and res["removed"] == 0 and "no duplicates" in res["detail"]
    assert len(db["meetings"]) == 6


def test_an_id_no_row_has_asks_instead_of_sweeping():
    db = _stored()
    res, _ = sweep.dedupe_meetings(db, {"meetingId": "zzz nothing like this"})
    assert not res["ok"] and res["error"] == "not_found"
    assert len(db["meetings"]) == 6, "an unmatched selector NEVER means «all of them» (V2-705)"


# ── 2 · the decision that stays ─────────────────────────────────────────────────────────────────────────

def test_cancel_meeting_takes_only_the_copy_it_names():
    """V2-965: nothing that is not named by its id is cancelled — not even an identical twin."""
    db = _stored()
    res, _ = sweep.cancel_meeting(db, {"meetingId": _id(db, "Agencia")})
    assert res["ok"] and res["removed"] == 1
    assert sum(1 for m in db["meetings"] if "Agencia" in m["title"]) == 1


def test_a_group_is_one_dup_key_and_only_dedupe_folds_it():
    """One `dup_key` says what a group of copies IS. `dedupe_meetings` named by one copy keeps one member of its
    group; `cancel_meeting` named by the same copy takes that copy alone (V2-965)."""
    a = {"title": "Dentist", "date": "2026-09-17", "startTime": "17:00"}
    b = {"title": " dentist ", "date": "2026-09-17", "startTime": "17:00", "notes": "different notes"}
    assert sweep.dup_key(a) == sweep.dup_key(b), "same title/day/hour is one appointment"
    assert sweep.dup_key(a) != sweep.dup_key(dict(a, startTime="18:00"))
    # …and the two callers, on rows they must group identically: one keeps a member, the other takes all.
    pair = [dict(a, meetingId="d1"), dict(a, meetingId="d2")]
    d1, d2 = {"meetings": [dict(m) for m in pair]}, {"meetings": [dict(m) for m in pair]}
    kept, _ = sweep.dedupe_meetings(d1, {"meetingId": "d1"})
    took, _ = sweep.cancel_meeting(d2, {"meetingId": "d1"})
    assert kept["removed"] == 1 and len(d1["meetings"]) == 1
    assert took["removed"] == 1 and [m["meetingId"] for m in d2["meetings"]] == ["d2"]


# ── 3 · declared, reachable and gated ───────────────────────────────────────────────────────────────────

def test_the_action_is_DECLARED_with_its_gate():
    acts = json.loads((ENGINE / "widgets/agenda/manifest.json").read_text())["actions"]
    spec = acts["dedupe_meetings"]
    assert spec.get("confirm") is True and spec.get("confirm_q"), "it removes rows — it asks first"
    assert __import__("widgets.refs", fromlist=["x"]).ref_spec("agenda", "dedupe_meetings")["key"] == "meetingId"
    cancel = acts["cancel_meeting"]                 # what is read: desc and the payload's fields (`widget_card`)
    assert "dedupe_meetings" in f"{cancel['desc']} {cancel['payload']}", \
        "cancel_meeting has to point at it, or the model keeps reaching for the only verb it knows"


def test_the_selector_is_optional_and_both_readers_agree():
    """«quita los duplicados» names no appointment on purpose. `contract` must not refuse it for a missing
    selector, and `refs` must not either — the V2-708 disagreement, one action later."""
    assert refs.id_field_for_action("agenda", "dedupe_meetings") == "meetingId"
    assert refs.selector_is_optional("agenda", "dedupe_meetings") is True
    assert contract.selector_for("agenda", "dedupe_meetings") == ""
    assert contract.guard("agenda", "dedupe_meetings", {}) is None, "an empty payload is a legal whole-sweep"


def test_it_reaches_its_handler_through_the_funnel():
    from widgets.agenda import data as agenda_data
    out = agenda_data.apply_action("dedupe_meetings", {"meetingId": _id(_stored(), "Agencia")})
    assert out.get("ok") is True and out["result"]["removed"] == 1
    assert sum(1 for m in store.load("agenda")["meetings"] if "Agencia" in m["title"]) == 1, \
        "…and it PERSISTED — the handler that forgets to save reports success over unchanged data"


def test_it_is_classified_as_a_confirm_action():
    from widgets import actions as wactions
    spec = ((runtime.get("agenda") or {}).get("actions") or {})["dedupe_meetings"]
    assert wactions.classify(spec, "dedupe_meetings") == wactions.CONFIRM
    assert contract.is_destructive(spec, "dedupe_meetings") is True
