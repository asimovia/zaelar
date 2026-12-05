"""widgets/host.py — the engine's half of the widget host: where the python of every widget MADE FOR THE USER runs.

A widget the budgets bind (`budget.binds`: its folder is not engine source) does not run in the engine. Its hooks go
to ONE long-lived child (`widgets/host_child.py`) that holds none of the engine; what the hook needs of the engine —
its store, the person's data, the network, memory from a `tick` — it asks through the same doors as before, and the
engine answers each on the real object (`widgets.store`, `access.of(wid)`, `TickCtx(wid)`), inside the caller's
context and budget. The widget is the one of the call in course: the child never names it.

A hook has its budget's time. Past it, the call has ENDED and its caller hears so; if the child does not answer
within a grace, the whole host is killed — a thread cannot be killed, a process can — and the next call starts a
new one. The widget that hung is the one charged: so many faults in a window and THAT widget is suspended until it is
installed again; every other widget keeps working. A call cut on the way: a read runs once more, an action answers
that its outcome is unknown, and what it declared it leaves (`done_when`) decides.

Installing a widget again restarts the host (`paths.forget_modules`): one mechanism, no module reloads in a live
process. Its network is NOT closed by the system yet (`health()` says so): the doors still count, but a widget's
python can reach the network by itself.
"""
from __future__ import annotations

import contextvars
import itertools
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as _Wait

from loguru import logger

from widgets import host_child as wire
from widgets.check import budgets as B

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRACE = float(os.environ.get("WIDGETS_HOST_GRACE", "2"))   # past a call's time, how long the host has to answer
FAULTS, FAULT_WINDOW = 3, 600.0      # so many hangs of ONE widget in this many seconds, and that widget is suspended
MISSING = object()                                   # the widget has no data module, or no such hook


def _refused(error: str, why: str) -> dict:
    """A hook the host did not run to its end: `error` for the model and the log, `why` the FACT for whoever tells
    him (`wording` words it as `act_failed`'s {why}). Each refusal declares its own, where it happens."""
    return {"ok": False, "error": error, "why": why}


class Ended(Exception):
    """The call has ended without an answer: past its time, cut on the way, suspended, or reaching the engine.
    `refusal` is what the host says of it (`_refused`)."""

    def __init__(self, refusal: dict):
        super().__init__(refusal["error"])
        self.refusal = refusal


class Raised(Exception):
    """The widget's hook raised; `kind` is the name of what it raised."""

    def __init__(self, kind: str, text: str):
        super().__init__(text)
        self.kind = kind


def env(home: str) -> dict:
    """The whole environment of a child that runs a widget's python: where to find python and a locale, and its own
    home. Nothing else of this process — a credential in the engine's environment never reaches a widget."""
    kept = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "SYSTEMROOT", "TMPDIR")
    out = {k: os.environ[k] for k in kept if k in os.environ}
    return {**out, "ZAELAR_WORKSPACE": home, "HOME": home, "PYTHONDONTWRITEBYTECODE": "1"}


class _Call:
    def __init__(self, wid: str, folder: str, fn: str, args, kwargs, ctx: bool, seconds: float, module: str = "data",
                 probe: bool = False, again: bool = False):
        self.wid, self.fn, self.seconds, self.again = wid, fn, float(seconds), bool(again)
        self.msg = {"wid": wid, "folder": folder, "fn": fn, "args": list(args), "kwargs": dict(kwargs), "ctx": ctx,
                    "module": module, "probe": probe}
        self.context = contextvars.copy_context()       # the caller's: its budget, its trace, its turn
        self.future: Future = Future()
        self.over = self.retried = False
        self.started = 0.0                               # when the host said it began running it (0: not yet)


