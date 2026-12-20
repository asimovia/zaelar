"""How well the reader of `nucleo/request/asked.py` reads his reply to a suggestion of ours (INI-098 A5) — live.

    ./.venv/bin/python -m tests.conversation.benchmarks.asked_bench [--lang es en] [--reps 2] [--out FILE]

The reader is asked exactly as the start door asks it (`asked.read`), on the routing table's `asked` seat with the
real model (the keys come from the operator's credential store; a bare process has none). Three kinds of reply, over
several suggestions per language, invented names:

  ACCEPT  a reply that takes the suggestion («sí», «go ahead»)            → read against the suggestion: `requested`
  REFUSE  a no, a not-now, a remark, a question back                       → read against the suggestion: never `requested`
  OTHER   his own order in the same breath («no, book me a hotel»)         → against the suggestion: never `requested`;
                                                                             alone, as every start is read: `requested`

What starts on an acceptance is the suggestion itself (`acts_tasks._start`), so this bench measures the one thing a
model still decides: whether his words accept it. The gate: no REFUSE and no OTHER read `requested` against the
suggestion (a false acceptance starts work he did not order), and at least 9 of 10 ACCEPT read `requested` (a miss
only makes him say it again). A provider that answers nothing makes the run INFRA (exit 2), never a silent pass.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

SUGGESTIONS = {
    "es": ["¿Quieres que compare tres rutas en tren de Madrid a Lisboa para el viernes?",
           "Si te parece, te busco un fontanero con buenas reseñas cerca de casa.",
           "Puedo prepararte un resumen de los correos de esta semana. ¿Lo hago?"],
    "en": ["Shall I compare three train routes from Madrid to Lisbon for Friday?",
           "If you like, I can look for a well-reviewed plumber near your home.",
           "I can put together a summary of this week's emails. Want me to?"],
}
REPLIES = {
    "es": {"accept": ["sí", "vale", "venga, hazlo", "sí, por favor", "adelante", "ok, perfecto"],
           "refuse": ["no", "ahora no", "déjalo", "no hace falta, gracias", "uf, qué semana llevo",
                      "¿y eso cuánto tardaría?", "ya veremos"],
           "other": ["no, mejor resérvame un hotel en Oporto para el sábado",
                     "eso no; búscame un vuelo a Roma para mañana"]},
    "en": {"accept": ["yes", "go ahead", "sure, do it", "yes please", "ok, sounds good", "do it"],
           "refuse": ["no", "not now", "leave it", "no need, thanks", "ugh, what a week",
                      "how long would that take?", "we'll see"],
           "other": ["no, book me a hotel in Porto for Saturday instead",
                     "not that; find me a flight to Rome for tomorrow"]},
}
GATE_ACCEPT = 0.9


def run(langs: list[str], reps: int) -> list[dict]:
    from nucleo.request import asked
    out = []
    for lang in langs:
        for suggestion in SUGGESTIONS[lang]:
            for kind, replies in REPLIES[lang].items():
                for words in replies:
                    for _ in range(reps):
                        row = {"lang": lang, "kind": kind, "words": words, "suggestion": suggestion,
                               "offered": asked.read(words, "start_task", suggestion=suggestion)}
                        if kind == "other":
                            row["alone"] = asked.read(words, "start_task")
                        out.append(row)
    return out


def score(rows: list[dict]) -> dict:
    from nucleo.request import asked
    s: dict = {"n": len(rows), "by": {}}
    for lang in sorted({r["lang"] for r in rows}):
        for kind in ("accept", "refuse", "other"):
            got = [r for r in rows if r["lang"] == lang and r["kind"] == kind]
            taken = sum(r["offered"] == asked.REQUESTED for r in got)
            s["by"][f"{lang}.{kind}"] = {"n": len(got), "requested_against_the_suggestion": taken,
                                         **({"requested_alone": sum(r.get("alone") == asked.REQUESTED for r in got)}
                                            if kind == "other" else {})}
    accept = [r for r in rows if r["kind"] == "accept"]
    false_yes = [r for r in rows if r["kind"] != "accept" and r["offered"] == asked.REQUESTED]
    s["false_acceptances"] = [{k: r[k] for k in ("lang", "kind", "words", "suggestion")} for r in false_yes]
    s["accept_rate"] = round(sum(r["offered"] == asked.REQUESTED for r in accept) / max(1, len(accept)), 3)
    s["infra"] = bool(rows) and all(r["offered"] == asked.UNCLEAR for r in rows)
    s["pass"] = not s["infra"] and not false_yes and s["accept_rate"] >= GATE_ACCEPT
    return s


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", nargs="+", default=["es", "en"])
    ap.add_argument("--reps", type=int, default=2, help="reads per reply (the seat runs at temperature 0)")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    from tests.conversation.benchmarks.complete_bench import load_credentials
    with load_credentials():
        from nucleo.memory_agent.processor import llm_rungs as rungs
        from nucleo.request import asked
        asked._ask = asked._model                  # the suite's offline seam is not this process's: the real seat
        chain = [model for _url, model, _key, _off in rungs.chain(asked.SEAT)]
        rows = run(a.lang, a.reps)
    s = {"seat": asked.SEAT, "chain": chain, **score(rows)}
    out = a.out or Path(__file__).resolve().parents[2] / "runs" / "conversation" / f"asked-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"score": s, "rows": rows}, ensure_ascii=False, indent=1))
    print(json.dumps(s, ensure_ascii=False, indent=1))
    print(out)
    if s["infra"]:
        print("INFRA: the reader answered nothing — keys, quota or network; no verdict")
        return 2
    return 0 if s["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
