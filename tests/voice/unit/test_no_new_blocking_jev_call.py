"""Node 3.61 — the blocking Jev callers are frozen at two, and the debt may only go down.

`jev.choose_sync` ends in `urllib.request.urlopen`: it blocks the calling thread for up to the
timeout (900 ms by default, against a measured p50 of 800 — V2-726 §1). Two callers do that from
inside the voice provider's `async def _run_inner`, which is the event loop STT, TTS and barge-in
all share, so a slow Jev call freezes the whole turn.

This is a RATCHET, not a fix: the two are recorded, and a third cannot appear without turning this
red. V2-726 F2 removes both by reading the verdict from the turn-start brief; when it does, this
list empties and the assertion says so.

Static on purpose. The alternative — proving at runtime that a coroutine stalled — needs a live
turn and a slow network, which is exactly the condition nobody can reproduce on demand.
"""
from __future__ import annotations


import ast
import pathlib

_ENGINE = pathlib.Path(__file__).resolve().parents[3]
_ROOTS = ("nucleo", "voice", "server", "widgets", "memory")

# The two measured in V2-726 §3.2. Shape: "<module path>::<enclosing function>".
KNOWN_BLOCKING: set[str] = set()   # the last one went with the old turn (INI-078 L1)

# Callers of `choose_sync` that are NEVER on the event loop, each with why. Not debt: the reason is pinned by
# `test_off_loop_callers_stay_off_the_loop` below, so it turns red the day it stops being true.
#   cover._choose — reached only through `cover_line` ← `PackWords.cover`, which the manager calls only as
#   `asyncio.to_thread(conv.words.cover, …)` (conversation/manager/cover.py: `start` in parallel with the model, `say`
#   under `wait_for(cover_pick_ms)`). Its wait blocks a worker thread, never STT, TTS or barge-in.
OFF_LOOP: dict[str, str] = {
    "nucleo/conversation_host/cover.py::_choose": "run in a thread by conversation/manager/cover.py",
}


def _blocking_callers() -> set[str]:
    """Every function in the engine that calls `choose_sync`, by `path::function`.

    `jev.py` itself is excluded: it DEFINES the blocking primitive, and `classify_sync` is its
    documented synchronous wrapper for tests and manual probes — neither is a caller on a path.
    """
    found: set[str] = set()
    for root in _ROOTS:
        for path in sorted((_ENGINE / root).rglob("*.py")):
            if path.name == "jev.py" or "__pycache__" in path.parts:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            rel = path.relative_to(_ENGINE).as_posix()
            funcs = [(n.lineno, getattr(n, "end_lineno", n.lineno), n.name)
                     for n in ast.walk(tree)
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                fn = node.func
                name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
                if name != "choose_sync":
                    continue
                enclosing = [f for f in funcs if f[0] <= node.lineno <= f[1]]
                enclosing.sort(key=lambda f: f[1] - f[0])          # innermost wins
                found.add(f"{rel}::{enclosing[0][2]}" if enclosing else f"{rel}::<module>")
    return found


def test_no_new_blocking_jev_caller_appears():
    """A third blocking caller is a third way to freeze a live turn. Add it to the brief instead."""
    found = _blocking_callers()
    new = found - KNOWN_BLOCKING - set(OFF_LOOP)
    assert not new, (
        f"new blocking `choose_sync` caller(s): {sorted(new)}. `choose_sync` blocks its thread on "
        f"urlopen and the voice path runs on the event loop — ask the question in the turn brief "
        f"(V2-726 F1) and peek the answer.")


def test_the_declared_blocking_debt_only_goes_down():
    """The other half of a ratchet: when F2 lands, this list must shrink, and the shrink is what
    proves it. Leaving a retired entry declared would hide the next regression behind it."""
    found = _blocking_callers()
    stale = (KNOWN_BLOCKING | set(OFF_LOOP)) - found
    assert not stale, (
        f"declared blocking callers that no longer exist: {sorted(stale)}. Remove them from "
        f"KNOWN_BLOCKING — a ratchet that over-declares stops catching anything.")


def test_off_loop_callers_stay_off_the_loop():
    """The reason `cover._choose` is in OFF_LOOP: every call of `words.cover` in the manager is the target of an
    `asyncio.to_thread`, never a direct call on the loop."""
    tree = ast.parse((_ENGINE / "conversation/manager/cover.py").read_text(encoding="utf-8"))
    is_cover = lambda n: isinstance(n, ast.Attribute) and n.attr == "cover" and \
        isinstance(n.value, ast.Attribute) and n.value.attr == "words"            # noqa: E731
    threaded = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "to_thread"
                and n.args and is_cover(n.args[0])]
    direct = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and is_cover(n.func)]
    assert len(threaded) == 2 and not direct, "words.cover must only be run through asyncio.to_thread"


# The voice provider's coroutine, and the functions that would freeze it if it named them.


def test_the_async_path_is_the_supported_one():
    """The non-blocking door exists and is what every hot-path caller is expected to use."""
    from nucleo import jev
    assert callable(jev.peek) and callable(jev.read)


# ── V2-726 A2 · WHERE the brief is fired, and that the voice door cannot block ───────────────────
# Static, for the same reason the ratchet above is: proving at runtime that the brief was fired on
# the merged sentence needs a live turn, a real accumulator and a network — the condition nobody can
# reproduce on demand. What CAN be pinned is the order of the two lines in the file, and that is the
# whole defect: the fire sat 170 lines above the merge, so it classified a fragment.
