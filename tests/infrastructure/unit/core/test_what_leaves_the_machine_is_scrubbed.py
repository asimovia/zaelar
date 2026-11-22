"""What leaves the machine, or lands in a file beside the timeline, is scrubbed first (V2-778 F4-37, 2026-10-01).

Two places carried the operator's words and the engine's prompt verbatim. The feedback button attaches the
session's newest events to a report — including the `system` category, whose forensic turn capture holds the
whole composed prompt (memory, state, his contacts) — and sends them to us. And the full prompt capture
(`.meshkore/logs/prompts/<session>.jsonl`, ~40 KB a turn) was written unredacted, under the repo root whatever the
workspace, with no size bound, and ON in a hosted account. Now: the evidence drops `system` events and every
string goes through one scrubber (personal secrets + token shapes); the capture is scrubbed, lives under the
workspace, stops at a size cap, and is OFF in a hosted account unless `ZAELAR_LOG_PROMPTS=1` says otherwise.
"""
from __future__ import annotations

import json

_SECRET = "sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAAAAAA"
_PASSWORD = "mi contraseña de netflix es Hunter2!xyz"


def _event(cat, label, payload):
    return {"id": 1, "ts_ms": 0, "topic": "observer", "corr_id": "", "session_id": "s1", "user_id": "u", "cat": cat,
            "kind": "brain", "label": label, "span": "", "ms": None, "model": "", "tokens_in": 0, "tokens_out": 0,
            "ver": "", "payload": json.dumps(payload, ensure_ascii=False)}


def test_the_feedback_evidence_drops_system_events_and_scrubs_the_rest(monkeypatch):
    from observability import flows
    from server import feedback_api as fb
    events = [_event("system", "🧾 turno (prompt+ventana+tools+decisión)", {"system_prompt": "MEMORY: his wife's name"}),
              _event("brain", f"key {_SECRET}", {"text": _PASSWORD, "token": "x"}),
              _event("ui", "ok", {"text": "nada que tapar"})]
    monkeypatch.setattr(flows, "session", lambda sid: {"session_id": sid})
    monkeypatch.setattr(flows, "events", lambda **k: list(events))
    out = fb._build_evidence("s1")
    blob = json.dumps(out, ensure_ascii=False)
    assert all(e.get("cat") != "system" for e in out["events"]), "the forensic prompt capture never leaves"
    assert _SECRET not in blob and "Hunter2!xyz" not in blob, blob
    assert "nada que tapar" in blob, "what has nothing to hide still travels"


