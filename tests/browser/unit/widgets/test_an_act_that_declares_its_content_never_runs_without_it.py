"""An act that declares what it FILLS (`fills`) is refused BEFORE it runs when the call fills none of it — every card.

Measured on his engine (2026-11-22, by text, real model): «pon un temporizador de cinco minutos» reached the timer as
`set {"minutes": 5}` over a timer that had already run. The card reads `seconds`, so it zeroed itself; the card had
CHANGED, so the after-judgement (`widgets/empty_act.py`, V2-879) kept its `ok`. An act whose content is named in its
manifest (`fills`) is judged before the card is touched: the `slots_unfilled` refusal naming the slots, the handler
never called. And every action's `hint` — the few words the model reads beside its name — fits `brief.HINT_MAX`.
"""
from __future__ import annotations

import asyncio

import pytest

from widgets import brief, contract, empty_act, runtime


def _acts(key: str) -> list[tuple[str, str, dict]]:
    return [(str(w.get("id")), str(n), s) for w in runtime.catalog()
            for n, s in ((w.get("actions") or {}) if isinstance(w.get("actions"), dict) else {}).items()
            if isinstance(s, dict) and s.get(key)]


FILLS = _acts("fills")


def test_the_cards_declare_what_their_acts_fill():
    assert {"timer", "map"} <= {w for w, _a, _s in FILLS}, FILLS


@pytest.mark.parametrize("wid,action,spec", FILLS, ids=[f"{w}.{a}" for w, a, _s in FILLS])
def test_an_act_that_fills_none_of_its_content_is_refused_before_it_runs(wid, action, spec):
    ran = []

    async def act(w, a, p):
        ran.append(a)
        return {"ok": True}
    res = asyncio.run(empty_act.run(wid, action, {"zz_not_its_content": "5"}, act))
    assert not ran, f"`{wid}.{action}` reached its handler with none of {spec['fills']} filled"
    assert res["ok"] is False and res["error"] == contract.SLOTS_UNFILLED and res["unmet"], res


@pytest.mark.parametrize("wid,action,spec", FILLS, ids=[f"{w}.{a}" for w, a, _s in FILLS])
def test_an_act_that_fills_its_content_runs(wid, action, spec):
    ran = []

    async def act(w, a, p):
        ran.append(a)
        return {"ok": True}
    asyncio.run(empty_act.run(wid, action, {spec["fills"][0]: "5"}, act))
    assert ran == [action]


HINTS = _acts("hint")


@pytest.mark.parametrize("wid,action,spec", HINTS, ids=[f"{w}.{a}" for w, a, _s in HINTS])
def test_every_hint_fits_beside_its_name(wid, action, spec):
    assert len(str(spec["hint"]).strip()) <= brief.HINT_MAX, f"`{wid}.{action}` hint is cut: {spec['hint']!r}"


def test_the_widget_he_sees_carries_its_acts_hints():
    from nucleo.conversation_host.memory_read import widget_facts
    acts = widget_facts("timer")["actions"]
    assert "remove_timer (ends a countdown before its time)" in acts and any(a.startswith("pause (") for a in acts), acts
    hints = [str(a.get("hint") or "") for a in (runtime.get("timer")["actions"]).values()]
    [line] = [n for n in brief.index() if n.startswith("timer ")]
    assert not any(h and h[:20] in line for h in hints), "the hints reached every turn's index"
