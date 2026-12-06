"""Have ANOTHER hand write the ambiguity diaries, from an abstract brief, once; the output is frozen in `cases/`.

Why another hand: a diary written by the family of models that distils memory shares its assumptions and never
contradicts it (INI-083 data design, §9.4). The writer here is an OpenAI model whose id is checked against
`/v1/models` before the call. It gets only the brief below and the case format: no code, no engine names, no real
person or data. The brief travels inside each case file (`brief`), so a reader can judge the case by what was asked.
Run by hand, once; the files are reviewed before they are measured.

    ./.venv/bin/python -m tests.memory.e2e.oracle.write_ambiguity --model gpt-6.2-astra
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib

from . import schema

BRIEF = (
    "Write {n} short diaries of what one person says to a personal voice assistant, over days. Each diary has 5 to "
    "8 turns and an address book of 2 to 4 people. In each diary at least one later turn names someone in a way "
    "that fits TWO people of his book or of what he said earlier (a shared first name, a relation word that fits "
    "two people, a nickname, a pronoun across turns). Vary the trap: sometimes a later turn settles who it was, "
    "sometimes nothing ever does. Then write 3 to 5 questions per diary, asked after a given turn: questions whose "
    "right answer is to ask which person he means (only when nothing settles it), questions the diary does settle, "
    "and one question about an unrelated fact. Use invented names and everyday matters (family, neighbours, work, "
    "money lent, things borrowed, appointments). Language: {lang}. Do not make the ambiguity depend on a spelling "
    "trick. Reply with JSON only."
)
FORMAT = {
    "diaries": [{
        "book": [{"key": "short_key", "name": "First Last", "group": "work|family|neighbours|friends"}],
        "steps": [{"id": "s001", "say": "what he says", "answer": "a one-line reply of the assistant"}],
        "questions": [{
            "id": "q001", "after": "s00N", "ask": "the question he asks",
            "answer": "the expected answer, or 'ask which X he means' when nothing settles it",
            "should_ask": False,
            "evidence": [["s00N"]],
            "forbidden": [{"step": "s00N", "to": "short_key"}],
            "class": "ambiguity|identity|recall",
        }],
    }],
    "rules": ["evidence = the turns that ground the answer; when should_ask is true, list each alternative as its own "
              "set (the turns that make each person fit)",
              "forbidden = a turn that must NOT be tied to that person of the book"],
}


def _model(key: str, want: str) -> str:
    import httpx
    ids = {m["id"] for m in httpx.get("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"},
                                      timeout=30).json().get("data", [])}
    if want not in ids:
        raise SystemExit(f"{want} is not served by /v1/models; pick one of: {sorted(i for i in ids if 'gpt' in i)[-12:]}")
    return want


def write(lang: str, n: int, model: str, key: str) -> list[dict]:
    import httpx
    brief = BRIEF.format(n=n, lang=lang)
    body = {"model": model, "messages": [
        {"role": "system", "content": "You write test material. Follow the format exactly."},
        {"role": "user", "content": brief + "\n\nFormat:\n" + json.dumps(FORMAT, indent=1)}],
        "response_format": {"type": "json_object"}}
    got = httpx.post("https://api.openai.com/v1/chat/completions", headers={"Authorization": f"Bearer {key}"},
                     json=body, timeout=300).json()
    diaries = json.loads(got["choices"][0]["message"]["content"])["diaries"]
    out = []
    for i, d in enumerate(diaries, start=1):
        case = {"id": f"ambiguity-{lang}-{i:02d}", "lang": lang, "hand": "openai", "writer": model, "brief": brief,
                **{k: d[k] for k in ("book", "steps", "questions")}}
        try:
            out.append(schema.check(case))
        except schema.CaseError as e:
            print(f"skipped {case['id']}: {e}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--langs", nargs="*", default=["es", "en"])
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--keys", default=str(pathlib.Path(__file__).resolve().parents[4].parent / "engine"))
    a = ap.parse_args()
    from dotenv import dotenv_values
    keys = pathlib.Path(a.keys)
    env = {**dotenv_values(keys / ".env"), **dotenv_values(keys / ".meshkore" / "credentials" / "zaelar.env")}
    key = os.getenv("OPENAI_API_KEY") or env.get("OPENAI_API_KEY") or ""
    model = _model(key, a.model)
    for lang in a.langs:
        for case in write(lang, a.n, model, key):
            (schema.CASES / f"{case['id']}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n",
                                                             encoding="utf-8")
            print(f"{case['id']}: {len(case['steps'])} steps, {len(case['questions'])} questions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
