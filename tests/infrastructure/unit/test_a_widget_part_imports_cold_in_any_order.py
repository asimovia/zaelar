"""A widget's parts import cold, in either order (V2-965): `data` and its `actions` read each other.

The handlers in `actions/` read the widget's `data` module (`_d.<name>`), and `data` maps its action names to them
(`data.ACTIONS`). Imported first, a part of `actions` reached `data`, which asked the half-built `actions` package for
its handlers and failed (`mensajeria.actions.replies`, and the same pair in seven more widgets). The runtime always
entered through `data`, so it never failed live; any other entry — a tool, a worker module, a test — did. Each
package now declares `data` its one entry (`widgets/<id>/__init__.py`), so every order works.

Varied: eight widgets, each part imported first in a fresh process, then `data` first.
Disarm: the same imports with the package's entry taken away (an empty package) fail.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

import pytest

ENGINE = pathlib.Path(__file__).resolve().parents[3]
PAIRS = {"mensajeria": "actions.replies", "agenda": "actions", "archivos": "actions", "contactos": "actions",
         "documento": "actions", "musica": "actions", "results": "actions", "youtube": "actions"}


def _cold(*modules: str, bare_package: str = "") -> subprocess.CompletedProcess:
    """Import `modules` in this order in a fresh process; `bare_package` replaces that package with an empty one."""
    pre = (f"import types; p = types.ModuleType({bare_package!r}); p.__path__ = "
           f"[{str(ENGINE / bare_package.replace('.', '/'))!r}]; sys.modules[{bare_package!r}] = p; "
           if bare_package else "")
    code = f"import importlib, sys; sys.path.insert(0, '.'); {pre}" + "; ".join(
        f"importlib.import_module({m!r})" for m in modules)
    return subprocess.run([sys.executable, "-c", code], cwd=ENGINE, capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("wid", sorted(PAIRS))
def test_a_part_first_and_data_first_both_import(wid):
    part, data = f"widgets.{wid}.{PAIRS[wid]}", f"widgets.{wid}.data"
    for order in ((part, data), (data, part)):
        got = _cold(*order)
        assert got.returncode == 0, f"{' then '.join(order)}: {got.stderr.strip().splitlines()[-1:]}"


def test_disarm_without_the_entry_the_part_first_fails():
    got = _cold("widgets.mensajeria.actions.replies", bare_package="widgets.mensajeria")
    assert got.returncode != 0 and "circular import" in got.stderr, "the test cannot see the cycle"
