"""nucleo/workers/spoken_delivery.py — what a finished errand SAYS, as opposed to what it wrote.

Demo pass 36 (2026-09-29): the monitor errand's closing summary was read out verbatim — a full report with
headings and bold, in Spanish, into an English session — about two and a half minutes of monologue. The next
two replies waited behind it and came out a turn late. A worker writes its summary for the sheet and the
brain; it is not a line to speak. The result is already on screen, so the voice says what came of it, briefly,
in the language the personal agent was set up in — whatever language the worker happened to write in.

The line is composed by the same fast model the conversation uses (one call, bounded). If that call does not
come back in time, the voice says the summary's opening instead, clipped — never the whole report.
"""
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
    """The receipt row `row`'s end declares, written after that end was born: the end it rules and the facts its door
    wrote to be TOLD (`tell`: never ids or hashes) — or {}: then the verdict and the worker's report are said (N9)."""
    try:
        from nucleo.circuit import ledger, spec
        dw = (spec.of_task(row) or {}).get("done_when") if row else None
        slot = str((dw or {}).get(spec.RECEIPT) or "") if isinstance(dw, dict) else ""
        got = ledger.store().artifact_get(row, slot) if slot else None
        if not isinstance(got, dict) or spec.receipt_owed(row, dw):
            return {}
        end = spec.by_receipt(row, dw)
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
    # Demo pass 62, T1: «johnny, plan a five day trip…» was delivered as «Johnny, the three trip plans…» — the
    # errand opens with the ASSISTANT's name, and the composer took it for the person's.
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
    """A task MATTER is a notice, never an ending: it is passed on as it stands, in his language, and an act in it is
    said by its row's receipt with the SAME sentence the turn says acts by (`circuit.verdict.SAID`, CRIT-CT18)."""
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
    """The line a task that ended owes him, as the genome states it (`genesis.tasks.done_line`, Q-8): ONE short
    sentence that opens with «done:». His own rules may change it later; this is the factory row."""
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
    """The spoken line for a FINISHED errand — composed in the agent's language, or `clipped(summary)`. Only an
    ending is said through here: it carries the errand and the circuit's verdict — or, when its row `row` holds the
    receipt its end declares, that receipt, which rules the facts and the tone (INI-083 N9)."""
    if not (summary or "").strip():
        return ""
    receipt = receipt_of(row)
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
    """The sentence of the receipt row `row` holds, with its numbers, or "" (none, or its door named none): the ONE
    source of what the row says it did — its result (`circuit._close`), its spoken ending and its line in OPEN (N9)."""
    receipt = receipt_of(row)
    said = sentence(receipt) if receipt else ""
    if said and _stopped_after(row):     # INI-083 N20: done by its receipt, then HIS stop took what was left
        from i18n.langs import words
        said = f"{said} {words('circuit.stopped_after') or ''}".strip()
    return said


def _stopped_after(row: str) -> bool:
    from nucleo.circuit import ending
    return ending.of(row).get("why") == "stopped_after"


def result(row: str, verdict: str, report: str) -> tuple[str, str]:
    """(its receipt's sentence, the row's result): the sentence alone, whole — and on a MET end the worker's report after
    it, as context (INI-083 N9-met). Which of the two is right where they disagree is not read here (no reader of words
    decides it): the receipt is said first and never changed; what the report says is its playbook's (step REPORT)."""
    said = told(row)
    extra = str(report or "").strip()
    if not said or verdict != "met" or not extra or said in extra:
        return said, said
    return said, f"{said}\n\n{extra}"


def sentence(receipt: dict) -> str:
    """The sentence its door named for this end (`tell.say`, a key of that door's own), formatted with its facts, then
    what is left by its text; "" when the door named none."""
    from i18n.langs import words
    facts = receipt.get("facts") or {}
    met = receipt.get("verdict") == "met"
    key = str((facts.get("say") or {}).get("met" if met else "unmet") or "")
    line = str(words(key) or "").format(met=facts.get("met", ""), of=facts.get("of", "")) if key else ""
    left = [x for x in facts.get("left") or [] if x]
    return f"{line} {'; '.join(left[:3])}".strip() if line and left and not met else line


def _told(receipt: dict) -> str:
    """A receipt said without the model: its door's sentence (`sentence`). A door that named none: an unmet end is
    still said as unmet (`circuit.gave_up`), never the report; a met one gives "" and the report is said (R5)."""
    from i18n.langs import words
    if (line := sentence(receipt)) or receipt.get("verdict") == "met":
        return line
    left = [x for x in (receipt.get("facts") or {}).get("left") or [] if x]
    line = str(words("circuit.gave_up") or "")
    return f"{line} {'; '.join(left[:3])}".strip() if left else line


async def matter(text: str, *, verdict: str = "", timeout: float = _TIMEOUT_S) -> str:
    """A task matter as speech: the notice itself, in the agent's language, an act in it said by `verdict` — its row's
    receipt (`circuit.verdict.of_row`); a notice of no task has none and is said as it stands. Not an ending."""
    if not (text or "").strip():
        return ""
    if not LIVE:
        return clipped(text)
    return await _composed(_matter_messages(text, verdict), clipped(text), timeout)
