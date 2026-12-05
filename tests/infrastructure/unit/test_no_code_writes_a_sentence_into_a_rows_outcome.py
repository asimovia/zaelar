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
MAX_LITERAL_OUTCOMES = 26   # measured 2026-12-05; only goes down


def _literal_outcomes() -> list[str]:
    out = []
    for p in sorted((ENGINE / "nucleo").rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name not in _WRITERS:
                continue
            for kw in node.keywords:
                if kw.arg == "outcome" and isinstance(kw.value, (ast.Constant, ast.JoinedStr)):
                    out.append(f"{p.relative_to(ENGINE)}:{node.lineno}")
    return out


def test_the_sentences_written_into_an_outcome_only_get_rarer():
    got = _literal_outcomes()
    assert len(got) <= MAX_LITERAL_OUTCOMES, (
        f"{len(got)} literal sentences written into a row's outcome (ceiling {MAX_LITERAL_OUTCOMES}): say why it ended "
        f"as a code (`circuit.settle(why=…)`), never a sentence:\n" + "\n".join(got))
    assert MAX_LITERAL_OUTCOMES - len(got) <= 2, f"the ceiling is slack: lower it to {len(got)}"
