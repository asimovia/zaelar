"""CRIT-T2f 🔒 — the playbook runs start to end in the worker: a STRUCTURAL ratchet over every writer of an ending.

`circuit.settle` is the one writer of a row's ending (`done|failed|cancelled`, and every verdict). This test lists every
function that calls it — directly, or through the three thin wrappers that forward to it (`ledger._settle`,
`waits._settle`, `op_pending._settle`) — and holds that set EXACTLY to the table below, each writer with the reason it
may end a row. On a row a worker drives, only the worker's own close and exit door end it, plus the declared
exceptions (his cancel or no, a crash after its one resume, its deadline); every other writer ends rows no worker
drives (inline acts, a turn's own acts, timed acts, notices, mirrors), and says which.

Measured 2026-12-11: three changes in a row added an engine-side close of a worker's errand in files the locked
sentence did not name (a followed yes ended the errand on its receipt; then its goal was judged by the engine), and
nothing saw it. A new writer — or a writer moved — fails here until its reason is written below under an
Operator-decision.

The same for the goal (CRIT-T2a): the spec slot stores no copy of an «errand's goal» the engine could judge by.
"""
from __future__ import annotations

import ast
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3]
ROOTS = ("nucleo", "conversation", "widgets", "server", "voice", "connectors", "search", "memory", "rules", "bus")
WRAPPERS = {("nucleo/circuit/ledger.py", "_settle"), ("nucleo/circuit/waits.py", "_settle"),
            ("nucleo/acts/op_pending.py", "_settle")}

W, CANCEL, CRASH, DEADLINE, NO_WORKER = ("the worker's own close / exit door", "his cancel or his no",
                                          "a crash after its one resume", "its deadline", "a row no worker drives")

