"""card.py — what a message card hands the shared machinery: who it is and the platforms it serves (V2-955 M2a-2).

A plain value, built once by each card and passed in. No registry and no «current card»: a caller with no card (the
core readers) reads the whole store, every platform the connectors declare.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Card:
    id: str                    # the card's widget id: its manifest, its data folder
    platforms: tuple = ()      # the platforms its sends may take; () = every platform the store declares


def platforms_of(card: "Card | None") -> tuple:
    from .shape import _platforms
    return tuple(card.platforms) if card is not None and card.platforms else _platforms()
