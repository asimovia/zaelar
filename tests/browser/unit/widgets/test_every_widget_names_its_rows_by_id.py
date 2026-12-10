"""V2-965 P3 — the row contract holds for every widget, the ones built later included (`widgets/check/ids.py`).

Class: a row act addressed by its place on a screen (a worker has no screen), or a data op closed to the worker. The
contract is read by the install door (a new widget, a fork, his own), by the catalog load (what is already installed)
and here (the shipped widgets, against today's debts, which only shrink: V2-965 P2 empties `DEBTS`).

Varied: a new widget with a place / a closed ref no collection keys / a `via` act keyed elsewhere / a data op closed
to the worker; a fork that keeps its shipped twin's debt and one that adds one; a pre-P1 messaging copy already
installed (closed to the worker, said once, his hand untouched); a custom widget on the contract (nothing closed).

Disarm: drop `position` from the rules → `test_a_new_widget_that_names_a_row_by_its_place_is_refused_at_the_door`
goes red; let `judge` skip installed folders → `test_an_old_copy_already_installed_is_closed_to_the_worker_and_said_once`
goes red.
"""
from __future__ import annotations

import json
import os
import shutil

import pytest

from nucleo.cli import worker_policy
from widgets import paths, runtime
from widgets.check import ids, static

#: widget → the breaches it carries today (`<rule>:<act>`), measured 2026-12-11 on main a691f3f16. Only shrinks: a
#: breach fixed leaves the list in the same change (V2-965 P2), a new one never enters.
DEBTS = {
    "agenda": "ref:accept_proposal ref:cancel_meeting ref:decline_proposal ref:dedupe_meetings ref:delete_task "
              "ref:move_meeting ref:open_meeting ref:rsvp_meeting ref:set_reminder ref:update_meeting ref:update_task "
              "via:cancel_meeting via:delete_task via:drop_project via:update_meeting via:update_task",
    "archivos": "ref:copy_file ref:delete_file ref:open_file ref:open_folder ref:rename_file ref:reveal_local_file "
                "ref:save_document ref:torrent_download",
    "contactos": "via:delete_group via:remove_contact via:rename_group via:update_contact worker:merge_contacts "
                 "worker:set_alias worker:split_contact",
    "cycling": "position:ghost_select ref:create_segment ref:delete_bike ref:delete_ride ref:delete_segment "
               "ref:edit_bike ref:enrich ref:ghost_select ref:recalc_segment ref:reconstruct_gaps ref:redo_segment "
               "ref:rename_ride ref:rename_segment ref:restore_ride ref:ride_detail ref:ride_gpx ref:segment_detail "
               "ref:set_bike ref:show ref:trim_ride",
    "documento": "col_id:@sections index: ref:goto",
    "imagenes": "ref:select",
    "map": "ref:select",
    "musica": "ref:delete_playlist worker:next worker:pause worker:previous worker:queue worker:queue_clear "
              "worker:queue_move worker:queue_remove worker:release worker:repeat worker:resume worker:seek "
              "worker:set_volume worker:shuffle worker:take_over worker:volume_down worker:volume_up",
    "navegador": "index: ref:auth_done",
    "results": "position:choose position:detail",
    "youtube": "position:channel_videos position:queue_search position:remove_from_list position:search "
               "position:show_history ref:delete_list ref:follow_channel ref:move ref:play_item ref:remove worker:add "
               "worker:add_results worker:captions_off worker:captions_on worker:channel_videos worker:clear_list "
               "worker:clear_search worker:close worker:close_list worker:filter_list worker:move worker:mute "
               "worker:name_list worker:next worker:open_channel worker:open_list worker:pause worker:play "
               "worker:play_item worker:play_list worker:previous worker:remove worker:restart worker:set_volume "
               "worker:sort_list worker:unmute worker:volume_down worker:volume_up",
}


def _shipped() -> dict[str, set[str]]:
    return {w: {ids.key(p) for p in ids.of_folder(os.path.join(paths.BUILTIN_ROOT, w))} for w in paths.shipped()}


def test_no_shipped_widget_breaks_the_row_contract_beyond_its_listed_debts_and_the_list_only_shrinks():
    now = _shipped()
    grew = {w: sorted(b - set(DEBTS.get(w, "").split())) for w, b in now.items()}
    assert not {w: g for w, g in grew.items() if g}, f"a new breach of the row contract: {grew}"
    paid = {w: sorted(set(d.split()) - now.get(w, set())) for w, d in DEBTS.items()}
    assert not {w: p for w, p in paid.items() if p}, f"fixed — take it off DEBTS: {paid}"


# ── a folder the door reads ───────────────────────────────────────────────────────────────────────────────────────

