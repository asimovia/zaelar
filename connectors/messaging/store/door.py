"""door.py — the ONE messaging store's read-modify-write door, put on every writer where it is defined (V2-955 M2a-2).

Both message cards' owners and every connector write `widgets/_data/mensajeria` from outside a card's action, and a
load … save not held under the store's `widgets.store.mutating` door loses the change another writer made in between.
A thread RLock: it guards across threads, not across an `await` on one loop — so a writer never awaits inside it.
Reentrant: an action already holds it.
"""
from __future__ import annotations

import functools

WIDGET_ID = "mensajeria"


def mutating():
    """Hold around load … change … save of the one store."""
    from widgets import store       # lazy: messaging import-time stays free of the widgets domain
    return store.mutating(WIDGET_ID)


def locked(fn):
    """A store writer whose whole read-modify-write runs behind the door."""
    @functools.wraps(fn)
    def run(*a, **k):
        with mutating():
            return fn(*a, **k)
    return run
