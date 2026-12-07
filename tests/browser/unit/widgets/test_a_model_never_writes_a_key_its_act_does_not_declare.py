"""A model's call never carries a key its act does not declare, on any act (INI-083 F1) — node 4.764.

Measured on a sandbox run: «put the dentist on Thursday at ten» became `agenda.add_meeting {"title": …, "start":
"thu <date> 10:00"}`. `start` is a key the agenda's code READS (its own synonym table) but does not declare, and the
`day` type only checks declared keys, so the coded day was never read as one: the meeting landed TODAY and the verdict
said «met and verified». The field rule (`contract.undeclared`) refused an undeclared key only on an irreversible act
or one whose reference arrived empty, because a widget's own screen shares that funnel.

Now the doors a model writes through (`contract.would_refuse`, which `server_api.brain_action` asks first) refuse an
undeclared key on EVERY act (`contract.model_keys`), silently: the detail lists what the act takes and the caller calls
again. The screen keeps the funnel's scope (`guard`). What the ENGINE puts on a call is not the model's: the errand's
sheet and the writer stamp (`contract._ENGINE_KEYS`), and the instance's `q`, stamped after the check.

Varied: the agenda's `start` and the contacts' `channel` (another widget, another key its code reads), ES and EN bodies.
Disarms seen red: the model's scope back to the funnel's (4 red); the check after the instance stamp (1 red); the
engine's stamps out of `_ENGINE_KEYS` (1 red).
"""
from __future__ import annotations

import asyncio
import datetime as dt

import pytest

from widgets import contract, server_api

_THU = dt.date.today() + dt.timedelta(days=(3 - dt.date.today().weekday()) % 7 or 7)
CALLS = {
    "agenda_es": ("agenda", "add_meeting", {"title": "w_Dentista", "start": f"thu {_THU} 10:00"}, "start"),
    "agenda_en": ("agenda", "add_meeting", {"title": "w_Dentist", "start": f"thu {_THU} 10:00"}, "start"),
    "contacts_es": ("contactos", "add_contact", {"name": "w_Ana Prueba", "channel": "telegram"}, "channel"),
    "contacts_en": ("contactos", "add_contact", {"name": "w_Ann Test", "channel": "telegram"}, "channel"),
}


@pytest.fixture
def ran(monkeypatch):
    got = []

    async def dispatch(wid, action, payload):
        got.append((wid, action, dict(payload)))
        return {"ok": True}
    monkeypatch.setattr(server_api, "_dispatch", dispatch)
    return got


@pytest.mark.parametrize("name", list(CALLS))
def test_a_models_undeclared_key_is_refused_silently_and_nothing_runs(name, ran):
    wid, act, payload, key = CALLS[name]
    got = asyncio.run(server_api.brain_action(wid, act, payload))
    assert got.get("error") == contract.FIELD_UNKNOWN and got.get("field") == key, got
    assert "message" not in got, "the caller calls again; nothing is said to him"
    assert ran == [], "refused before the act runs"


@pytest.mark.parametrize("name", list(CALLS))
def test_the_screen_keeps_the_funnels_scope(name):
    wid, act, payload, _key = CALLS[name]
    assert contract.guard(wid, act, payload) is None, "a reversible act with its reference: the screen is not refused"


def test_the_same_order_in_declared_keys_passes_the_models_door():
    assert contract.model_keys("agenda", "add_meeting", {"title": "w_Dentista", "when": f"thu {_THU} 10:00"}) is None
    assert contract.model_keys("contactos", "add_contact", {"name": "w_Ann Test", "channels": ["telegram"]}) is None


def test_what_the_engine_stamps_is_not_the_models():
    stamped = {"state": "searching", "sheet": "9f3a1c-1", "writer": "worker"}
    assert contract.model_keys("results", "progress", stamped) is None


def test_an_instances_q_is_stamped_after_the_check(ran):
    got = asyncio.run(server_api.brain_action("results::9f3a1c-1", "progress", {"state": "searching"}))
    assert got == {"ok": True} and ran and ran[0][2].get("q") == "9f3a1c-1", (got, ran)


def test_his_held_tap_keeps_what_the_funnel_took_from_him_and_a_workers_call_does_not(monkeypatch):
    """R1 (Advisor on #658): his tap kept for later runs through `would_refuse` at its time, under `his_hand`; a key the
    funnel accepted undeclared from his screen is his there, as `screen_key` already reads it. Disarm seen red: the
    `_HIS_HAND` line out of `model_keys` → 1 red."""
    from widgets import field_types, hooks
    monkeypatch.setattr(hooks, "call", lambda *a, **k: None)      # the widget's own dry reading is not this rule
    tap = {"text": "w_hola", "messageId": "w_m1", "files": ["w_a.pdf"], "zz_screen": "1"}   # its funnel takes it
    with field_types.his_hand():
        assert contract.would_refuse("mensajeria", "draft", tap) is None
    got = contract.would_refuse("mensajeria", "draft", tap)
    assert got and got.get("error") == contract.FIELD_UNKNOWN, got
