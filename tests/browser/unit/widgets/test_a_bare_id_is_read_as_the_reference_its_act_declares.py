"""A bare `id`, with no selector of the act filled, is read as the reference the act declares (V2-980-T13).

The class: one identity, two names. A widget's read names each row's identity `id`; its act names it by its own
key (the agenda's `meetingId`). The model carried the trip's real id under the read's name, the act's selector
arrived empty, and the door refused «which one?» — three loops of the same order. The contract renames the bare
`id` into the act's declared reference (`contract._bare_id`, through `fold_aliases`): an exact identity, never a
title; an act that declares `id` itself, or got an id of its own, is left as it came.

The rule only holds if no read's `id` can name a row of ANOTHER collection under the act's key. Every collection
whose rows expose `id`, in a widget with an act that removes or leaves, is listed below with why its ids cannot
name a wrong row; a new one fails here until someone has looked.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from widgets import contract, effects

ROOT = Path(__file__).resolve().parents[4]

#: (widget, collection whose rows expose `id`) → why that `id`, read as another act's key, names no wrong row.
LOOKED_AT = {
    ("agenda", "record"): "an appointment's id IS its meetingId (every day of a series carries the series' own, and "
                          "the act's date/whole decides the day), a task's IS its taskId; under the other key it "
                          "names no row and the act refuses",
    ("agenda", "reminders"): "the engine's own scheduled-task ids: they name no meeting and no list task",
    ("agenda", "writes"): "a write-log entry's own id: it names no meeting and no task",
    ("mensajeria", "sent"): "an out message's own messageId (a queued one: its send ref, which names no message); a "
                            "bare id found in several chats is refused as ambiguous (`messages/rowid.find`)",
    ("musica", "playlists"): "prefixed playlist ids (`pls…`): they name no track",
    ("youtube", "lists"): "prefixed list ids (`l…`): they name no video",
    ("archivos", "transfers"): "its one removing act declares `id` itself, so the rule leaves it",
}


def _exposing_id() -> set[tuple[str, str]]:
    out = set()
    for mf in sorted((ROOT / "widgets").glob("*/manifest.json")):
        wid = mf.parent.name
        m = json.loads(mf.read_text(encoding="utf-8"))
        acts = m.get("actions") or {}
        if not any(isinstance(s, dict) and (contract.is_destructive(s, a) or effects.leaves(wid, a))
                   for a, s in acts.items()):
            continue
        for name, col in (m.get("collections") or {}).items():
            if isinstance(col, dict) and (col.get("id") or col.get("key") or col.get("id_field")) == "id":
                out.add((wid, name))
    return out


def test_every_read_whose_rows_name_their_identity_id_has_been_looked_at():
    seen = _exposing_id()
    assert seen, "no collection exposes `id` any more — read the rule again"
    assert seen <= set(LOOKED_AT), sorted(seen - set(LOOKED_AT))


@pytest.mark.parametrize("wid,act,call,key", [
    ("agenda", "cancel_meeting", {"id": "f1c14acc53ae"}, "meetingId"),
    ("agenda", "drop", {"id": "atk1"}, "taskId"),
    ("mensajeria", "reply", {"id": "42", "text": "ok"}, "messageId"),
])
def test_a_bare_id_is_renamed_into_the_acts_reference(wid, act, call, key):
    got = contract.action_payload(wid, act, call)
    assert got.get(key) == call["id"] and "id" not in got
    assert contract.guard(wid, act, got) is None


def test_the_trip_by_its_id_is_not_asked_which_one():
    got = contract.action_payload("agenda", "cancel_meeting", {"id": "f1c14acc53ae"})
    assert (contract.guard("agenda", "cancel_meeting", got) or {}).get("error") != contract.SELECTOR_MISSING


def test_the_same_identity_said_twice_is_said_once():
    call = {"meetingId": "830077ae5e3c", "id": "830077ae5e3c"}
    got = contract.action_payload("agenda", "cancel_meeting", call)
    assert got.get("meetingId") == "830077ae5e3c" and "id" not in got
    assert contract.guard("agenda", "cancel_meeting", got) is None


def test_two_different_identities_in_a_removal_are_refused():
    call = {"meetingId": "830077ae5e3c", "id": "f1c14acc53ae"}
    got = contract.action_payload("agenda", "cancel_meeting", call)
    assert got == call
    assert (contract.guard("agenda", "cancel_meeting", got) or {}).get("error") == contract.FIELD_UNKNOWN


@pytest.mark.parametrize("wid,act,call", [
    ("agenda", "cancel_meeting", {"id": "a", "meetingId": "b"}),          # its own key wins
    ("mensajeria", "trash", {"id": "42", "messageIds": ["7"]}),           # another id of its own is filled
    ("archivos", "torrent_remove", {"id": "t1"}),                         # the act declares `id` itself
])
def test_an_act_with_an_id_of_its_own_is_left_as_it_came(wid, act, call):
    assert contract.action_payload(wid, act, call) == call


def test_a_title_still_resolves_nothing():
    got = contract.action_payload("agenda", "cancel_meeting", {"title": "Viaje a Lisboa"})
    assert (contract.guard("agenda", "cancel_meeting", got) or {}).get("error") == contract.SELECTOR_MISSING


@pytest.mark.parametrize("wid,act,call", [
    ("agenda", "cancel_meeting", {"id": "f1c14acc53ae"}),                          # a bare id
    ("agenda", "cancel_meeting", {"meetingId": "830077ae5e3c", "id": "830077ae5e3c"}),   # said twice
    ("agenda", "drop", {"id": "atk1"}),
    ("mensajeria", "reply", {"id": "42", "text": "ok"}),
    ("agenda", "cancel_meeting", {"meetingId": "830077ae5e3c", "id": "f1c14acc53ae"}),   # two: refused at both
])
def test_the_dry_door_reads_the_call_as_the_live_door_will(wid, act, call):
    """The brain's door (`server_api`) asks `would_refuse` BEFORE `_dispatch` folds: read raw, `{id}` was asked
    «which one?» there and never reached the act the live door would have run (measured, «borra el viaje»)."""
    dry = (contract.would_refuse(wid, act, call) or {}).get("error")
    live = (contract.guard(wid, act, contract.action_payload(wid, act, call)) or {}).get("error")
    if live:
        assert dry == live, (dry, live)
    else:          # past the contract: whether that row exists is the widget's own reading (no store here)
        assert dry not in (contract.SELECTOR_MISSING, contract.FIELD_UNKNOWN), dry


@pytest.mark.parametrize("wid,act", [("agenda", "cancel_meeting"), ("agenda", "drop"), ("mensajeria", "reply")])
def test_every_act_a_bare_id_is_renamed_into_declares_its_ref(wid, act):
    from widgets import refs
    assert refs.ref_spec(wid, act)["key"], f"{wid}.{act}: the rename reads the declared `ref`, and it declares none"


@pytest.mark.parametrize("wid,act", [("mensajeria", "mail_sort"), ("contactos", "link_contact"),
                                     ("mensajeria", "mail_open"), ("contactos", "set_agent")])
def test_an_act_that_declares_no_ref_keeps_the_id_as_it_came(wid, act):
    """No key is guessed by its suffix (`mail_sort` would land in `said`, `link_contact` take the first of two)."""
    from widgets import refs
    assert not refs.ref_spec(wid, act)["key"]
    assert contract.action_payload(wid, act, {"id": "r1"}) == {"id": "r1"}
