"""«Nuevo chat» lists HIS CONTACTS as a face of the list, a page at a time, searched on the server (V2-955 M5c-2c-2).

The people are the directory's own, closest first; listed are the ones he can be written to now (a channel on a chat
platform whose link is up) and the rest are one number, never greyed rows. A search or one more page answers with
the face alone, and an act that changes nothing writes nothing. Choosing a person is the existing `open`, by the row
he chose — never his name read again. On his screen a row may carry a handle; what the brain reads of the face is
that it is open, how many and what he searches — never a row.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from tests.outbound_lane import his_hand  # noqa: F401 — his hand on the card

ROOT = pathlib.Path(__file__).parents[4]


def _person(i, platform="telegram"):
    return {"id": f"c{i}", "name": f"w_person {i:02d}", "channels": [{"platform": platform, "handle": f"@w_handle{i:02d}", "chatId": ""}]}


@pytest.fixture
def box(tmp_path, monkeypatch):
    from widgets import directory, store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.mensajeria import data as md
    people = [_person(i) for i in range(60)] + [_person(100 + i, "whatsapp") for i in range(3)] + [{"id": "c200", "name": "w_no channel"}]
    people[7]["name"] = "w_Ánna Roca"
    monkeypatch.setattr(directory, "_contacts", lambda: [dict(c) for c in people])
    from widgets.messages.outbound import targets
    monkeypatch.setattr(targets, "connected_platforms", lambda db=None: {"telegram"})
    seen: list = []

    def resolve(p, **how):
        seen.append((dict(p), how))
        return {"ok": True, "platform": "telegram", "to": "@w_handle07", "chatId": "", "name": "w_Ánna Roca", "contactId": "c7"}
    monkeypatch.setattr(md._outbound, "resolve_target", resolve)
    md.view_data()
    md.seen = seen
    md.tmp = tmp_path
    return md


def _files(md):
    return {f.name: f.read_bytes() for f in pathlib.Path(md.tmp).rglob("*") if f.is_file()}


def test_the_face_is_one_page_of_who_he_can_write_to_now_and_the_rest_are_a_number(box):
    r = box.apply_action("show_view", {"new": "chat"})
    f = r["new_chat"]
    assert f["mode"] == "chat" and len(f["rows"]) == 50 and f["total"] == 60 and f["more"] is True and f["matched"] is None
    assert f["unreachable"] == 4, "three whose only channel is down and one with none: a number, never greyed rows"
    assert set(f["rows"][0]) == {"id", "name", "platforms", "sub"} and f["rows"][0]["platforms"] == ["telegram"]
    assert all(row["id"] not in ("c100", "c200") for row in f["rows"])


def test_a_search_and_one_more_page_answer_with_the_face_alone_and_nothing_changed_writes_nothing(box):
    box.apply_action("show_view", {"new": "chat"})
    r = box.apply_action("show_view", {"search": "anna"})
    assert set(r) == {"ok", "new_chat"}, "the face alone, never the whole card again"
    assert [row["name"] for row in r["new_chat"]["rows"]] == ["w_Ánna Roca"] and r["new_chat"]["matched"] == 1, "accents and case aside"
    before = _files(box)
    again = box.apply_action("show_view", {"search": "anna"})
    assert again["new_chat"]["matched"] == 1 and _files(box) == before
    box.apply_action("show_view", {"search": ""})
    more = box.apply_action("show_view", {"more": True})
    assert len(more["new_chat"]["rows"]) == 60 and more["new_chat"]["more"] is False


def test_choosing_a_person_is_the_existing_open_by_the_row_he_chose(box):
    box.apply_action("show_view", {"new": "chat"})
    r = box.apply_action("open", {"_contactId": "c7"})
    payload, how = box.seen[-1]
    assert payload["contact_id"] == "c7" and how == {"sending": False}, "the row, never his name read again"
    assert r["active_chat"]["chatId"] == "@w_handle07" and r["new_chat"] is None and "picker" not in box.load_db()


@pytest.mark.parametrize("leave", [{"new": ""}, {"platform": "all"}])
def test_closing_it_or_any_other_list_view_leaves_it(box, leave):
    box.apply_action("show_view", {"new": "chat"})
    r = box.apply_action("show_view", leave)
    assert "picker" not in box.load_db() and not (r.get("new_chat"))


def test_what_the_brain_reads_is_that_it_is_open_and_how_many_never_a_row(box):
    from widgets.mensajeria import picker
    box.apply_action("show_view", {"new": "chat"})
    box.apply_action("show_view", {"search": "anna"})
    face = picker.face(box.load_db())
    assert face["rows"][0]["sub"] == "@w_handle07", "on HIS screen: what tells two namesakes apart"
    said = picker.describe(face)
    assert "60" in said and "anna" in said and "w_handle" not in said and "Roca" not in said
    man = json.loads((ROOT / "widgets" / "mensajeria" / "manifest.json").read_text())
    assert set(man["state"]["report"]) == {"thread_open", "screen", "kind", "platform", "folder"}, "no field of the report can carry a row"
    assert "w_handle" not in json.dumps(box.facts({"platform": "all"}, {}, box.load_db()))


def test_the_list_is_the_directorys_own_and_this_widget_reads_no_other_store():
    src = (ROOT / "widgets" / "mensajeria" / "picker.py").read_text()
    assert "book.people()" in src and ".contactos" not in src and "import contactos" not in src and "load_db" not in src


def test_the_act_declares_the_face_and_what_the_screen_sends_passes_the_contract():
    from widgets import contract
    man = json.loads((ROOT / "widgets" / "mensajeria" / "manifest.json").read_text())
    assert {"new", "search", "more"} <= set(man["actions"]["show_view"]["payload"])
    for act, payload in (("show_view", {"new": "chat"}), ("show_view", {"search": "an"}), ("show_view", {"more": True}),
                         ("show_view", {"new": ""}), ("open", {"_contactId": "c7"})):
        assert contract.guard("mensajeria", act, payload) is None, (act, payload)
