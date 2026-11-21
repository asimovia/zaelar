"""The line said while a voice answer works (2026-11-21): ONE function, `cover_line(operator_text, hint) -> str`.

In: what he said, and optionally `hint`, the name of the tool the model called first. Out: the line to say ("" when the
pack has none). Inside, Jev (`nucleo/jev`) chooses from the language pack's CATALOG of covers the line that best fits
what he asked — never one said lately (`langs.recent_lines`); a `hint` narrows the choice to the classes that fit that
tool (`declared.json` → `cover`). Jev off, failed, unsure, still on its way, or answering a class that does not fit:
the pack's picker for the tool's class (`langs.pick_filler` / `pick_cover`), which already avoids what was said lately.

The manager asks twice and never waits on Jev: once as its run starts (in a thread: the question to Jev goes out then,
in parallel with the model — that call waits for Jev and its line is not counted as said), and again when it is about
to SAY the line — at the tool seam with the hint, or when the model's first token is late. The second call finds the
question already asked: Jev's choice if it landed, the picker if not, and the line it returns counts as said.
"""
from __future__ import annotations

import threading

from nucleo.conversation_host.declared import declared

#: a class of the catalog → the pack field its lines are in (`langs.COVER_FIELDS` names the covers)
FIELDS = {"short": "fillers", "act": "fillers_action", "look": "covers_look", "search": "covers_search",
          "recall": "covers_recall", "long": "covers_long", "wait": "covers_wait"}
#: Jev's deadline for the choice: past it the picker answers (Jev's p50 is ~800 ms, measured 2026-09-20)
JEV_S = 2.0
#: Jev's choice is taken when it is this sure of its CLASS — the summed probability of the lines of the class it chose.
#: Measured live 2026-11-21 over the 72-line catalog: Jev spreads its probability among near-identical lines of one
#: class (the line it chose held 0.16–0.44), so the line's own confidence says how alike the lines are, not whether
#: it read the situation; the class's sum does.
MIN_CONFIDENCE = 0.5
#: how many questions are remembered (one per run; a few runs back is plenty)
KEEP = 8

_asked: dict[str, dict] = {}
_lock = threading.Lock()


def _spec() -> dict:
    return declared()["cover"]


def tool_class(tool: str) -> str:
    """The class of the tool the model called first: declared by name, else a read is a look and anything else an act."""
    for cls, tools in (_spec().get("tools") or {}).items():
        if tool in tools:
            return cls
    from nucleo.conversation_host import tools_read
    return "look" if tool in tools_read.SPECS else "act"


def _code(text: str) -> str | None:
    from i18n import spoken_lang
    return (spoken_lang.language_of(text) if text else "") or None


def catalog(code: str | None) -> list[tuple[str, str]]:
    """Every line of the pack's catalog as (line, class), the lines said lately left out."""
    from i18n import langs
    spec, recent = langs.spec(code), langs.recent_lines()
    return [(line, cls) for cls, field in FIELDS.items() for line in (getattr(spec, field, ()) or ())
            if line and line not in recent]


def _choose(text: str, code: str | None) -> tuple[str, str] | None:
    """Jev's choice among the catalog for his words, as (line, class); None when Jev did not answer, or not surely."""
    from nucleo import jev
    lines = catalog(code)
    if not lines or not jev.enabled():
        return None
    about = _spec().get("about") or {}
    options = {f"c{n}": f"«{line}» — {about.get(cls, cls)}" for n, (line, cls) in enumerate(lines, 1)}
    got = jev.choose_sync("cover", text, instructions=_spec().get("question") or "", criteria=options,
                          timeout_s=JEV_S, question_id="cover")
    if not got or got.get("choice") not in options:
        return None
    line, cls = lines[int(got["choice"][1:]) - 1]
    sure = sum(float(p or 0.0) for c, p in (got.get("probs") or {}).items()
               if c in options and lines[int(c[1:]) - 1][1] == cls)
    return (line, cls) if sure >= MIN_CONFIDENCE else None


def _jev(text: str, code: str | None) -> tuple[tuple[str, str] | None, bool]:
    """(Jev's choice for these words, whether this call is the one that asked). The call that finds no question asks
    it and waits for it; a call that finds it asked never waits: its answer if it landed, None if not."""
    with _lock:
        entry = _asked.get(text)
        mine = entry is None
        if mine:
            entry = _asked[text] = {"done": threading.Event(), "pick": None}
            for old in list(_asked)[:-KEEP]:
                _asked.pop(old, None)
    if not mine:
        return (entry["pick"] if entry["done"].is_set() else None), False
    try:
        entry["pick"] = _choose(text, code)
    except Exception:  # noqa: BLE001 — Jev is advisory: a failure is the picker's turn, never the run's
        entry["pick"] = None
    finally:
        entry["done"].set()
    return entry["pick"], True


def _pick(cls: str, code: str | None) -> str:
    from i18n import langs
    if cls in ("short", "act"):
        return langs.pick_filler(code=code, kind="action" if cls == "act" else "neutral")
    return langs.pick_cover(cls, code=code) or langs.pick_filler(code=code)


def cover_line(operator_text: str, hint: str = "") -> str:
    """The line to say while his answer is worked on: Jev's choice from the catalog, else the picker by the tool's
    class (a short acknowledgement with no tool named)."""
    from i18n import langs
    text = " ".join(str(operator_text or "").split())
    code = _code(text)
    cls = tool_class(hint) if hint else ""
    fits = set((_spec().get("fits") or {}).get(cls) or ()) if cls else None
    got, asked = _jev(text, code) if text else (None, False)
    if got is not None and (fits is None or got[1] in fits):
        if not asked:
            langs.note_line(got[0])                 # said now: the pickers and the next choice avoid it
        return got[0]
    return _pick(cls or "short", code)
