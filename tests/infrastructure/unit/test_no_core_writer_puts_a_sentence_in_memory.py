"""No writer in the core puts a fixed sentence into his memory (INI-083).

The memory is in his language. A frame the core writes around a pill («El encargo … terminó el …», «Widget X was
CREATED on …») is one language's sentence in every pill, whatever he speaks; a pill is built from fields (his words,
a result, an id, a day) and one-word markers a reader takes as they are (`[task:<id>]`, `[created]`).

The check needs no word list: in the text argument of every memory write (`write` / `write_now` reached through
whatever name the module imports `memory.api` as, and any module function that hands its first parameter to one), the
LITERAL text — every piece outside the placeholders, module constants, local variables and one level of a same-module
function's `return` included, taken WHOLE so a phrase split across fields is seen — holds at most one word once its
`[…]` markers are set aside. A sentence has more. What it cannot see: text built deeper than one call, in another
module, or that comes from data (his, or a widget's own).
"""
from __future__ import annotations

import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[3]
DIRS = ("nucleo", "widgets", "voice", "conversation", "server", "connectors", "memory", "search", "rules", "bus")
WRITERS = {"write", "write_now"}
#: A word: two characters or more, starting with a letter; a code (`work_discarded`) is one. `%Y-%m` is a format.
_WORD = re.compile(r"[^\W\d_]\w+")

#: Sites that still write a sentence, each with its cause. Only goes down.
_KNOWN: dict[str, int] = {}


def _consts(tree: ast.Module) -> dict[str, str]:
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            out.update({t.id: node.value.value for t in node.targets if isinstance(t, ast.Name)})
    return out


def _assigned(fn) -> dict[str, list]:
    """What each local name of a function is assigned (`=` and `+=`), so a sentence built in a variable is seen."""
    out: dict[str, list] = {}
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out.setdefault(t.id, []).append(node.value)
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)) and isinstance(node.target, ast.Name) and node.value:
            out.setdefault(node.target.id, []).append(node.value)
    return out


#: a placeholder: what a field puts there is data, never the frame
_HOLE = "\x00"
#: how many alternative texts one expression may expand to before the rest are dropped
_ALTS = 64
_MARKER = re.compile(r"\[[^\]]*\]")


def _cat(parts: list[list[str]]) -> list[str]:
    out = [""]
    for alts in parts:
        out = [x + y for x in out for y in alts][:_ALTS]
    return out