#: Every function that writes an ending, and why it may (CRIT-T2f). Keep it exact: a new key needs an
#: Operator-decision; a key whose function stopped writing is removed.
ALLOWED = {
    "nucleo/circuit/__init__.py::_close": W + ": the worker session's close, judged by its goal",
    "nucleo/circuit/ledger.py::closed": W + ": the commission's record when its worker ends (a relay is not an end)",
    "nucleo/workers/exit_risk.py::_taken_out": W + ": its exit door finds the act already in another task",
    "nucleo/cli/worker_api_answer.py::_answer": CANCEL + ": he refused the send it asked about",
    "nucleo/dispatch/control.py::cancel_row": CANCEL + ": he stopped the task",
    "nucleo/dispatch/confirm.py::rerun_start": CANCEL + ": he did not confirm the rerun",
    "nucleo/circuit/later_rows.py::stop": CANCEL + ": he stopped a task for later",
    "nucleo/request/errand_end.py::_hand_back": CRASH + ": resumed by id once more and not resumable → worker_lost",
    "nucleo/request/errand_end.py::worker_gone": CRASH + ": a worker row nobody carries, resumed by id once → worker_lost",
    "nucleo/request/answered_task.py::start": CRASH + ": the answered task could not be started",
    "nucleo/circuit/ledger.py::ended_early": CRASH + ": it ended before its worker started (no provider, pool cancel)",
    "nucleo/circuit/ledger.py::interrupted": CRASH + ": a restart cut its worker in half",
    "nucleo/queue/boot.py::_old_send": CRASH + ": a send lane gone after a restart",
    "nucleo/queue/sweep.py::_ends": DEADLINE + ": its life (`lives_until`) ran out, or an orphan of its lane",
    "nucleo/circuit/waits.py::expired_waits": DEADLINE + ": it waited for his answer past its wait",
    "nucleo/request/errand_end.py::_ends_alone": NO_WORKER + ": a timed act the engine fired ends on its receipt",
    "nucleo/circuit/ledger.py::settle_unclaimed": NO_WORKER + ": an inline row of a previous boot or a queue orphan with "
                                                  "no worker session (a worker row goes to `errand_end.worker_gone`)",
    "nucleo/circuit/later.py::missed": NO_WORKER + ": a one-shot timed row missed while off, `if_late: drop`",
    "nucleo/circuit/later.py::park": NO_WORKER + ": a task for later whose clock could not be written",
    "nucleo/circuit/later_fire.py::fire": NO_WORKER + ": a timed act fired (or none held)",
    "nucleo/circuit/later_fire.py::rest": NO_WORKER + ": a timed act fired",
    "nucleo/circuit/later_fire.py::_lived_out": NO_WORKER + ": a timed row past its life",
    "nucleo/circuit/later_fire.py::job_moved": NO_WORKER + ": a timed row withdrawn",
    "nucleo/circuit/later_goal.py::ended": NO_WORKER + ": a timed goal row's run ended",
    "nucleo/circuit/later_rows.py::schedule": NO_WORKER + ": a timed row whose clock could not be written",
    "nucleo/circuit/__init__.py::confirm": NO_WORKER + ": an inline act read back where it lives",
    "nucleo/circuit/__init__.py::tick": NO_WORKER + ": open INLINE specs re-verified (a worker row's is not read)",
    "nucleo/circuit/__init__.py::_settle_unconfirmed_send": NO_WORKER + ": an inline send with no echo",
    "nucleo/circuit/__init__.py::_settle_unmet_inline": NO_WORKER + ": an inline act unmet",
    "nucleo/circuit/harness.py::_expire": NO_WORKER + ": a harness goal never read before its time",
    "nucleo/circuit/harness.py::sweep": NO_WORKER + ": a harness goal read met",
    "nucleo/acts/data_ops.py::_say_it_did_not_run": NO_WORKER + ": the turn's own act did not run",
    "nucleo/acts/data_ops.py::_write_ending": NO_WORKER + ": the turn's own act, read back",
    "nucleo/acts/images.py::_row_end": NO_WORKER + ": the turn's own image act",
    "nucleo/acts/op_pending.py::still_running": NO_WORKER + ": the turn's own op that outlived the turn",
    "nucleo/circuit/ledger.py::first_rung_delivered": NO_WORKER + ": delivered in the turn, no worker",
    "nucleo/request/inline_answer.py::rerun": NO_WORKER + ": an inline act on his answer",
    "nucleo/pulse/notice_ask.py::close_quietly": NO_WORKER + ": a notice's question",
    "nucleo/pulse/notice_ask.py::answered": NO_WORKER + ": a notice's question answered",
    "nucleo/mesh_jobs.py::_tell": NO_WORKER + ": a network agent's job whose result could not be told",
    "nucleo/errands/__init__.py::close": NO_WORKER + ": an errand's conversation binding (its own row)",
    "nucleo/conversation_host/tasks.py::order": NO_WORKER + ": a conversation order row",
}


def _writers() -> dict[str, int]:
    """`{file::function: calls}` of every caller of `circuit.settle` or of one of its wrappers."""
    found: dict[str, int] = {}
    for root in ROOTS:
        for p in sorted((ENGINE / root).glob("**/*.py")):
            rel = p.relative_to(ENGINE).as_posix()
            tree = ast.parse(p.read_text(encoding="utf-8"))
            wrappers = {f for (f_path, f) in WRAPPERS if f_path == rel}

            def visit(node, stack):
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        visit(child, stack + [child.name])
                        continue
                    if isinstance(child, ast.Call) and _is_settle(child.func, rel, wrappers) and stack:
                        key = f"{rel}::{stack[0]}"
                        if (rel, stack[0]) not in WRAPPERS:
                            found[key] = found.get(key, 0) + 1
                    visit(child, stack)
            visit(tree, [])
    return found


def _is_settle(f, rel: str, wrappers: set[str]) -> bool:
    if isinstance(f, ast.Attribute) and f.attr == "settle":
        v = f.value
        if isinstance(v, ast.Name) and "circuit" in v.id or isinstance(v, ast.Name) and v.id == "_deliv":
            return True
        return isinstance(v, ast.Call) and "nucleo.circuit" in ast.unparse(v) and "__import__" in ast.unparse(v)
    if isinstance(f, ast.Name):
        return (f.id == "settle" and rel == "nucleo/circuit/__init__.py") or f.id in wrappers
    return False


