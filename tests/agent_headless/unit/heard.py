"""A question HE HEARD, as the product learns it (V2-950 P3): the mouth delivers it (`asked_last.ours`, the one
writer), then his words begin (`asked_last.began`, the ear's onset). A question only created on a row was never told.
Each step is a later instant than the one before (a short sleep), as in a real exchange.
"""
from __future__ import annotations

import time

from nucleo.circuit import asked_last

_TICK = 0.002


def told(ask_id: str) -> str:
    """The mouth delivered the line that voices `ask_id` (it ends now)."""
    time.sleep(_TICK)
    now = time.monotonic()
    asked_last.ours(now, now, True, ask_id)
    return ask_id


def he_speaks() -> None:
    """His next words begin now — after every line already delivered."""
    time.sleep(_TICK)
    asked_last.began(time.time())


def heard(ask_id: str) -> str:
    """Delivered, and then he spoke: his declared answer is that question's."""
    told(ask_id)
    he_speaks()
    return ask_id
