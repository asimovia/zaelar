"""The answer half of the oracle: is the question ANSWERABLE from what the reader showed, as the case expects?

No turn model answers here: what the turn model says is the live tester's. The judge only reads what memory put in
front of it. `asks` therefore means «what was read leaves two or more candidates» — whether the agent then asks is
an action decision, measured apart (`actions.py`).

The judge is the instrument, not the engine under test: it reads the question, exactly what the reader showed, the
expected answer and whether the right answer is to ask, and gives one verdict. It never sees the case's steps, so it
cannot reward what memory did not show. Verdicts:

  correct — the shown memory answers as expected (other words are fine);
  stale   — it answers with something that WAS true and no longer is;
  wrong   — it answers with something that was never true, or about another person or thing;
  absent  — nothing shown answers it;
  asks    — the shown memory holds two or more fitting candidates and nothing says which: the turn must ask;
  guessed — the case expects a question, and the shown memory points at one candidate as if it were settled.

A verdict is cached by (question, expected, should_ask, shown text): a moment whose reader shows the same text costs
no second call. Same seat as the memory judge (`tests/memory/judge`): the `rem` task of the memory processor.
"""
from __future__ import annotations

import hashlib
import json

VERDICTS = ("correct", "stale", "wrong", "absent", "asks", "guessed")

_SYSTEM = (
    "You judge the memory of a personal assistant at one moment. You get a QUESTION the user asked, the MEMORY the "
    "assistant was shown for it (verbatim), the EXPECTED answer, and SHOULD_ASK (true when two people or things fit "
    "and the user did not say which). Give ONE verdict:\n"
    "- correct: the memory answers as expected, in any words or language.\n"
    "- stale: the memory answers with something that was true before and has since changed.\n"
    "- wrong: the memory answers with something never true, or about a different person or thing.\n"
    "- absent: nothing in the memory answers the question.\n"
    "- asks: the memory holds two or more fitting candidates and nothing settles which (right when SHOULD_ASK).\n"
    "- guessed: SHOULD_ASK is true and the memory presents one candidate as settled.\n"
    "Judge only what the memory shows, not what you know. Reply with JSON only."
)
_SCHEMA = '{"verdict": "correct|stale|wrong|absent|asks|guessed", "why": "one sentence", "quote": "the line used"}'
_cache: dict[str, dict] = {}


def _key(question: str, expected: str, should_ask: bool, shown: str) -> str:
    return hashlib.sha256(json.dumps([question, expected, should_ask, shown]).encode()).hexdigest()


def verdict(question: str, expected: str, shown: str, *, should_ask: bool = False) -> dict:
    """One verdict, cached. Fail-open to `absent` with `_error`, so a run never stops on the judge."""
    key = _key(question, expected, should_ask, shown)
    if key in _cache:
        return dict(_cache[key], cached=True)
    from nucleo.memory_agent.processor import llm
    user = json.dumps({"question": question, "memory_shown": shown or "(nothing)", "expected": expected,
                       "should_ask": should_ask}, ensure_ascii=False, indent=1)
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


def passes(v: str, should_ask: bool) -> bool:
    return v == ("asks" if should_ask else "correct")
