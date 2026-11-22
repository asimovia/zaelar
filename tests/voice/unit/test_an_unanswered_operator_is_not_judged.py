"""fix01 · the third unanswered speech is not judged — session 6d19df41 went deaf on arrival.

Measured live: the cold-start judge returned `llm_ambient` on «Hey, Tony. Open my messages.»
(an explicit order), then on «Are you copying?» (a direct second-person check-in) — four turns
unanswered before «Hello?» got through. One discard may be room noise; speech that keeps coming
while nobody answers is the operator talking to a wall.

The gate counts consecutive discards (`note_ambient`, the single seam every drop goes through)
and after two of them the next cold turn is directed WITHOUT consulting the judge
(`unanswered_repeat`). A handled turn, a deliberate reset, or 60 s of silence ends the streak.
"""
from __future__ import annotations

import asyncio

import pytest

from voice import attention


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ("ZAELAR_ATTENTION", "ZAELAR_ATTENTION_WINDOW", "ZAELAR_WAKEWORDS"):
        monkeypatch.delenv(k, raising=False)
    attention.reset()
    yield
    attention.reset()


def _run(coro):
    return asyncio.run(coro)


async def _HOSTILE_JUDGE(text, context):
    return False  # the judge at its worst: always ambient


def test_empty_discards_do_not_feed_the_streak():
    attention.note_ambient("", now=1000.0)
    attention.note_ambient("   ", now=1010.0)
    assert attention.unanswered_streak(1020.0) == 0


def test_a_deliberate_reset_ends_the_streak():
    attention.note_ambient("noise one", now=1000.0)
    attention.note_ambient("noise two", now=1010.0)
    attention.close_window(src="test")
    assert attention.unanswered_streak(1020.0) == 0
