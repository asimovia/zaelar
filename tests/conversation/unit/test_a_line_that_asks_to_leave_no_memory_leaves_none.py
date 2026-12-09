"""A typed line that asks to leave no memory leaves none (node 13.190).

The text channel's `ingest: false` is how a test speaks on a real engine without writing the person's memory. With the
conversation manager the flag was accepted and dropped: the record filed every answered pair — the `conv` row and his
words to the memory agent — and a test on his engine left tastes and notes in his memory (2026-11-24). Now the
channel's door marks the line before it enters (`record.unfile`), and the host's record files nothing of the pair that
carries it; a line that did not ask is filed as ever.
"""
from __future__ import annotations

import asyncio


def test_a_marked_line_files_neither_the_pair_nor_his_words(monkeypatch):
    from memory import api as memory
    from nucleo.conversation_host import record
    wrote, filed = [], []
    monkeypatch.setattr(memory, "write", lambda *a, **k: wrote.append(a))
    monkeypatch.setattr(record, "_ingest", lambda said, channel, ref="": filed.append(said))
    monkeypatch.setattr(record, "_presented", lambda ref, answered: None)
    record.unfile("w_notes  of the garden")
    record.MemoryRecord().pair("a", "w_notes of the garden", "w_ok", ref="run1", channel="typed")
    assert wrote == [] and filed == []
    record.MemoryRecord().pair("a", "w_notes of the garden", "w_ok", ref="run2", channel="typed")
    assert len(wrote) == 1 and filed == ["w_notes of the garden"]       # its mark is spent: the next one is filed


def test_the_text_channels_door_marks_a_line_that_says_ingest_false(monkeypatch):
    from nucleo.cli import turn
    from nucleo.conversation_host import entry, record, switch
    marked = []
    monkeypatch.setattr(switch, "on", lambda: True)
    monkeypatch.setattr(record, "unfile", marked.append)

    async def _wait(text, dev=""):
        return {"ok": True, "reply": "w_ok", "conv": {}}
    monkeypatch.setattr(entry, "typed_and_wait", _wait)
    asyncio.run(turn.run_turn("w_a", ingest=False))
    asyncio.run(turn.run_turn("w_b"))
    assert marked == ["w_a"]
