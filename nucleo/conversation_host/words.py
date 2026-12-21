"""Localize manager replies and receipt verdicts. Pack lines backstop generated wording."""
from __future__ import annotations

from conversation.ports import ACT_CLASS, GO


#: the pack every language falls back to when its own does not carry a line yet
FALLBACK = "en"


def _of(spec, key: str) -> str:
    v = getattr(spec, str(key), "")
    if isinstance(v, (list, tuple)):                     # a family of variants: its first, the pack's own
        v = v[0] if v else ""
    return v.strip() if isinstance(v, str) else ""


#: Free wording is reserved for fully verified receipts.
ACTED = ("Some of what he asked for was acted on. Tell him what landed, exactly as the "
         "facts say: confirmed is done (a removal said as removed). "
         "{rest} Never ask him to say it again. The facts: {facts}")
#: what those facts do not cover (`Words.acted` `rest`): an automatic end — not done; his stop — let go
REST = {"not_done": "Say the rest was not done and he can ask again.",
        "let_go": "Say the rest stopped at his request."}
# Only a receipt can establish completion. An absent verdict stays unconfirmed.
_PIECES = {"met": "acted_done", "remove": "acted_removed", "started": "acted_running", "cancelled": "acted_declined",
           "already": "acted_already"}


class PackWords:
    def price(self, value: str, unit: str, near: str) -> str:
        from i18n import langs, quantities, spoken_lang
        code = (spoken_lang.language_of(near) if near else "") or langs.current_code()
        return quantities.spoken(value, code, unit)

    def line(self, key: str, near: str = "") -> str:
        """Prefer the utterance language, then the operator's pack and finally English."""
        from i18n import langs, spoken_lang
        heard = spoken_lang.language_of(near) if near else ""
        packs = ([langs.spec(heard)] if heard else []) + [langs.current_language(), langs.spec(FALLBACK)]
        return next((got for got in (_of(p, key) for p in packs) if got), "")

    def acted(self, acts: list[dict], near: str = "", rest: str = "not_done") -> str:
        """Only a met verdict confirms completion. Preserve open questions and use localized fallback lines."""
        from nucleo import wording
        said, facts, met = [], [], []
        # In a mixed result, name the confirmed step without claiming the whole request.
        readings = [(a, *_fact(a)) for a in acts]
        mixed = any(verdict != "met" for _, _, verdict, _ in readings)
        for act, card, verdict, removal in readings:
            if rest == "partial":
                verdict = "unverifiable"
            if verdict == "met":
                met.append(act)
            question = str(_data(act).get("asked") or "").strip()     # it only asked his yes: its question is the line
            if question and _data(act).get("done") != "met":
                piece, fact = question, ""
            else:
                key = _PIECES["already"] if verdict == "met" and _data(act).get("outcome") == "already" else (
                    _PIECES["remove"] if verdict == "met" and removal else _PIECES.get(verdict, "acted_unconfirmed"))
                if mixed and key == "acted_done":
                    key = "acted_navigation" if _data(act).get(ACT_CLASS) == GO else "acted_step"
                piece = self.line(key, near).replace("{card}", card or self.line("acted_what", near))
                fact = f"«{card or 'what he asked'}»: " + ("removed" if key == "acted_removed" else
                                                           "it already was so" if key == "acted_already" else verdict)
            if piece not in said:
                said.append(piece)
                facts.append(fact)
        if not mixed and met and all(_data(a).get("undo") for a in met):
            said.append(self.line("acted_undo", near))
            facts.append("what was done can be undone")
        if tail := {"let_go": "acted_let_go", "not_done": "acted_not_done"}.get(rest):
            said.append(self.line(tail, near))
        plain = " ".join(filter(None, said))
        if mixed or rest == "partial":
            return plain  # Preserve incomplete verdicts and open questions verbatim.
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
