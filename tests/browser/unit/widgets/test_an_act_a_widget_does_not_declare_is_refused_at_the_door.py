"""An act a widget does not declare is refused at the one door every caller takes, and the widget never runs it.

The class: a name the manifest does not hold reached the widget's `apply_action`, and whatever the widget did with
it — nothing, a default branch, an «ok» — went back as done. A renamed act made it concrete: a name kept from before
the rename (a stored errand, a cached card) ran nowhere and could still read as success. The door
(`server_api._dispatch`, step 0, `contract.unknown_act`) now answers every widget the same way: an act its manifest
does not declare is refused with the acts it does declare, so the caller can call again right. The generic data door
(`rows.*`) is not a widget act: it resolves to the widget's own declared act and passes.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from widgets import contract, server_api

ROOT = Path(__file__).resolve().parents[4]


def _declared(wid: str) -> set[str]:
    return set(json.loads((ROOT / "widgets" / wid / "manifest.json").read_text()).get("actions") or {})


@pytest.fixture
def ran(monkeypatch):
    calls: list[tuple] = []

    async def _run(wid, fn, *args, **kwargs):
        calls.append((wid, fn, *args))
        return {"ok": True}

    monkeypatch.setattr(server_api, "_run_widget", _run)
    return calls


@pytest.mark.parametrize("wid", ["agenda", "timer", "youtube"])
def test_an_undeclared_act_is_refused_and_never_reaches_the_widget(wid, ran):
    assert "zz_not_an_act" not in _declared(wid)
    got = asyncio.run(server_api._dispatch(wid, "zz_not_an_act", {}))
    assert got.get("ok") is False and got.get("error") == contract.ACT_UNKNOWN
    assert set(got.get("actions") or []) == _declared(wid)           # what it can do, so the caller calls again right
    assert str(got.get("message") or "").strip()                     # a sentence he can hear, from the language table
    assert not [c for c in ran if c[1] == "apply_action"]


def test_a_name_from_before_a_rename_is_refused_at_the_door(ran):
    assert "cancel_meeting" not in _declared("agenda")
    got = asyncio.run(server_api._dispatch("agenda", "cancel_meeting", {"meetingId": "m1"}))
    assert got.get("error") == contract.ACT_UNKNOWN
    assert not [c for c in ran if c[1] == "apply_action"]


@pytest.mark.parametrize("wid,act", [("agenda", "replan"), ("map", "tell_place"), ("map", "quiet_place")])
def test_a_declared_act_is_not_refused_as_unknown(wid, act):
    assert act in _declared(wid)
    assert contract.unknown_act(wid, act) is None


def test_a_declared_act_still_reaches_the_widget(ran):
    assert "replan" in _declared("agenda")
    asyncio.run(server_api._dispatch("agenda", "replan", {}))
    assert ("agenda", "apply_action", "replan", {}) in ran


def test_the_generic_data_door_is_not_a_widget_act():
    assert contract.unknown_act("agenda", "rows.list") is None


def test_a_widget_the_engine_does_not_know_is_left_to_its_own_answer():
    assert contract.unknown_act("zz_no_such_widget", "anything") is None
