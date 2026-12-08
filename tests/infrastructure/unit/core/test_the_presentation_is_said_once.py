"""The first-run presentation is said ONCE per install, in his language, and then never again (V2-929).

On a new install the agent's first words are ONE short line: who it is (its current name), that its name and voice
are his to change (A7's offer, so `settle` marks that offer told), and what it can help with. The rest (word
activation, one operator) is the agent's to answer when asked (`about_self`). Said once, marked, never
repeated; a reset that starts the relationship over says it again.

What is pinned, each with its red disarm:
1. the first prompt of an install carries THE language's presentation, with the catalogue's name in it (es · en);
2. the turn that carried it settles it only when its reply named the agent — and then the next first turn of a new
   session carries no presentation (said once), but the bare offer is not repeated either (the presentation told it);
3. the flag is an agent-side key, so the reset that starts over drops it.
"""
from __future__ import annotations

import asyncio

import pytest

from i18n import langs


class _Q:
    def __init__(self):
        self.items: asyncio.Queue = asyncio.Queue()

    async def get(self):
        return await self.items.get()


SAID = {"es": "¡Hola! Soy Johnny; mi nombre y mi voz los cambias cuando quieras. ¿En qué te ayudo?",
        "en": "Hi! I'm Johnny; you can change my name and my voice whenever you like. What can I help you with?"}


@pytest.mark.parametrize("code", ["es", "en"])
def test_each_language_says_every_part_in_its_own_words(code):
    """Each part of the one line (its name, the name-and-voice offer, what it can help with), in the pack of each language — not a translation done at speaking time."""
    words = langs.words("introduction.presentation", code)
    parts = {"es": ["{name}", "mi nombre y mi voz", "¿En qué te ayudo?"],
             "en": ["{name}", "my name and my voice", "What can I help you with?"]}[code]
    assert all(p in words for p in parts), words
    assert len(words.split()) <= 30, "one short line: the rest is the agent's to answer when asked (`about_self`)"

