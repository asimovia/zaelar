"""Localize manager replies and receipt verdicts. Pack lines backstop generated wording."""
from __future__ import annotations

from conversation.ports import ACT_CLASS, CONTROL, GO, REMOVE


#: the pack every language falls back to when its own does not carry a line yet
FALLBACK = "en"


def _of(spec, key: str) -> str:
    v = getattr(spec, str(key), "")
    v = next(iter(v), "") if isinstance(v, (list, tuple)) else v
    return v.strip() if isinstance(v, str) else ""


#: Free wording is reserved for fully verified receipts.
ACTED = "Report only these facts. Confirmed means done, removed means removed. {rest} Never ask for a repeat. Facts: {facts}"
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
        said, facts = [], []
        rs = [(a, *_fact(a)) for a in acts]     # a mixed result names the confirmed step, never the whole request; a view its card then confirmed is said by it
        readings = [r for i, r in enumerate(rs) if not (r[2] == "unverifiable" and r[3] in (GO, CONTROL) and any(x[1] == r[1] and x[2] == "met" for x in rs[i + 1:]))]
        bounded = rest == "partial" or any(a.get("incomplete") or v != "met" or kind in (GO, "acted_step", "stopped") for a, _, v, kind in readings)
        for act, card, verdict, kind in readings:
            verdict = "unverifiable" if rest == "partial" else verdict
            question = str(_data(act).get("asked") or "").strip()     # it only asked his yes: its question is the line
            if question and _data(act).get("done") != "met":
                piece = question
            else:
                key = _PIECES["already"] if verdict == "met" and _data(act).get("outcome") == "already" else (
                    _PIECES["remove"] if verdict == "met" and kind == REMOVE else _PIECES.get(verdict, "acted_unconfirmed"))
                if bounded and key == "acted_done":
                    key = {GO: "acted_navigation", "stopped": "stopped"}.get(kind, "acted_step")
                piece = self.line(key, near).replace("{card}", card or self.line("acted_what", near))
                if not bounded and piece not in said:
                    fact = {"acted_removed": "removed", "acted_already": "it already was so"}.get(key) or ": ".join(filter(None, (verdict, str(_data(act).get("did") or ""))))
                    facts.append(f"«{card or 'what he asked'}»: {fact}")
            said.append(piece)
        if not bounded and acts and all(_data(a).get("undo") for a in acts):
            facts.append("what was done can be undone")
            said.append(self.line("acted_undo", near))
        if tail := {"let_go": "acted_let_go", "not_done": "acted_not_done"}.get(rest):
            said.append(self.line(tail, near))
        plain = " ".join(filter(None, dict.fromkeys(said)))
        if bounded:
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


def _fact(act: dict) -> tuple[str, str, str]:
    """The receipt owns its class. Reconstruct older records from the same tool declaration."""
    from nucleo.conversation_host.acts import act_class
    from widgets import names, read, runtime, validator_protocol
    args = act.get("args") if isinstance(act.get("args"), dict) else {}
    named = str(args.get("widget") or "").strip()
    kind = _data(act).get(ACT_CLASS) or act_class(act.get("act") or "", args)
    if not kind and named and args.get("action"):
        kind = act_class("widget_action", args) or "acted_step"  # No class to support a more specific statement.
    try:
        named = (read.resolve(named) or named) if named else ""
        if kind == CONTROL and named:
            acts = validator_protocol.block(runtime.get(named.split("::")[0].strip().lower()))["acts"]
            if str(args.get("action") or "").strip() in validator_protocol.handlers_of(acts.get("stop")):
                kind = "stopped"  # Stopping the activity does not prove its window closed.
    except Exception:  # noqa: BLE001 — preserve the name and restrict an unclassified operation.
        kind = "acted_step" if kind == CONTROL else kind
    return names.card_name(named) if named else "", str(_data(act).get("done") or "unverifiable"), kind
