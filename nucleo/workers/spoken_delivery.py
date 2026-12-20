"""Speak measured outcomes in the session language. Keep unverified reports private."""
from __future__ import annotations

import re

from loguru import logger

_TIMEOUT_S = 6.0
#: False inside the test suite (root conftest): a deterministic test that reaches this composer would otherwise call a
#: paid model and hear its words instead of the summary it asserts on.
LIVE = True
_MAX_CHARS = 280


def _language() -> str:
    try:
        from i18n.langs import current_language
        lang = current_language()
        return f"{lang.name} ({lang.native})" if lang.native and lang.native != lang.name else lang.name
    except Exception:  # noqa: BLE001
        return ""


def receipt_of(row: str) -> dict:
    """Only current, compatible evidence may supply a spoken receipt."""
    try:
        from nucleo.circuit import ending, ledger, spec
        entry = (spec.of_task(row) or {}) if row else {}
        if entry.get("status") == "unverifiable":
            return {}  # An empty receipt cannot promote a check the circuit could not read.
        dw = entry.get("done_when")
        slot = str((dw or {}).get(spec.RECEIPT) or "") if isinstance(dw, dict) else ""
        got = ledger.store().artifact_get(row, slot) if slot else None
        if not isinstance(got, dict) or spec.receipt_owed(row, dw):
            return {}
        # A long-running check may have left the live registry before the row closed.
        closed = ending.of(row)
        end = spec.by_receipt(row, dw)
        current = closed.get("verdict") if closed.get("at", 0) >= entry.get("born", 0) else None
        if current == "unverifiable" or ("unmet" in (current, entry.get("status")) and (not end or end[0] != "unmet")):
            return {}
        return {"verdict": end[0] if end else "met", "facts": got.get("tell") or {}}   # what its door wrote to be told
    except Exception as e:  # noqa: BLE001 — unread: told as before
        logger.debug(f"spoken_delivery: receipt of {row} unread — {e!r}")
        return {}


def _messages(goal: str, summary: str, ok: bool, verdict: str = "", receipt: dict | None = None) -> list[dict]:
    lang = _language()
    in_lang = f"Say it in {lang}." if lang else "Say it in the language of the request."
    # V2-776 L3 — the outcome sentence is the CIRCUIT's verdict, never the worker's `ok`: «done» only over met,
    # «done, unverified» over an end state nobody could read, «what is missing» over a gave-up ending.
    from nucleo import circuit as _circuit
    if receipt:          # INI-083 N9: what its door recorded rules the facts AND the tone, with the end it rules
        verdict = str(receipt.get("verdict") or verdict)
    outcome = _circuit.outcome_line(verdict, ok)
    facts = {k: v for k, v in ((receipt or {}).get("facts") or {}).items() if k != "say"}   # `say`: its door's sentence
    rules = _circuit.voice_rules_line()
    # An opening address names the assistant, not the operator.
    names = ""
    try:
        from nucleo.self import presence as _presence
        own = [n for n in _presence.assistant_names() if n]
        if own:
            names = (f"\nYOUR own name is {own[0].title()}: when the errand opens with it, he was calling you — never "
                     "call him by it.")
    except Exception:  # noqa: BLE001
        names = ""
    return [
        {"role": "system",
         "content": (
             "You are a personal voice assistant telling your person that an errand they gave you has finished. "
             f"{outcome} Its full result is already on their screen.\n"
             f"Return ONLY what you will say out loud. {_done_rule()} {in_lang}\n"
             "Name the outcome with its one or two most useful facts (the pick and its price, the date, the "
             "place). No markdown, no lists, no headings, no links, no symbols to read out."
             + names + (f"\n{rules}" if rules else ""))},
        {"role": "user", "content": f"Errand: {(goal or '').strip()}\n\n" + (
            f"What its door recorded (the facts to name; where the report below contradicts it, this wins):\n"
            f"{facts}\n\nWorker's report, as context:\n{summary}" if receipt
            else f"Worker's report:\n{summary}")},
    ]


def _matter_messages(matter: str, verdict: str) -> list[dict]:
    """Pass on a notice in the session language with the verdict of its own task."""
    lang = _language()
    in_lang = f"Say it in {lang}." if lang else "Say it in the language of the notice."
    from nucleo import circuit as _circuit
    from nucleo.circuit import verdict as _verdict
    rules = _circuit.voice_rules_line()
    return [
        {"role": "system",
         "content": (
             "You are a personal voice assistant passing a notice about one of their tasks on to your person.\n"
             f"Return ONLY what you will say out loud, to them directly, in one or two short sentences. {in_lang}\n"
             "Say what the notice says and nothing else. "
             + (f"How an act is said: {_verdict.SAID}. The receipt of this notice's task: done: {verdict}. "
                if verdict else "")
             + "No markdown, no lists, no links, no symbols to read out."
             + (f"\n{rules}" if rules else ""))},
        {"role": "user", "content": f"Notice:\n{matter}"},
    ]