class _Host:
    """One child process and the calls it is serving."""

    def __init__(self):
        self.home = tempfile.mkdtemp(prefix="widget-host-")
        code = f"import sys; sys.path.insert(0, {ENGINE!r}); from widgets import host_child; host_child.main()"
        self.proc = subprocess.Popen(
            [sys.executable, "-I", "-c", code], cwd=self.home,
            env={**env(self.home), "ZAELAR_WIDGET_HOST_MEMORY": str(B.HOST_MEMORY_BYTES)},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        self.calls: dict[str, _Call] = {}
        self.lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True, name="widget-host-read").start()
        threading.Thread(target=self._log, daemon=True, name="widget-host-log").start()
        logger.info(f"widget host up (pid {self.proc.pid}): network {health()['network']}")

    def alive(self) -> bool:
        return self.proc.poll() is None

    def send(self, cid: str, msg: dict) -> None:
        with self.lock:
            self.proc.stdin.write(wire.dumps({"id": cid, **msg}) + "\n")
            self.proc.stdin.flush()

    def _log(self) -> None:
        for line in self.proc.stderr:
            logger.debug(f"widget host: {line.rstrip()[:300]}")

    def _read(self) -> None:
        for line in self.proc.stdout:
            try:
                msg = wire.loads(line)
            except ValueError as e:
                logger.debug(f"widget host: an unreadable line from the host was skipped — {e!r}")
                continue
            call = self.calls.get(msg.get("id"))
            if call is None:
                continue
            if msg.get("started"):
                call.started = time.monotonic()
                continue
            if "ask" in msg:
                _DOORS.submit(self._answer, msg["id"], call, msg)
                continue
            self.calls.pop(msg["id"], None)
            if not call.over:
                call.future.set_result(msg)
        _ended(self)

    def _answer(self, cid: str, call: _Call, msg: dict) -> None:
        door, name = msg["ask"]
        try:
            got = call.context.copy().run(_door, call.wid, door, name, msg.get("args") or [], msg.get("kwargs") or {})
            out = {"reply": got}
            wire.dumps(out)                   # what does not cross (a lock, an object) is refused here, not on the wire
        except Exception as e:  # noqa: BLE001 — the door's refusal is the widget's answer
            out = {"raise": [type(e).__name__, str(e)[:500]]}
        try:
            self.send(cid, out)
        except (OSError, ValueError) as e:     # the host went while its door answered: the call is cut, not lost
            logger.debug(f"widget host: a door answer for {call.wid} found no host — {e!r}")

    def kill(self) -> None:
        try:
            self.proc.kill()
        except OSError as e:
            logger.debug(f"widget host: already gone when killed — {e!r}")


def _door(wid: str, door: str, name: str, args: list, kwargs: dict):
    """One door call of widget `wid`, on the real door. Only its public callables; its own store, never another's."""
    if name.startswith("_"):
        raise wire.Refused(f"widget '{wid}' has no door «{door}.{name}»")
    if door == "store":
        from widgets import store as obj
        if not args or str(args[0]).split("::", 1)[0] != wid:
            raise wire.Refused(f"widget '{wid}' reaches only its own store")
    elif door == "access":
        from widgets import access
        obj = access.of(wid)
    elif door != "ctx":
        raise wire.Refused(f"widget '{wid}' has no door «{door}»")
    else:
        from widgets.background import TickCtx
        obj = TickCtx(wid)
    fn = getattr(obj, name, None)
    if not callable(fn):
        raise wire.Refused(f"widget '{wid}' has no door «{door}.{name}»")
    return fn(*args, **kwargs)


_DOORS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="widget-door")
_ids = itertools.count(1)
_state: dict = {"host": None, "restarts": 0}
_faults: dict[str, list[float]] = {}
_suspended: set[str] = set()
_guard = threading.Lock()


def _host() -> _Host:
    with _guard:
        h = _state["host"]
        if h is None or not h.alive():
            h = _state["host"] = _Host()
        return h


def _submit(call: _Call) -> None:
    h = _host()
    cid = f"c{next(_ids)}"
    h.calls[cid] = call
    try:
        h.send(cid, call.msg)
    except (OSError, ValueError):
        h.calls.pop(cid, None)
        call.future.set_result({"cut": True})


def _ended(h: _Host) -> None:
    """The host is gone: every call it still held is cut. One whose reader declared it may run again (`again`) runs once
    more; any other's outcome is unknown."""
    with _guard:
        if _state["host"] is h:
            _state["host"] = None
            _state["restarts"] += 1
    held, h.calls = list(h.calls.values()), {}
    for call in held:
        if call.over:
            continue
        if call.again and not call.retried:
            call.retried = True
            _submit(call)
        else:
            call.future.set_result({"cut": True})


