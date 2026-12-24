#
# brief.py: the widgets' INDEX for the model — one line per widget of the catalogue (its mission and every action it
# offers), read by the conversation's prefix and the worker's widgets family — and the offered-action helpers both
# read a card by (`offered_by_screen`, `_payload_keys`).
#
import re

from . import runtime


# How much of a widget's `whenToUse` the model gets to read (V2-547).
#
# This line is the ONLY thing routing a turn to a widget, and it was cut at 80 characters MID-WORD — all
# eleven widgets truncated, several losing exactly the clause that disambiguates them:
#
#   contactos   …por sus sitios o p‹CUT›rofesionales guardados, o por sus favoritos («mi restaurante favorito…
#   clock       …un reloj. NO para el‹CUT› tiempo meteorológico (eso es 'tiempo/clima' → widget de search)
#   mensajeria  …qué debe responder‹CUT›, su WhatsApp/Telegram/correo…
#   search      …FRONTERA con `result‹CUT›s`: esto es el CARTEL DE PROGRESO mientras se busca…
#
# Measured live 2026-09-01 23:25: «Enséñame mis restaurantes favoritos» — the phrase `contactos` names in its
# own manifest — reached a model that could not see it, so it escalated to a CODE AGENT and answered «Sigo con
# ello; te aviso en cuanto lo tenga». The routing text is written by us FOR routing; cutting it mid-word is
# cutting the one thing this block is for. The same shape as the V2-027 tersening that removed `usage` and
# made a smaller model escalate rather than infer, noted a few lines below.
#
# Still bounded, because a catalog has to stay cheap (V2-526): a generous cap, and the cut lands on a SENTENCE
# boundary when there is one and a word boundary otherwise — never inside a word, where the fragment left
# behind reads like a different meaning («result‹CUT›» for `results`). The number of widgets listed is already
# bounded by the catalogue, so this bounds prose per widget, not the size of the block.
_PURPOSE_CAP = 300


