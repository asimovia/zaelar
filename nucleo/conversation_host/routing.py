"""The `Route` port (INI-078 F2 steps 3-4, R-3): NOTHING decides his words before the model but a verbatim shortcut
(`shortcut.py`), which only hands the manager the declared call the model would make. The port keeps the batch in
course (`said`); the model is the one decider — an open task by its #number (`task_say`).
"""
from __future__ import annotations

_last = dict(said="")     # a record of the batch in course, never a table


def said() -> str:
    """His words in the batch the manager is answering now (one batch at a time per account)."""
    return _last["said"]


class HostRoute:
    """The port before the model: it KEEPS his words of the batch and takes none (S4 — one decider: the model)."""

    async def take(self, account: str, text: str) -> str | None:
        _last["said"] = text
        return None

    async def shortcut(self, account: str, text: str):
        """Its first stage that can act (`shortcut.call`): his whole utterance as the declared act it is verbatim, when
        the manifest and the screen allow it now — the manager runs it through its gateway; None, the model's."""
        import asyncio
        from nucleo.conversation_host import shortcut
        return await asyncio.to_thread(shortcut.call, text)
