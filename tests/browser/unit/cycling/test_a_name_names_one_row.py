"""V2-961 P5b — the widget's ONE naming rule (`names.pick`), the same for a ride, a segment and a bike: the row whose
name IS what was said wins over a longer one; with none, one row holding every word of it AS A WORD is it (never a
piece of one); several are a question — the act refuses with the candidates (`ambiguous`) and changes nothing — never
the first in store order. A name given that matches nothing is nothing. Segments and bikes, said only by name, keep
one row per name (`names.taken`, the same fold).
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
                      enumerate([("Morning loop", "Sitges"), ("Morning loop extended", "Sitges"), ("Evening", "Vic"), ("Playera", "Calella")], start=1)]
    db["bikes"] = [{"id": 1, "name": "Canyon", "kind": "pedal"}, {"id": 2, "name": "Canyon Grail", "kind": "gravel"},
                   {"id": 3, "name": "Orbea Grail", "kind": "electric"}]
    cyc._save(db)
    return cyc


@pytest.mark.parametrize("said, want", [("stretch 1", 2), ("STRETCH 12", 1), ("subida", 3), ("Faro Norte", 4)])
def test_a_segment_said_by_name(named, said, want):
    assert named.resolve_segment(named._load(), said)["id"] == want


@pytest.mark.parametrize("said, want", [("morning loop", 1), ("extended", 2), ("evening", 3), ("vic", 3)])
def test_a_ride_said_by_name_or_town(named, said, want):
    assert named.resolve_ride(named._load(), said)["id"] == want


@pytest.mark.parametrize("said, want", [("canyon", 1), ("canyon grail", 2), ("orbea", 3), ("ÓRBEA grail", 3)])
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
        BK.resolve(named._load(), "grail")
    assert set(e.value.names) == {"Canyon Grail", "Orbea Grail"}


@pytest.mark.parametrize("said", ["ayer", "stretch 3", "tch", "can"])
def test_a_piece_of_a_word_names_nothing(named, said):
    db = named._load()
    assert named.resolve_ride(db, said) is None and named.resolve_segment(db, said) is None and BK.resolve(db, said) is None


def test_a_number_is_a_word_of_a_name_not_a_piece_of_one():
    rows = [{"id": 1, "name": "Stretch 12"}, {"id": 2, "name": "Climb 1"}]               # (a bare number is an id at the act)
    name = lambda r: [r["name"]]                                                         # noqa: E731
    assert NM.pick(rows, "stretch 1", name, "segment") is None and NM.pick(rows, "1", name, "segment")["id"] == 2


def test_a_bike_name_that_matches_none_is_not_one_of_the_kind_beside_it(named):
    r = named.apply_action("set_bike", {"bike": "Cube", "kind": "electric"})               # one electric bike exists
    assert (r["ok"], r["error"]) == (False, "bike_not_found")
    assert named.apply_action("set_bike", {"kind": "electric"})["ok"]                      # no name: the kind is read


@pytest.mark.parametrize("act, payload, holder", [
    ("add_bike", {"name": "CÁNYON", "kind": "pedal"}, ("bike", 1)),
    ("edit_bike", {"bike": "3", "name": "canyon  grail"}, ("bike", 2)),
    ("rename_segment", {"segment": "2", "name": "Faró Norte"}, ("segment", 4)),
    ("create_segment", {"ride": "1", "name": "stretch 12", "from_km": 0.1, "to_km": 0.9}, ("segment", 1)),
])
def test_one_name_one_row_where_the_name_is_the_only_handle(named, act, payload, holder):
    before = named._load()
    r = named.apply_action(act, payload)
    assert (r["ok"], r["error"], r[holder[0]]) == (False, "name_taken", holder[1]) and r["note"]
    after = named._load()
    assert (after["bikes"], after["segments"]) == (before["bikes"], before["segments"])


# ── ONE refusal for a row that is not there (P7, `names.on_row`) ───────────────────────────────────────────────────
# Every act on one saved ride or segment finds it through the same door: a name or id that names nothing is refused
# the same way by all of them and the store does not move; the act itself only ever sees a row.
_ON_ROW = [
    ("ride_detail", "ride"), ("rename_ride", "ride"), ("delete_ride", "ride"), ("trim_ride", "ride"),
    ("restore_ride", "ride"), ("ride_gpx", "ride"), ("reconstruct_gaps", "ride"), ("segment_detail", "segment"),
    ("rename_segment", "segment"), ("delete_segment", "segment"), ("recalc_segment", "segment"), ("redo_segment", "segment")]


@pytest.mark.parametrize("act, kind", _ON_ROW)
def test_a_row_that_is_not_there_is_refused_once_for_every_act(named, act, kind):
    before = named._load()
    assert named.apply_action(act, {kind: "Nowhere at all", "name": "x"}) == {"ok": False, "error": kind + "_not_found"}
    assert named._load() == before
    assert hasattr(named.ACTIONS[act], "__wrapped__")              # it goes through the one door, not a copy of it


def test_the_act_is_handed_the_row_it_named(named):
    assert named.apply_action("rename_ride", {"ride": "Evening", "name": "Night"})["ride"] == 3
    assert NM.on_row("ride")(lambda db, row, p: {"ok": True, "id": row["id"]})("x", {"ride": "Playera"}) == {"ok": True, "id": 4}


# ── What a ride answers to is declared ONCE (P7b) ─────────────────────────────────────────────────────────────────
# The widget's resolver and the index the core resolves a spoken reference against read the same `ride_names`: a ride
# named by its name, its town or its day is the same row to both (measured by text: «Night spin», «Reus» were refused
# by the core's index, which knew only the full label, while the widget took them).
@pytest.mark.parametrize("said, want", [("Evening", ["3"]), ("Vic", ["3"]), ("2026-11-04", ["4"]), ("Sitges", ["1", "2"])])
def test_the_core_index_knows_every_name_the_widget_takes(named, said, want):
    from widgets import refs
    rides = [r for r in named.ref_index() if r["field"] == "ride"]
    assert sorted(r["id"] for r in refs.identify(said, rides)) == want          # a town of two rides is a question
    for r in rides:
        s = next(x for x in named._load()["sessions"] if str(x["id"]) == r["id"])
        assert set(named.ride_names(s)) - {None, ""} == {r["label"], *r["also"]}    # the one list, both readers


@pytest.mark.parametrize("rid", ["rde_A9x", "007"])
def test_a_ride_id_wins_even_over_another_rides_name(named, rid):
    db = named._load()
    first, second = db["sessions"][:2]
    first["id"], second["name"] = rid, rid
    assert named.resolve_ride(db, rid) is first


def test_a_bike_id_keeps_its_case(named):
    db = named._load()
    first, second = db["bikes"][:2]
    first["id"], second["id"] = "bik_A9x", "bik_a9x"
    assert BK.resolve(db, first["id"]) is first
