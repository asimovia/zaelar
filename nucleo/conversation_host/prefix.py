"""The model's stable prefix for the conversation manager (V2-941, the F1 plan §4.7): who is who, the language, how it
speaks (the language pack's `speech_style`: DNA, never a sentence here), what it may read (an act it carries out is a
tool of its own, never listed as a read), what exists but is held, and the fields of its two orders — declared, never
a script of how to behave (principles: «declare capabilities, never script behaviour»). Byte-identical between turns for the same names,
language and catalogue, so the provider caches it; every line is one of `LINES`, and the whole stays under
`MAX_TOKENS`.
"""
from __future__ import annotations

from nucleo.conversation_host.declared import declared

from conversation.ports import ToolSpec

#: measured with names of 23 letters, never the short ones (the stop review's P-2); it grew with what the prefix must declare
#: (history in git): the stops among the orders (650), STYLE and the narrower stop rule (750), `read_state` and `read_widget`'s
#: actions (800), the turn's shape in STYLE (850), and on 2026-11-23 what a reply to him owes — never silent, a widget's act
#: said done only on its receipt, a complaint is the act done whole, by voice only what he asked, a typed «do you hear me?» (979);
#: on 2026-11-24 an entry that makes no sense is asked about, never answered with our last line again (R2: 1027);
#: on 2026-11-25 an act is said by its receipt's `done`, a started one never redone (F-A: 1038); a waiting question
#: recalled once (1052); `messaging.unsend` (1057); 11-26, `unverifiable` said unconfirmed, never done (1070, with a 23-letter name); a
#: search's `answered: false` is pages, not a failure (A1: 1085); 11-27, `offers` and a remark that orders nothing, offered by
#: `start_task` with `ask` (P2: 1128, measured in a sandbox: unasked work 11 → 7 of 12, asked offers 0 → 2); 12-01, two group acts held (1143); 12-02, the entry decides the reply's language (1191);
#: 12-02, what else an entry asks goes in the same answer as its stop or close (measured in a sandbox: «stop the music and note down …» ran the second act 0 → 2 of 2);
#: 12-04, STYLE: what he just said, dictated or had sent is never said back (his session of 12-03: a 190-character recap after each report)
MAX_TOKENS = 1245

#: the pack whose STYLE line the model reads: the prompt's own language, whatever the engine's. The engine's pack says the
#: same in its language, with its own example words («vale, ahora mismo») — and those pulled a reply to an English entry
#: into Spanish (measured: 13 of 16 in English with the engine's line, 16 of 16 with this one; Spanish entries 16 of 16)
PROMPT_LANG = "en"

#: the only lines a prefix carries, in this order
#: the state field the prefix names him by (PERSON): HIM does not say it again
PERSON_FIELD = "operator_name"
LINES = tuple(declared()["prefix_lines"])                     # declared data (`declared.json`), in their order


def build(catalog: list[ToolSpec], *, native: str, name: str, agent: str = "", person: str = "",
          held: tuple[str, ...] = (), budget: dict | None = None, style: str = "", widgets: tuple | list = ()) -> str:
    """`agent`: the assistant's own name; `person`: the person's, when known; `held`: the acts that exist but are held in
    this phase (the event vocabulary's names); `style`: how the agent speaks, the language pack's `speech_style` (DNA,
    never a sentence of this file); `widgets`: the widgets' index (`widgets.brief.index`: each widget, its mission and
    EVERY action it offers), on one line — its own ceiling is the index's (`brief.INDEX_MAX_TOKENS`), not `MAX_TOKENS`."""
    from conversation.types import EffectClass
    reads = "; ".join(f"{t.name}: {t.about}" if t.about else t.name
                      for t in sorted(catalog, key=lambda t: t.name) if t.effect_class is EffectClass.READ)
    lines = {
        "YOU": f"the assistant{f', named {agent}' if agent else ''} — the name others call you, never the person's; "
               f"speak in the first person",
        "PERSON": f"named {person}" if person else "name not known yet",
        "LANGUAGE": f"the entry you answer decides, entry by entry: one written in English is answered in English "
                    f"even after a whole conversation in another language, and the other way round; {native} ({name}) "
                    f"only for an entry with no words of any language (a name, a number, «ok»)",
        "STYLE": style or "none declared",
        "INPUT": "the entries to answer now, each on its own whatever TIMELINE holds, with its id, channel and "
                 "time; an entry cut off says so; TIMELINE: today, folded, then said (ours as heard) and what ended, "
                 "timed; HIM: the person; STATE: now, what is open; notes maybe in another language than the "
                 "conversation's",
        "READS": reads or "none",
        "ACTS": ("held now, refused: never done, promised or said as done — the reply says so: "
                 + ", ".join(held)) if held
                else "none held in this session",
        "WIDGETS": " | ".join(widgets) or "none",
        "ORDERS": "reply(text, claims, complete, later, offers) | no_reply(reason, complete) | stop_voice | stop_media | stop_run | "
                  f"stop_all; {declared()['stop_rule']}; no_reply: an entry not addressed to you (noise, someone else); one to you, even «forget it», "
                  "gets at least a word or two; by voice only what he asked; older news only if asked or needed; "
                  f"{_said_done()}; "
                  "an entry to you that makes no sense (a broken transcription): ask what he meant, never repeat your last answer unless asked; "
                  "a waiting task's question is recalled once; "
                  "his ask again or complaint about what did not happen («I hear nothing») is that act done whole, never a question; typed «can you "
                  "hear me?»: you read him, his voice does not reach you; an act held or refused, or a fact "
                  "missing: say so or ask for it; a fault or wish you can't fix: offer note_for_support, sent on his yes",
        "CLAIMS": "one per figure in the text, with its evidence id (a read, his entry, NOW for the time and date "
                  "it shows, HIM or TIMELINE for what they hold); derived: true for a "
                  "figure computed from evidence, citing every id its operands are in, op and operands, "
                  "said with its basis",
        "COMPLETE": "true: the person has finished this thought, whether or not you can answer it yet; false: they "
                    "seem to be mid-thought; later: true when your text says something will be done that you neither did "
                    "nor started in this answer; offers: true when it offers him work he did not order — a remark "
                    "orders nothing: offer it by start_task with ask, his yes starts it",
    }
    told = "; ".join(f"{ch}: {v}" for ch, v in sorted((budget or {}).items()))
    lines["LENGTH"] = f"{told}; longer only when asked" if told else "as the answer needs"
    return "\n".join(f"{k}: {lines[k]}" for k in LINES)


