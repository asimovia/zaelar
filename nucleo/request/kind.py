"""nucleo/request/kind.py — WHICH KIND of errand this is: a question of the turn's brief, never a reading of its words.

The kind picks the worker's tools: `web` gets a browser, `code` builds or changes a widget (behind the gate that asks
him first, CRIT-C4), `generic` is everything else. It was six regexes and a chain of site and money word tables, each
born of a worker that went off to do what was not asked — «rellena el widget» read as code, «un proyecto» of a
second-hand boat read as a software project, a known site in a question read as navigation. Every one of those was a
reading of the REQUEST, which is what the brief's model reads anyway, in any language (V2-851 F4, audit P0-4).

So the kind is the model's own argument: the conversation host's `start_task(kind)` carries it in the errand's context
as `errand_kind` (`acts_tasks.errand_context`), at full confidence, and it is read here. Without one (a cron relaunch,
a resumed row) the errand is `generic`: a worker without a browser asks for what it needs, a browser nobody asked for
is the failure this file was written against.
"""
from __future__ import annotations

KEY = "errand_kind"
#: the errand's context says the card work was his SURE order (the conversation manager's `start_task`): no «shall I?»
SURE = "sure_order"
WEB, BUILD, CHANGE, GENERIC = "web", "build_card", "change_card", "generic"
#: The answers, declared once: the brief asks them, the readers below map them to the worker's kind.
_KINDS = (
    (WEB, "it has to be DONE ON a website: navigate or sign in to a site, book a table, a room or a flight, buy, pay a "
         "bill, cancel or change a subscription or account on the provider's site"),
    (BUILD, "build him a NEW widget (a widget on his screen)"),
    (CHANGE, "change the CODE or the design of one of his existing widgets, or work on one of his software projects"),
    (GENERIC, "anything else: research, comparing options, writing a document or a report, reading his own messages "
             "or data, filling one of his widgets with data"),
)


def _sure(v: dict | None) -> str:
    from nucleo import jev
    choice, conf = str((v or {}).get("choice") or ""), float((v or {}).get("confidence") or 0.0)
    return choice if choice in dict(_KINDS) and conf >= jev.MIN_CONFIDENCE else ""


def kind_of(v: dict | None) -> str:
    """The worker's kind from the verdict: `web` · `code` (a card built or changed) · `generic` (unsure included)."""
    choice = _sure(v)
    return WEB if choice == WEB else "code" if choice in (BUILD, CHANGE) else "generic"


def code_change(v: dict | None) -> str:
    """`"create"` / `"modify"` / `""` — WHICH card work this errand is, from the same verdict `kind_of` reads, so the
    gate's sentence and the worker it would start cannot disagree (V2-757)."""
    choice = _sure(v)
    return "create" if choice == BUILD else "modify" if choice == CHANGE else ""


def code_change_question(request: str, change: str = "") -> str:
    """The sentence the operator HEARS before we build or rewrite one of his cards (V2-757), in HIS language (V2-682):
    the gate stops the product doing something, so it says what, as he asked for it."""
    t = (request or "").strip()
    short = (t[:120] + "…") if len(t) > 120 else t
    from i18n import langs as _lg
    sp = _lg.current_language()
    tpl = sp.widget_build_confirm if change == "create" else sp.widget_change_confirm
    return tpl.format(what=short)


#: the kinds no later question of his protects (CRIT-C4): building or rewriting a widget of his runs with no yes of
#: his after it starts, so whether he ASKED for it is read before it starts (`request/asked`). Every other kind's act
#: on the world asks his yes at its own door (a send, a payment), and the model's call is the order (INI-103-T2)
JUDGED = (BUILD, CHANGE)


def judged(ctx: dict | None) -> bool:
    """Is whether he asked for this errand read before it starts? Its kind is one no later question protects, or the
    model did not say its kind surely (doubt reads)."""
    choice = _sure((ctx or {}).get(KEY))
    return not choice or choice in JUDGED


def sure_order(ctx: dict | None) -> bool:
    """He ORDERED this card work: the conversation manager's `start_task` carries it as a fact of the errand (`SURE`) —
    the model's call is the order — with the kind of work (build a card, change one). Then it starts with no question
    (his rule, 2026-11-18: certainty that he asked needs no «shall I?»). Anything less is doubt, and doubt asks once."""
    return (ctx or {}).get(SURE) is True and str(((ctx or {}).get(KEY) or {}).get("choice") or "") in (BUILD, CHANGE)


async def asked(request: str, ctx: dict | None) -> str:
    """The ONE question of a card errand the reading is not sure he ordered, worded for him (`nucleo/wording`)."""
    change = code_change((ctx or {}).get(KEY))
    plain = code_change_question(request, change)
    from nucleo import wording
    what = " ".join(str(request or "").split())[:160]
    return await wording.word_soon(wording.UNSURE_CARD.format(change="build" if change == "create" else "change", what=what),
                                   examples=(plain,), fallback=plain)


def default_label(kind: str, request: str = "") -> str:
    """The task row's label before the worker says anything, in the instance's language."""
    from nucleo.workers.progress import say as _say
    key, en = {"web": ("label_web", "Searching the web…"), "code": ("label_code", "Working on a widget…"),
               "memory": ("label_memory", "Updating memory…"),
               "research": ("label_research", "Researching…")}.get(kind, ("label_generic", "Thinking…"))
    return _say(key, en)


def change_of(widget: str) -> dict:
    """The call that changes widget `widget` itself, named by its id: what a refusal of an act it does not have offers."""
    return {"call": "start_task", "kind": CHANGE, "widget": widget}
