"""The `Record` port: the conversation's pair in the engine's record (V2-941, v3.1 §1.8) — the same `kind='conv'`
rows the old turn wrote (`nucleo/turn/pipeline_close.py`), so «what did I tell you yesterday», the day's ledger and
recall see a switched session's conversation like any other. The memory queue writes it; a repeat after a crash
carries the same `conv` ref. And his words of that batch go to the memory agent to be filed (C14b), as the old turn's
gate filed them — unless the line asked not to be (the text channel's `ingest: false`, marked by its door before it
enters, `unfile`): then nothing of the pair that carries it reaches the memory.
"""
from __future__ import annotations

import threading

_lock = threading.Lock()
_unfiled: list[str] = []                     # the lines that asked to leave no memory, newest last
#: how many of those it keeps: a line answered with silence leaves no pair to spend its mark
UNFILED_KEEP = 64
_flat = lambda t: " ".join(str(t or "").split())


def unfile(text: str) -> None:
    """This line, about to enter, asks to leave no memory."""
    if _flat(text):
        with _lock:
            _unfiled[:] = (_unfiled + [_flat(text)])[-UNFILED_KEEP:]


def _spent(said: str) -> bool:
    """Does what he said carry a line that asked to leave no memory? Its mark is spent."""
    with _lock:
        hit = [t for t in _unfiled if t in _flat(said)]
        _unfiled[:] = [t for t in _unfiled if t not in hit]
    return bool(hit)


class MemoryRecord:
    def pair(self, account: str, said: str, answered: str, *, ref: str, channel: str = "voice") -> None:
        from memory import api as memory
        _presented(ref, answered)               # the introduction is settled by what was SAID, memory or not (T4)
        if _spent(said):                        # a line that asked to leave no memory: neither its pair nor its words
            return
        # the literal dialogue (prompt composer F4): the turn whole, one row, `dialogue_days` (genome), with a vector
        # in its own lane; his words and ours kept apart (`u`, `a`) — only his are evidence for a figure
        memory.write(f"{said}\n{answered}", kind="conv", level="short", importance=0.2, ttl_days=_dialogue_days(),
                     meta={"source": "conv", "u": said, "a": answered, "conv": ref}, by="door")
        _ingest(said, channel, ref)


    def discard(self, ref: str) -> None:
        __import__("nucleo.self.presentation", fromlist=["x"]).discard(ref)    # frees the opener it carried at once


def _presented(ref: str, answered: str) -> None:
    """What sounded of run `ref` settles the presentation points that run declared (INI-080): only when it sounded whole."""
    from nucleo.self import presentation
    presentation.settle(ref, answered)


def _dialogue_days() -> float:
    """How long the literal dialogue lives (genesis `conversation.thresholds.dialogue_days`, inside its bounds)."""
    from nucleo.conversation_host import config
    return float(config.build()[0].dialogue_days)


def _ingest(said: str, channel: str, ref: str = "") -> None:
    """His words of an answered batch to the memory's one writer (`memory_agent.ingest_utterance`), in the background
    on its own loop — what he tells the agent is remembered, as on the old path. A batch closed silent (another voice,
    a word not for us) is never answered, so never filed."""
    if not str(said or "").strip():
        return
    import asyncio

    from nucleo import memory_agent
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:                     # handed over off a loop (a sweep in a thread): the next pair files it
        __import__("logging").getLogger("zaelar.conversation_host").debug("record: his words not filed off a loop")
        return None
    _PENDING.add(task := loop.create_task(memory_agent.ingest_utterance(       # it routes itself to its home loop
        said, role="operator", channel="typed" if channel == "typed" else "voice", turn=ref)))
    task.add_done_callback(_PENDING.discard)


_PENDING: set = set()                         # the filings in flight, kept alive until they end
