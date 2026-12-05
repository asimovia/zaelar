"""widgets/host_child.py — the ONE place where a widget's python runs outside the engine.

`widgets/host.py` starts this as the widget host: one long-lived child for every widget made for the user. It holds
none of the engine — no memory, no connectors, no credentials. A widget reaches the person's data, the network and
its own store through the same doors as before (`widgets.store`, `widgets.access`, the `ctx` of `tick`): here they
are stand-ins that ask the engine, which runs the real door for the call in course.

Wire: one JSON object per line. Requests arrive on stdin; answers and asks leave by a descriptor of their own, and
fd 1 is pointed at stderr before any widget loads, so a `print` in a widget never reaches the wire.

    engine → host   {"id", "wid", "folder", "fn", "args", "kwargs", "ctx"}      run one hook
    host → engine   {"id", "ask": [door, name], "args", "kwargs"}               a door call, from inside that hook
    engine → host   {"id", "reply": value} | {"id", "raise": [type, text]}      its answer
    host → engine   {"id", "result": value} | {"id", "missing": true} | {"id", "raise": [type, text]}

The pieces the widget check's child shares — the call binding, the memory cap, the closed network — live here too.
Nothing in this module imports the engine.
"""
from __future__ import annotations

import base64
import importlib
import importlib.abc
import importlib.util
import inspect
import json
import os
import sys
import threading
import types
from concurrent.futures import ThreadPoolExecutor

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKERS = 4                       # as many hooks at once as the engine's own widget pool


class Refused(Exception):
    """A door said no: what the widget did not declare."""


class Over(Exception):
    """A budget refused this call. The widget's data is as it was."""


class ReachesEngine(ImportError):
    """The widget's python imports a piece of the engine, which a widget made for the user does not reach."""


def closed(*_a, **_k):
    raise OSError("the network is closed for this widget")


def close_network() -> None:
    """Close the network inside this process. It is a patch of `socket`, not a barrier: a widget can undo it."""
    import socket
    socket.socket.connect = socket.create_connection = socket.getaddrinfo = closed


def cap_memory(limit: int) -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    except Exception as e:  # noqa: BLE001 — a platform that cannot cap address space still has the time limit
        sys.stderr.write(f"widget python: no memory cap on this platform ({type(e).__name__})\n")


def bind(target, args: list | tuple = (), kwargs: dict | None = None):
    """Call a hook with what its signature takes: extra positional values and unknown keywords are dropped, so
    `view_data(q=…)` reaches an old `view_data()` and `tick(ctx)` reaches a `tick()`. One form for every hook."""
    kwargs = dict(kwargs or {})
    try:
        params = inspect.signature(target).parameters.values()
    except (TypeError, ValueError):
        return target(*args, **kwargs)
    if not any(p.kind is p.VAR_POSITIONAL for p in params):
        args = tuple(args)[:sum(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) for p in params)]
    if not any(p.kind is p.VAR_KEYWORD for p in params):
        names = {p.name for p in params if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)}
        kwargs = {k: v for k, v in kwargs.items() if k in names}
    return target(*args, **kwargs)


def encode(value):
    """JSON for the wire; bytes travel tagged."""
    if isinstance(value, (bytes, bytearray)):
        return {"__bytes__": base64.b64encode(bytes(value)).decode("ascii")}
    raise TypeError(f"{type(value).__name__} does not cross to a widget")


def decode(obj: dict):
    return base64.b64decode(obj["__bytes__"]) if set(obj) == {"__bytes__"} else obj


def dumps(msg: dict) -> str:
    return json.dumps(msg, default=encode, ensure_ascii=False)


def loads(line: str) -> dict:
    return json.loads(line, object_hook=decode)


class _NoEngine(importlib.abc.MetaPathFinder):
    """Every package of the engine but `widgets` (whose doors are stand-ins here) is out of reach, read off the disk:
    a package the engine gains is out of reach too."""

    def __init__(self):
        self.engine = {d for d in os.listdir(ENGINE) if os.path.isfile(os.path.join(ENGINE, d, "__init__.py"))}
        self.engine.discard("widgets")

    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in self.engine:
            raise refusal(name)
        return None


def refusal(name: str) -> ReachesEngine:
    """The one refusal of a widget made for the user that imports the engine, in the host and in the check child."""
    return ReachesEngine(f"a widget's python does not import the engine ('{name}'); it reaches it through "
                         "widgets.store, widgets.access and the ctx of tick")


def refuse_engine_to(wid: str) -> None:
    """In a process that holds the engine too (the check child): an import of the engine from widget `wid`'s own
    python is refused as the host refuses it, though the engine is already loaded here (a finder never sees that)."""
    import builtins
    engine, real, own = _NoEngine().engine, builtins.__import__, f"widgets.{wid}"

    def guarded(name, globals=None, locals=None, fromlist=(), level=0):
        caller = str((globals or {}).get("__name__") or "")
        if level == 0 and (caller == own or caller.startswith(own + ".")) and name.split(".")[0] in engine:
            raise refusal(name)
        return real(name, globals, locals, fromlist, level)
    builtins.__import__ = guarded


