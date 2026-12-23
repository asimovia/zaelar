"""Every port call of the manager goes through here: a DEADLINE and a MEASURE.

`call(...)` awaits a port coroutine under `asyncio.wait_for` and emits `conv_run/port_slow` when it took longer
than `Config.port_budget_ms`; a timeout raises `PortTimeout`, which the run turns into a visible recovery. `stream`
reads the model's events under ONE transport timeout per request, sized by what it sends and may write
(`model_timeout_ms`, INI-103-T2): past it the request ends in a `Failed`, an error like any other, and the stand-in takes
the step. `TimedStore` measures every
transaction of the store (synchronous by contract, local and short — a lock held for seconds is an event, not a
silence). Deadlines are wall-clock: a port that hangs hangs in real time.
"""
from __future__ import annotations

import asyncio
import time
from contextlib import contextmanager
from typing import AsyncIterator, Awaitable, Callable, TypeVar

from conversation.config import Config
from conversation.ports import Failed, Lease, Store
from conversation.telemetry import Emitter

T = TypeVar("T")


class PortTimeout(TimeoutError):
    def __init__(self, port: str, ms: int) -> None:
        super().__init__(f"{port} did not answer in {ms} ms")
        self.port = port


def _slow(em: Emitter, cfg: Config, port: str, ms: float, refs: dict | None = None, timed_out: bool = False) -> None:
    if ms > getattr(cfg, f"{port}_budget_ms", cfg.port_budget_ms) or timed_out:
        em.emit("conv_run", "port_slow", owner="manager", cause={"kind": "port", "ref": port}, refs=refs or {},
                trace=None if refs else f"port:{port}",       # outside a run, the port is its own flow
                port=port, ms=int(ms), timed_out=timed_out)


async def call(em: Emitter, cfg: Config, port: str, aw: Awaitable[T], timeout_ms: int,
               refs: dict | None = None) -> T:
    t0, timed_out = time.monotonic(), False
    try:
        return await asyncio.wait_for(aw, timeout=max(timeout_ms, 1) / 1000)
    except asyncio.TimeoutError as e:
        timed_out = True
        raise PortTimeout(port, timeout_ms) from e
    finally:
        _slow(em, cfg, port, (time.monotonic() - t0) * 1000, refs, timed_out)


#: how much longer than its size says a model request may take before it is an error: × 3/2
HEADROOM = (3, 2)


def model_timeout_ms(cfg: Config, tokens_in: int, channel: str) -> int:
    """The transport timeout of ONE request to the model, sized by what it sends (`tokens_in`) and what THAT request
    may write — the ceiling of its channel (`model_out_tokens_voice` / `_text`) — with `HEADROOM`, never past
    `model_timeout_max_ms`. The one place it is decided: past it the request is an error like any other — the
    stand-in takes the same step once (`ports.RELAY`); both failing, he is told once and the turn ends."""
    out = cfg.model_out_tokens_voice if channel == "voice" else cfg.model_out_tokens_text
    ms = (cfg.model_base_ms + 1000 * max(0, tokens_in) // cfg.model_in_tokens_per_s
          + 1000 * out // cfg.model_out_tokens_per_s)
    return min(cfg.model_timeout_max_ms, ms * HEADROOM[0] // HEADROOM[1])


async def stream(em: Emitter, cfg: Config, agen: AsyncIterator, refs: dict | None = None,
                 timeout_ms: int | None = None) -> AsyncIterator:
    """The model's events, the whole request under its transport timeout (`model_timeout_ms`): a request returns
    data or an error, and running out of time is that error — a `Failed`, never a wait the pulse revives. Only the
    time spent WAITING on the provider counts: a tool run between two events is not the request's."""
    it, end = agen.__aiter__(), object()
    left = None if timeout_ms is None else timeout_ms / 1000
    try:
        while True:
            t0 = time.monotonic()
            try:
                ev = await asyncio.wait_for(anext(it, end), timeout=None if left is None else max(left, 0.001))
                left = None if left is None else left - (time.monotonic() - t0)
            except asyncio.TimeoutError:
                _slow(em, cfg, "model", (time.monotonic() - t0) * 1000, refs, timed_out=True)
                yield Failed(f"timeout: no whole answer in {timeout_ms} ms", "provider")
                return
            _slow(em, cfg, "model", (time.monotonic() - t0) * 1000, refs)
            if ev is end:
                return
            yield ev
    finally:                                   # a timeout or a stop: the provider's stream is closed, never left open
        closer = getattr(it, "aclose", None)
        if closer is not None:
            await closer()


class TimedStore:
    """The `Store` port, every transaction and snapshot measured."""

    def __init__(self, store: Store, em: Emitter, cfg: Config) -> None:
        self._s, self._em, self._cfg = store, em, cfg

    def acquire(self, account: str, owner: str) -> Lease:
        return self._s.acquire(account, owner)

    def current(self, account: str):
        return self._s.current(account)

    def check(self, lease: Lease) -> None:
        self._s.check(lease)

    @contextmanager
    def tx(self, lease: Lease):
        t0 = time.monotonic()
        try:
            with self._em.deferred(), self._s.tx(lease) as t:   # no port inside: what it says waits for the commit
                yield t
        finally:
            _slow(self._em, self._cfg, "store", (time.monotonic() - t0) * 1000)

    def snapshot(self, account: str):
        t0 = time.monotonic()
        try:
            return self._s.snapshot(account)
        finally:
            _slow(self._em, self._cfg, "store", (time.monotonic() - t0) * 1000)

    def view(self, account: str):
        """What a run reads: no read happens here — each of the view's reads is one bounded query."""
        return self._s.view(account)

    def close(self) -> None:
        self._s.close()

    def __getattr__(self, name: str):          # the adapter's own extras (an audited store's log) stay reachable
        return getattr(self._s, name)


@contextmanager
def measured(em: Emitter, cfg: Config, port: str, refs: dict | None = None):
    """Measure a port call whose deadline the callee enforces itself (the gateway's dispatch)."""
    t0 = time.monotonic()
    try:
        yield
    finally:
        _slow(em, cfg, port, (time.monotonic() - t0) * 1000, refs)


def sync(em: Emitter, cfg: Config, port: str, fn: Callable[[], T]) -> T:
    """A synchronous port call (the mouth's duck / stop: immediate by contract), measured."""
    t0 = time.monotonic()
    try:
        return fn()
    finally:
        _slow(em, cfg, port, (time.monotonic() - t0) * 1000)
