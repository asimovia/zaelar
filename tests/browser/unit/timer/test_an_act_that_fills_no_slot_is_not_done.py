"""A card act whose call fills none of its declared slots is refused, said, and never reported done (V2-879).

Measured in the sandbox, es and en, 4 of 4: «pon un temporizador de 10 minutos» / «set a 10-minute timer» reached the
timer as `set {"minutes": 10}` (once `{"duration": 600}`). The card reads `seconds`, set 0, answered `ok: True`, and the
turn said «Listo» / «There you go» over a timer that never ran. The single funnel every mutation crosses
(`widgets/server_api._dispatch` → `contract.guard`) now refuses a call that carries keys of its own and fills none of
the act's declared slots, naming them; the turn's one mouth says the refusal in his language; and the timer declares
its end state (`running` is true), so the claim is checked against the card.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.circuit import verify
from widgets import contract, runtime, server_api
from widgets.timer import data as timer


@pytest.fixture(autouse=True)
def _clean_timer():
    timer.apply_action("reset", {})
    yield
    timer.apply_action("reset", {})


def _done_when() -> dict:
    return dict(((runtime.get("timer") or {}).get("actions") or {})["set"]["done_when"])


@pytest.mark.parametrize("payload", [{"minutes": 10}, {"duration": 600}])
def test_a_timer_set_in_another_vocabulary_is_refused_and_names_its_slot(payload):
    res = asyncio.run(server_api._dispatch("timer", "set", payload))
    assert res["ok"] is False and res["error"] == contract.SLOTS_UNFILLED, res
    assert "seconds" in res["unmet"], "the refusal does not name the slot the app reads"
    assert timer.view_data()["running"] is False, "the refused act still touched the card"
    assert verify.check(_done_when()) is False, "the declared end state reads as met over a timer that never ran"


def test_the_declared_slot_starts_the_timer_and_meets_its_end_state():
    res = asyncio.run(server_api._dispatch("timer", "set", {"seconds": 600, "label": "pasta"}))
    assert res.get("ok") is True and timer.view_data()["running"] is True, res
    assert verify.check(_done_when()) is True, "a running timer does not meet its declared end state"


@pytest.mark.parametrize("payload", [{"minutes": 10}, {"minutes": 5, "label": "pasta"}, {"seconds": 0}, {}])
def test_a_running_timer_is_never_zeroed_by_a_set_that_names_no_time(payload):
    """Measured on his engine: `set {"minutes": 5}` over a timer that had run zeroed it — the card CHANGED, so the
    after-judgement kept its `ok`. `set` declares what it fills (`seconds`): a call that fills none of it is refused
    BEFORE it runs, and the card refuses a set of no time itself, so the countdown he had is still running."""
    asyncio.run(server_api._dispatch("timer", "set", {"seconds": 600}))
    res = asyncio.run(server_api._dispatch("timer", "set", payload))
    assert res["ok"] is False, res
    assert timer.view_data()["running"] is True, "the refused set still zeroed the countdown he had"
    assert verify.check(_done_when()) is True


def test_a_handler_that_reads_an_undeclared_key_keeps_working():
    """`documento.append` reads `text` beside its declared `body`: the act changed the card, so it stands."""
    res = asyncio.run(server_api._dispatch("documento", "append", {"text": "hola"}))
    assert res.get("ok") is True, res


def test_an_empty_call_stays_the_handlers_business():
    """`filter_list {}` clears a filter, `read {}` reads the newest: an EMPTY call is not «another vocabulary»."""
    spec = (runtime.get("youtube") or {})["actions"]["filter_list"]
    assert contract.unfilled("youtube", "filter_list", spec, {}) is None
    timer_set = (runtime.get("timer") or {})["actions"]["set"]
    assert contract.unfilled("timer", "set", timer_set, {"seconds": 600}) is None
    assert contract.unfilled("timer", "set", timer_set, {"seconds": 600, "minutes": 10}) is None