def _hung(h: _Host, call: _Call) -> None:
    """Past its time and its grace and still unanswered: the host goes, and the widget charged is the one whose call
    the host said STARTED and has not finished — this call when it started, else the oldest started one it waited
    behind (another's load, a hook that hangs). A call that only waited is never charged; none started: nobody is."""
    if call not in h.calls.values():
        return
    now = time.monotonic()
    started = [c for c in h.calls.values() if c.started]
    culprit = call if call.started else (min(started, key=lambda c: c.started) if started else None)
    if culprit is not None:
        with _guard:
            seen = _faults[culprit.wid] = [t for t in _faults.get(culprit.wid, []) if now - t < FAULT_WINDOW] + [now]
            if len(seen) >= FAULTS:
                _suspended.add(culprit.wid)
    logger.warning(f"widget host: {call.wid}.{call.fn} unanswered past its time; host restarted"
                   + (f", '{culprit.wid}' {culprit.fn} charged" if culprit else ", nobody charged (none had started)")
                   + (" and suspended" if culprit and culprit.wid in _suspended else ""))
    h.kill()


def call(wid: str, folder: str, fn: str, args=(), kwargs=None, *, ctx: bool = False, seconds: float | None = None,
         module: str = "data", probe: bool = False, again: bool = False):
    """Run hook `fn` of widget `wid` (its code in `folder`, its module `module`) in the host and wait for it, at most
    its time. Answers the hook's value or MISSING; `probe` answers whether the hook exists, without running it. A hook
    that raised raises `Raised`; a call the host did not run to its end raises `Ended` with its refusal. `again`: the
    READER declares that running it twice changes nothing, so a cut on the way runs it once more (default: it does
    not, and the outcome is unknown)."""
    if wid in _suspended:
        raise Ended(_refused(f"widget '{wid}' is suspended: it hung {FAULTS} times; install it again to run it",
                             "the widget kept hanging, so it was stopped until it is made or installed again"))
    c = _Call(wid, folder, fn, args, kwargs or {}, ctx, B.CALL_SECONDS if seconds is None else seconds, module, probe,
              again or probe)
    _submit(c)
    try:
        got = c.future.result(timeout=c.seconds)
    except _Wait:
        c.over = True
        h = _state["host"]
        if h is not None:
            threading.Timer(GRACE, _hung, (h, c)).start()
        raise Ended(_refused(f"widget '{wid}' ended after {c.seconds:g}s: what it had not saved by then is not kept",
                             "the widget took longer than it is allowed, so it was stopped; what it had not saved is "
                             "not kept")) from None
    if got.get("missing"):
        return MISSING
    if got.get("cut"):
        raise Ended(_refused(f"widget '{wid}' was cut on the way: its outcome is unknown",
                             "the widget was interrupted while doing it, so it is not known whether it was done"))
    if got.get("raise", [""])[0] == "ReachesEngine":
        raise Ended(_refused(f"widget '{wid}' failed: {got['raise'][1]}", "this copy of the widget uses parts of the "
                             "assistant itself, which a widget made for him cannot reach; it has to be made again to "
                             "work"))
    if "raise" in got:
        raise Raised(*got["raise"])
    return got.get("result")


def forget(wid: str) -> None:
    """Widget `wid` was installed again (or removed): the host restarts, so no process answers from its old code, and
    the widget is no longer suspended."""
    with _guard:
        _suspended.discard(wid)
        _faults.pop(wid, None)
        h, _state["host"] = _state["host"], None
    if h is not None:
        h.kill()


def health() -> dict:
    """What the host is, said plainly: whether it runs, which widgets are suspended, which modules of a widget made for
    the user ran in the engine by another road (`escaped`: the guard warns, it does not refuse), and how its network is
    closed."""
    from widgets import hooks
    h = _state["host"]
    return {"running": bool(h and h.alive()), "pid": h.proc.pid if h and h.alive() else None,
            "restarts": _state["restarts"], "suspended": sorted(_suspended), "escaped": hooks.escaped(),
            "network": "open: not closed by the system yet, the widget's python can reach the network by itself"}