def _widget(folder, actions: dict, collections: dict | None = None, index: bool = True) -> str:
    os.makedirs(folder, exist_ok=True)
    man = {"id": os.path.basename(folder), "actions": actions, "collections": collections or {}}
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(man, fh)
    with open(os.path.join(folder, "data.py"), "w", encoding="utf-8") as fh:
        fh.write("def ref_index():\n    return []\n" if index else "X = 1\n")
    return str(folder)


_NOTES = {"notes": {"id": "noteId", "via": {"delete": "drop", "patch": "edit"}}}


def test_a_widget_on_the_contract_reads_clean(tmp_path):
    f = _widget(tmp_path / "zznotes", {"drop": {"payload": {"noteId": "x"}, "ref": "noteId"},
                                        "edit": {"payload": {"noteId": "x", "text": ""}, "ref": "noteId"},
                                        "tab": {"payload": {}, "view": True, "worker": False},
                                        "find": {"payload": {"q": ""}, "ref": {"key": "q", "open": True}}}, _NOTES)
    assert ids.of_folder(f) == [] and static._rows(f, "zznotes") is None


def test_a_new_widget_that_names_a_row_by_its_place_is_refused_at_the_door(tmp_path):
    f = _widget(tmp_path / "zznotes", {"drop": {"payload": {"n": 1}, "ref": "noteId"},
                                        "edit": {"payload": {"title": ""}, "ref": "title"},
                                        "pin": {"payload": {"noteId": "x"}, "worker": False}}, _NOTES, index=False)
    got = {ids.key(p) for p in ids.of_folder(f)}
    assert got == {"position:drop", "via:edit", "ref:edit", "worker:pin", "index:"}
    said = static._rows(f, "zznotes")
    assert "takes a place (`n`)" in said and "declare \"ref\": \"noteId\"" in said and "is never `\"worker\": false`" in said


def test_a_fork_keeps_its_shipped_twins_debt_and_is_refused_a_new_one(tmp_path):
    fork = str(tmp_path / "results")
    shutil.copytree(os.path.join(paths.BUILTIN_ROOT, "results"), fork)
    assert static._rows(fork, "results") is None                 # `detail {index}` is the shipped widget's debt
    man = json.load(open(os.path.join(fork, "manifest.json"), encoding="utf-8"))
    man["actions"]["present"]["payload"]["n"] = 1
    json.dump(man, open(os.path.join(fork, "manifest.json"), "w", encoding="utf-8"))
    assert [ids.key(p) for p in ids.new_in(fork, "results")] == ["position:present"]


@pytest.fixture
def installed(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setattr(ids, "_LOADED", {})
    runtime.invalidate()
    yield paths.generated_root()
    runtime.invalidate()


def _old_messaging(root: str) -> str:
    """A fork of the messaging card cut before P1: `archive` takes a place again."""
    f = os.path.join(root, "mensajeria")
    shutil.copytree(os.path.join(paths.BUILTIN_ROOT, "mensajeria"), f)
    man = json.load(open(os.path.join(f, "manifest.json"), encoding="utf-8"))
    man["actions"]["archive"] = {**man["actions"]["archive"], "payload": {"n": 1}}
    man["actions"]["archive"].pop("ref", None)
    json.dump(man, open(os.path.join(f, "manifest.json"), "w", encoding="utf-8"))
    return f


def _act(wid, act):
    return {"widget_id": wid, "action": act, "payload": {}}


def test_an_old_copy_already_installed_is_closed_to_the_worker_and_said_once(installed, monkeypatch):
    said = []
    monkeypatch.setattr(ids.logger, "warning", said.append)
    old = _old_messaging(installed)
    assert paths.dir_for("mensajeria") == old
    runtime.catalog()
    runtime.catalog()
    assert len(said) == 1 and "«mensajeria» predates the row contract" in said[0] and "`archive`" in said[0]
    assert worker_policy.classify_act("widget_data", _act("mensajeria", "archive")) == worker_policy.DENY
    why = worker_policy.deny_reason("widget_data", _act("mensajeria", "archive"))
    assert "a worker has no screen" in why and "rows.list" in why
    assert worker_policy.contract_closed(_act("mensajeria", "reply")) is None     # what keeps the contract stays open
    assert ids.installed() == {"mensajeria": [p["say"] for p in ids.new_in(paths.dir_for("mensajeria"), "mensajeria")]}


def test_a_custom_widget_on_the_contract_closes_nothing(installed):
    _widget(os.path.join(installed, "zznotes"), {"drop": {"payload": {"noteId": "x"}, "ref": "noteId"},
                                                  "edit": {"payload": {"noteId": "x"}, "ref": "noteId"}}, _NOTES)
    assert ids.closed_to_worker("zznotes", "drop") is None and ids.installed() == {}


def test_a_shipped_widget_is_never_closed_by_the_load(installed):
    assert ids.closed_to_worker("results", "detail") is None       # its debt is DEBTS', paid by P2