class _Wire:
    """Both ends of the wire, and which call each hook thread is serving."""

    def __init__(self, out):
        self.out, self.lock, self.local = out, threading.Lock(), threading.local()
        self.waiting: dict[str, list] = {}

    def send(self, msg: dict) -> None:
        line = dumps(msg)
        with self.lock:
            self.out.write(line + "\n")
            self.out.flush()

    def ask(self, door: str, name: str, args, kwargs):
        cid = getattr(self.local, "call", None)
        if cid is None:
            raise Refused("a widget reaches the engine only from inside one of its hooks")
        slot = self.waiting[cid] = [threading.Event(), None]
        self.send({"id": cid, "ask": [door, name], "args": list(args), "kwargs": dict(kwargs)})
        slot[0].wait()
        got = self.waiting.pop(cid)[1]
        if "raise" in got:
            kind, text = got["raise"]
            raise {"Refused": Refused, "Over": Over}.get(kind, RuntimeError)(text)
        return got.get("reply")

    def answered(self, msg: dict) -> None:
        slot = self.waiting.get(msg["id"])
        if slot:
            slot[1] = msg
            slot[0].set()


class _Door:
    """A stand-in for one door: every public name is a call the engine answers on the real door."""

    def __init__(self, wire: _Wire, door: str):
        self._wire, self._door = wire, door

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **k: self._wire.ask(self._door, name, a, k)


def _door_module(wire: _Wire, door: str) -> types.ModuleType:
    mod = types.ModuleType(f"widgets.{door}")
    mod.Refused, mod.Over = Refused, Over
    stand_in = _Door(wire, door)
    mod.__getattr__ = lambda name: getattr(stand_in, name)
    if door == "access":
        mod.of = lambda _wid=None: stand_in        # the engine names the widget, by the call in course
    return mod


def _install(wire: _Wire) -> None:
    sys.meta_path.insert(0, _NoEngine())
    import widgets
    for door in ("store", "access"):
        mod = sys.modules[f"widgets.{door}"] = _door_module(wire, door)
        setattr(widgets, door, mod)


_loading = threading.Lock()


def _load(wid: str, folder: str, started=lambda: None):
    """The widget's `data` module, from its folder, as `widgets.<id>.data` (relative imports included). One load at
    a time: a second call must never see a module whose top level is still running. `started` is told when THIS call
    holds the load, so a call still waiting behind another's load has not started."""
    with _loading:
        started()
        return _load_once(wid, folder)


def _load_once(wid: str, folder: str):
    name = f"widgets.{wid}.data"
    if name in sys.modules:
        return sys.modules[name]
    path = os.path.join(folder, "data.py")
    if not os.path.isfile(path):
        return None
    pkg = types.ModuleType(f"widgets.{wid}")
    pkg.__path__ = [folder]
    sys.modules[pkg.__name__] = pkg
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return mod


def _serve(wire: _Wire, msg: dict) -> None:
    cid = msg["id"]
    wire.local.call = cid
    try:
        mod = _load(msg["wid"], msg["folder"], lambda: wire.send({"id": cid, "started": True}))
        if mod is not None and msg.get("module", "data") != "data":       # a module of its own, entry first
            mod = importlib.import_module(f"widgets.{msg['wid']}." + str(msg["module"]).replace("/", "."))
        target = getattr(mod, msg["fn"], None) if mod and msg["fn"] else None
        if msg.get("probe"):                       # does it have the hook (or, with no name, does it load)?
            wire.send({"id": cid, "result": callable(target) if msg["fn"] else mod is not None})
            return
        if not callable(target):
            wire.send({"id": cid, "missing": True})
            return
        args = list(msg.get("args") or [])
        if msg.get("ctx"):
            args.insert(0, _Door(wire, "ctx"))
        wire.send({"id": cid, "result": bind(target, args, msg.get("kwargs"))})
    except BaseException as e:  # noqa: BLE001 — a widget's failure is its answer, never the host's end
        wire.send({"id": cid, "raise": [type(e).__name__, str(e)[:500]]})
    finally:
        wire.local.call = None


def main() -> None:
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    if os.environ.get("ZAELAR_WIDGET_HOST_MEMORY"):
        cap_memory(int(os.environ["ZAELAR_WIDGET_HOST_MEMORY"]))
    wire = _Wire(out)
    _install(wire)
    pool = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="widget-host")
    for line in sys.stdin:
        msg = loads(line)
        if "reply" in msg or ("raise" in msg and "fn" not in msg):
            wire.answered(msg)
        else:
            pool.submit(_serve, wire, msg)
    os._exit(0)


if __name__ == "__main__":
    main()
