"""The Python a widget's logic is written in: named here, so that every host can run it whatever its interpreter.

It is a list of what IS allowed. Growing it is a minor of the contract; a construct that is not here is refused by the gate
before the widget runs. The walls that hold a hostile widget are the system's, not this file.
"""
from __future__ import annotations

import ast

from widgets._host.ctx import HELPERS, NEEDS
from widgets._host.schema import DATA

#: standard modules, whole, but for the names of `CLOCKS`
MODULES = DATA["python"]["modules"]
#: the instant is `ctx.now`: the same act run twice must read the same clock
CLOCKS = DATA["python"]["clocks"]
BUILTINS = DATA["python"]["builtins"]
HOST_MODULE = "host"
OWN_PACKAGE = "logic"

SYNTAX = (
    "functions (also inside functions, and `lambda`), `if`, `for`, `while`, `break`, `continue`, `pass`, `return`, "
    "`try` / `except` / `else` / `finally`, `raise`, `del`, assignments with unpacking, comprehensions, slices, f-strings, "
    "the conditional expression, `import` at the top of the file"
)
NOT_SYNTAX = "classes, decorators, generators, `async`, `with`, `global`, `nonlocal`, `match`, `:=`, `assert`, names with `__`"

_NODES = (
    ast.Module, ast.FunctionDef, ast.Lambda, ast.arguments, ast.arg, ast.Return, ast.If, ast.For, ast.While, ast.Break,
    ast.Continue, ast.Pass, ast.Try, ast.ExceptHandler, ast.Raise, ast.Delete, ast.Assign, ast.AugAssign, ast.AnnAssign,
    ast.Expr, ast.Import, ast.ImportFrom, ast.alias, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.IfExp, ast.Dict, ast.Set,
    ast.List, ast.Tuple, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.comprehension, ast.Compare,
    ast.Call, ast.keyword, ast.FormattedValue, ast.JoinedStr, ast.Constant, ast.Attribute, ast.Subscript, ast.Starred,
    ast.Name, ast.Slice, ast.boolop, ast.operator, ast.unaryop, ast.cmpop, ast.expr_context,
)
_SAID = {
    ast.ClassDef: "a class", ast.AsyncFunctionDef: "`async`", ast.Await: "`await`", ast.Yield: "a generator (`yield`)",
    ast.YieldFrom: "a generator (`yield`)", ast.With: "`with`", ast.AsyncWith: "`with`", ast.AsyncFor: "`async`",
    ast.Global: "`global`", ast.Nonlocal: "`nonlocal`", ast.NamedExpr: "`:=`", ast.Assert: "`assert`",
}


def _bound(tree: ast.AST) -> set[str]:
    """Every name the file gives a value to, anywhere in it."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            out.add(n.id)
        elif isinstance(n, ast.arg):
            out.add(n.arg)
        elif isinstance(n, ast.FunctionDef):
            out.add(n.name)
        elif isinstance(n, ast.alias):
            out.add((n.asname or n.name).split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            out.add(n.name)
    return out


def _import(node, top: bool, own: set[str]):
    if not top:
        yield node.lineno, "an import inside a function", "move it to the top of the file"
    if isinstance(node, ast.Import):
        for a in node.names:
            if a.name not in MODULES:
                yield node.lineno, f"the module `{a.name}`", f"use one of {', '.join(MODULES)}, or a door of `ctx`"
        return
    mod = "." * node.level + (node.module or "")
    names = [a.name for a in node.names]
    if "*" in names:
        yield node.lineno, "`import *`", "name what you import"
    elif mod == HOST_MODULE:
        for n in names:
            if n not in HELPERS:
                yield node.lineno, f"`{n}` from `{HOST_MODULE}`", f"it has {', '.join(HELPERS)}"
    elif mod == OWN_PACKAGE or mod.startswith(OWN_PACKAGE + "."):
        for m in ([mod.partition(".")[2]] if "." in mod else names):
            if m not in own:
                yield node.lineno, f"`{OWN_PACKAGE}/{m}.py`, which is not in the folder", "name one of its own files"
    elif mod not in MODULES:
        yield node.lineno, f"the module `{mod}`", f"use one of {', '.join(MODULES)}, or a door of `ctx`"


def problems(tree: ast.Module, own: set[str] = frozenset()):
    """`(line, what is outside the subset, how to fix it)` for one parsed file. `own`: the names under `logic/`."""
    top, bound, known = set(map(id, tree.body)), _bound(tree), set(BUILTINS)
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 1)
        if not isinstance(node, _NODES):
            what = _SAID.get(type(node), f"`{type(node).__name__}`")
            yield line, what, f"the subset has {SYNTAX}"
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            yield from _import(node, id(node) in top, own)
        elif isinstance(node, ast.FunctionDef) and node.decorator_list:
            yield line, "a decorator", "call the function yourself"
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in bound | known:
            yield line, f"the name `{node.id}`", f"the built-in names are {', '.join(BUILTINS)}"
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__"):
                yield line, f"the attribute `{node.attr}`", "names with `__` are the interpreter's"
            elif node.attr in CLOCKS and not (isinstance(node.value, ast.Name) and node.value.id == "ctx"):
                yield line, f"the clock `.{node.attr}`", "the instant is `ctx.now`"


def kept_doors(tree: ast.Module, takes: dict[str, list[str]]):
    """`(line, what, fix)` for each use of `ctx` the gate could not follow: a door is called where it is named, never kept in
    a name or handed on, and `ctx` goes whole to a function of the package that calls it `ctx`. `takes`: function → its
    parameters. The host refuses at run time all the same; this says it before the widget runs."""
    plain = set()       # the nodes found in a place where they may be
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        if isinstance(f, ast.Attribute):
            plain |= {id(f), id(f.value)} if isinstance(f.value, (ast.Name, ast.Call)) else {id(f)}
        elif isinstance(f, ast.Name):
            named = [*zip(n.args, takes.get(f.id, [])), *((k.value, k.arg) for k in n.keywords if f.id in takes)]
            plain |= {id(a) for a, name in named if name == "ctx"}
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "ctx":
            plain.add(id(n.value))
            if n.attr in NEEDS and id(n) not in plain:
                yield n.lineno, f"the door `ctx.{n.attr}` kept in a name", f"call it where you name it: `ctx.{n.attr}(…)`"
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                and n.func.value.id == "ctx" and n.func.attr in ("rows", "widget") and id(n) not in plain:
            yield n.lineno, f"`ctx.{n.func.attr}(…)` kept in a name", f"say what you do with them there: `ctx.{n.func.attr}(…).list()`"
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id == "ctx" and isinstance(n.ctx, ast.Load) and id(n) not in plain:
            yield n.lineno, "`ctx` kept in another name", "pass it to a function of your package whose parameter is `ctx`"
