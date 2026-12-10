"""search/hooks.py — the service's few outward calls, as SEAMS the host wires at boot (V2-782 T5.1).

`search/` never imports `nucleo/flash` or `voice`: the turn calls the service, the service never calls the turn
(`tests/search/unit/test_the_search_service_owes_the_turn_nothing.py` is the ratchet). Two things the old
modules did reach for are kept as callables the server sets in its lifespan (`server/boot_halves.py`):

  · `on_chain_failure(kind, detail)` — lights the operator's status light (`voice.health_state.record("search", …)`
    in the engine; nothing in a standalone process).
  · `emit(family, label, **extra)` — the observability bus (`voice.observer.emit`), so the service's own rows
    (route chosen, provider answered) land on the timeline when it runs inside the engine.
  · `room(what)` — an async context manager around a Chromium launch (`nucleo.workers.room.room_for`, V2-867 F2):
    in the engine the launch waits for room on the host, pausing the newest worker; alone it launches at once.
  · `proxy()` — the local proxy the browser and the direct fetches leave through while an egress tunnel is up
    (`nucleo.daemon_egress.link.proxy_url`, V2-836); None — a direct connection, as always — otherwise or alone.
  · `model(system, user)` — one short structured call to the host's fast, non-reasoning model (the engine's
    `media_condition` route), for the media door's condition reader (`media.read_condition`); alone, None: no reader,
    so no condition is read and nothing is filtered.
  · `sentence()` — the words of the turn now running (`nucleo.request.model.heard`): what the person SAID, which the condition
    is read from, since a query the model writes can drop «today». Alone, "".

Unset, every seam is a no-op: the service works alone, which is the point of making it a service.
"""
from __future__ import annotations

import contextlib
from typing import AsyncContextManager, Callable

from loguru import logger

on_chain_failure: Callable[[str, str], None] | None = None
emit: Callable[..., None] | None = None
#: The host's declared resource policy (`nucleo.workers.envelope.policy` in the engine): `browser_bg_wait_s` lives there.
policy: Callable[[], dict] | None = None
#: The host's room for a heavy launch (`nucleo.workers.room.room_for` in the engine, V2-867 F2).
room: Callable[[str], AsyncContextManager] | None = None
#: The host's egress proxy URL while a tunnel is up, else None (`nucleo.daemon_egress.link.proxy_url`, V2-836).
proxy: Callable[[], str | None] | None = None
#: The host's fast structured model: `(system, user) -> text | None` (INI-090 S5, `media.read_condition`).
model: Callable[[str, str], str | None] | None = None
#: The words of the turn running now (`nucleo.request.model.heard` in the engine), or "".
sentence: Callable[[], str] | None = None
#: The identity of the turn running now (its trace), so a refusal of this turn is told from a later answer.
turn: Callable[[], str] | None = None


def egress_proxy() -> str | None:
    """The proxy a launch or a direct fetch uses right now, or None (direct) — always None when the service runs alone."""
    if proxy is None:
        return None
    try:
        return proxy() or None
    except Exception as e:  # noqa: BLE001 — the tunnel is additive: a search never fails on it
        logger.debug(f"search.hooks: the proxy hook raised ({e!r})")
        return None


def declared(key: str, default: float) -> float:
    """One number of the host's declared policy, or `default` when the service runs alone."""
    try:
        return float((policy() if policy is not None else {}).get(key, default))
    except Exception as e:  # noqa: BLE001 — an unreadable policy keeps the default
        logger.debug(f"search.hooks: policy unreadable ({e!r})")
        return default


def chain_failed(kind: str, detail: str) -> None:
    if on_chain_failure is None:
        return
    try:
        on_chain_failure(kind, detail)
    except Exception as e:  # noqa: BLE001 — a status light must never take a search down
        logger.debug(f"search.hooks: the failure hook raised ({e!r})")


def note(family: str, label: str, **extra) -> None:
    if emit is None:
        return
    try:
        emit(family, label, **extra)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"search.hooks: the emit hook raised ({e!r})")


def room_for(what: str) -> AsyncContextManager:
    """The host's room for a launch of `what`, or an empty context when the service runs alone."""
    if room is None:
        return contextlib.nullcontext()
    return room(what)


def ask_model(system: str, user: str) -> str | None:
    """The host's fast model's answer, or None when the service runs alone or the call fails — a reader that cannot
    read leaves its caller's default, never raises."""
    if model is None:
        return None
    try:
        return model(system, user)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"search.hooks: the model hook raised ({e!r})")
        return None


def turn_key() -> str:
    """The turn running now as an identity (its trace; his words when it has none), or "" with no turn."""
    try:
        return str((turn() if turn is not None else "") or "") or turn_sentence()
    except Exception as e:  # noqa: BLE001
        logger.debug(f"search.hooks: the turn hook raised ({e!r})")
        return turn_sentence()


def turn_sentence() -> str:
    """What the person said in the turn running now, or "" (alone, or no turn in this context)."""
    if sentence is None:
        return ""
    try:
        return str(sentence() or "")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"search.hooks: the sentence hook raised ({e!r})")
        return ""
