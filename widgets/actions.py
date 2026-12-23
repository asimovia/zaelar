"""widgets/actions.py — CANONICAL SEMANTICS for widget actions (V2-025).

A widget declares an `actions` vocabulary in its `manifest.json` (the widget's **DATA API**: which
mutations its `apply_action()` accepts, with `desc` and `payload`). This module is the ONLY place that
decides **HOW each action runs** from that declaration. The FlashBrain gate, the provider's forced boundary,
and the brain brief all read it. One source of truth, zero divergence.

## The bug it fixes (the `safe` flag was OVERLOADED)

Previously, `"safe": false` combined TWO independent questions:
  (a) "Can the fast layer execute this mutation?" and
  (b) "Is this an IRREVERSIBLE action that requires confirmation?"
`add_meeting` was marked `safe:false`, so it was auto-escalated to a CODE AGENT in the SlowBrain that had
nothing to program (it would only have called the same `apply_action`), took minutes, and once hung for more
than six minutes. A trivial data mutation is NOT code work.

## The new model — THREE modes, two SEPARATE axes

Every DECLARED action is a **data-op**: the FlashBrain executes it immediately by calling the widget's
`apply_action()` (or queues it to the owner for a `backed` widget). It is **NEVER** escalated to a code agent.
The SlowBrain is reserved ONLY for CREATING/MODIFYING a widget's CODE.

  - `FAST` — default: the FlashBrain executes it immediately, without friction.
  - `CONFIRM` — the action is IRREVERSIBLE (pay/send/publish/wipe): the FlashBrain still executes it, but
    asks for confirmation first. Mark it with `"confirm": true` (alias `"irreversible": true`) or infer it
    from a narrow name-and-description heuristic.
  - `ESCALATE` — a TASK, run by a Brain Worker: every action that declares `external.send` (its end lies outside
    its call: the worker asks at its exit door and verifies its `done_when`), and the rare explicit `"escalate": true`.

## Compatibility with existing manifests (legacy `safe` flag)

  - `"safe": true` → `FAST` (same as before: direct and immediate).
  - `"safe": false` → **no longer escalates**: it is `FAST` (or `CONFIRM` if the heuristic matches).
  - absent → `FAST` (or `CONFIRM` by heuristic).
An EXPLICIT `"confirm"`/`"irreversible"`/`"escalate"` always takes precedence over legacy behavior and the heuristic.
"""
from __future__ import annotations

import re

FAST = "fast"          # The FlashBrain executes it immediately.
CONFIRM = "confirm"    # The FlashBrain executes it, but asks for confirmation first.
ESCALATE = "escalate"  # A task: a Brain Worker runs it (an act that leaves, or an explicit `escalate`).

# Narrow irreversibility heuristic — LOCAL to the
# widget module (it must not import from the voice core). Only verbs with real consequences are included:
# pay/purchase/send/publish/delete-account/wipe-all. Reversible actions and blind stems are excluded to avoid
# false positives. It applies to the action NAME and `desc`, both in the manifest language (es/en). An explicit
# `confirm`/`irreversible` flag makes this heuristic unnecessary.
_IRREVERSIBLE_RE = re.compile(
    r"\b(pagar|paga|pago|comprar|compra|publicar|publica|enviar|envia|env[íi]o|mandar|manda|"
    r"eliminar cuenta|borrar cuenta|vaciar|borrar todo|eliminar todo|"
    r"pay|purchase|buy|publish|post\b|send|checkout|delete account|wipe|clear all|empty)\b",
    re.I,
)


def _own_clause(desc: str) -> str:
    """The action's OWN statement — everything before the first sentence break.

    V2-665: what follows is USAGE GUIDANCE, and it routinely talks about OTHER actions. `youtube:search`
    ends «…add_results los MANDA a la cola», and that stray «manda» made a pure search irreversible: the
    operator asked for a video and got «Ojo, esto es permanente» over a card that had already loaded it.
    This is the same boundary `confirm_gate._human_confirm_question` already draws when it quotes a desc —
    the guidance lives after the first period and is not the operator's business — applied one level
    earlier, to the DECISION instead of to the sentence.
    """
    return (desc or "").split(". ")[0]


def _looks_irreversible(name: str, desc: str) -> bool:
    """Whether the action name/description looks irreversible.

    Deterministic backstop for a generated widget that forgot to mark `confirm:true` on a consequential action.
    """
    return bool(_IRREVERSIBLE_RE.search(f"{name or ''} {_own_clause(desc)}"))


