"""The answer half of the oracle: is the question ANSWERABLE from what the reader showed, as the case expects?

No turn model answers here: what the turn model says is the live tester's. The judge only reads what memory put in
front of it. A question whose right answer is to ask is never the judge's: the driver scores it by code (every
alternative visible, no row tied to one candidate), and whether the agent then asks is an action decision, measured
apart (`actions.py`).

The judge is the instrument, not the engine under test: it reads the question, exactly what the reader showed, the
expected answer, and gives one verdict. It never sees the case's steps, so it
cannot reward what memory did not show. Verdicts:

  correct — the shown memory answers as expected (other words are fine);
  stale   — it answers with something that WAS true and no longer is;
  wrong   — it answers with something that was never true, or about another person or thing;
  absent  — nothing shown answers it.

Two readings are fixed in its instruction, so the verdict does not depend on the judge's mood: a line read from a piece
(the reading WITH the pieces beside memory) is evidence like any memory line, and a kinship or role word is not a
person's name unless a shown line links the two.

A verdict is cached by (question, expected, shown text) WITHIN one repetition: a moment whose reader shows the same
text costs no second call there. The runner empties the cache between repetitions (`forget`), so a cell is
`unstable` when the judge itself changes its verdict on identical text, not only when the text changes. Same seat as the memory judge (`tests/memory/judge`): the `rem` task of the memory processor.
"""
from __future__ import annotations

import hashlib
import json

VERDICTS = ("correct", "stale", "wrong", "absent")

_SYSTEM = (
    "You judge the memory of a personal assistant at one moment. You get a QUESTION the user asked, the MEMORY the "
    "assistant was shown for it (verbatim) and the EXPECTED answer. Give ONE verdict:\n"
    "- correct: the memory answers as expected, in any words or language.\n"
    "- stale: the memory answers with something that was true before and has since changed.\n"
    "- wrong: the memory answers about the person or thing asked with something never true, or puts on a NAMED "
    "other person what the question asks about.\n"
    "- absent: nothing in the memory answers the question — including a memory that never names or links the person "
    "asked about.\n"
    "The memory shown may include lines read from the assistant's own widgets (an agenda entry, a contact card, a "
    "message it sent): each such line is evidence like any memory line.\n"
    "A kinship or role word (a sister-in-law, the neighbour, a boss) is not a person's name: it answers a question "
    "about a named person only when a shown line links that word to that person.\n"
    "Judge only what the memory shows, not what you know. Reply with JSON only."
)
_SCHEMA = '{"verdict": "correct|stale|wrong|absent", "why": "one sentence", "quote": "the line used"}'
_cache: dict[str, dict] = {}


def _key(question: str, expected: str, shown: str) -> str:
    return hashlib.sha256(json.dumps([question, expected, shown]).encode()).hexdigest()


def digest(shown: str) -> str:
    """The cell's fingerprint of what the reader showed (B2): two passes that showed the same text and disagree
    disagree in the JUDGE, never in memory."""
    return hashlib.sha256(shown.encode()).hexdigest()[:16]


def verdict(question: str, expected: str, shown: str) -> dict:
    """One verdict, cached. Fail-open to `absent` with `_error`, so a run never stops on the judge."""
    key = _key(question, expected, shown)
    if key in _cache:
        return dict(_cache[key], cached=True)
    from nucleo.memory_agent.processor import llm
    user = json.dumps({"question": question, "memory_shown": shown or "(nothing)", "expected": expected},
                      ensure_ascii=False, indent=1)
    content = llm.chat_sync("rem", _SYSTEM + "\n\nFormat:\n" + _SCHEMA, user, max_tokens=300, timeout=60.0)
    out = {"verdict": "absent", "why": "the judge did not answer", "quote": "", "_error": "no_content"}
    if content:
        try:
            got = json.loads(content[content.find("{"): content.rfind("}") + 1])
            if got.get("verdict") in VERDICTS:
                out = {k: got.get(k, "") for k in ("verdict", "why", "quote")}
            else:
                out = {**out, "why": f"verdict out of catalogue: {got.get('verdict')!r}", "_error": "catalogue"}
        except ValueError:
            out = {**out, "why": "unparseable", "_error": "unparseable", "_raw": content[:300]}
    if not out.get("_error"):
        _cache[key] = out
    return dict(out, cached=False)


def forget() -> None:
    """A fresh repetition: no verdict carried over from the last one."""
    _cache.clear()


def passes(v: str, should_ask: bool) -> bool:
    """`asks` (set by the driver's code) for a question that should ask; `correct` for the rest."""
    return v == ("asks" if should_ask else "correct")
