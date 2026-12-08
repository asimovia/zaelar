"""The agent's first-run PRESENTATION — owed points, told in the turn's model's own words (V2-929, INI-080).

What it tells is CONTENT declared once in the genome (`nucleo/genesis.json › persona.presentation.points`: an id and
what to convey); the words are the model's, in his language. Two things are mechanism, not instruction:
- the OPENER (`i18n/genesis/<lang>/voice.json › introduction.opener`, `{name}` = its current name) is the fixed text the
  engine itself puts in front of the first reply that presents (`present`), so it always goes first and the model, told
  it is already said, never greets;
- a point COUNTS only when the reply carries it: the model names, for each point it tells, its id and `said` — the exact
  passage of its reply that carries it. The passage must have SOUNDED (inside what was heard): a passage the reply
  does not hold, or one that was cut, counts nothing, and what he interrupted stays owed. The model is offered only the
  next `max_points_per_reply` points in the genome's order, and only offered points count.
A point with `unless` is told already when that field of his state is known. An install that said the old fixed
presentation (its flag set and no told ids) owes nothing: that text carried all five points. The told ids and the flags
live on the agent side (`config/settings.AGENT_KEYS`), so a reset that starts the relationship over presents it again.
"""
from __future__ import annotations

import threading
import time

from loguru import logger

#: the opener was said: the first reply that presented sounded
FLAG = "intro_presentation_said"
#: the relationship's introduction is over: nothing of it is owed any more
DONE_FLAG = "intro_done"
#: the ids of the points told so far
TOLD = "intro_told"
#: the field of his state that holds his name
USER_FIELD = "operator_name"

_lock = threading.Lock()
#: how many unsettled declarations are kept
KEEP = 32
#: how long an unsettled opener keeps the next reply from saying it again (a reply composed before the first sounds)
INFLIGHT_S = 60.0
_declared: dict = {}                 # run id → the points its reply told and its text, until what sounded settles it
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
        told = settings.get(TOLD)
        if told is None and settings.get(FLAG):
            return []                     # a legacy install: the old text carried all five points, said for good
        told = set(told or ())
    except Exception as e:  # noqa: BLE001 — unreadable: never present on a guess
        logger.debug(f"presentation: settings unreadable ({e!r})")
        return []
    return _left(told)


def _left(told) -> list[dict]:
    """The points not yet told: a point with `unless` is told already when that field of his state is known."""
    return [p for p in points() if p["id"] not in set(told) and not (p.get("unless") and _known(str(p["unless"])))]


def _user() -> str:
    """His name when his state holds it ('' otherwise): the same field the `unless` of a point reads."""
    try:
        from memory import api as memory
        return str((memory.state() or {}).get(USER_FIELD) or "").strip()
    except Exception as e:  # noqa: BLE001 — his state unreadable: no name on a guess
        logger.debug(f"presentation: state unreadable ({e!r})")
        return ""


def opener(name: str, code: str | None = None) -> str:
    """The fixed opener with `name` in it, while nothing was presented yet ('' after): in `code` (the reply's language)
    when given, else the active language."""
    try:
        from config import settings
        if settings.get(FLAG):
            return ""
    except Exception as e:  # noqa: BLE001 — unreadable: no opener on a guess
        logger.debug(f"presentation: settings unreadable ({e!r})")
        return ""
    from i18n import langs as _lg
    user = _user()
    # his name known: the opener greets him by it (`opener_named`), so the model has no greeting left to add
    named = _lg.words("introduction.opener_named", code, default="") if user else ""
    tpl = str(named or _lg.words("introduction.opener", code, default="") or "")
    return tpl.replace("{name}", name).replace("{user}", user) if tpl else ""


def openers(name: str) -> list[str]:
    """The opener in every language of the install while one is owed ([] once presented): the values the model may write
    in `reply.opener`, the first words of its own message — `text` goes on from them, so the greeting is never doubled."""
    try:
        from i18n import langs as _lg
        codes = [str(getattr(s, "code", "") or "") for s in _lg.supported()]
    except Exception as e:  # noqa: BLE001 — the languages unreadable: the engine's own opener stands in
        logger.debug(f"presentation: languages unreadable ({e!r})")
        codes = []
    return list(dict.fromkeys(o for o in (opener(name, c or None) for c in codes or [""]) if o))


def cap() -> int:
    """How many points one reply may tell (the genome's `max_points_per_reply`; every point when it declares none)."""
    from genome import persona
    n = (persona.presentation() or {}).get("max_points_per_reply")
    return n if isinstance(n, int) and n > 0 else len(points())


