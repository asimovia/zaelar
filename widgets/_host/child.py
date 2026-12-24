"""The process a widget's logic runs in: one for each widget, with an empty environment and none of the engine in it.

It imports the standard library and nothing else, reads no file of the widget (its sources arrive by the wire) and reaches the
world only by asking. The walls are the system's (`wall.py`); the short list of built-in names and modules is the subset of
the contract, so that a widget that ran here runs on any host.

One JSON object per line, on descriptors of its own: a `print` of the widget is kept for its log.

    host → child   {"load": {module: source}, "modules", "builtins", "witness", "must_seal", "keep", "memory"}   once
    child → host   {"ready": {"sealed": bool}} | {"raise": [kind, text]}
    host → child   {"fn", "args", "now", "zone", "lang", "settings"}              one call at a time
    child → host   {"ask": [door, …], "args", "kwargs"}                           from inside the call
    host → child   {"reply": value} | {"raise": [kind, text]}
    child → host   {"result": value, "log": [line]} | {"raise": [kind, text], "log"}
"""
from __future__ import annotations

import builtins
import importlib
import json
import os
import socket
import sys
import time
import types


class Refused(Exception):
    pass


class Failed(Exception):
    pass


class Conflict(Exception):
    pass


_RAISED = {e.__name__: e for e in (Refused, Failed, Conflict, KeyError, ValueError)}


def sealed(witness: str, keep: list[str]) -> bool:
    """Is the wall standing, whole? The host leaves a file that nobody inside may read; no socket may open; it is not root and cannot
    be again; and where it built its own tree (`keep`), the root is that one and not the machine's."""
    closed = []
    for reach in (lambda: open(witness).close(), lambda: socket.create_connection(("127.0.0.1", 9), 0.2).close(), lambda: os.setuid(0)):
        try:
            reach()
        except OSError as e:
            closed.append(not isinstance(e, ConnectionRefusedError))    # refused by the machine: it did reach it
    return closed == [True, True, True] and (not keep or set(os.listdir("/")) <= {path.split("/")[1] for path in keep})


def stands(witness: str, keep: list[str], memory: int) -> bool:
    """Builds the wall where it is for the process to build, and proves it. One that was left half built counts as none."""
    if keep:
        try:
            shut_in(keep, memory)
        except OSError as e:
            sys.stderr.write(f"no wall here: {e}\n")
            return False
    return sealed(witness, keep)


# ── the wall on Linux: the process builds it around itself, as root, and then stops being root for good ───────────

_MS = {"rdonly": 1, "nosuid": 2, "nodev": 4, "remount": 32, "bind": 4096, "rec": 16384, "private": 262144}
_NO_NEW_PRIVS = 38


def shut_in(keep: list[str], memory: int) -> None:
    """A network, a file tree and a user of its own. The tree holds `keep`, read only, and nothing else.

    It is built on `/tmp`, seen only from here. Raises `OSError` where the system does not allow it (`stands` decides).
    """
    import ctypes
    import resource
    libc = ctypes.CDLL(None, use_errno=True)

    def mount(source: str, target: str, kind: str, *flags: str) -> None:
        if libc.mount(source.encode(), target.encode(), kind.encode() or None, sum(_MS[f] for f in flags), None):
            raise OSError(ctypes.get_errno(), f"mount {target}")

    os.unshare(os.CLONE_NEWNET | os.CLONE_NEWNS | os.CLONE_NEWIPC)
    mount("none", "/", "", "rec", "private")
    mount("tmpfs", "/tmp", "tmpfs", "nosuid", "nodev")
    for path in keep:
        if os.path.isdir(path):
            os.makedirs("/tmp" + path, exist_ok=True)
            mount(path, "/tmp" + path, "", "bind")
            mount("none", "/tmp" + path, "", "bind", "remount", "rdonly", "nosuid", "nodev")
    mount("none", "/tmp", "", "remount", "rdonly", "nosuid", "nodev")
    os.chroot("/tmp")
    os.chdir("/")
    user = 100_000 + os.getpid()                # its own: it can signal nobody and shares no limit
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.setgroups([])
    os.setresgid(user, user, user)
    os.setresuid(user, user, user)
    if libc.prctl(_NO_NEW_PRIVS, 1, 0, 0, 0):
        raise OSError(ctypes.get_errno(), "prctl")


