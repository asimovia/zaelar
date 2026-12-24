"""widgets/hooks.py — THE door to a widget's python, for every reader in the engine.

A widget's `data.py` (and the modules it imports) answers hooks by NAME: `view_data`, `apply_action`, `ref_index`,
`consent_scope`, `radius`, whatever a reader asks. Every reader asks through here, by widget and hook name — no
reader imports `widgets.<id>` by hand (`tests/infrastructure/unit/test_a_widgets_python_has_one_door.py`). There is
no list of hooks: a reader asks any name, and a widget that does not define it answers NONE.

Each reader declares two things at its call, because they are the reader's, not the door's:
  · `wait` — how long it can wait for the answer (a consent gate or a state line asks in passing, a read of the
    card can wait longer). Here, in the engine, a hook runs to its end; `wait` is what bounds it where it runs apart.
  · what an unanswered hook means (`unanswered`, NONE by default) — a hook that raised or did not answer in time is
    DOUBT, not absence: a consent or radius reader takes it as a scope nobody knows (he is asked, the manifest's
    class stands); a reader that paints falls to «no data». A widget with no such hook answers NONE, and there
    the manifest's own declaration stands.

`strict=True` is for the few readers that must tell «it raised» from «it has no such hook» (the install check, the
widget API's error answer): there a raise goes through and only absence is NONE.

WHERE it runs is the door's: a widget made for the user (`budget.binds`: its folder is not engine source) runs in
the widget host (`widgets/host.py`), never in this process — `wait`, or what is left of the time `budget.running`
gave it, is its time there, and past it the call has ended. A shipped widget runs here. Anything that imports a
widget made for the user into the engine by another road is told (`widget` · `escaped`): the guard warns, the door
is the road.
"""
from __future__ import annotations

import importlib
import importlib.abc
import inspect
import sys

from loguru import logger

#: The hook did not answer: absent, raised, or out of time. What that means is the reader's to say.
NONE = object()
#: The usual waits a reader declares: in passing (a gate, a state line), and a read of the card itself.
PASSING_S = 1.5
READ_S = 8.0


def _base(wid: str) -> str:
    """The widget an id names: an instance (`results::4e8213`) is its base's python."""
    return str(wid or "").split("::", 1)[0].strip()


def _module(wid: str, module: str = "data"):
    """The widget's module `module` (`data`, or a path of its own such as `lists/resolve`), entry first: its modules
    import through it."""
    base = _base(wid)
    parts = [p for p in str(module or "data").replace("/", ".").split(".") if p]
    if not base or not all(p.isidentifier() for p in parts) or not all(c.isalnum() or c in "-_" for c in base):
        raise ImportError(f"no widget module for {wid!r}:{module!r}")
    from widgets import paths
    paths.roots()                         # the import path follows the widget roots (a generated one shadows)
    if parts != ["data"]:
        importlib.import_module(f"widgets.{base}.data")
    return importlib.import_module(f"widgets.{base}." + ".".join(parts))


_state = {"here": False}     # True in a process that IS a widget's own (the check's child): its hooks run here


def run_here() -> None:
    """This process is one a widget's python runs in (the widget check's child): every hook runs here, and no
    import of a widget is an escape."""
    _state["here"] = True
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, _Guard)]


def _apart(wid: str) -> bool:
    """Is widget `wid` made for the user, so its python runs in the widget host and never here?"""
    from widgets import budget
    return not _state["here"] and budget.binds(_base(wid))


def _seconds(wait: float) -> float:
    """The time a hook has in the host: what is left of `budget.running`'s, else the reader's `wait`."""
    import time
    from widgets import budget
    cur = budget._running.get()
    return max(0.0, cur[1] - time.monotonic()) if cur else float(wait)


def _in_host(wid: str, name: str, args, kwargs, *, wait: float, module: str = "data", probe: bool = False,
             again: bool = False):
    """Hook `name` of a widget made for the user, run in the widget host. A `TickCtx` first crosses as the host's
    stand-in for it. Raises `host.Raised` (the hook raised) or `host.Ended` (past its time, suspended, cut)."""
    from widgets import host, paths
    from widgets.background import TickCtx
    args = list(args)
    ctx = bool(args) and isinstance(args[0], TickCtx)
    got = host.call(_base(wid), paths.dir_for(_base(wid)) or "", str(name or ""), args[1:] if ctx else args,
                    kwargs, ctx=ctx, seconds=_seconds(wait), module=module, probe=probe, again=again)
    return NONE if got is host.MISSING else got


