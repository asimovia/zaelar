"""The `Words` port (V2-941, B7b): the few fixed lines the manager says itself, as they are, from the language pack of
the person's language (`i18n.langs`) — a figure it could not confirm (`unverified_fact`), an answer it lost
(`mute_lines`, its first variant), and what a run that lost its answer did (`acted`: the card, a removal, the
verdict, the undo — worded by a model with the pack's line as the example and the last resort). The operator's pack first, then the English one: a pack that does not carry a key
yet falls back, so the manager is never silent for a missing line — and never says a line of ours.
"""
from __future__ import annotations


#: the pack every language falls back to when its own does not carry a line yet
FALLBACK = "en"


def _of(spec, key: str) -> str:
    v = getattr(spec, str(key), "")
    if isinstance(v, (list, tuple)):                     # a family of variants: its first, the pack's own
        v = v[0] if v else ""
    return v.strip() if isinstance(v, str) else ""


#: what a run that acted and lost its answer tells him, worded from the receipts' facts (C4w: never a fixed sentence)
ACTED = ("Some of what he asked for was acted on. Tell him what landed, exactly as the "
         "facts say: confirmed is done (a removal said as removed), a question waiting for his yes is asked again as it is, "
         "the rest asked but not confirmed — never done. "
         "{rest} Never ask him to say it again. The facts: {facts}")
#: what those facts do not cover (`Words.acted` `rest`): an automatic end — not done; his stop — let go
REST = {"not_done": "Whatever else he asked that these facts do not cover was NOT done: say so in a few words, and that "
                    "he can ask for it again.",
        "let_go": "He stopped it: whatever else he asked that these facts do not cover was let go, not done — say so "
                  "in a few words."}
#: a receipt's verdict, in the pack's three pieces: confirmed, confirmed removal, not confirmed
#: `started` (an act still running or handed on) is said under way; `cancelled` (his no) as not done; `already` (P5: nothing
#: was left to go) as it already was so. No receipt outside his answer carries `cancelled`.
_PIECES = {"met": "acted_done", "remove": "acted_removed", "started": "acted_running", "cancelled": "acted_declined",
           "already": "acted_already"}


class PackWords:
    def price(self, value: str, unit: str, near: str) -> str:
        from i18n import langs, quantities, spoken_lang
        code = (spoken_lang.language_of(near) if near else "") or langs.current_code()
        return quantities.spoken(value, code, unit)

    def line(self, key: str, near: str = "") -> str:
        """The pack of the language his words are in (`near`, when the engine can tell), else the operator's, then
        English: a reply to an English line is never a Spanish one, and a pack without the key never makes the manager
        silent."""
        from i18n import langs, spoken_lang
        heard = spoken_lang.language_of(near) if near else ""
        packs = ([langs.spec(heard)] if heard else []) + [langs.current_language(), langs.spec(FALLBACK)]
        return next((got for got in (_of(p, key) for p in packs) if got), "")

    def acted(self, acts: list[dict], near: str = "", rest: str = "not_done") -> str:
        """What landed, from declared data only: each act's card (`card_name`), whether its action is of the `remove`
        class its manifest declares, its receipt's verdict (`done`: only `met` is done); «it can be undone» only when
        every confirmed act's receipt carries `undo`; an act that only asked his yes (`asked`) is said as its question.
        The pack's line is the model's example and the last resort."""
        from nucleo import wording
        said, facts, met = [], [], []
        for act in acts:
            card, verdict, removal = _fact(act)
            # Neither a card name nor a generic label identifies which of several orders landed.
            if rest == "partial":
                verdict = "unverifiable"
            if verdict == "met":
                met.append(act)
            question = str(_data(act).get("asked") or "").strip()     # it only asked his yes: its question is the line
            if question and _data(act).get("done") != "met":
                piece, fact = question, f"«{card or 'what he asked'}»: waits for his yes to «{question}»"
            else:
                key = _PIECES["already"] if verdict == "met" and _data(act).get("outcome") == "already" else (
                    _PIECES["remove"] if verdict == "met" and removal else _PIECES.get(verdict, "acted_unconfirmed"))
                piece = self.line(key, near).replace("{card}", card or self.line("acted_what", near))
                fact = f"«{card or 'what he asked'}»: " + ("removed" if key == "acted_removed" else
                                                           "it already was so" if key == "acted_already" else verdict)
            if piece not in said:
                said.append(piece)
                facts.append(fact)
        if met and all(_data(a).get("undo") for a in met):
            said.append(self.line("acted_undo", near))
            facts.append("what was done can be undone")
        plain = " ".join(p for p in said if p)
        if rest == "partial":
            return plain  # No free wording can reconstruct the missing link between orders and receipts.
        tail = self.line({"let_go": "acted_let_go", "not_done": "acted_not_done"}[rest], near) if rest in (
            "let_go", "not_done") else ""            # the pack's own, true whatever is left: it stopped, or did not finish
        plain = " ".join(p for p in (plain, tail) if p)
        return wording.word(ACTED.format(facts="; ".join(facts), rest=REST.get(rest, "")), examples=(plain,), about=near,
                            fallback=plain)

    def sentences(self, text: str) -> list[str]:
        """A reply in its sentences, by the marks the ear reads as a sentence's end (`figures.sentences`)."""
        from nucleo.conversation_host.figures import sentences
        return sentences(text)

    def cover(self, near: str, hint: str = "") -> str:
        """The line said while a voice answer works (`cover.cover_line`): his words, and the tool called first."""
        from nucleo.conversation_host.cover import cover_line
        return cover_line(near, hint)


def _data(act: dict) -> dict:
    return act.get("data") if isinstance(act.get("data"), dict) else {}


def _fact(act: dict) -> tuple[str, str, bool]:
    """(the card's name in his language, the receipt's verdict, whether the action is of the `remove` class)."""
    args = act.get("args") if isinstance(act.get("args"), dict) else {}
    named, action = str(args.get("widget") or "").strip(), str(args.get("action") or "").strip()
    verdict = str(_data(act).get("done") or "unverifiable")      # no verdict read back: not confirmed
    if not named:
        return "", verdict, False
    from widgets import names, runtime, validator_protocol
    from widgets import read as widget_read
    base = named.split("::", 1)[0].strip().lower()
    try:
        base = str(widget_read.resolve(named) or base).split("::", 1)[0].strip().lower()   # the act's own resolver
        removal = "remove" in validator_protocol.class_of(runtime.get(base) or {}).get(action, set())
    except Exception:  # noqa: BLE001 — a manifest unread declares no removal
        removal = False
    return names.card_name(base), verdict, removal
