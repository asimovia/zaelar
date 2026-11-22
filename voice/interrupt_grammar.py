"""The close-all grammar: does his close order QUANTIFY the whole canvas (`close_scope`), deterministic, never through
the model (V2-778 F1). Read by the conversation manager's close act; `_norm` is shared with `voice/attention.py`.
"""
from __future__ import annotations

import re
import unicodedata


def _norm(text: str) -> str:
    """Lowercase without accents (robust es/en STT comparison)."""
    n = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in n if not unicodedata.combining(c)).lower()


# ── HARD interruption (T136): STOP always handled, BYPASSES the gate, DETERMINISTIC (does not depend on the LLM) ────
# ENCLITIC PRONOUN (fix 2026-08-12, REAL live failure): in Spanish, the imperative is ATTACHED to the pronoun —
# «close-it all», «stop-it all», «remove-them» — and `\bcierra\b` does NOT match «cierralo» (after 'cierra' come
# more word characters, so there is no boundary). Measured result (13:01:51): the operator said «Close it all
# and stop it all», the detector returned None, the command ENDED UP IN THE MODEL — which stalled on that turn — and nothing was closed.
# Exactly what this deterministic path exists to prevent: closing and stopping cannot depend on the LLM.
# This is not a phrase table: it is the MORPHOLOGY of the Spanish imperative (up to two pronouns: «devuélveMeLO»), so it
# covers any verb in the list and any that are added.
_ENCLITIC = r"(?:(?:me|te|se|nos|os|lo|la|le|los|las|les){1,2})?"


# Close EVERYTHING: closing verb + "everything/widgets" word. Short, language-agnostic (es/en).
_CLOSE_VERB_RE = re.compile(
    r"\b(?:cierra|cierre|cierr|quita|elimina|esconde|oculta|limpia|despeja)" + _ENCLITIC + r"\b"
    r"|\b(?:close|hide|clear)\b")


# The CARDS themselves — these nouns name the canvas, so a close verb next to one is a close-ALL on its own.
_ALL_RE = re.compile(
    r"\b(widgets|tarjetas|apps|ventanas|pantalla|escritorio|everything)\b")


# V2-664 — A BARE QUANTIFIER IS NOT THE CANVAS UNTIL IT SAYS SO. «todo/todos/todas/all» used to count
# anywhere in the turn, so a close verb in one clause and a quantifier fifteen words later in ANOTHER wiped
# the desktop. Measured live 2026-09-11 (session eedf7f9b): «Vale, quita, por favor, los datos de comidas de
# la agenda… todas esas entradas de la…» — an order to delete ROWS INSIDE the agenda — matched «quita» +
# «todas» and closed every card he had open, twice (the glued fragments re-fired it).
# What decides is structural and needs no lexicon of intentions: look at what the quantifier GOVERNS. It is
# the canvas when it governs nothing («cierra todo», «ciérralo todo ya») or governs a card noun («todos los
# widgets»); it is a thing inside a widget when it governs any other noun («todas esas entradas»).
_QUANT_RE = re.compile(
    r"\b(?:todo|toda|todos|todas|all|everything)\b"
    r"(?:\s+(?:los|las|el|la|mis|tus|sus|esos|esas|estos|estas|the|my|your)\b)?"
    r"(?:\s+(\w+))?")


# Nouns that ARE the cards (what a quantifier may govern and still mean the whole canvas) …
_CARD_WORD_RE = re.compile(
    r"^(?:widgets?|tarjetas?|apps?|ventanas?|cards?|pantallas?|escritorios?|canvas|mural|esto|eso|abierto|abiertos)$")


# … and the particles that are not a noun at all, so the quantifier governs NOTHING through them.
_PARTICLE_RE = re.compile(
    r"^(?:ya|ahora|porfa|por|favor|please|now|de|una|vez|y|pero|vale|ok|anda|venga|gracias)$")


def _quantifies_the_canvas(n: str) -> bool:
    """True when some bare quantifier in `n` means THE CARDS — see `_QUANT_RE` above."""
    for m in _QUANT_RE.finditer(n):
        w = m.group(1) or ""
        if not w or _PARTICLE_RE.match(w) or _CARD_WORD_RE.match(w):
            return True
    return False


# V2-678 — the close-ALL door is the most destructive thing the operator can trigger by accident: it
# bypasses the attention gate, executes immediately, and there is no undo. It was also the ONLY close door
# with no grammar behind it — `close_guards` has vetoed negations and narrated closes since V2-631, and this
# one asked two bare questions of the WHOLE turn: «is there a close verb anywhere?» and «is there a canvas
# quantifier anywhere?».
#
# Measured live 2026-09-12 (session 352268b5), twice in six seconds:
#   10:59:45  «Close also the agenda. And reposition all the widgets.» → every card gone. The close verb
#             was in the FIRST clause and the quantifier in the SECOND, where the verb is «reposition».
#   10:59:51  «I said reposition widgets. Do not close the widgets.» → every card gone AGAIN, on the
#             sentence that says not to.
#
# V2-664 taught the quantifier WHAT it governs; this teaches it which VERB governs it. Both directions of
# failure are not equal — a false veto hands the turn to the model, which can still close everything; a
# false positive destroys the desktop — so it errs toward NOT firing.
_AND_SPLIT_RE = re.compile(r"[.;!?\n]|\sy\s|\sand\s|\spero\s|\sbut\s", re.I)

#: «pantalla completa» / fullscreen is a SCREEN-STATE subject, never a close-all (V2-600)
_FULLSCREEN_RE = re.compile(r"\bpantalla\s+completa(?:mente)?\b|\bfull\s*screen\b|\bfullscreen\b", re.I)


def _closes_the_whole_canvas(n: str, quantified: bool = False) -> bool:
    """True when SOME CLAUSE orders the whole canvas closed — verb and quantifier (`quantified`: not a card noun alone)."""
    if _FULLSCREEN_RE.search(n):
        return False                       # a screen-state subject is never a close-all (V2-600)
    for clause in _AND_SPLIT_RE.split(n):
        c = (clause or "").strip()
        if not c or not _CLOSE_VERB_RE.search(c):
            continue
        if not (_ALL_RE.search(c) or _quantifies_the_canvas(c)) or (quantified and not _quantifies_the_canvas(c)):
            continue
        try:
            from nucleo.acts.close_words import is_negated_or_narrated
            if is_negated_or_narrated(c):
                continue                   # «do not close the widgets», or narrating one already done
        except Exception:  # noqa: BLE001
            pass                           # unreadable guard: the clause already carries verb + quantifier
        return True
    return False


def close_scope(text: str) -> str:   # «all» when the close QUANTIFIES the canvas, "" when it names/restricts (T-02)
    return "all" if _closes_the_whole_canvas(_norm(text), quantified=True) else ""


