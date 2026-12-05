"""A row's `outcome` is its result as the worker or the act said it, whole: no code writes a sentence of its own into
it. Why a row ended is a CODE and what it left undone is data, both in its kept ending (`circuit.ENDING`), read by
whoever reads the row (INI-083 finding 4: the undone was the tail of a text cut at 400, and the manager made one up).

The literal sentences still written into an ending's `outcome` are counted here: the count only goes down, as each
writer moves to `why=` (a code) — the second step of the same class."""
from __future__ import annotations

import ast
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3]
#: the doors an ending's outcome is written through
_WRITERS = {"settle", "_settle", "signal", "task_patch", "queue_archive", "cancel_row"}
MAX_LITERAL_OUTCOMES = 0   # 26 on 2026-12-05; step 2 moved every writer to `why=` (node 7.160)


def _said(n, consts: frozenset = frozenset()) -> bool:
    """The value can BE a sentence written here: a literal, an f-string, or one as a fallback or a branch (`x or "…"`,
    `a if c else "…"`, `"…" + x`, `str(x or "…")`) — never a key or an argument it only reads with."""
    if isinstance(n, ast.JoinedStr) or (isinstance(n, ast.Name) and n.id in consts):   # a sentence by its constant
        return True
    if isinstance(n, ast.Constant):
        return isinstance(n.value, str) and bool(n.value)
    if isinstance(n, ast.BoolOp):
        return any(_said(v, consts) for v in n.values)
    if isinstance(n, ast.IfExp):
        return _said(n.body, consts) or _said(n.orelse, consts)
    if isinstance(n, ast.BinOp):
        return _said(n.left, consts) or _said(n.right, consts)
    if isinstance(n, ast.Subscript):                 # a cut of one: `f"…"[:400]`
        return _said(n.value, consts)
    if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "str":
        return any(_said(a, consts) for a in n.args)
    return False


def _literal_outcomes() -> list[str]:
    out = []
    for p in sorted((ENGINE / "nucleo").rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        consts = frozenset(t.id for a in tree.body if isinstance(a, ast.Assign) and isinstance(a.value, ast.Constant)
                           and isinstance(a.value.value, str) and a.value.value for t in a.targets
                           if isinstance(t, ast.Name))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name not in _WRITERS:
                continue
            for kw in node.keywords:
                if kw.arg == "outcome" and _said(kw.value, consts):
                    out.append(f"{p.relative_to(ENGINE)}:{node.lineno}")
    return out


def test_the_sentences_written_into_an_outcome_only_get_rarer():
    got = _literal_outcomes()
    assert len(got) <= MAX_LITERAL_OUTCOMES, (
        f"{len(got)} literal sentences written into a row's outcome (ceiling {MAX_LITERAL_OUTCOMES}): say why it ended "
        f"as a code (`circuit.settle(why=…)`), never a sentence:\n" + "\n".join(got))
    assert MAX_LITERAL_OUTCOMES - len(got) <= 2, f"the ceiling is slack: lower it to {len(got)}"


def test_every_reason_a_writer_gives_is_a_code_of_the_vocabulary():
    """A `why=` outside `verdict.REASONS` is kept as unsaid at run time: here it is caught where it is written."""
    from nucleo.circuit import verdict
    bad = []
    for p in sorted((ENGINE / "nucleo").rglob("*.py")):
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name not in {"settle", "_settle", "cancel_row", "close"}:
                continue
            for kw in node.keywords:
                if kw.arg != "why":
                    continue
                for n in ast.walk(kw.value):
                    if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value \
                            and n.value not in verdict.REASONS:
                        bad.append(f"{p.relative_to(ENGINE)}:{node.lineno} why={n.value!r}")
    assert not bad, "a reason that is not a code of `verdict.REASONS`:\n" + "\n".join(bad)
