"""The impacted run selects the tests that reach a changed module through the package above it.

`tests/agent_headless/unit/test_dispatch.py` imports `from nucleo import dispatch` and drives
`nucleo/dispatch/session_steps.py` through it. The impact map matched only the module's own dotted name, so a
change to `session_steps.py` never ran that file, and four reds landed on main (2026-12-05).
"""
from __future__ import annotations

import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ENGINE / "tests"))
import watchdog  # noqa: E402


def test_a_submodule_change_selects_the_tests_that_import_its_package(monkeypatch):
    monkeypatch.setattr(watchdog, "changed_files", lambda base: ["nucleo/dispatch/session_steps.py"])
    picked, why = watchdog.impacted_targets("origin/main")
    rel = {str(p.relative_to(ENGINE)) for p in picked}
    assert "tests/agent_headless/unit/test_dispatch.py" in rel, why


def test_the_top_package_alone_does_not_select_every_test(monkeypatch):
    monkeypatch.setattr(watchdog, "changed_files", lambda base: ["nucleo/dispatch/session_steps.py"])
    picked, _ = watchdog.impacted_targets("origin/main")
    every = [p for p in watchdog.TESTS.rglob("test_*.py") if "__pycache__" not in p.parts]
    assert len(picked) < len(every) // 4