def _hook(wid: str, name: str, module: str = "data"):
    try:
        from widgets import paths
        if paths.contract_dir(wid):                  # a widget of the contract: the host answers for it
            from widgets._host import bridge
            return bridge.hook(_base(wid), str(name or "")) if module == "data" else None
        fn = getattr(_module(wid, module), str(name or ""), None)
    except Exception as e:  # noqa: BLE001 — a widget whose python does not load answers no hook
        logger.debug(f"hooks: {wid} has no {module} module ({type(e).__name__}: {e})")
        return None
    return fn if callable(fn) else None


class Unfit(TypeError):
    """The hook needs more than this call gives (`_empty(reason)` asked with nothing): it is not a hook for this call."""


def bind(target, args: list | tuple = (), kwargs: dict | None = None):
    """Call a hook with what its signature takes: extra positional values and unknown keywords are dropped, so
    `view_data(q=…)` reaches an old `view_data()` and `prompt_digest(sheet)` reaches a `prompt_digest()`. A hook
    that needs more than the call gives raises `Unfit` without running."""
    kwargs = dict(kwargs or {})
    try:
        sig = inspect.signature(target)
    except (TypeError, ValueError):
        return target(*args, **kwargs)
    params = sig.parameters.values()
    if not any(p.kind is p.VAR_POSITIONAL for p in params):
        args = tuple(args)[:sum(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) for p in params)]
    if not any(p.kind is p.VAR_KEYWORD for p in params):
        names = {p.name for p in params if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)}
        kwargs = {k: v for k, v in kwargs.items() if k in names}
    try:
        sig.bind(*args, **kwargs)
    except TypeError as e:
        raise Unfit(str(e)) from None
    return target(*args, **kwargs)


def may_have(wid: str, name: str) -> bool:
    """Can widget `wid` hold hook `name` at all? Read off its `data.py` SOURCE, without running it: a reader that asks
    every widget (on the event loop) does not import each one to learn it declares nothing (1.6 s measured for one).
    True when the source cannot be read: the call then says."""
    import os
    from widgets import paths
    folder = paths.dir_for(_base(wid))
    try:
        with open(os.path.join(folder or "", "data.py"), encoding="utf-8") as f:
            return str(name) in f.read()
    except OSError:
        return True


def loads(wid: str, module: str = "data") -> str:
    """Why widget `wid`'s python does not load, or "" when it does: for the reader that must say it (the check)."""
    try:
        from widgets import paths
        if _apart(wid):
            _in_host(wid, "", (), {}, wait=READ_S, module=module, probe=True)
        elif paths.contract_dir(wid):
            from widgets._host import bridge
            bridge.live(_base(wid))
        else:
            _module(wid, module)
    except Exception as e:  # noqa: BLE001 — the answer IS the failure
        return f"{type(e).__name__}: {e}"
    return ""


def has(wid: str, name: str, *, module: str = "data") -> bool:
    """Does widget `wid` answer hook `name`?"""
    if _apart(wid):
        try:
            return _in_host(wid, name, (), {}, wait=READ_S, module=module, probe=True) is True
        except Exception as e:  # noqa: BLE001 — a widget whose python does not load answers no hook
            logger.debug(f"hooks: {_base(wid)} has no {name} in the widget host ({type(e).__name__}: {e})")
            return False
    return _hook(wid, name, module) is not None


