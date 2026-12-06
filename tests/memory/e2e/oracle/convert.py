"""Turn a bot corpus (`tests/memory/e2e/bot/cases*.py`) into an oracle diary: same inputs, new oracle.

The bot's question said «this word is in that layer». The oracle keeps what he said and asks what memory owes him:
  · every step he speaks (`save`, `extract`, `turn`) becomes a dialogue step with its own id;
  · `want` becomes the expected answer, and its evidence the steps that SAID it (each such step is one acceptable
    set: any of them grounds the answer). A want no earlier step said leaves the question without evidence, and
    the converter drops it with its reason in `dropped`, so nothing is scored against an anchor nobody gave;
  · `not_want` (a superseded value) goes into the expected answer as what it must no longer say — the judge's
    `stale` verdict — and the steps that said it into `superseded`, for a reader reviewing the case.
Every converted question is of class `converted`: it finds its evidence by the bot's anchor word, so it inherits that
oracle's blindness and measures RECALL only — never identity, role or relation, which only the cases written by hand
measure. The bot's dimension stays in `dim`.
Other step kinds (connectors, scale, forget…) probe other doors and stay in the bot; they are listed in `skipped`.
The written JSON is frozen and reviewed: a reader corrects a question by hand in the file, never in this code.

    ./.venv/bin/python -m tests.memory.e2e.oracle.convert cases4 bot-v4
"""
from __future__ import annotations

import importlib
import json
import sys
import unicodedata

from . import schema

SPOKEN = ("save", "extract", "turn")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or ""))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def convert(module: str, cid: str) -> dict:
    cases = importlib.import_module(f"tests.memory.e2e.bot.{module}").CASES
    steps, questions, skipped, dropped = [], [], {}, []
    for i, c in enumerate(cases):
        t = c.get("t")
        if t in SPOKEN:
            steps.append({"id": f"s{len(steps) + 1:03d}", "say": c.get("text") or c.get("op") or "",
                          "answer": c.get("hb", ""), "bot": i})
        elif t == "query" and steps:
            want = [w for w in c.get("want") or [] if str(w).strip()]
            said = [s["id"] for s in steps if want and all(_norm(w) in _norm(s["say"]) for w in want)]
            said = said or [s["id"] for s in steps if any(_norm(w) in _norm(s["say"]) for w in want)]
            if not said:
                dropped.append({"bot": i, "q": c.get("q"), "why": f"no earlier step said {want}"})
                continue
            gone = c.get("not_want") or []
            answer = " · ".join(want) + (f" (no longer: {' · '.join(gone)})" if gone else "")
            old = [s["id"] for s in steps if any(_norm(w) in _norm(s["say"]) for w in gone)]
            questions.append({"id": f"q{len(questions) + 1:03d}", "after": steps[-1]["id"], "ask": c["q"],
                              "answer": answer, "evidence": [[s] for s in said], "class": "converted",
                              "dim": c.get("dim") or "", **({"superseded": old} if old else {}),
                              "note": c.get("note", ""), "bot": i})
        else:
            skipped[t] = skipped.get(t, 0) + 1
    lang = "es"
    return schema.check({"id": cid, "lang": lang, "hand": "converted", "origin": f"tests/memory/e2e/bot/{module}.py",
                         "steps": steps, "questions": questions, "skipped": skipped, "dropped": dropped})


def main() -> int:
    module, cid = sys.argv[1], sys.argv[2]
    out = convert(module, cid)
    (schema.CASES / f"{cid}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{cid}: {len(out['steps'])} steps, {len(out['questions'])} questions, dropped {len(out['dropped'])}, "
          f"skipped {out['skipped']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
