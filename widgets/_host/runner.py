"""One widget's process, from the outside: starts it, calls it, answers what it asks, and ends it when it overstays."""
from __future__ import annotations

import json
import os
import selectors
import subprocess
import tempfile
import time
from typing import Callable

import psutil

from widgets._host import subset, wall
from widgets._host.ctx import Conflict, Failed, Refused

MEMORY = 256 << 20              # bytes; watched from outside, since a process cannot be capped from inside on every system
LINE = 32 << 20                 # bytes of one message
START_S = 10


class Broken(Exception):
    """The widget's code raised, or its process had to be ended. `kind` is the name of what happened."""

    def __init__(self, kind: str, text: str):
        super().__init__(f"{kind}: {text}")
        self.kind = kind


class Runner:
    """`sources`: module → text. `must_seal`: a widget made by a user, which only runs behind a wall that stands."""

    def __init__(self, sources: dict[str, str], must_seal: bool):
        self.sources, self.must_seal = sources, must_seal
        self.proc: subprocess.Popen | None = None
        self.sealed = False
        self.log: list[str] = []

    def call(self, message: dict, answer: Callable, budget_s: float):
        """One function of the widget. `answer(door, args, kwargs)` is what its `ctx` reaches."""
        if self.proc is None or self.proc.poll() is not None:
            self.start()
        end = time.monotonic() + budget_s
        self.send(message)
        while True:
            got = self.receive(end)
            if "ask" in got:
                self.send(self.answered(answer, got))
                continue
            self.log = got.get("log") or []
            if "raise" in got:
                raise Broken(*got["raise"])
            return got["result"]

    @staticmethod
    def answered(answer: Callable, got: dict) -> dict:
        try:
            return {"reply": answer(got["ask"], got["args"], got["kwargs"])}
        except (Refused, Failed, Conflict, KeyError, ValueError) as e:
            return {"raise": [type(e).__name__, str(e.args[0]) if e.args else ""]}
        except TypeError as e:                  # a door called with what it does not take
            return {"raise": ["ValueError", str(e)]}

    def start(self) -> None:
        self.proc = subprocess.Popen(wall.command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
                                     env={"LANG": "C.UTF-8"}, cwd="/", close_fds=True)
        os.set_blocking(self.proc.stdout.fileno(), False)
        self.buffer = b""
        self.eyes = selectors.DefaultSelector()
        self.eyes.register(self.proc.stdout, selectors.EVENT_READ)
        with tempfile.NamedTemporaryFile(prefix="wall-") as witness:
            self.send({"load": self.sources, "modules": list(subset.MODULES), "builtins": list(subset.BUILTINS),
                       "witness": witness.name, "must_seal": self.must_seal, "keep": wall.keep(), "memory": 4 * MEMORY})
            got = self.receive(time.monotonic() + START_S)
        if "raise" in got:
            self.end()
            raise Broken(*got["raise"])
        self.sealed = got["ready"]["sealed"]

    def send(self, message: dict) -> None:
        try:
            left = memoryview(json.dumps(message, ensure_ascii=False).encode() + b"\n")
            while left:
                left = left[self.proc.stdin.write(left):]
        except OSError:
            self.stop("Ended", "its process is gone")

    def receive(self, end: float) -> dict:
        """The next line, watching the clock and the memory while it comes."""
        while b"\n" not in self.buffer:
            left = end - time.monotonic()
            if left <= 0:
                self.stop("Overtime", "it did not answer in its time")
            if self.eyes.select(min(left, 0.1)):
                chunk = self.proc.stdout.read(1 << 20)
                if not chunk:
                    self.stop("Ended", "its process is gone")
                self.buffer += chunk
                if len(self.buffer) > LINE:
                    self.stop("Overmemory", "its message is too long")
            elif self.memory() > MEMORY:
                self.stop("Overmemory", "it took more memory than it may")
        line, _, self.buffer = self.buffer.partition(b"\n")
        try:
            got = json.loads(line)
        except ValueError:
            got = None
        if not isinstance(got, dict):
            self.stop("Ended", "it said what the host does not read")
        return got

    def memory(self) -> int:
        try:
            return psutil.Process(self.proc.pid).memory_info().rss
        except psutil.Error:
            self.stop("Ended", "its process is gone")

    def stop(self, kind: str, text: str):
        self.end()
        raise Broken(kind, text)

    def end(self) -> None:
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()
            self.eyes.close()
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc = None
