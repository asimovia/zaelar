"""A `criteria` call the sheet accepts is a call its manifest declares (node 4.740).

The sheet's handler reads a goal, the hard and soft lists, what was assumed, the breadth — and the manifest declared
two slots, `changes` and `excluded`. Three places said three shapes: the brief's seed sent the whole brief, the
worker's lines said `{"hard": […]}`, the manifest said `{changes, excluded}`. The funnel judges a call by the
manifest (`widgets/empty_act.py`): a call that fills none of the declared slots over a view that did not move comes
back as `slots_unfilled`, «nothing was done» — over criteria that had been written. Now the manifest's payload is the
whole contract: every field the handler keeps is a declared slot, and the senders are held to it here.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from nucleo.workers import brief as brief_store
from widgets import contract, empty_act, runtime
from widgets.results import clean, hard_checks

#: Errands of other domains than the one it was measured on, each as the composer leaves its brief.
BRIEFS = {
    "flat_en": {"goal": "Two-bedroom flat to rent in Lisbon under 1,500 euros a month", "round": 1,
                "domain": "housing", "subjects": [], "hard": ["two bedrooms", "under 1,500 €/month"],
                "soft": ["near a metro stop"], "assumed": ["long-term rental"], "enrichments": ["floor and lift"],
                "quality_bar": ["the listing is still live"], "request": "find me a flat in Lisbon with its price",
                "breadth": {"min_candidates": 20}, "deliverable": {"n_final": 5}},
    "vet_es": {"goal": "Veterinario de urgencias abierto esta noche en Valencia", "round": 2,
               "hard": ["abierto de noche"], "feedback": ["que no sea una cadena"]},
    "bare": {"goal": "Photos of the new tram line", "round": 1},
}
SHEET = "9f3a1c-1"


def _declared() -> dict:
    return ((runtime.get("results") or {}).get("actions") or {})["criteria"]["payload"]


def _refusal(payload: dict):
    return contract.unfilled("results", "criteria", contract._spec("results", "criteria"), payload)


@pytest.mark.parametrize("name", list(BRIEFS))
def test_the_seed_of_a_brief_fills_declared_slots(name):
    payload = {**brief_store.to_criteria(BRIEFS[name]), "sheet": SHEET}
    assert _refusal(payload) is None, (name, sorted(payload))
    kept = clean._clean_criteria(payload)
    assert set(kept) <= set(_declared()), f"the handler keeps {sorted(set(kept) - set(_declared()))}, undeclared"


def test_what_the_worker_is_told_to_send_fills_a_declared_slot():
    said = hard_checks.worker_block()
    sample = json.loads(said[said.index("{"):said.index("}") + 1])
    assert sample and set(sample) <= set(_declared()), sample
    assert _refusal({**sample, "sheet": SHEET, "writer": "worker"}) is None


def test_every_declared_slot_is_one_the_handler_keeps_and_alone_is_a_call():
    full = {"goal": "g", "domain": "d", "subjects": ["s"], "excluded": ["e"], "min_candidates": 3, "n_final": 2,
            **{k: ["x"] for k in clean._CRIT_LISTS}}
    assert set(clean._clean_criteria(full)) == set(_declared()), "the manifest's payload is the handler's contract"
    for key, value in full.items():
        assert _refusal({key: value, "sheet": SHEET}) is None, key


def test_the_funnel_keeps_the_answer_of_a_seed_whose_view_did_not_move(monkeypatch):
    async def same_view(wid, payload):          # what the funnel reads when the write went to a named sheet
        return {"criteria": {}}
    monkeypatch.setattr(empty_act, "_view", same_view)
    ran = []

    async def act(w, a, p):
        ran.append(sorted(p))
        return {"ok": True}
    payload = {**brief_store.to_criteria(BRIEFS["bare"]), "sheet": SHEET}
    res = asyncio.run(empty_act.run("results", "criteria", payload, act))
    assert ran and res == {"ok": True}, res
    off = asyncio.run(empty_act.run("results", "criteria", {"filters": ["cheap"], "sheet": SHEET}, act))
    assert off["error"] == contract.SLOTS_UNFILLED, "a call in another vocabulary is still refused"
