"""V2-961 P5b — the widget's ONE naming rule (`names.pick`), the same for a ride, a segment and a bike: the row whose
name IS what was said wins over a longer one; with none, one row holding every word of it is it; several are a question
— the act refuses with the candidates (`ambiguous`) and changes nothing — never the first in store order.
"""
from __future__ import annotations

import pytest

from widgets.cycling import bikes as BK
from widgets.cycling import names as NM


@pytest.fixture
def named(cyc):
    db = cyc._load()
    db["segments"] = [{"id": i, "name": n, "distance_m": 800} for i, n in
                      enumerate(["Stretch 12", "Stretch 1", "La subida del faro", "Faro norte"], start=1)]
    db["sessions"] = [{"id": i, "status": "done", "name": n, "locality": town, "started_at": f"2026-11-0{i}T08:00:00Z",
                       "distance_km": 20} for i, (n, town) in
                      enumerate([("Morning loop", "Sitges"), ("Morning loop extended", "Sitges"), ("Evening", "Vic")], start=1)]
    db["bikes"] = [{"id": 1, "name": "Canyon", "kind": "pedal"}, {"id": 2, "name": "Canyon Grail", "kind": "gravel"}]
    cyc._save(db)
    return cyc


@pytest.mark.parametrize("said, want", [("stretch 1", 2), ("STRETCH 12", 1), ("subida", 3), ("Faro Norte", 4)])
def test_a_segment_said_by_name(named, said, want):
    assert named.resolve_segment(named._load(), said)["id"] == want


@pytest.mark.parametrize("said, want", [("morning loop", 1), ("extended", 2), ("evening", 3), ("vic", 3)])
def test_a_ride_said_by_name_or_town(named, said, want):
    assert named.resolve_ride(named._load(), said)["id"] == want


@pytest.mark.parametrize("said, want", [("canyon", 1), ("grail", 2), ("canyon grail", 2)])
def test_a_bike_said_by_name(named, said, want):
    assert BK.resolve(named._load(), said)["id"] == want


@pytest.mark.parametrize("act, payload, what, names", [
    ("rename_segment", {"segment": "stretch", "name": "x"}, "segment", {"Stretch 12", "Stretch 1"}),
    ("rename_segment", {"segment": "faro", "name": "x"}, "segment", {"La subida del faro", "Faro norte"}),
    ("delete_ride", {"ride": "morning"}, "ride", 2),
    ("rename_ride", {"ride": "sitges", "name": "x"}, "ride", 2),                 # a town two rides share
])
def test_two_candidates_are_a_question_and_nothing_changes(named, act, payload, what, names):
    before = named._load()
    r = named.apply_action(act, payload)
    assert (r["ok"], r["error"], r[what]) == (False, "ambiguous", next(iter(payload.values())))
    assert (set(r["candidates"]) == names) if isinstance(names, set) else len(r["candidates"]) == names
    after = named._load()
    assert (after["segments"], after["sessions"]) == (before["segments"], before["sessions"])


def test_a_bike_with_two_candidates_is_a_question(named):
    with pytest.raises(NM.Ambiguous) as e:
        BK.resolve(named._load(), "can")
    assert set(e.value.names) == {"Canyon", "Canyon Grail"}
