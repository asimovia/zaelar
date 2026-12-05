"""The agent's first-run PRESENTATION — said once per install, in his language, then never again (V2-929).

Who it is, how it listens, that its name is his to change, that it answers to one operator, and his name asked unless
his name is known: the words are LANGUAGE DATA (`i18n/genesis/<lang>/voice.json › introduction.presentation`,
`{name}` = its current name, then `introduction.ask_name`). It is a line the engine OWES him, never an order to the
turn's model: the first answered batch hands it ONCE to the one ledger of owed lines (`nucleo/pulse/notices.py`), which
says it right after that reply (by voice through the manager's owed port, on the wall in text). Given to the model to
say «beside whatever else», it once became the whole turn and his order was closed undone (INI-083 H9). The flag lives
on the agent side (`config/settings.AGENT_KEYS`), so a reset that starts the relationship over says it again; the
presentation carries the name-and-voice offer, so it settles that flag too.
"""
from __future__ import annotations

from loguru import logger

FLAG = "intro_presentation_said"
#: that he was told, once, that the agent's name and voice are his to change (A7) — the presentation tells it
OFFER_FLAG = "intro_offer_told"
#: the relationship's introduction is over: nothing of it is owed any more
DONE_FLAG = "intro_done"


def said() -> bool:
    try:
        from config import settings
        return bool(settings.get(FLAG))
    except Exception as e:  # noqa: BLE001 — unreadable: never repeat it on a guess
        logger.debug(f"presentation: {FLAG} unreadable ({e!r})")
        return True


def text(name: str, his_name: str = "") -> str:
    """The presentation in the active language with `name` in it, then the pack's question for his name unless it is
    known ('' when no pack carries one)."""
    from i18n import langs as _lg
    tpl = str(_lg.words("introduction.presentation", default="") or "")
    ask = "" if str(his_name or "").strip() else str(_lg.words("introduction.ask_name", default="") or "")
    return " ".join(x for x in (tpl.replace("{name}", name), ask) if x) if tpl else ""


def _his_name() -> str:
    try:
        from memory import api as memory
        return str((memory.state() or {}).get("operator_name") or "").strip()
    except Exception as e:  # noqa: BLE001 — unknown is «not known»: the question is asked
        logger.debug(f"presentation: his name unreadable ({e!r})")
        return ""


def pending(name: str) -> str:
    """The presentation still owed on this install, or '': not said, the introduction not over, and his language
    chosen (before the language ceremony nobody has spoken yet)."""
    try:
        from config import settings
        if said() or settings.get(DONE_FLAG) or not str(settings.get("stt_language") or "").strip():
            return ""
    except Exception as e:  # noqa: BLE001
        logger.debug(f"presentation: settings unreadable ({e!r})")
        return ""
    return text(name, _his_name())


def owe(name: str) -> bool:
    """The first answered batch: the presentation still owed goes ONCE to the ledger of owed lines, which says it right
    after that reply and owns its delivery from then on. True when it was handed now; off a loop it waits for the next
    answered batch."""
    import asyncio
    words = pending(name)
    if not words:
        return False
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:                     # handed over off a loop (a sweep in a thread): the next batch owes it
        logger.debug("presentation: not handed off a loop")
        return False
    try:
        from config import settings
        settings.update({FLAG: True, OFFER_FLAG: True})
    except Exception as e:  # noqa: BLE001 — a flag that cannot persist would repeat it every turn: not handed
        logger.warning(f"presentation: could not persist {FLAG}: {e!r}")
        return False
    import time

    from nucleo.pulse import notices
    _PENDING.add(task := loop.create_task(notices.notify(
        "zaelar", words, key=f"presentation:{int(time.time() * 1000)}", kind="info",
        asks_=False)))                   # his name is answered to the conversation, no ledger question
    task.add_done_callback(_PENDING.discard)
    logger.info("presentation: the first-run presentation is owed to him, right after this reply")
    return True


_PENDING: set = set()                         # the hand-over in flight, kept alive until it ends