def test_every_writer_of_an_ending_is_named_with_its_reason():
    found = set(_writers())
    new, gone = sorted(found - set(ALLOWED)), sorted(set(ALLOWED) - found)
    assert not new, ("CRIT-T2f 🔒: only the worker ends its errand — needs Operator-decision. New writer(s) of an "
                     f"ending: {new}. Name each in ALLOWED with the reason it may end a row, under the operator's decision.")
    assert not gone, f"these no longer write an ending: drop them from ALLOWED so the table stays exact: {gone}"


def test_no_receipt_writes_a_verdict_on_a_worker_row():
    """The receipt's follower holds no writer of its own: every ending it causes goes through `errand_end`, which
    writes only for a row no worker drives (`_ends_alone`) or a worker lost after its one resume (`_hand_back`)."""
    assert not [k for k in _writers() if k.startswith("nucleo/request/send_receipt.py::")]
    assert {k for k in _writers() if k.startswith("nucleo/request/errand_end.py::")} == {
        "nucleo/request/errand_end.py::_ends_alone", "nucleo/request/errand_end.py::_hand_back",
        "nucleo/request/errand_end.py::worker_gone"}


def test_the_engine_keeps_no_goal_of_its_own_beside_the_workers():
    """CRIT-T2a: the goal is the worker's. The spec slot stores no `goal` copy (the field an engine-side judge of the
    errand read), and nothing outside `circuit/spec.py` writes the slot directly."""
    src = (ENGINE / "nucleo/circuit/spec.py").read_text(encoding="utf-8")
    persist = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == "persist")
    keys = {k.value for d in ast.walk(persist) if isinstance(d, ast.Dict) for k in d.keys if isinstance(k, ast.Constant)}
    assert "goal" not in keys and "goal" not in {c.value for c in ast.walk(persist) if isinstance(c, ast.Constant)}, \
        "CRIT-T2f 🔒: the engine keeps no goal of its own beside the worker's — needs Operator-decision"
    direct = []
    for root in ROOTS:
        for p in (ENGINE / root).glob("**/*.py"):
            rel = p.relative_to(ENGINE).as_posix()
            if rel != "nucleo/circuit/spec.py" and "ARTIFACT_SLOT" in p.read_text(encoding="utf-8") and \
                    "artifact_put" in p.read_text(encoding="utf-8"):
                direct.append(rel)
    assert not direct, f"the spec slot is written only through `circuit/spec.py`: {direct}"


def _verdicts_of(key: str) -> list[tuple[str, str]]:
    """`(verdict|state, source text)` of each ending call of a writer."""
    rel, fn = key.split("::")
    tree = ast.parse((ENGINE / rel).read_text(encoding="utf-8"))
    func = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn)
    wrappers = {f for (f_path, f) in WRAPPERS if f_path == rel}
    return [(k.arg, ast.unparse(k.value)) for c in ast.walk(func) if isinstance(c, ast.Call) and
            _is_settle(c.func, rel, wrappers) for k in c.keywords if k.arg in ("verdict", "state")]


def test_no_writer_but_the_workers_own_close_writes_met_on_a_worker_row():
    """CRIT-T2f: `met` on a worker's row is its own close's (its evaluation). A writer allowed for his cancel, a crash
    or a deadline never writes `met` nor `done` — nor a verdict it computes, which could be `met`. (A `state` it is
    handed is its caller's: `failed` or `cancelled` today, `ended_early` and `queue/sweep._ends`.)"""
    bad = {}
    for key, why in ALLOWED.items():
        if why.startswith((CANCEL, CRASH, DEADLINE)):
            said = [v for arg, v in _verdicts_of(key) if "met" in v or "done" in v
                    or (arg == "verdict" and not v.startswith(("'", '"')))]
            if said:
                bad[key] = said
    assert not bad, f"CRIT-T2f 🔒: only the worker's own close writes `met` on its row — needs Operator-decision: {bad}"