def window() -> list[dict]:
    """The points offered to this turn: the next `cap()` still owed, in the genome's order."""
    return owed()[:cap()]


def block(frame: dict, name: str) -> str:
    """The PRESENT block while points are owed: the frame, the opener the engine puts first while nothing was presented
    (so the model never greets), and the offered points by id and content — never text to read out; '' once all is
    told."""
    left = window()
    if not left:
        return ""
    first = opener(name)
    lines = [frame["owed"], f"{frame['bound']}: {len(left)}"] + ([f"{frame['opener']}: «{first}»"] if first else [])
    return "\n".join(lines + [f"- {p['id']}: {p['tell']}" for p in left])


def _place(body: str, said: str, start: int, taken: list) -> tuple | None:
    """Where `said` sits in `body` after `start` without touching a span already taken (None when nowhere)."""
    i = body.find(said, start)
    while i != -1:
        j = i + len(said)
        if all(j <= a or i >= b for a, b in taken):
            return i, j
        i = body.find(said, i + 1)
    return None


def _opener_in_flight(run_id: str) -> bool:
    """Another run composed the opener and has not sounded yet (within `INFLIGHT_S`)."""
    now = time.monotonic()
    return any(r != run_id and d["opener"] and now - d["at"] < INFLIGHT_S for r, d in _declared.items())


def present(run_id: str, args: dict, name: str) -> dict:
    """The model's `reply` with the presentation done by the engine: the opener goes in front of its text (while owed),
    and what it declared in `told` — `[{id, said}]` — is kept under the run's id until what sounded settles it. Only a
    point offered this turn is kept (the offer is at most `cap()` points); its passage counts only if it sounded."""
    with _lock:
        _declared.pop(run_id, None)                  # a declaration of this run left by an earlier compose is stale
    written = _flat(args.get("opener"))
    args = {k: v for k, v in args.items() if k != "opener"}      # the opener is composed into `text`, never carried on
    text = str(args.get("text") or "")
    if not (text.strip() and run_id and window()):
        return args
    own = next((o for o in openers(name) if _flat(o) == written), "") if written else ""
    with _lock:                                      # the opener the model wrote starts its own message; else the engine's
        first = own or ("" if _opener_in_flight(run_id) else opener(name, str(args.get("lang") or "") or None))
    full = f"{first} {text}".strip() if first else text
    body, start = _flat(full), len(_flat(first))
    offered, kept, taken = {p["id"] for p in window()}, {}, []
    for t in args.get("told") or ():
        said, pid = _flat(t.get("said")) if isinstance(t, dict) else "", t.get("id") if isinstance(t, dict) else None
        if pid not in offered or not said or pid in kept:
            continue
        span = _place(body, said, start, taken)        # disjoint from the others and outside the opener
        if span:
            kept[pid] = said
            taken.append(span)
    with _lock:
        _declared[run_id] = {"told": kept, "opener": _flat(first), "at": time.monotonic()}
        while len(_declared) > KEEP:                 # a run that never sounded (cut, dropped) leaves nothing behind
            _declared.pop(next(iter(_declared)))
    return {**args, "text": full}


def discard(run_id: str) -> None:
    """A reply that can no longer sound (parked then dropped, held and discarded) gives its declaration back: the opener
    it carried is owed again at once, not after the in-flight window."""
    with _lock:
        _declared.pop(run_id, None)


def settle(ref: str, answered: str) -> list[str]:
    """What sounded of run `ref`: the opener and each declared passage that is inside what was HEARD count; a passage
    that was cut, or never in the reply, counts nothing. A no-op when that run declared nothing or nothing is owed."""
    with _lock:
        got = _declared.pop(ref, None)
    if not got or not owed():
        return []
    heard = _flat(answered)
    told = [pid for pid, said in got["told"].items() if said in heard]
    opened = bool(got["opener"]) and got["opener"] in heard
    if not (told or opened):
        return []
    try:
        from config import settings
        every = list(dict.fromkeys(list(settings.get(TOLD) or ()) + told))
        update = {TOLD: every, FLAG: True}          # TOLD always rides FLAG: a told-nothing install is never «legacy»
        if not _left(every):
            update[DONE_FLAG] = True
        settings.update(update)
        logger.info(f"presentation: opened={opened} told={told}")
        return told
    except Exception as e:  # noqa: BLE001
        logger.warning(f"presentation: could not persist what was told: {e!r}")
        return []