def _said_done() -> str:
    """How an act is said: by the verdict its receipt carries (`done`, F-A) — with `circuit.receipt_waits` off, the line
    from before it."""
    from nucleo import circuit
    if not circuit.receipt_waits():
        return ("a widget's act is said as playing, or on a device, only when its receipt or STATE confirms it, else "
                "being put on or not started")
    return ("an act is said done only on done: met; started: begun, its end not seen — said so, never redone in this "
            "answer; unverifiable: its outcome could not be confirmed — said so, never as done; unmet: what is missing")


def held_acts(catalog: list[ToolSpec] = ()) -> tuple[str, ...]:
    """Every leaving act of the event vocabulary, by its name (`messaging.send_new`), but the ones the catalogue
    carries as a local act or that a carried act declares it `covers` (starting an errand): they exist, and the
    gateway refuses them. The names, not their descriptions: the line
    stays under the prefix's ceiling."""
    from conversation.types import EffectClass
    from nucleo.events import vocabulary
    acts = declared().get("acts") or {}
    opened = {t.act for t in catalog if t.effect_class is EffectClass.WRITE}
    opened |= {c for t in catalog if t.effect_class is EffectClass.WRITE for c in (acts.get(t.name) or {}).get("covers", ())}
    if any(acts.get(t.name, {}).get("door") == "widget" for t in catalog):
        opened |= _widget_tasks()      # a widget's act that leaves is a task its door opens (CRIT-T2e): not held
    return tuple(n for n in vocabulary.names(vocabulary.OUT) if n not in opened)


def _widget_tasks() -> set:
    """The event types the widgets' leaving actions declare, read from their manifests — the act's own, and the
    ones its call may be instead (`consent_refines`: a revoked link is not an edit)."""
    from widgets import effects, runtime
    specs = [sp for w in runtime.catalog() for sp in (w.get("actions") or {}).values()
             if isinstance(sp, dict) and effects.spec_leaves(sp)]
    return {str(c) for sp in specs for c in (sp.get("event") or sp.get("consent_class") or "",
                                             *(sp.get("consent_refines") or ()))} - {""}


def current(catalog: list[ToolSpec]) -> str:
    """The prefix in the operator's language as it stands (`i18n.langs`), with the names as the engine knows them."""
    from i18n import langs
    from memory import api as memory
    from nucleo.self import snapshot
    spec = langs.current_language()
    person = str((memory.state() or {}).get(PERSON_FIELD) or "").strip()
    import genome
    budget = (genome.genesis().get("conversation") or {}).get("reply_budget") or {}
    from widgets import brief
    return build(catalog, native=spec.native, name=spec.name, agent=snapshot.name(), person=person, held=held_acts(catalog),
                 budget=budget, style=style_line(str(langs.words("speech_style", PROMPT_LANG) or "")),
                 widgets=brief.index())


def style_line(speech_style: str) -> str:
    """How it speaks, from ONE source (`style_policy.line`): the language pack's `speech_style` and the turn's shape as
    genesis `style` and his rows set it now — the same line every worded line reads (`nucleo/wording`)."""
    from nucleo import style_policy
    return style_policy.line(speech_style)