class Wire:
    def __init__(self, incoming, outgoing):
        self.incoming, self.outgoing = incoming, outgoing

    def send(self, message: dict) -> None:
        self.outgoing.write(json.dumps(message, ensure_ascii=False, allow_nan=False) + "\n")
        self.outgoing.flush()

    def next(self) -> dict:
        line = self.incoming.readline()
        if not line:
            os._exit(0)                         # the host is gone
        return json.loads(line)

    def ask(self, *door, args=(), kwargs=None):
        self.send({"ask": list(door), "args": list(args), "kwargs": kwargs or {}})
        got = self.next()
        if "raise" in got:
            kind, text = got["raise"]
            raise _RAISED.get(kind, Failed)(text)
        return got["reply"]


class Rows:
    def __init__(self, wire: Wire, door: tuple):
        self._wire, self._door = wire, door

    def __getattr__(self, name: str):
        return lambda *a, **k: self._wire.ask(*self._door, name, args=a, kwargs=k)


class Ctx:
    """The values of the call, and every door as a question to the host, which is the one that knows what is allowed."""

    def __init__(self, wire: Wire, call: dict):
        self._wire = wire
        self.now, self.zone, self.lang, self.settings = call["now"], call["zone"], call["lang"], call["settings"]

    def rows(self, collection):
        return Rows(self._wire, ("rows", collection))

    def widget(self, id, collection):
        return Rows(self._wire, ("widget", id, collection))

    def __getattr__(self, name: str):
        return lambda *a, **k: self._wire.ask(name, args=a, kwargs=k)


class Loader:
    """The widget's modules, from their sources. Any import that is not in the list does not exist."""

    def __init__(self, sources: dict, modules: list, names: list):
        self.sources, self.loaded, self.log = sources, {}, []
        self.modules = {m: importlib.import_module(m) for m in modules}
        self.names = {n: getattr(builtins, n) for n in names if hasattr(builtins, n)}
        self.names.update(__import__=self.bring, print=self.print)
        host = types.ModuleType("host")
        host.Refused, host.Failed, host.Conflict = Refused, Failed, Conflict
        self.modules["host"] = host

    def print(self, *values, sep=" ", end="", **_):
        self.log = (self.log + [(str(sep).join(map(str, values)) + str(end))[:2000]])[-200:]

    def bring(self, name, globals=None, locals=None, fromlist=(), level=0):
        if name in self.modules:
            return self.modules[name]
        if name not in self.sources or level:
            raise ImportError(f"a widget has no module `{name}`")
        if name not in self.loaded:
            self.load(name)
        for part in fromlist or ():             # `from logic import letters`
            if f"{name}.{part}" in self.sources and not hasattr(self.loaded[name], part):
                setattr(self.loaded[name], part, self.bring(f"{name}.{part}", fromlist=("*",)))
        return self.loaded[name]

    def load(self, name: str):
        module = self.loaded[name] = types.ModuleType(name)
        module.__dict__["__builtins__"] = self.names
        exec(compile(self.sources[name], name.replace(".", "/") + ".py", "exec", dont_inherit=True), module.__dict__)
        return module


def told(error: BaseException) -> list:
    """What went wrong and where in the widget's own files, for its log. Never a trace of the host."""
    at, tb = "", error.__traceback__
    while tb:
        name = tb.tb_frame.f_code.co_filename
        at = f" ({name}:{tb.tb_lineno})" if name.startswith("logic") else at
        tb = tb.tb_next
    return [type(error).__name__, f"{error}"[:500] + at]


def serve(wire: Wire, loader: Loader) -> None:
    logic = loader.loaded["logic"]
    while True:
        call = wire.next()
        loader.log = []
        try:
            fn = getattr(logic, call["fn"]) if call["fn"] != "MIGRATIONS" else logic.MIGRATIONS[call["shape"]]
            args = call["args"]
            answer = {"result": fn(Ctx(wire, call), *args) if isinstance(args, list) else fn(Ctx(wire, call), **args)}
            json.dumps(answer, allow_nan=False)
        except Exception as e:  # noqa: BLE001 — any failure of the widget is its answer
            answer = {"raise": told(e)}
        wire.send({**answer, "log": loader.log})


def main() -> None:
    os.environ["TZ"] = "UTC"
    time.tzset()
    wire = Wire(os.fdopen(os.dup(0), "r", encoding="utf-8"), os.fdopen(os.dup(1), "w", encoding="utf-8"))
    os.dup2(2, 1)
    first = wire.next()
    try:
        loader = Loader(first["load"], first["modules"], first["builtins"])     # the library's own modules: none of the widget yet
        shut = stands(first["witness"], first["keep"], first["memory"])
        if first["must_seal"] and not shut:
            raise Refused("there is no wall around this process")
        loader.load("logic")
    except Exception as e:  # noqa: BLE001 — a widget that does not load says why
        wire.send({"raise": told(e)})
        return
    wire.send({"ready": {"sealed": shut}})
    serve(wire, loader)


if __name__ == "__main__":
    main()