def _purpose(text: str, cap: int = _PURPOSE_CAP) -> str:
    if len(text) <= cap:
        return text
    head = text[:cap]
    for sep in (". ", "; ", ", "):
        j = head.rfind(sep)
        if j >= cap // 2:                       # a boundary near the end, not one that throws most of it away
            return head[:j + 1].rstrip()
    j = head.rfind(" ")
    return (head[:j] if j >= cap // 2 else head).rstrip() + "…"
purpose = _purpose   # the public name another domain reads a card's mission by (V2-860 T3.3)


def _payload_keys(acts: dict) -> str:
    """The declared payload KEYS of each offered action — `criteria: changes·excluded` — for the card his words name or
    that a turn writes on (V2-838, V2-879). A key the model never saw is a field it never fills: the row named the act
    only (`set`) and the model filled it in its own vocabulary — `{"minutes": 10}` on a timer that reads `seconds`.
    Keys, never values or prose: the declared field is the mechanism. An internal op, a row verb and work (named,
    never filled, by the manager: C16) are not listed. Asked per card, so an idle turn pays nothing."""
    from . import actions as wactions
    out = []
    for name, spec in acts.items():
        spec = spec if isinstance(spec, dict) else {}
        pay = spec.get("payload") if isinstance(spec.get("payload"), dict) else {}
        if pay and spec.get("internal") is not True and spec.get("row_verb") is not True \
                and wactions.direct(spec, name, acts):
            out.append(f"{name}: {'·'.join(pay)}")
    return " ; ".join(out)


#: the longest an action's `hint` may be: a few words of what it does, read beside its name (CRIT-K7)
HINT_MAX = 60

#: the longest an action's `takes` may be: the fields it is called with, in the line every turn carries
TAKES_MAX = 60


def _takes(spec: dict) -> str:
    """What the manifest says the action is called with, if it is that and nothing else: names of its own payload, «?» on what may be
    left out, «…» when there are more. A manifest may be written by a model: any other text never reaches the prompt."""
    said, pay = spec.get("takes"), spec.get("payload")
    names = said.removesuffix(", …").split(", ") if isinstance(said, str) and len(said) <= TAKES_MAX and isinstance(pay, dict) else []
    return said if names and all(re.fullmatch(r"[A-Za-z]\w*\??", n, re.ASCII) and n.removesuffix("?") in pay for n in names) else ""


#: the mark of an action that is WORK (its manifest does not declare it `direct`): the manager names it, its fields are
#: never offered, and `start_task` takes it with his words (C16)
WORK = "(task)"

#: `screen=EVERY_SCREEN`: every offered action, whatever screen it is declared `on`
EVERY_SCREEN = "*"


def screens_of(spec) -> tuple[str, ...]:
    """The screens an action is declared `on` (`"on": ["chats", …]`, values of the widget's `state.report.screen`
    enum); () = global, offered from any screen."""
    on = spec.get("on") if isinstance(spec, dict) else None
    return tuple(str(s) for s in on) if isinstance(on, list) else ()


def _offered_action_names(acts: dict, *, hints: bool = False, takes: bool = False, screen: str | None = EVERY_SCREEN) -> list[str]:
    """The declared action names the model is OFFERED, each marked when it asks first — or when it is WORK (`WORK`,
    `ESCALATE`: a task the manager names and `start_task` takes whole, C16). An op the card fires by
    itself (`"internal": true`) is never named: the model must not call it, and naming it costs every turn.

    An op whose only object is a row the card holds for his word (`"row_verb": true`, e.g. opening or dropping a
    held draft) is not named here either: that row reaches every turn with its own verbs while it exists
    (`nucleo/pending_work`), and without the row the op has nothing to act on.

    `screen` splits by where an action is declared `on`: `EVERY_SCREEN` = all of them; None = the globals only (the
    prefix's index); a screen the widget reports = the globals plus that screen's. Only what is OFFERED changes: the
    act's door takes any declared action from any screen.

    `takes`: each name with the fields it is called with, when its manifest says them short (`takes`).

    `hints`: each name with its declared `hint` — what it does in a few words, so a name that reads like a screen act
    (`reset`, `close`, `clear`) is not lost to closing the widget. Only for a widget named or on screen. Order: direct
    first, WORK last, each in manifest order (FD-0; closed widgets 94→112/160 side by side, YouTube 120→124, none fell)."""
    from . import actions as wactions
    names, work = [], []
    for name, spec in acts.items():
        spec = spec if isinstance(spec, dict) else {}
        if spec.get("internal") is True or spec.get("row_verb") is True:
            continue
        on = screens_of(spec)
        if on and screen != EVERY_SCREEN and screen not in on:
            continue
        mode = wactions.classify(spec, name)
        mark = WORK if not wactions.direct(spec, name, acts) else "(confirmar)" if mode == wactions.CONFIRM else ""
        hint = str(spec.get("hint") or "").strip()[:HINT_MAX] if hints else ""
        fields = _takes(spec) if takes and mark != WORK else ""      # a task is not called with them
        (work if mark == WORK else names).append(f"{name}{mark}" + (f"({fields})" if fields else "") + (f" ({hint})" if hint else ""))
    return names + work


def offered_by_screen(acts: dict, *, hints: bool = False) -> dict[str, list[str]]:
    """Every offered action grouped by where it is offered: `"any"` (the globals), then each declared screen — what
    `read_widget` answers, so a screen act is reachable from any screen once the model asks for the widget."""
    out = {"any": _offered_action_names(acts, hints=hints, screen=None)}
    for spec in acts.values():
        for s in screens_of(spec):
            if s not in out:
                out[s] = [n for n in _offered_action_names(acts, hints=hints, screen=s) if n not in out["any"]]
    return {k: v for k, v in out.items() if v}


#: how much of a widget's mission its line in the index carries — the names of its actions are never cut
INDEX_MISSION = 70
#: what the whole index may cost (est. tokens, `fast_client.est_tokens`). Measured 2026-11-21 on the shipped catalogue:
#: 17 widgets, 288 offered actions, 1,218 with the names folded by their first word (1,312 written out). A widget or an
#: action that pushes it past is a defect of size: fold more, never cut a name — raise it only with the cause beside it.
#: +10 2026-12-01 (INI-042 H3, 4.720): the document's `read`, the one act that says a sheet aloud to its end
INDEX_MAX_TOKENS = 1_443   # +103 2026-12-18 measured: stories +71 (a new widget, #810) and map +35 (road navigation, #809; `check_providers` stays offered: «Check services» and by voice); +30 2026-12-10 (V2-952 T4): video lists as collections, 7 new acts


def index(mission_chars: int = INDEX_MISSION, *, workers: bool = False) -> list[str]:
    """THE index of what the widgets can do, one line per widget of the catalogue, by id: «id — mission · actions:
    <every GLOBAL action it OFFERS>» — the names `_offered_action_names(screen=None)` gives (never an internal op,
    never a row's verb, never one declared `on` a screen: those reach the model with the widget in front, FRONT, or
    when it reads the widget, `read_widget`), whole and none left out, never written by hand. Both catalogues read it:
    the conversation's prefix and the worker's widgets family. Byte-stable while no widget changes (sorted by id, and
    no screen read), so the provider caches it."""
    out = []
    for w in sorted((w for w in runtime.catalog() if w.get("id") and (workers or not runtime.workers_only(w))),
                    key=lambda w: str(w["id"])):        # a workers-only widget is in the workers' index alone
        wid = str(w["id"])
        mission = _purpose(str(w.get("whenToUse") or w.get("title") or "").strip().replace("\n", " "), mission_chars)
        acts = (runtime.get(wid) or {}).get("actions")
        names = ([n.replace("(confirmar)", "") for n in _offered_action_names(acts, screen=None, takes=True)]
                 if isinstance(acts, dict) else [])
        folded = ", ".join(g for g in (grouped([n for n in names if not n.endswith(WORK)]), grouped([n for n in names if n.endswith(WORK)])) if g)
        out.append(f"{wid} — {mission}".rstrip(" —") + (f" · actions: {folded}" if folded else ""))
    return out


def grouped(names: list[str]) -> str:
    """Action names written once each, those that share a first word folded under it — «add_{meeting,reminder}» —
    in the order they are declared: the same names, whole, for fewer tokens (never cut, never one left out). A bare
    name stays its own item."""
    heads: dict[str, list[str]] = {}
    for n in names:
        head, sep, tail = n.partition("_")
        heads.setdefault(f"{head}_" if sep and tail else n, []).append(tail if sep and tail else "")
    return ", ".join(h if tails == [""] else (h + tails[0] if len(tails) == 1 else f"{h}{{{','.join(tails)}}}")
                     for h, tails in heads.items())


