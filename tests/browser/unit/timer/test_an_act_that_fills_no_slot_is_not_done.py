"""A card act whose call fills none of its declared slots is refused, said, and never reported done (V2-879).

Measured in the sandbox, es and en, 4 of 4: «pon un temporizador de 10 minutos» / «set a 10-minute timer» reached the
timer as `set {"minutes": 10}` (once `{"duration": 600}`). The card reads `seconds`, set 0, answered `ok: True`, and the
turn said «Listo» / «There you go» over a timer that never ran. The single funnel every mutation crosses
(`widgets/server_api._dispatch` → `contract.guard`) now refuses a call that carries keys of its own and fills none of
the act's declared slots, naming them, and what he had running is left as it was.
"""
from __future__ import annotations

import asyncio

import pytest

from widgets import contract, runtime, server_api
from widgets._host import bridge


@pytest.fixture(autouse=True)
def _clean_timer():
    bridge.live("timer").blank()
    yield
    bridge.live("timer").blank()


def _timers() -> list[dict]:
    return bridge.live("timer").view_data()["timers"]


@pytest.mark.parametrize("payload", [{"minutes": 10}, {"duration": 600}, {"minutes": 5, "label": "pasta"}])
def test_a_timer_set_in_another_vocabulary_is_refused_and_names_its_slot(payload):
    res = asyncio.run(server_api._dispatch("timer", "set_timer", payload))
    assert res["ok"] is False and res["error"] == contract.SLOTS_UNFILLED, res
    assert "seconds" in res["unmet"] and not _timers(), res


@pytest.mark.parametrize("payload", [{"minutes": 10}, {"seconds": 0}, {}])
def test_a_running_timer_is_left_alone_by_a_set_that_names_no_time(payload):
    asyncio.run(server_api._dispatch("timer", "set_timer", {"seconds": 600}))
    had = _timers()
    res = asyncio.run(server_api._dispatch("timer", "set_timer", payload))
    assert len(had) == 1 and res["ok"] is False and _timers() == had, res


def test_a_handler_that_reads_an_undeclared_key_keeps_working():
    """`documento.append` reads `text` beside its declared `body`: the act changed the card, so it stands."""
    res = asyncio.run(server_api._dispatch("documento", "append", {"text": "hola"}))
    assert res.get("ok") is True, res


def test_an_empty_call_stays_the_handlers_business():
    """`filter_list {}` clears a filter, `read {}` reads the newest: an EMPTY call is not «another vocabulary»."""
    spec = (runtime.get("youtube") or {})["actions"]["filter_list"]
    assert contract.unfilled("youtube", "filter_list", spec, {}) is None
    timer_set = (runtime.get("timer") or {})["actions"]["set_timer"]
    assert contract.unfilled("timer", "set_timer", timer_set, {"seconds": 600}) is None
    assert contract.unfilled("timer", "set_timer", timer_set, {"seconds": 600, "minutes": 10}) is None
