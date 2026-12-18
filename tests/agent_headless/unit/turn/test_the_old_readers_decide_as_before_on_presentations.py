"""The readers of «which question he heard last» decide exactly as before on the register of presentations (V2-979
step 2: same decisions, a new source — this step changes who authorizes nothing).

`asked_last` now keeps every delivered line as a presentation (conversation, endpoint, whole, start and end) and binds
his entries to one. Its old readers — `last` (both modes), `told_at`, `told_since_he_began`, and through them `again`,
the answer door, the reminder — must not notice. The oracle below is the reader as it was on `main` before the
change, line for line; both are fed the same seeded sequences of lines of ours (questions, other lines, cut lines,
several endpoints, a line overlapping his onset) and of his entries, on one fake clock, and every reader is compared
after every step.

Disarm: sort `last` by a line's end instead of its start → red; make `told_at` read only whole lines → red.
"""
from __future__ import annotations

import random

import pytest

from nucleo.circuit import asked_last


class _Clock:
    def __init__(self) -> None:
        self.t = 5000.0

    def time(self) -> float:
        return self.t

    def monotonic(self) -> float:
        return self.t - 4321.0


class _Before:
    """The reader on `main` before step 2 (`nucleo/circuit/asked_last.py` at ddd41adbd), line for line."""

    def __init__(self, clock: _Clock) -> None:
        self.c, self.told, self.began_at = clock, [], 0.0

    def ours(self, start, end, whole, ask_id=""):
        self.told.append((float(start), str(ask_id or ""), self.c.time() - max(0.0, self.c.monotonic() - float(end))))
        del self.told[:-64]

    def told_at(self, ask_id):
        return max((t[2] for t in self.told if ask_id and t[1] == ask_id), default=0.0)

    def began(self, at):
        self.began_at = float(at or 0)

    def last(self, ask_id, *, any_line=True):
        told = sorted((t for t in self.told if any_line or t[1]), key=lambda t: t[0])
        return bool(ask_id) and bool(told) and told[-1][1] == ask_id and self.began_at >= told[-1][2]

    def told_since_he_began(self, ask_id):
        return bool(ask_id) and any(t[1] == ask_id and t[2] >= self.began_at for t in self.told)


ASKS = ("", "", "q1", "q2", "q3")
ENDPOINTS = ("holder", "phone", "")


def _check(old: _Before) -> None:
    for a in ASKS + ("never",):
        assert asked_last.last(a) == old.last(a), a
        assert asked_last.last(a, any_line=False) == old.last(a, any_line=False), a
        assert asked_last.told_at(a) == old.told_at(a), a
        assert asked_last.told_since_he_began(a) == old.told_since_he_began(a), a


@pytest.mark.parametrize("seed", range(40))
def test_every_reader_decides_as_before_on_seeded_sequences(monkeypatch, seed):
    rng, c = random.Random(seed), _Clock()
    monkeypatch.setattr(asked_last, "time", c)
    monkeypatch.setattr(asked_last, "_conv", lambda: "acct")
    asked_last.reset()
    old = _Before(c)
    for step in range(rng.randint(5, 90)):              # past `_KEEP` sometimes: the window drops the same lines
        move = rng.random()
        if move < 0.55:                                  # a line of ours, sometimes overlapping the last one
            start = c.monotonic() - (rng.random() * 3 if rng.random() < 0.2 else 0)
            c.t += rng.choice((0.0, 0.5, 2.0, 7.0))
            args = (start, c.monotonic(), rng.random() < 0.8, rng.choice(ASKS))
            asked_last.ours(*args, endpoint=rng.choice(ENDPOINTS))
            old.ours(*args)
        else:                                            # an entry of his, begun now, a while ago, or in the future
            at = c.t + rng.choice((0.0, -1.0, -5.0, 0.5))
            asked_last.began(at, iv=f"iv{step}", endpoint=rng.choice(ENDPOINTS))
            old.began(at)
        c.t += rng.choice((0.0, 0.1, 1.0))
        _check(old)
    asked_last.reset()


def test_the_cases_the_old_tests_name_decide_as_before(monkeypatch):
    """The sequences the existing tests of the answer door replay: delivered then answered; displaced by another
    line; a restart; begun before it ended; displaced only by a question in the longer-yes mode."""
    c = _Clock()
    monkeypatch.setattr(asked_last, "time", c)
    monkeypatch.setattr(asked_last, "_conv", lambda: "acct")
    for seq in (
        [("ours", "a"), ("began", 1)],
        [("ours", "a"), ("ours", ""), ("began", 1)],
        [("ours", "a"), ("reset",), ("began", 1)],
        [("began", -1), ("ours", "a")],
        [("ours", "a"), ("ours", ""), ("began", 1), ("ours", "b"), ("began", 1)],
        [("ours", "earlier"), ("ours", "m"), ("began", 1)],
    ):
        asked_last.reset()
        old = _Before(c)
        for op in seq:
            if op[0] == "ours":
                start = c.monotonic()
                c.t += 1
                asked_last.ours(start, c.monotonic(), True, op[1], endpoint="holder")
                old.ours(start, c.monotonic(), True, op[1])
            elif op[0] == "began":
                asked_last.began(c.t + op[1], iv="iv", endpoint="holder")
                old.began(c.t + op[1])
            else:
                asked_last.reset()
                old = _Before(c)
            for a in ("a", "b", "m", "earlier"):
                assert asked_last.last(a) == old.last(a) and asked_last.last(a, any_line=False) == old.last(
                    a, any_line=False) and asked_last.told_since_he_began(a) == old.told_since_he_began(a), (seq, a)
    asked_last.reset()