def _leaves(spec: dict) -> bool:
    try:
        from .effects import spec_leaves
        return spec_leaves(spec)
    except Exception as e:  # noqa: BLE001 — unreadable: the friction the flags give, and said
        return __import__("loguru").logger.debug(f"actions: whether an act leaves is unread ({e!r})") or False


def classify(spec: dict | None, name: str = "") -> str:
    """Return the execution mode (`FAST`/`CONFIRM`/`ESCALATE`) from one manifest action spec — WHO runs it.

    An action that declares `external.send` (outright or by its class) is a TASK: `ESCALATE` — its end lies outside
    its call, so a Brain Worker runs it, asks at its exit door and verifies its `done_when` (CRIT-T2e). Every other
    action runs at the conversation manager: `FAST`, or `CONFIRM` (his yes on its row first).
    Precedence: explicit `escalate` or `external.send` → explicit `confirm`/`irreversible` → legacy `safe` →
    irreversibility heuristic. Malformed input falls back to `FAST`.

    CRIT-T2b 🔒 · A message is a widget action its manifest gives to a worker: one circuit, no owner of its own.
    — nodes 13.185
    """
    spec = spec if isinstance(spec, dict) else {}
    if spec.get("escalate") is True or _leaves(spec):
        return ESCALATE
    return friction(spec, name)


def direct(spec: dict | None, name: str = "", acts: dict | None = None) -> bool:
    """Does the conversation manager run this action itself — ONE call that ends in itself, as its manifest declares
    (`"direct": true`: a view, play or pause, an appointment added or deleted)? Anything else is WORK, a worker's task
    (operator, 2026-11-22: when in doubt, the worker). An action that leaves is never direct. A manifest that declares
    `direct` on NONE of its `acts` (a widget of his written before the key, a fork) is read by the old rule — what
    does not leave runs at the manager — and said once (`python -m widgets.mark_direct` marks it)."""
    spec = spec if isinstance(spec, dict) else {}
    if classify(spec, name) == ESCALATE:
        return False
    if spec.get("direct") is True:
        return True
    if isinstance(acts, dict) and acts and not declares_direct(acts):
        _legacy(acts)
        return True
    return False


def control_of(spec) -> tuple[str, tuple[str, ...] | None]:
    """The agent's control an action takes and the screens where it takes it: `"takes_control": "<act>"` takes it
    wherever the action is offered (screens None); `{"control": "<act>", "on": [screens]}` only on those screens
    of `state.report.screen` — where an act is OFFERED (`on`) and where it TAKES his control are two declarations."""
    t = spec.get("takes_control") if isinstance(spec, dict) else None
    if isinstance(t, dict):
        on = t.get("on")
        return str(t.get("control") or ""), tuple(str(x) for x in on) if isinstance(on, list) else None
    return (t, None) if isinstance(t, str) and t else ("", None)


def taken_controls(wid: str, screen: str | None = None) -> dict:
    """The agent's own controls (`agent_controls` acts) this widget's actions take while it is in front, control →
    action (`control_of`), only those OFFERED on the screen it reports (`brief._offered_action_names`) and, when the
    control names its screens, taken there: «unmute» over the map guiding is its route's voice; with no route, his
    agent's, though «unmute the directions» is still offered there."""
    from widgets import brief, runtime
    acts = (runtime.get(str(wid or "").split("::", 1)[0]) or {}).get("actions") if wid else None
    offered = set(brief._offered_action_names(acts or {}, screen=brief.EVERY_SCREEN if screen is None else screen))
    taken = {n: control_of(s) for n, s in (acts or {}).items() if n in offered}
    return {c: n for n, (c, on) in taken.items() if c and (screen is None or on is None or screen in on)}


def declares_direct(acts: dict) -> bool:
    """Does this manifest's `actions` declare the `direct` key on any action?"""
    return any(isinstance(s, dict) and "direct" in s for s in (acts or {}).values())


_said_legacy: set = set()


def _legacy(acts: dict) -> None:
    key = ",".join(sorted(acts))[:200]
    if key not in _said_legacy:
        _said_legacy.add(key)
        __import__("loguru").logger.warning("actions: a manifest declares no `direct` action — read by the old rule "
                                            f"(what does not leave runs at the manager): {key[:120]}")


