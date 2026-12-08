"""The agent's first-run PRESENTATION — owed points, told in the turn's model's own words (V2-929, INI-080).

What it tells is CONTENT declared once in the genome (`nucleo/genesis.json › persona.presentation.points`: an id and
what to convey); the words are the model's, in his language, woven into its answer to what he said. The only fixed text
is the opener (`i18n/genesis/<lang>/voice.json › introduction.opener`, `{name}` = its current name), said at the start
of the first reply that presents. A point is told when a reply that SOUNDED WHOLE named its id in `reply.told` — by
identity, never by reading words; a cut reply tells nothing, so what he interrupted stays owed. A point with `unless`
is told already when that field of his state is known. The told ids and the flags live on the agent side
(`config/settings.AGENT_KEYS`), so a reset that starts the relationship over presents it again.
"""
from __future__ import annotations

import threading

from loguru import logger

#: the opener was said: the first reply that presented sounded
FLAG = "intro_presentation_said"
#: that he was told, once, that the agent's name and voice are his to change (A7) — set with the rest when all is told
OFFER_FLAG = "intro_offer_told"
#: the relationship's introduction is over: nothing of it is owed any more
DONE_FLAG = "intro_done"
#: the ids of the points told so far
TOLD = "intro_told"

_lock = threading.Lock()
_declared: dict = {}                 # the last reply's `told` and its text, until what sounded settles it
_flat = lambda t: " ".join(str(t or "").split())


def points() -> list[dict]:
    """The declared points, in order (the genome's; nothing when it declares none)."""
    from genome import persona
    sec = persona.presentation() or {}
    return [p for p in sec.get("points") or () if isinstance(p, dict) and str(p.get("id") or "").strip()]


def ids() -> list[str]:
    return [str(p["id"]) for p in points()]


def _known(field: str) -> bool:
    try:
        from memory import api as memory
        return bool(str((memory.state() or {}).get(field) or "").strip())
    except Exception as e:  # noqa: BLE001 — his state unreadable: the point stays owed
        logger.debug(f"presentation: state unreadable ({e!r})")
        return False


def owed() -> list[dict]:
    """The points still owed on this install, in order: none before his language is chosen (before the language
    ceremony nobody has spoken yet), none once the introduction is over."""
    try:
        from config import settings
        if settings.get(DONE_FLAG) or not str(settings.get("stt_language") or "").strip():
            return []
        told = set(settings.get(TOLD) or ())
    except Exception as e:  # noqa: BLE001 — unreadable: never present on a guess
        logger.debug(f"presentation: settings unreadable ({e!r})")
        return []
    return _left(told)


def _left(told) -> list[dict]:
    """The points not yet told: a point with `unless` is told already when that field of his state is known."""
    return [p for p in points() if p["id"] not in set(told) and not (p.get("unless") and _known(str(p["unless"])))]


def opener(name: str) -> str:
    """The fixed opener in the active language with `name` in it, while nothing was presented yet ('' after)."""
    try:
        from config import settings
        if settings.get(FLAG):
            return ""
    except Exception as e:  # noqa: BLE001 — unreadable: no opener on a guess
        logger.debug(f"presentation: settings unreadable ({e!r})")
        return ""
    from i18n import langs as _lg
    tpl = str(_lg.words("introduction.opener", default="") or "")
    return tpl.replace("{name}", name) if tpl else ""


def block(frame: dict, name: str) -> str:
    """The PRESENT block while points are owed: the frame, the opener while nothing was presented, each owed point by
    id and content — never text to read out; '' once all is told."""
    left = owed()
    if not left:
        return ""
    first = opener(name)
    lines = [frame["owed"]] + ([f"{frame['opener']}: «{first}»"] if first else [])
    return "\n".join(lines + [f"- {p['id']}: {p['tell']}" for p in left])


def declare(told, text: str) -> None:
    """A reply's own declaration of the points it told (its `told`), held until what sounded settles it."""
    keep = [i for i in (told or ()) if isinstance(i, str) and i in ids()]
    with _lock:
        _declared.clear()
        if keep and _flat(text):
            _declared.update(told=keep, text=_flat(text))


def settle(answered: str) -> list[str]:
    """What sounded: the declared points are told when their reply sounded WHOLE; a cut one tells nothing."""
    with _lock:
        got = dict(_declared)
        _declared.clear()
    if not got or got["text"] not in _flat(answered):
        return []
    try:
        from config import settings
        told = list(dict.fromkeys(list(settings.get(TOLD) or ()) + got["told"]))
        update = {TOLD: told, FLAG: True}
        if not _left(told):
            update.update({DONE_FLAG: True, OFFER_FLAG: True})
        settings.update(update)
        logger.info(f"presentation: told {got['told']}")
        return got["told"]
    except Exception as e:  # noqa: BLE001
        logger.warning(f"presentation: could not persist what was told: {e!r}")
        return []
