"""A widget's python has ONE door: `widgets/hooks.py` (INI-083 system 4, B step 1a).

35 places in the engine imported `widgets.<id>.data` by hand to ask a hook by name, three of them calling
`view_data`/`apply_action` past the widget pool. Where a widget's python runs can only be decided in one place if
every reader asks there. This ratchet holds it: no product file but the door imports a widget's module from an id it
computes (`import_module(f"widgets.{wid}…")`, `__import__("widgets." + …)`, a `find_spec` of one).

Negative control: `test_the_ratchet_sees_a_hand_import` feeds it the shapes it must catch.
"""
from __future__ import annotations

import ast
import subprocess
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3]
THE_DOOR = {"widgets/hooks.py"}
_LOADERS = {"import_module", "__import__", "find_spec", "reload", "spec_from_file_location"}


def _computed_widget_name(arg) -> bool:
    """`f"widgets.{x}…"` or `"widgets." + x`: a widget module named by an id computed at run time."""
    if isinstance(arg, ast.JoinedStr) and arg.values:
        head = arg.values[0]
        return (isinstance(head, ast.Constant) and str(head.value).startswith("widgets.")
                and any(isinstance(v, ast.FormattedValue) for v in arg.values))
    if isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Add):
        left = arg.left
        while isinstance(left, ast.BinOp):
            left = left.left
        return isinstance(left, ast.Constant) and str(left.value).startswith("widgets.")
    return False


def hand_imports(source: str) -> list[int]:
    """Lines where `source` loads a widget's module by a computed name."""
    out = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        if name in _LOADERS and _computed_widget_name(node.args[0]):
            out.append(node.lineno)
    return out


def _product_files() -> list[str]:
    tracked = subprocess.run(["git", "ls-files", "*.py"], cwd=ENGINE, capture_output=True, text=True).stdout.split()
    return [f for f in tracked if not f.startswith("tests/") and f not in THE_DOOR]


def test_no_reader_imports_a_widget_by_hand():
    found = []
    for rel in _product_files():
        try:
            src = (ENGINE / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        found += [f"{rel}:{n}" for n in hand_imports(src)]
    assert not found, ("a widget's python is reached only through `widgets/hooks.py` (`hooks.call(wid, name, …)`, "
                       f"`hooks.has`): {found}")


def test_the_ratchet_sees_a_hand_import():
    caught = hand_imports(
        "import importlib\n"
        "importlib.import_module(f'widgets.{wid}.data')\n"
        "__import__('widgets.' + wid + '.data', fromlist=['x'])\n"
        "importlib.util.find_spec(f'widgets.{wid}.data')\n"
        "importlib.import_module('widgets.agenda.data')\n")      # a fixed name of the engine's own: not a hand import
    assert caught == [2, 3, 4], caught