def _done_rule() -> str:
    """Read the completion style from the genome."""
    try:
        import genome
        return str(((genome.genesis().get("tasks") or {}).get("done_line")) or "").strip()
    except Exception:  # noqa: BLE001 — the line is still said, in one short sentence
        return "One short spoken sentence."


def clipped(summary: str) -> str:
    """The summary's opening, as speech: its first sentences up to `_MAX_CHARS`, markup dropped."""
    from voice import speech
    text = speech.sanitize(summary or "") or ""
    if len(text) <= _MAX_CHARS:
        return text
    out = ""
    for s in re.split(r"(?<=[.!?…])\s+", text):
        if out and len(out) + len(s) + 1 > _MAX_CHARS:
            break
        out = f"{out} {s}".strip()
    return out or text[:_MAX_CHARS].rsplit(" ", 1)[0]


async def _composed(messages: list[dict], fallback: str, timeout: float) -> str:
    try:
        import asyncio

        from nucleo.request.title import spec_for_naming
        from nucleo.llm.fast_client import FastClient
        spec = spec_for_naming()
        if spec is not None:
            out = await asyncio.wait_for(
                FastClient().complete(messages, spec=spec, max_tokens=160, no_thinking=True), timeout=timeout)
            said = " ".join(str(out or "").split())
            from i18n import spoken_lang as _ol   # «Ya está en tu pantalla…» to an English session (V2-781)
            if said and _ol.foreign_to_session(said):
                said = await _ol.said_in_session_language(said)
            if said:
                return said[: _MAX_CHARS * 2]
    except Exception as e:  # noqa: BLE001
        logger.info(f"spoken_delivery: no composed line ({str(e)[:80]}) — the opening is said")
    return fallback


async def line(goal: str, summary: str, *, ok: bool = True, verdict: str = "", row: str = "",
               timeout: float = _TIMEOUT_S) -> str:
    """Speak the verdict first. A report alone never proves a declared action succeeded."""
    if not (summary or "").strip():
        return ""
    if verdict == "unverifiable" and ok:
        from nucleo.circuit.ending import words
        return words("circuit.unverifiable")
    receipt = receipt_of(row)
    if verdict == "unmet":
        return failed(receipt)
    if receipt and (said := sentence(receipt)):   # its door named the sentence: the ONE source of this ending, as the
        if said not in summary:                    # circuit wrote it on the row (`result`), never recomposed
            return _told(receipt)
        rest = summary[len(said):].strip() if summary.startswith(said) else ""   # a met end: the report after it, as
        return f"{said} {clipped(rest)}" if rest else summary                     # context, bounded (N9-met)
    # without the model (off, or late) a receipt still rules: its end's outcome sentence, never the clipped report
    fallback = (_told(receipt) if receipt else "") or clipped(summary)
    if not LIVE:
        return fallback
    return await _composed(_messages(goal, summary, ok, verdict, receipt), fallback, timeout)


def told(row: str) -> str:
    """One receipt sentence for the row, its spoken ending and later questions (N9)."""
    receipt = receipt_of(row)
    said = sentence(receipt) if receipt else ""
    from nucleo.circuit import ending
    if said and ending.of(row).get("why") == "stopped_after":     # INI-083 N20: done by its receipt, then HIS stop took what was left
        from i18n.langs import words
        said = f"{said} {words('circuit.stopped_after') or ''}".strip()
    return said


def result(row: str, verdict: str, report: str) -> tuple[str, str]:
    """Keep the receipt first and unchanged. Only a met end carries the report as context (N9)."""
    said = told(row)
    extra = str(report or "").strip()
    if not said or verdict != "met" or not extra or said in extra:
        return said, said
    return said, f"{said}\n\n{extra}"


def sentence(receipt: dict) -> str:
    """Format the named receipt sentence and up to three measured shortfalls."""
    from i18n.langs import words
    facts = receipt.get("facts") or {}
    met = receipt.get("verdict") == "met"
    key = str((facts.get("say") or {}).get("met" if met else "unmet") or "")
    line = str(words(key) or "").format(met=facts.get("met", ""), of=facts.get("of", "")) if key else ""
    left = [x for x in facts.get("left") or [] if x]
    return f"{line} {'; '.join(left[:3])}".strip() if line and left and not met else line


def failed(receipt: dict) -> str:
    """A failed check can report measured shortfalls, never a conflicting success."""
    from i18n.langs import words
    base = str(words("circuit.gave_up") or "")
    if receipt.get("verdict") != "unmet":
        return base
    left = [x for x in (receipt.get("facts") or {}).get("left") or [] if x]
    return f"{base} {sentence(receipt) or '; '.join(left[:3])}".strip()


def _told(receipt: dict) -> str:
    return sentence(receipt) or (failed(receipt) if receipt.get("verdict") == "unmet" else "")


async def matter(text: str, *, verdict: str = "", timeout: float = _TIMEOUT_S) -> str:
    """Speak a notice independently of the final outcome."""
    if not (text or "").strip():
        return ""
    if not LIVE:
        return clipped(text)
    return await _composed(_matter_messages(text, verdict), clipped(text), timeout)
