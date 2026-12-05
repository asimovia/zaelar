"""No writer in the core puts a fixed sentence into his memory (INI-083).

The memory is in his language. A frame the core writes around a pill («El encargo … terminó el …», «Widget X was
CREATED on …») is one language's sentence in every pill, whatever he speaks; a pill is built from fields (his words,
a result, an id, a day) and one-word markers a reader takes as they are (`[task:<id>]`, `[created]`).

The check needs no word list: in the text argument of every memory write (`memory.write`, `write_now`, and any
module function that hands its first parameter to one), each LITERAL chunk — the text between the placeholders,
module constants included — holds at most one word. A sentence has more. A sentence built first in a local variable is followed. What it
cannot see: text built in another function and passed in, or text that comes from data (his, or a widget's own).
"""
from __future__ import annotations

import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[3]
DIRS = ("nucleo", "widgets", "voice", "conversation", "server", "connectors", "memory", "search", "rules", "bus")
WRITERS = {"write", "write_now"}
HOLDERS = {"memory", "_memory", "memapi", "mem", "_mem"}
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


def _chunks(node, consts: dict, seen: frozenset = frozenset()) -> list[str]:
    """The literal pieces of a text expression (`consts`: module constants and the function's local names)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return [v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str)] + \
            [c for v in node.values if isinstance(v, ast.FormattedValue) for c in _chunks(v.value, consts, seen)]
    if isinstance(node, ast.Name) and node.id in consts and node.id not in seen:
        vals = consts[node.id] if isinstance(consts[node.id], list) else [consts[node.id]]
        return [c for v in vals for c in ([v] if isinstance(v, str) else _chunks(v, consts, seen | {node.id}))]
    if isinstance(node, ast.BinOp):
        return _chunks(node.left, consts, seen) + _chunks(node.right, consts, seen)
    if isinstance(node, ast.IfExp):
        return _chunks(node.body, consts, seen) + _chunks(node.orelse, consts, seen)
    return []


def _is_writer(call: ast.Call, local: set[str]) -> bool:
    f = call.func
    if isinstance(f, ast.Attribute) and f.attr in WRITERS and isinstance(f.value, ast.Name) and f.value.id in HOLDERS:
        return True
    return isinstance(f, ast.Name) and f.id in local


def _wrappers(tree: ast.Module) -> set[str]:
    """Module functions that hand their first parameter, as it is, to a memory write."""
    out = set()
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.args.args:
            first = fn.args.args[0].arg
            if any(isinstance(c, ast.Call) and _is_writer(c, set()) and c.args and isinstance(c.args[0], ast.Name)
                   and c.args[0].id == first for c in ast.walk(fn)):
                out.add(fn.name)
    return out


def sentences(source: str) -> list[str]:
    """One entry per memory write in this source whose text has a literal chunk of more than one word."""
    tree = ast.parse(source)
    consts, local = _consts(tree), _wrappers(tree)
    found = []
    scopes = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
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
            if _is_writer(call, local) and call.args:
                bad = [c.strip() for c in _chunks(call.args[0], names) if len(_WORD.findall(c)) > 1]
                if bad:
                    found.append(" … ".join(bad))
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
    """Negative control: a frame of words, through a constant and through a wrapper, is seen; fields are not."""
    bad = '''
DONE = "the list is gone now"
def _w(text, k=1):
    memory.write(text, kind="x")
def f(uid, name, when):
    _memory.write(f"[task:{uid}] El encargo «{name}» terminó el {when}.")
    memory.write(f"{name}: {DONE}")
    _w(f"Widget '{name}' was CREATED on {when}")
    line = f"[task:{uid}] {name}."
    line += f" Lo pidió así: «{when}»."
    _memory.write(line)
'''
    assert len(sentences(bad)) == 4
    good = '''
def f(uid, name, when, said):
    _memory.write(f"[task:{uid}] {when} · {name} — {said}")
    memory.write(f"[widget:{uid}] [created] {when} · {name}")
    memory.write(f"zaelar: {said}")
'''
    assert sentences(good) == []
