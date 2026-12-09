"""INI-088 — a transport cause a plugin logged explains only the failure right behind it.

A plugin logs a refused socket inside its `except`, then reconnects and succeeds: hours later an unrelated bare error
must not carry that old «refused». And a plugin package that serves both families (ear and voice) cannot say whose
failure it logged, so neither takes it.

Disarm (measured 2026-12-09): with `relay._FRESH_S` unbounded the first test reds (the old cause is named); writing the
capture to every family the package serves reds the second.
"""
from __future__ import annotations

import errno
import logging

import pytest

from voice.engine.speech import relay


class _Provider:
    __module__ = "livekit.plugins.fakeplug.tts"
    label = "fakeplug.TTS"


def _logged_refusal() -> None:
    try:
        raise ConnectionRefusedError(errno.ECONNREFUSED, "refused")
    except ConnectionRefusedError:
        logging.getLogger("livekit.plugins.fakeplug").warning("reconnecting")


@pytest.fixture(autouse=True)
def _clean():
    yield
    relay.forget("tts")
    relay.forget("stt")


def test_an_old_logged_refusal_does_not_label_a_later_bare_error(monkeypatch):
    inst = _Provider()
    relay.track("tts", [("fake", inst)])
    clock = [1000.0]
    monkeypatch.setattr(relay.time, "monotonic", lambda: clock[0])
    _logged_refusal()                                  # the reconnect then succeeds: no failure follows
    clock[0] += 3600.0
    relay.note("tts", inst, RuntimeError("bare"))
    assert "refused" not in relay.take_cause("tts", "fake").lower()


def test_a_fresh_logged_refusal_still_names_the_failure_behind_it(monkeypatch):
    inst = _Provider()
    relay.track("tts", [("fake", inst)])
    _logged_refusal()
    relay.note("tts", inst, RuntimeError("bare"))
    assert "refused" in relay.take_cause("tts", "fake").lower()


def test_a_package_serving_both_families_labels_neither():
    ear, voice = _Provider(), _Provider()
    relay.track("stt", [("fake", ear)])
    relay.track("tts", [("fake", voice)])
    _logged_refusal()
    relay.note("tts", voice, RuntimeError("bare"))
    relay.note("stt", ear, RuntimeError("bare"))
    assert "refused" not in relay.take_cause("tts", "fake").lower()
    assert "refused" not in relay.take_cause("stt", "fake").lower()
