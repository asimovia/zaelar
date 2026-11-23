"""An unmet end state runs the app's declared next step before it is said unmet (operator, 2026-11-08).

«Si falla el primer intento, tiene que iterar hasta que el arnés se cumpla.» Measured: a request for an artist was
refused three times on the same provider and nothing tried another; the inline circuit only settled `unmet`.

Mechanism (`nucleo/circuit/__init__.py::_next_step`): an action may declare `on_unmet: [{action, payload}]` in its
manifest — `{key}` filled from the original payload. When its end state is still unmet past the grace period the
circuit runs the next step through the widget's own funnel (`server_api.brain_action`), keeps the SAME end state
owed with a fresh grace, at most `MAX_STEPS`; an action that declares nothing is settled as before. Nothing is
guessed: the steps are the app's data.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from nucleo import circuit
from nucleo.circuit import spec as _spec


@pytest.fixture
def world(monkeypatch):
    ran: list = []

    async def brain_action(wid, action, payload):
        ran.append((wid, action, payload))
        return {"ok": True}
    monkeypatch.setattr("widgets.server_api.brain_action", brain_action)
    manifests = {"musica": {"actions": {
        "play": {"done_when": {"widget": "musica", "field": "here.title", "expect": "changed"},
                 "on_unmet": [{"action": "play", "payload": {"query": "{query}", "source": "youtube"}}]},
        "pause": {"done_when": {"widget": "musica", "field": "here.title", "expect": "absent"}}}}}
    monkeypatch.setattr("widgets.runtime.get", lambda wid: manifests.get(wid))
    return ran


def _entry(action, payload):
    return {"widget": "musica", "action": action, "payload": payload, "born": 1.0, "tries": 0, "id": "s1",
            "done_when": {"widget": "musica", "field": "here.title", "expect": "changed"}}


def test_the_declared_step_runs_with_the_original_words(world):
    e = _entry("play", {"query": "lena hall"})
    assert circuit._next_step(e, now=100.0) is True
    assert world == [("musica", "play", {"query": "lena hall", "source": "youtube"})]
    assert e["step"] == 1 and e["born"] == 100.0 and e["tries"] == 1, "the same end state stays owed, fresh grace"


def test_the_steps_are_bounded_then_it_is_said_unmet(world):
    e = _entry("play", {"query": "lena hall"})
    assert circuit._next_step(e, now=1.0) is True
    assert circuit._next_step(e, now=2.0) is False, "one declared step: the second unmet is the verdict"
    assert len(world) == 1


def test_an_action_that_declares_nothing_is_settled_as_before(world):
    assert circuit._next_step(_entry("pause", {}), now=1.0) is False and world == []


def test_the_tick_runs_the_step_instead_of_settling(world, monkeypatch):
    e = _entry("play", {"query": "lena hall"})
    monkeypatch.setattr(_spec, "open_specs", lambda now=None: [e])
    monkeypatch.setattr(_spec, "attest", lambda entry, now=None: False)
    settled: list = []
    monkeypatch.setattr(circuit, "_settle_unmet_inline", lambda entry, now: settled.append(entry))
    circuit.tick(now=1.0 + circuit.INLINE_GRACE_S + 10)
    assert world and not settled, "past the grace, the declared step ran instead of the unmet verdict"


def test_an_opened_end_state_keeps_the_payload_its_steps_are_rendered_from(monkeypatch):
    monkeypatch.setattr(_spec, "render", lambda wid, action, payload: {"widget": wid, "field": "x", "expect": "present"})
    e = _spec.open_for_action("musica", "play", {"query": "creep"})
    assert e is not None and e["payload"] == {"query": "creep"}


def test_every_declared_step_names_an_action_its_app_has():
    for mf in sorted(Path("widgets").glob("*/manifest.json")):
        acts = (json.loads(mf.read_text(encoding="utf-8")).get("actions") or {})
        for name, spec in acts.items():
            for step in (spec or {}).get("on_unmet") or [] if isinstance(spec, dict) else []:
                assert step.get("action") in acts, f"{mf.parent.name}:{name} steps to an unknown action {step}"


def test_a_step_without_the_words_it_needs_does_not_run(world):
    """A resume (`play` with no query) left unmet must not start another provider with nothing (2026-11-24)."""
    assert circuit._next_step(_entry("play", {}), now=1.0) is False and world == []
    assert circuit._next_step(_entry("play", {"query": "  "}), now=1.0) is False and world == []


def _noop_start(monkeypatch, title):
    """A start the card answered `noop`, read against what the surface REPORTS (`title`)."""
    from nucleo.circuit import reported as _reported, verify as _verify
    monkeypatch.setattr(_spec, "render", lambda wid, action, payload: {"widget": wid, "field": "here.title", "expect": "changed"})
    monkeypatch.setattr(_verify, "current_value", lambda clause: title)
    monkeypatch.setattr(_reported, "unheard", lambda e, now=None: False)
    e = _spec.open_for_action("musica", "play", {"query": "bohemian rhapsody"})
    _spec.landed("musica", "play", {"ok": True, "noop": True}, entry=e)
    return e


def test_a_start_answered_as_already_sounding_owes_that_it_sounds_now(monkeypatch):
    """«The same song, while it sounds»: the card answers `noop`, so the start owes that the title is PRESENT now —
    met by what the surface reports, so `on_unmet` never starts a second player over it (2026-11-24, ev 14337→14349)."""
    e = _noop_start(monkeypatch, "Bohemian Rhapsody")
    assert e["done_when"]["expect"] == "present" and _spec.attest(e) is True


def test_a_noop_start_with_nothing_reported_sounding_is_not_met(monkeypatch):
    """The card's `noop` comes from its stored state; with nothing reported sounding (audio blocked, no screen) it is
    NOT met — the false «already playing» never gets a green verdict, and the declared next step may run."""
    e = _noop_start(monkeypatch, "")
    assert "existing" not in e and _spec.attest(e) is False


def test_a_start_that_did_something_still_owes_its_change(monkeypatch):
    monkeypatch.setattr(_spec, "render", lambda wid, action, payload: {"widget": wid, "field": "here.title", "expect": "changed"})
    other = _spec.open_for_action("musica", "play", {"query": "creep"})
    _spec.landed("musica", "play", {"ok": True, "now_playing": "Creep"}, entry=other)
    assert other["done_when"]["expect"] == "changed" and "existing" not in other