def call(wid: str, name: str, *args, wait: float, module: str = "data", strict: bool = False, again: bool = False,
         unanswered=NONE, **kwargs):
    """Hook `name` of widget `wid`, called with what its signature takes of `args`/`kwargs`, or NONE. `wait`: how long
    this reader can wait (see the module's note). `strict`: a raise goes through instead of being NONE. `again`: this
    reader declares that running the hook twice changes nothing, so a call cut on the way runs once more.
    `unanswered`: what this reader gets from a hook that EXISTS and did not answer (raised, out of time, ended in the
    host) — a consent reader declares its doubt there; a widget with no such hook still answers NONE."""
    if _apart(wid):
        from widgets import host
        try:
            return _in_host(wid, name, args, kwargs, wait=wait, module=module, again=again)
        except host.Ended as e:                  # not run to its end: a strict reader hears the host's refusal
            if strict:
                return e.refusal
            logger.debug(f"hooks: {_base(wid)}.{name} ended in the widget host ({e}) — unanswered")
            return unanswered
        except Exception as e:  # noqa: BLE001 — the reader decides what an unanswered hook means
            if strict:
                raise
            logger.debug(f"hooks: {_base(wid)}.{name} gave no answer in the widget host ({e}) — unanswered")
            return unanswered
    fn = _hook(wid, name, module)
    if fn is None:
        return NONE
    try:
        return bind(fn, args, kwargs)
    except Unfit:
        return NONE                              # it needs more than this call gives: not a hook for this call
    except Exception as e:  # noqa: BLE001 — the reader decides what an unanswered hook means
        if strict:
            raise
        logger.debug(f"hooks: {_base(wid)}.{name} raised ({type(e).__name__}: {e}) — unanswered")
        return unanswered


def resolved(wid: str, name: str, *, module: str = "data"):
    """Hook `name` of widget `wid` resolved ONCE, for a reader that asks it many times in one pass (a scan): a callable
    that answers as `call` does (NONE when it has none, does not fit or raises)."""
    fn = _hook(wid, name, module)
    try:
        sig = inspect.signature(fn) if fn is not None else None
    except (TypeError, ValueError):
        sig = None
    try:
        one = sig is not None and bool(sig.bind(None))      # it takes one value: called as it is, nothing to drop
    except TypeError:
        one = False

    def run(*args, **kwargs):
        if fn is None:
            return NONE
        try:
            if one and len(args) == 1 and not kwargs:
                return fn(*args)
            if sig is None:
                return bind(fn, args, kwargs)
            try:
                sig.bind(*args, **kwargs)            # its signature read once, not per call
            except TypeError:
                return bind(fn, args, kwargs)        # what it does not take is dropped, as `call` drops it
            return fn(*args, **kwargs)
        except Exception as e:  # noqa: BLE001 — as `call`: the reader decides what an unanswered hook means
            logger.debug(f"hooks: {_base(wid)}.{name} raised ({type(e).__name__}: {e}) — NONE")
            return NONE
    return run


def fresh(wid: str) -> None:
    """Forget what the engine holds of widget `wid`'s python, so the next call reads its folder as it is now (a
    widget just written, forked or removed)."""
    from widgets import paths
    paths.forget_modules(_base(wid))
    importlib.invalidate_caches()


def owner(wid: str):
    """The engine-side service of a backed widget (`owner.py`): it runs in the engine's loop, so it is a module, not
    a hook. Raises when it does not import, and for a widget made for the user, which is never backed."""
    if _apart(wid):
        raise ImportError(f"widget '{_base(wid)}' is made for the user: it has no service in the engine")
    return _module(wid, "owner")


#: every module of a widget made for the user that came into the engine by another road: {module: widget}
_escaped: dict[str, str] = {}


def escaped() -> dict[str, str]:
    """What the guard has told in this process: each module of a widget made for the user imported into the engine
    by a road other than the door, with its widget (`host.health` says it)."""
    return dict(_escaped)


class _Guard(importlib.abc.MetaPathFinder):
    """Warns when a widget made for the user is imported into the engine by any road but the door: its python then
    runs here, with the engine's memory and credentials. It does not refuse (a fork of a shipped widget is imported
    by a fixed name elsewhere, and refusing would break that reader); it tells, once per module."""

    def find_spec(self, name, path=None, target=None):
        parts = name.split(".")
        if len(parts) < 2 or parts[0] != "widgets" or _state["here"]:
            return None
        try:
            from widgets import budget
            if budget.binds(parts[1]):
                _escaped.setdefault(name, parts[1])
                logger.warning(f"hooks: '{name}' was imported into the engine, not run in the widget host")
                from voice.observer import emit
                emit("widget", "escaped", text=name, extra={"id": parts[1]})
        except Exception as e:  # noqa: BLE001 — a guard never breaks an import
            logger.debug(f"hooks: the guard could not read '{name}' ({type(e).__name__}: {e})")
        return None


if not any(isinstance(f, _Guard) for f in sys.meta_path):
    sys.meta_path.insert(0, _Guard())
