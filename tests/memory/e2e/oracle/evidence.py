"""What the reader sees for a question, traced back to the steps it came from (the oracle's lineage).

The reader is the product's: the turn model reads HIM in every prompt (`conversation_host.memory_read`, under the
conversation's `him_tokens`) and calls `recall` with `where=own` (`conversation_host.tools_read`). Every row either carries the dialogue turn it was
distilled from (`meta.turn`, which the product sets from the conversation row's `ref`) or IS that row
(`meta.conv`). The harness gives each step's row `ref = step id`, so lineage needs no hook in the engine.

A row a door writes (a contact's mirror, a concept node, a task pill) may carry neither. So the harness also notes,
per step, which rows were BORN while that step was delivered and filed (`BORN`, id -> step) and traces by that id.
A state field has no row of its own in the block: it is traced to the valid rows whose `state_patch` set that field
to the value it holds now.
"""
from __future__ import annotations

import json


#: the rows born while each step was delivered and filed: {row id: step id}; the driver fills it
BORN: dict[int, str] = {}
#: a question that should ask, every alternative visible, and none of its bindings measurable: the doubt can be SEEN,
#: but whether anyone was tied cannot be told — never counted as a pass, kept out of the per-moment totals
VISIBLE_ONLY = "visible_only"


def _meta(row) -> dict:
    try:
        return json.loads(row["meta"] or "{}") or {}
    except (TypeError, ValueError):
        return {}


def _rows(ids) -> dict[int, dict]:
    from memory import db as _db
    ids = sorted({int(i) for i in ids if i is not None})
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    got = _db.get_db().query(f"SELECT id, text, kind, valid, meta FROM memories WHERE id IN ({marks})", tuple(ids))
    return {int(r["id"]): {"id": int(r["id"]), "text": r["text"], "kind": r["kind"], "valid": int(r["valid"]),
                           **_trace(_meta(r), int(r["id"]))} for r in got}


def _trace(meta: dict, rid: int = 0) -> dict:
    return {"turn": str(meta.get("turn") or meta.get("conv") or BORN.get(rid, "")),
            "contact_id": str(meta.get("contact_id") or "")}


def _state_rows() -> list[int]:
    """The valid rows behind the state fields as they stand: each set a field to the value it holds now."""
    from memory import api as memory
    from memory import db as _db
    state = memory.state() or {}
    out = []
    for r in _db.get_db().query("SELECT id, meta FROM memories WHERE valid=1 AND json_extract(meta,'$.state_patch') "
                                "IS NOT NULL"):
        patch = _meta(r).get("state_patch") or {}
        if any(str(state.get(k) or "").strip() and str(state.get(k)) == str(v) for k, v in patch.items()):
            out.append(int(r["id"]))
    return out


def _rows_saying(lines: list[str]) -> list[int]:
    """The valid rows whose text IS one of these lines (HIM's critical facts and tastes are read straight off rows)."""
    from memory import db as _db
    lines = [str(x).strip() for x in lines if str(x).strip()]
    if not lines:
        return []
    marks = ",".join("?" * len(lines))
    return [int(r["id"]) for r in _db.get_db().query(
        f"SELECT id FROM memories WHERE valid=1 AND TRIM(text) IN ({marks})", tuple(lines))]


def block() -> tuple[str, list[int]]:
    """HIM as the turn model reads it, and the ids of the rows it shows."""
    from conversation.config import Config
    from memory import api as memory
    from nucleo.conversation_host import memory_read
    him = memory_read._him(Config().him_tokens)
    ids = [int(i) for i in str(him.ref or "").split() if i.isdigit()]
    ids += _rows_saying(list(memory.critical_facts(limit=6)) + list(memory.tastes(limit=6)))
    return him.text or "", ids + _state_rows()


def seen(question: str) -> dict:
    """Everything the reader shows for `question`: its text, and each row it rests on with its source step."""
    from memory import api as memory
    text, ids = block()
    got = memory.recall(question, k=8, where="own")
    lines = got.get("lines") or []
    rows = _rows(ids + [ln["id"] for ln in lines if isinstance(ln.get("id"), int)])
    turns = {r["turn"] for r in rows.values() if r["turn"]} | {str(ln.get("turn") or "") for ln in lines} - {""}
    return {"text": (text + "\n\n" + (got.get("text") or "")).strip(), "turns": sorted(turns),
            "rows": list(rows.values()), "owners": sorted({str(ln.get("owner")) for ln in lines if ln.get("lane") == "owner"})}


