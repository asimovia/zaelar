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
  · `class`     — the failure class it probes (identity, update, temporal, ambiguity, mixed-domain, cut, person,
                  day, told, …); `converted` for the bot's questions, which measure recall only;
  · `answer_at` — the expected answer at a moment where it is no longer the first one (the lunch is past at M5);
  · `unmeasurable_at` — moments with no expected answer at all («on Friday» 40 days later names another Friday):
                  not measured, out of the totals;
  · `points_to` — `<widget>.<collection>`: a piece OWNS the answer, so memory must point to it and never state it
                  (V2-967-T5); scored by code, with its cause in `points_to_why`;
  · `pieces`    — the widgets the turn model may read for it (`read_widget` with the question): read beside memory,
                  scored apart as a CEILING, never mixed into the memory number.

A step whose `say` is empty is his hand on a card: it acts, and no spoken turn reaches memory.
A step that ACTS (`act`) is a whole turn: his words go through the record port like any step AND the act goes
through the piece's door — the distiller reads his words too, so the same fact may land twice, and that is measured.
`act` names `widget`, `action`, `payload` and `payload_by`: `hand` when written by hand, or the id of the real-model
turn it was captured from. A date in a payload may be relative (`+3d`, the day the step is delivered plus three).
A send (`mensajeria.send_to`) also carries `echo`: what its connector answers through the real seam — `sent`,
`queued` (nothing comes back), `failed`, or `other` (sent, but to another chat: `echo_to` names the book entry).

A case file is JSON in `cases/`, frozen; its `hand` says who wrote it (converted, hand, openai) and `brief` the
abstract brief another hand wrote it from, so a reader can tell the generator's assumptions from the case's.
"""
from __future__ import annotations

import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
CASES = HERE / "cases"
MOMENTS = ("M1", "M2", "M3", "M4", "M5", "M6")   # before the distiller ends · after capture · short sleep · long
#                                                  sleep · 10 days later · 40 days later
ECHOES = ("sent", "queued", "failed", "other")
PAYLOAD_BY_HAND = "hand"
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
    for st in case["steps"]:
        act = st.get("act")
        if act is None:
            continue
        if not all(act.get(k) for k in ("widget", "action", "payload_by")) or not isinstance(act.get("payload"), dict):
            raise CaseError(f"{case['id']}/{st['id']}: an act names widget, action, payload and payload_by")
        if act["action"] == "send_to" and act.get("echo") not in ECHOES:
            raise CaseError(f"{case['id']}/{st['id']}: a send declares its echo, one of {ECHOES}")
        if act.get("echo") == "other" and act.get("echo_to") not in book:
            raise CaseError(f"{case['id']}/{st['id']}: an echo to another chat names its book entry")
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
        if q.get("points_to") and ("." not in str(q["points_to"]) or not q.get("points_to_why")):
            raise CaseError(f"{where}: `points_to` names `<widget>.<collection>` and its cause (`points_to_why`)")
        if not str(q.get("answer") or "").strip():
            raise CaseError(f"{where}: no expected answer")
        moments = set(q.get("answer_at") or {}) | set(q.get("unmeasurable_at") or [])
        if moments - set(MOMENTS):
            raise CaseError(f"{where}: a moment that is not one of {MOMENTS}: {sorted(moments - set(MOMENTS))}")
    return case


def load(names: list[str] | None = None) -> list[dict]:
    """The frozen cases, by file stem (all when None, none when empty), each checked."""
    files = sorted(CASES.glob("*.json"))
    if names is not None:
        files = [f for f in files if f.stem in names]
    return [check(json.loads(f.read_text(encoding="utf-8"))) for f in files]
