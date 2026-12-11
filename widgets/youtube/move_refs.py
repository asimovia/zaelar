"""How the queue's `move` reads WHERE a video goes, and what it says when a half is missing.

The video itself and a «before»/«after» anchor are ids (V2-965): the place he said is turned into the id by
`refs.resolve` against the card's `ref_index`, never here. What is read here is the DESTINATION only:
  · a SLOT is a number, an ordinal («first», «primero», «3rd») or an end of the queue («al principio», «top»,
    «al final», «last»), under `to` — closed classes (`widgets/refs` owns the ordinal table; no verb table);
  · a refusal names the half that is MISSING — the video or the slot — through a bundle key, so the operator
    hears it in his language, and a move that would change nothing is refused too: «Done.» over an unchanged queue
    is the worse outcome.
"""
from __future__ import annotations

from . import helpers as _h

#: Words around a slot that say nothing about it: «a la 1», «al puesto 3», «to the top», «position 2».
_SLOT_FILLER = frozenset("a al la el lo the to at in into de del todos todo all of position posicion puesto slot "
                         "spot lugar sitio number numero no n cola queue list lista".split())
_HEAD = frozenset("principio inicio comienzo cabeza arriba top front head start beginning".split())
_TAIL = frozenset("final fin fondo abajo ultimo ultima end bottom back tail".split())

#: What each refusal says, in Spanish (the house convention for `message`) and as the bundle key that speaks it in
#: the session's language (`say`, read by `refusal_line.speakable`).
_REFUSALS = {
    "missing_item": "¿Cuál de los vídeos muevo? Dime su número o parte del título.",
    "missing_position": "¿A qué posición de la cola lo muevo?",
    "bad_position": "No entiendo a qué posición moverlo: dime un número o «el primero» / «el último».",
    "already_there": "Ese vídeo ya está en esa posición.",
}


def refusal(code: str, **extra) -> dict:
    """The refusal for `code`, with its spoken line in both shapes."""
    out = {"ok": False, "error": code, "say": f"widgets.youtube.move_{code}", "message": _REFUSALS[code]}
    out.update(extra)
    return out


def slot(value, n: int) -> "int | None":
    """0-based destination for a spoken or numeric slot, or None when `value` names none.

    A digit is clamped into the queue (the manifest's `1-N`; «ponlo el 20» over four rows is the end); an ordinal
    or an end word resolves through the one table every reader shares."""
    if n <= 0:
        return None
    from widgets import refs as _refs
    toks = [t for t in _refs.from_the_end(_h._norm(value).replace("#", " ")).split() if t not in _SLOT_FILLER]
    if len(toks) != 1:
        return None
    t = toks[0]
    if t.isdigit():
        return max(0, min(n - 1, int(t) - 1))
    if t in _HEAD:
        return 0
    if t in _TAIL:
        return n - 1
    return _refs.position_index(t, n)


def destination(p: dict, n: int) -> "tuple[int | None, bool]":
    """`(slot, given)` from the payload's `to`. `given` tells a refusal whether the slot was MISSING or unreadable."""
    raw = p.get("to")
    if not str(raw if raw is not None else "").strip():
        return None, False
    return slot(raw, n), True