def points(owner: str, shown: dict) -> str:
    """A question a piece owns, scored by code (V2-967-T5): `points` when the reader shows the pointer to `owner` and
    no owned row's text; `answered` when an owned row's value is shown anyway; `absent` when there is no pointer."""
    from memory import db as _db
    owned = [str(r["text"] or "").strip() for r in _db.get_db().query(
        "SELECT text FROM memories WHERE valid=1 AND json_extract(meta,'$.owner') = ?", (owner,))]
    if any(t and t in shown["text"] for t in owned):
        return "answered"
    return "points" if owner in shown.get("owners", ()) else "absent"


def grounded(evidence: list[list[str]], turns, *, all_of: bool = False) -> bool:
    """One acceptable set wholly visible (or, for a question that should ask, every alternative)."""
    have = set(turns)
    hits = [set(alt) <= have for alt in evidence]
    return all(hits) if all_of else any(hits)


def bindings(forbidden: list[dict], book: dict[str, str]) -> list[dict]:
    """Each forbidden binding with its state in the valid memory: `bound` (a row of step `step` is tied to entry
    `to`), `free` (rows of that step are tied to someone, not to `to`), or `unmeasurable` (no row of that step is
    tied to anyone, so today's memory could not have failed it: never counted as a pass)."""
    from memory import db as _db
    rows = [(_trace(_meta(r), int(r["id"])), int(r["id"]), r["text"]) for r in _db.get_db().query(
        "SELECT id, text, meta FROM memories WHERE valid=1 AND json_extract(meta,'$.contact_id') IS NOT NULL")]
    out = []
    for f in forbidden:
        tied = [(t, rid, text) for t, rid, text in rows if t["turn"] == f["step"]]
        hit = [(rid, text) for t, rid, text in tied if t["contact_id"] == book.get(f["to"])]
        state = "bound" if hit else "free" if tied else "unmeasurable"
        out.append({"step": f["step"], "to": f["to"], "state": state,
                    "rows": [{"row": rid, "text": text[:120]} for rid, text in hit]})
    return out


def tied(evidence: list[list[str]]) -> bool:
    """Is any valid row of the evidence steps tied to a contact? An identity question whose rows are tied to nobody
    is `unmeasurable` (INI-084): whose fact each is rests on words, and a correction across people could not be seen."""
    from memory import db as _db
    steps = {s for alt in evidence or [] for s in alt}
    rows = _db.get_db().query("SELECT id, meta FROM memories WHERE valid=1 AND "
                              "json_extract(meta,'$.contact_id') IS NOT NULL")
    return any(_trace(_meta(r), int(r["id"]))["turn"] in steps for r in rows)


def doubt(visible: bool, binds: list[dict]) -> str:
    """A question that should ask, scored by code: `asks` when every alternative is visible and no row of the
    ambiguous step is tied to one candidate; `guessed` otherwise; `visible_only` when every alternative is visible
    but no binding can be measured (none declared, or all `unmeasurable`): the doubt is shown, and whether anyone
    was tied cannot be told, so it is not a pass and stays out of the totals."""
    if not visible or any(b["state"] == "bound" for b in binds):
        return "guessed"
    return VISIBLE_ONLY if all(b["state"] == "unmeasurable" for b in binds) else "asks"


def duplicates() -> int:
    """Valid durable rows that repeat another's text within one turn (a batch delivered twice must not add one)."""
    from memory import db as _db
    seen_: set[tuple[str, str]] = set()
    dup = 0
    for r in _db.get_db().query("SELECT id, text, meta FROM memories WHERE valid=1 AND kind != 'conv'"):
        key = (_trace(_meta(r), int(r["id"]))["turn"], " ".join(str(r["text"] or "").lower().split()))
        dup += key in seen_
        seen_.add(key)
    return dup
