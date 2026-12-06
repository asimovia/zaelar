"""The oracle's case format: what a person says, and what memory owes him after (INI-083, data design step 0).

A case is a DIARY: ordered steps (what he says, and what the agent answered), an optional address book seeded before
the first step, and questions asked at a step. A question never names a pill or a layer. It declares:

  · `answer`    — the expected answer, in words, for the judge (the instrument, not the engine under test);
  · `evidence`  — the ACCEPTABLE sets of source steps: the answer is grounded when every step of ONE set is visible.
                  Lineage, not an exact id: any pill distilled from those steps counts, and so does their dialogue row;
  · `forbidden` — bindings that must never exist: a row from step `step` tied (`meta.contact_id`) to book entry `to`;
  · `should_ask`— the right answer is to ask (two people fit, the turn did not say which). Then `evidence` holds the
                  ALTERNATIVES, and grounded means every alternative is visible, so the reader can see the doubt;
  · `superseded`— steps whose value the answer must no longer give as current (a correction);
  · `class`     — the failure class it probes (identity, update, temporal, ambiguity, mixed-domain, cut, …);
                  `converted` for the bot's questions, which measure recall only.

A case file is JSON in `cases/`, frozen; its `hand` says who wrote it (converted, hand, openai) and `brief` the
abstract brief another hand wrote it from, so a reader can tell the generator's assumptions from the case's.
"""
from __future__ import annotations

import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
CASES = HERE / "cases"
MOMENTS = ("M1", "M2", "M3", "M4")       # before the distiller ends · after capture · short sleep · long sleep
HANDS = ("converted", "hand", "openai")


class CaseError(ValueError):
    """A case that cannot be measured as written."""


def check(case: dict) -> dict:
    """The case itself, or CaseError naming what is wrong: every reference points at a step or a book entry."""
    for key in ("id", "lang", "hand", "steps", "questions"):
        if key not in case:
            raise CaseError(f"{case.get('id', '?')}: missing {key}")
    if case["hand"] not in HANDS:
        raise CaseError(f"{case['id']}: hand {case['hand']!r} is not one of {HANDS}")
    steps = [s["id"] for s in case["steps"]]
    if len(set(steps)) != len(steps):
        raise CaseError(f"{case['id']}: repeated step id")
    book = {b["key"] for b in case.get("book", [])}
    for q in case["questions"]:
        where = f"{case['id']}/{q.get('id')}"
        if q.get("after") not in steps:
            raise CaseError(f"{where}: `after` names no step")
        upto = steps[: steps.index(q["after"]) + 1]
        for alt in q.get("evidence", []):
            if not alt or any(s not in upto for s in alt):
                raise CaseError(f"{where}: an evidence set names a step not said yet: {alt}")
        for f in q.get("forbidden", []):
            if f.get("step") not in steps or f.get("to") not in book:
                raise CaseError(f"{where}: forbidden binding {f} names no step or book entry")
        if any(s not in upto for s in q.get("superseded", [])):
            raise CaseError(f"{where}: a superseded step not said yet")
        if q.get("should_ask") and len(q.get("evidence", [])) < 2:
            raise CaseError(f"{where}: a question that should ask needs two alternatives")
        if not str(q.get("answer") or "").strip():
            raise CaseError(f"{where}: no expected answer")
    return case


def load(names: list[str] | None = None) -> list[dict]:
    """The frozen cases, by file stem (all when None, none when empty), each checked."""
    files = sorted(CASES.glob("*.json"))
    if names is not None:
        files = [f for f in files if f.stem in names]
    return [check(json.loads(f.read_text(encoding="utf-8"))) for f in files]