def friction(spec: dict | None, name: str = "") -> str:
    """How much friction running this action costs, whoever runs it: `CONFIRM` (his yes first) or `FAST`."""
    spec = spec if isinstance(spec, dict) else {}
    conf = spec.get("confirm")
    if conf is None:
        conf = spec.get("irreversible")
    # V2-665 — A VIEW ACTION CAN NEVER BE IRREVERSIBLE, so the heuristic may not reach one. `view` means the
    # action only changes what is DISPLAYED and «writes nothing the operator would have to undo and nothing
    # outside the app» (the generator contract, verbatim) — the two flags are mutually exclusive by
    # definition, and nothing but the guess ever put them together. Measured over the whole catalog the day
    # this shipped: every true confirmation carries an EXPLICIT flag, and the heuristic's only two hits were
    # `youtube:search` and `torrent:open` — both `view: true`, both caught by the word «manda» in prose about
    # a sibling action. An explicit `confirm: true` still wins: a widget author who marks both is telling us
    # something the flags cannot, and we obey the one that asks for friction.
    if conf is None and spec.get("view") is True:
        return FAST
    if conf is None and _leaves(spec):     # ONE consent door: its exit asks by its type's level (CRIT-T2e, C14)
        return FAST
    if conf is None:
        # No reliable new or legacy flag: infer it. (`safe:true` explicitly signals "trivial/reversible", so
        # preserve FAST even if the description contains a strong verb.)
        conf = False if spec.get("safe") is True else _looks_irreversible(name, str(spec.get("desc") or ""))
    return CONFIRM if conf else FAST


def label(mode: str) -> str:
    """Return the human-readable label shown beside each action in the brain brief."""
    return {FAST: "(directa)", CONFIRM: "(confirmar)", ESCALATE: "(escala)"}.get(mode, "(directa)")


def is_view(spec: dict | None, name: str = "") -> bool:
    """Whether the action only changes WHAT IS DISPLAYED inside the card (V2-545).

    A SECOND axis, orthogonal to the execution mode above. `classify` answers «how much friction does running
    this cost»; this one answers «is running it the same thing the operator asked for when they only asked to
    LOOK». A view action switches a lens, opens or closes an element, moves between the widget's own screens —
    it never writes anything the operator would have to undo and never reaches the outside world.

    ## Why it exists

    «Ábreme el Telegram» is a pure show order, and the correct answer to it is `show_view {platform:'telegram'}`
    — a data-op. But a pure show order is also exactly where a small model invents a mutation («abre la agenda»
    → `add_meeting` «Reunión con Axa Seguros», measured live 2026-07-16), so the voice rail refuses to run a
    data-op on one. Telling those two apart by reading the TEXT does not work: the first attempt (V2-544)
    compared the words against the widget's manifest aliases, and mensajeria's aliases ARE the names of its
    lenses («whatsapp», «telegram», «correo»), so «ábreme el Telegram» read as «show the card» and the card sat
    there — measured live 2026-09-01, three turns, while «muéstrame SOLO LOS MENSAJES de Telegram» worked only
    because the extra words failed the match. The distinction is not in the phrasing; it is in the ACTION, and
    the widget is the one that knows.

    ## The contract

    Opt-in and EXPLICIT: `"view": true` in the action's manifest spec. Nothing is inferred from the name — the
    same `open` is display-only in mensajeria (opens a chat) and a real-world side effect in navegador (loads a
    URL), so a name heuristic would be wrong in exactly the cases that matter. A widget that declares nothing
    keeps the old behavior (a pure show order only shows its card), which is what every widget did before this.

    An action that needs confirmation or escalates is NEVER a view, whatever the manifest says: `trash` («BORRA
    el correo en el buzón real») must not become runnable by a phrasing.

    ## Flagging a widget: start with the action that FILLS it, not the ones that navigate it

    An opt-in flag is a list somebody walks, and the easiest action to walk past is the one that IS the
    widget's purpose — because it does not look like a lens or a step. Measured (V2-547): the pass that
    flagged these reached `imagenes`, marked `select`, `next`, `previous` and `local` — every way of moving
    around photos already on screen — and skipped `show`, the only one that PUTS a photo there. Two hours
    later «Enséñame la foto de un Ferrari F40» discarded that `show` and opened an empty viewer, live.

    So the first question for a widget is not «which of these are lenses» but «which one answers the sentence
    this widget exists for». If that action is not a view, a pure show order can only ever open a bare card.
    """
    spec = spec if isinstance(spec, dict) else {}
    if spec.get("view") is not True:
        return False
    return classify(spec, name) == FAST