def _texts(node, names: dict, funcs: dict, seen: frozenset = frozenset(), depth: int = 0) -> list[str]:
    """The texts an expression can make, each with its placeholders as `_HOLE` (`names`: module constants and the
    function's local names; `funcs`: the module's functions, followed one level through their `return`)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return _cat([[v.value] if isinstance(v, ast.Constant) else _texts(v.value, names, funcs, seen, depth)
                     for v in node.values])
    if isinstance(node, ast.Name) and node.id in names and node.id not in seen:
        vals = names[node.id] if isinstance(names[node.id], list) else [names[node.id]]
        return _cat([[v] if isinstance(v, str) else _texts(v, names, funcs, seen | {node.id}, depth) for v in vals])
    if isinstance(node, ast.BinOp):
        return _cat([_texts(node.left, names, funcs, seen, depth), _texts(node.right, names, funcs, seen, depth)])
    if isinstance(node, ast.IfExp):
        return (_texts(node.body, names, funcs, seen, depth) + _texts(node.orelse, names, funcs, seen, depth))[:_ALTS]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in funcs and depth == 0):
        fn = funcs[node.func.id]
        inner = {**{k: v for k, v in names.items() if not isinstance(v, list)}, **_assigned(fn)}
        rets = [r.value for r in ast.walk(fn) if isinstance(r, ast.Return) and r.value is not None]
        return [t for r in rets for t in _texts(r, inner, funcs, seen, depth + 1)][:_ALTS] or [_HOLE]
    return [_HOLE]


def _words(text: str) -> list[str]:
    return _WORD.findall(_MARKER.sub(" ", text.replace(_HOLE, " ")))


def _holders(tree: ast.Module) -> tuple[set[str], set[str]]:
    """The names this module reaches the memory's writer by: what it imports `memory.api` as (`from memory import api
    as X`, `import memory.api as X`), and the writers it imports by name (`from memory.api import write as W`)."""
    holders, direct = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module == "memory":
            holders |= {a.asname or a.name for a in n.names if a.name == "api"}
        elif isinstance(n, ast.ImportFrom) and n.module == "memory.api":
            direct |= {a.asname or a.name for a in n.names if a.name in WRITERS}
        elif isinstance(n, ast.Import):
            holders |= {a.asname for a in n.names if a.name == "memory.api" and a.asname}
            holders |= {"memory.api" for a in n.names if a.name in ("memory", "memory.api") and not a.asname}
    return holders, direct


def _dotted(node) -> str:
    return node.id if isinstance(node, ast.Name) else (f"{_dotted(node.value)}.{node.attr}"
                                                       if isinstance(node, ast.Attribute) else "")


def _is_writer(call: ast.Call, local: set[str], reach: tuple[set[str], set[str]]) -> bool:
    f, (holders, direct) = call.func, reach
    if isinstance(f, ast.Attribute) and f.attr in WRITERS and _dotted(f.value) in holders:
        return True
    return isinstance(f, ast.Name) and (f.id in local or f.id in direct)


def _wrappers(tree: ast.Module, reach) -> set[str]:
    """Module functions that hand their first parameter, as it is, to a memory write."""
    out = set()
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.args.args:
            first = fn.args.args[0].arg
            if any(isinstance(c, ast.Call) and _is_writer(c, set(), reach) and c.args
                   and isinstance(c.args[0], ast.Name) and c.args[0].id == first for c in ast.walk(fn)):
                out.add(fn.name)
    return out


def sentences(source: str) -> list[str]:
    """One entry per memory write in this source whose text holds more than one literal word."""
    tree = ast.parse(source)
    reach = _holders(tree)
    consts, local = _consts(tree), _wrappers(tree, reach)
    scopes = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    funcs = {f.name: f for f in tree.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
    found = []
    for scope in scopes + [tree]:
        names = {**consts, **(_assigned(scope) if scope is not tree else {})}
        body = scope.body if scope is tree else [scope]
        calls = [c for b in body for c in ast.walk(b) if isinstance(c, ast.Call)]
        if scope is tree:      # module level: only the calls outside every function
            inner = {id(c) for f in scopes for c in ast.walk(f)}
            calls = [c for c in calls if id(c) not in inner]
        else:                  # this function's own calls, not those of a function nested in it
            nested = {id(c) for f in ast.walk(scope) if f is not scope and isinstance(f, (ast.FunctionDef,
                      ast.AsyncFunctionDef)) for c in ast.walk(f)}
            calls = [c for c in calls if id(c) not in nested]
        for call in calls:
            if _is_writer(call, local, reach) and call.args:
                bad = [t for t in _texts(call.args[0], names, funcs) if len(_words(t)) > 1]
                if bad:
                    found.append(" … ".join(" ".join(_words(t)) for t in bad[:2]))
    return found


def _files():
    for d in DIRS:
        for p in sorted((ROOT / d).rglob("*.py")):
            rel = p.relative_to(ROOT).as_posix()
            if "/_user/" not in rel and "/tests/" not in rel:
                yield rel, p


def test_no_core_writer_puts_a_sentence_in_memory():
    seen = {}
    for rel, p in _files():
        try:
            n = len(sentences(p.read_text(encoding="utf-8")))
        except SyntaxError:
            continue
        if n:
            seen[rel] = n
    over = {k: v for k, v in seen.items() if v > _KNOWN.get(k, 0)}
    assert not over, f"a fixed sentence written into his memory — build the pill from fields and markers: {over}"
    stale = {k: v for k, v in _KNOWN.items() if seen.get(k, 0) < v}
    assert not stale, f"the ceiling went down — lower `_KNOWN`: {stale} (now {seen})"


def test_the_check_sees_a_sentence_and_lets_fields_and_markers_through():
    """Negative control: a frame of words is seen through a constant, a wrapper, a local variable, any name `memory.api`
    is imported as, a same-module function's `return`, and split across fields; fields and markers are not."""
    bad = '''
from memory import api as _api
from memory.api import write as _put
DONE = "the list is gone now"
def _w(text, k=1):
    _api.write(text, kind="x")
def _pill(name, when):
    return f"Widget {name} was created on {when}"
def f(uid, name, when, verb):
    _api.write(f"[task:{uid}] El encargo «{name}» terminó el {when}.")
    _api.write(f"{name}: {DONE}")
    _w(f"Widget '{name}' was CREATED on {when}")
    line = f"[task:{uid}] {name}."
    line += f" Lo pidió así: «{when}»."
    _api.write(line)
    _put(f"{name} {verb} {when}" + " was here")
    _api.write(_pill(name, when))
    _api.write(f"{name} was {verb} on {when}")
'''
    assert len(sentences(bad)) == 7, sentences(bad)
    good = '''
from memory import api as _api
def _pill(wid, event, when):
    return f"[widget:{wid}] [{event}] {when}"
def f(uid, name, when, said, ok):
    _api.write(f"[task:{uid}] {when} · {name} — {said}")
    _api.write(f"[widget:{uid}] [created] {when} · {name}")
    _api.write(f"zaelar: {said}")
    _api.write(_pill(uid, "created", when))
    _api.write(f"[{'done' if ok else 'failed'}] {name}")
    other.write(f"this is not his memory at all")
'''
    assert sentences(good) == []
