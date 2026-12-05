"""V2-707 F6 · A complaint about what already happened is not an order to do it.

Session `080b96a7`, 2026-09-16: after nine agenda rows were deleted, four turns that only complained about it
(«No. You did delete all», «You just did delete.») each opened a Brain Worker task that parked at the
irreversibles gate. The words decided then. Since V2-857 phase 4 an errand's class is the model's verdict
(`errand.class_of`), never his words, and only a critical class asks at birth: these four sentences, with no
verdict, start nothing that asks — and the model's sure `moves_money` still does (an `account_change` asks at
its exit, naming the row it found: INI-083 H5c).
"""
from __future__ import annotations

import pytest

MEASURED = [
    "No. You did delete all",
    "No. You did delete all day, and I just set three of them.",
    "Are you stupid? You just did delete.",
    "What appointments are you talking about? We are talking about items that you did delete without my "
    "permission.",
]


@pytest.mark.parametrize("text", MEASURED)
def test_the_worker_gate_lets_a_complaint_through_and_still_stops_an_order(text):
    """The worker gate's door (`errand.class_of` → `asks_first`, read by `dispatch._run_session`): with no class
    verdict, a complaint starts nothing that asks; the brief's sure `moves_money` still asks."""
    from nucleo.acts import errand
    assert errand.class_of(None, text) == "none"
    assert errand.asks_first(errand.class_of(None, text), confirmed=False) is False
    sure = {"choice": "moves_money", "confidence": 0.9}
    assert errand.asks_first(errand.class_of(sure, "pay my bill"), confirmed=False) is True
