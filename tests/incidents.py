"""The testing INCIDENTS inbox — where every red a test finds is written down for a developer (V2-780).

The operator's rule (2026-10-02): *tests diagnose and evaluate; they never fix*. A failure is marked, kept as
an incident — one task in ONE initiative — and a developer drains them one by one. So this module only WRITES
tasks; nothing here touches product code, and nothing here closes a task (closing is the developer's, after
the task's «Done when» is green).

One task per KEY (a test node id, a use case id): the first occurrence creates task `T<n>` (module `tester`,
the key in its `key` field); a repeat on an OPEN task appends one dated line under «Occurrences» instead of
opening a duplicate. A key whose task is closed and fails again gets a NEW task that cites the old one — a
regression is a new incident, not a reopened diary.

The tasks live in the engine's project notes (`.meshkore/`, a MeshKore project database local to the
maintainer's machine; never in this repository) and are written only through its own tool. Where the notes are
absent (a public clone) filing is a no-op that says so.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from tests.notes import Notes, notes_root

ENGINE = Path(__file__).resolve().parent.parent
PROJECT = notes_root()                 # the folder holding `.meshkore/` (tests point it at a scratch project)
MODULE = "tester"
INITIATIVE = "V2-780"
CLOSED = ("done", "cancelled")

_ID = re.compile(r"^T(\d+)$")


def available() -> bool:
    return Notes(PROJECT, "test-incidents").available()


def _call(*argv: str):
    return Notes(PROJECT, "test-incidents").call(*argv)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "incident"


def _next_number(tasks: list[dict]) -> int:
    """Highest `T<n>` across EVERY task + 1 — the numbering is global (tasks of all modules share it)."""
    return max((int(m.group(1)) for t in tasks if (m := _ID.match(t["id"]))), default=0) + 1


def find(key: str) -> list[dict]:
    """Every task filed under `key`, oldest first (rows: id, status, …)."""
    if not available():
        return []
    rows = [t for t in _call("query", "task", f"module={MODULE}")["results"]
            if (t.get("extra") or {}).get("key") == key]
    return sorted(rows, key=lambda t: int(_ID.match(t["id"]).group(1)) if _ID.match(t["id"]) else 0)


def body(task_id: str) -> str:
    return _call("show", task_id)["body"]


def file(key: str, *, title: str, kind: str, symptom: str, reproduce: str, evidence: str,
         diagnosis: str = "", done_when: str = "", priority: str = "medium") -> dict:
    """Create the incident for `key`, or append an occurrence to its open task. Returns what happened.

    `kind` is one of: `product bug`, `non-hermetic test`, `ratchet`, `environment`, `stale test`,
    `use case` (a FAIL the judge and the mechanism report agree on, not yet narrowed to a cause), `unknown`.
    Fail-soft: bookkeeping must never take down the run that produced the verdict.
    """
    try:
        if not available():
            return {"skipped": "no project notes here (.meshkore/ is local to the maintainer's machine)"}
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
        prior = find(key)
        open_ = [t for t in prior if t.get("status") not in CLOSED]
        if open_:
            tid = open_[-1]["id"]
            head = "" if "\n## Occurrences\n" in body(tid) else "\n## Occurrences\n"
            line = symptom.splitlines()[0][:200] if symptom else "again"
            _call("append", tid, f"{head}\n- {stamp} — {line}")
            return {"task": tid, "created": False}
        tid = f"T{_next_number(_call('query', 'task')['results'])}"
        regression = (f"\n**Regression** — this key was fixed before in `{prior[-1]['id']}`.\n" if prior else "")
        text = (f"Filed by the test system ({stamp}). Tests diagnose; a developer fixes — see {INITIATIVE}.\n"
                f"{regression}\n"
                f"## Symptom\n{symptom.strip() or '—'}\n\n"
                f"## Reproduce\n{reproduce.strip() or '—'}\n\n"
                f"## Evidence\n{evidence.strip() or '—'}\n\n"
                f"## Diagnosis\n{diagnosis.strip() or 'Not narrowed yet.'}\n\n"
                f"## Kind\n{kind}\n\n"
                f"## Done when\n{done_when.strip() or 'The reproduce command above is green.'}\n")
        _call("new", "task", f"id={tid}", f"title={title}", "status=backlog", f"priority={priority}",
              f"module={MODULE}", f"initiative={INITIATIVE}", f"key={key}", f"slug={_slug(title)}", f"body={text}")
        return {"task": tid, "created": True}
    except Exception as e:                               # noqa: BLE001 — see the docstring
        return {"error": str(e)}
