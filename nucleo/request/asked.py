"""nucleo/request/asked.py — did HE ask for this work? A bounded reader of his words (V2-950 urgent).

A remark started work in 8 of 12 runs: the door took the model's CALL as his order, and when the model was asked to
declare it in the call it declared the remark itself an order and quoted it as «his words». So the reading is not the
conversing model's: ONE call to the table's fast model, with no conversation and no tools, made only when the model
calls an act that starts work. It sees his literal words of this turn (and his sentence just before, so «for two» is
read with the request it completes), the act's fixed description and the host's own fields — NEVER the model's text
about the work — and answers one of three verdicts. Only `requested` starts work with
no question; anything else, or no answer, parks it as ONE offer and asks him once. The same reader shape reads a
partial answer later (P7): an instruction frozen in code, facts in, one closed verdict out.
"""
from __future__ import annotations

import time

from nucleo.request import note

#: the table's seat (`llm_routes`): the fast model of the small judges, reasoning off
SEAT = "asked"
REQUESTED, NOT_REQUESTED, UNCLEAR = "requested", "not_requested", "unclear"
VERDICTS = (REQUESTED, NOT_REQUESTED, UNCLEAR)
#: frozen before the bench (V2-950, encargo 44; his previous sentence added before re-measuring, follow-up (a); a
#: question about the ABILITY added after a «can you book…?» started a booking he had only asked about, re-measured):
#: changing it means measuring it again
INSTRUCTION = (
    "You read ONE thing: whether the person, in HIS WORDS below, asked the assistant to do THE WORK described.\n"
    "- requested: his words ask for it — an order, a request, or a question that asks for it («can you…?», "
    "«¿me buscas…?», «I need you to…»); or they are a short answer that completes a request he made in HIS "
    "PREVIOUS WORDS (how many, where, when, which one).\n"
    "- not_requested: he only remarks, complains, wonders aloud, or says how he feels or how something looks; "
    "nothing in his words asks the assistant to act. His previous words never turn a remark into a request.\n"
    "- unclear: you cannot tell; or he only asks whether the assistant CAN do that kind of work or whether it is "
    "POSSIBLE («¿tienes posibilidad de…?», «¿eres capaz de…?», «¿se puede…?», «is it possible for you to…?»), or "
    "asks «can you…?» about the work in general without saying what exactly to do now: that asks about the ability, "
    "it does not order the work.\n"
    "Judge only his words, in any language. Answer with exactly one word: requested, not_requested or unclear.")
#: how far back his previous sentence still belongs to this exchange
BEFORE_S = 180.0
#: what each act that starts work does, said the same way every time: the reader never sees the model's own text
WORK = {
    "start_task": "start a piece of work for him: search, compare, book, buy, write, send or do something on his behalf",
    "build_widget": "build a new widget on his screen",
    "change_widget": "change the code or the look of his widget «{widget}»",
}
TIMEOUT_S = 4.0


def _model(system: str, user: str) -> str:
    from nucleo.memory_agent.processor import llm
    return llm.chat_sync(SEAT, system, user, max_tokens=8, temperature=0.0, timeout=TIMEOUT_S) or ""


_ask = _model       # the seam: the suite keeps the reader offline by replacing THIS name (`tests/conftest.py`)


def _before(said: str) -> str:
    """His sentence just before this turn, inside `BEFORE_S` (`nucleo/his_words`, his turns with their time), "" for
    none: a short answer («for two») is read with the request it completes."""
    from nucleo import his_words
    turns = [t for t in his_words.since(time.time() - BEFORE_S) if " ".join(t.split()) != said]
    return turns[-1] if turns else ""


def read(words: str, act: str, widget: str = "") -> str:
    """The verdict on his `words` for `act` (a key of WORK), with the host's `widget` when it names one. `unclear`
    when his words are empty or the reader does not answer one of the three: never a start by default."""
    said = " ".join(str(words or "").split())
    if not said or act not in WORK:
        return UNCLEAR
    t0 = time.monotonic()
    got = ""
    try:
        prior = _before(said)
        got = _ask(INSTRUCTION, (f"HIS PREVIOUS WORDS: «{prior[:300]}»\n" if prior else "")
                   + f"HIS WORDS (this turn): «{said[-600:]}»\nTHE WORK: {WORK[act].format(widget=widget or '?')}")
    except Exception as e:  # noqa: BLE001 — a reader that fails decides nothing: the work is offered, never started
        note(e)
    verdict = next((v for v in VERDICTS if v == got.strip().strip(".").lower()), UNCLEAR)
    try:
        from voice.observer import emit
        emit("task", f"🧭 did he ask? {verdict}", role="system", text=said[:160],
             extra={"cat": "conversation", "act": act, "asked": verdict, "ms": int((time.monotonic() - t0) * 1000)})
    except Exception as e:  # noqa: BLE001
        note(e)
    return verdict
