"""The agent's voice is ONE setting: one writer (`config.settings.update(assistant_voice=<id>)`), one reader
(`voices.selected_voice()` through `config.settings`), and the change reaches the next spoken turn.

Class: a setting with two stores, one of them dead, and a reader of per-install state that resolves its file
around the workspace. The phone's «change voice» row wrote an in-memory INDEX (`POST /config` →
`STATE["voice"]`) that no TTS read, and the TTS read `<repo>/config/settings.json` while the writer wrote
`<workspace>/config/settings.json` — so with `ZAELAR_WORKSPACE` set no path could change the voice.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3]


def test_a_voice_written_in_a_workspace_is_the_voice_the_tts_reads(tmp_path):
    """With `ZAELAR_WORKSPACE` pointing away from the repo, the saved voice is the one the TTS builder gets.
    A subprocess, because the workspace is resolved at import time and the test session relocates the file."""
    ws = tmp_path / "ws"
    (ws / "config").mkdir(parents=True)
    (ws / "config" / "settings.json").write_text(json.dumps({"stt_language": "es"}), encoding="utf-8")
    code = (
        "from config import settings\n"
        "from voice.engine.speech import voices\n"
        "r = settings.update({'assistant_voice': 'Mercedes'})\n"
        "print(voices.selected_voice('inworld'))\n"
    )
    env = dict(os.environ, ZAELAR_WORKSPACE=str(ws), ZAELAR_LANGUAGE="es", ASSISTANT_VOICE="")
    out = subprocess.run([sys.executable, "-c", code], cwd=ENGINE, env=env, capture_output=True, text=True,
                         timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip().splitlines()[-1:] == ["Mercedes"]


def test_the_voice_reader_goes_through_the_settings_owner():
    """`voices.py` never opens a settings file of its own: the path has one owner (`config.settings`)."""
    src = (ENGINE / "voice" / "engine" / "speech" / "voices.py").read_text(encoding="utf-8")
    assert "settings.json\"" not in src and "ZAELAR_ROOT" not in src


def test_no_voice_index_is_written_anywhere():
    """The in-memory index and its `POST /config` door are gone: the only voice a surface sends is an id."""
    offenders = []
    for p in list(ENGINE.glob("server/*.py")) + list(ENGINE.glob("config/*.py")):
        if re.search(r'STATE\["voice"\]\s*=', p.read_text(encoding="utf-8")):
            offenders.append(p.name)
    api = (ENGINE / "frontend" / "app" / "services" / "api.js").read_text(encoding="utf-8")
    va = (ENGINE / "server" / "voice_api.py").read_text(encoding="utf-8")
    assert not offenders, offenders
    assert "setVoiceConfig" not in api
    assert '@router.post("/config")' not in va


def test_a_picked_voice_reaches_the_live_tts(monkeypatch):
    """Choosing a voice re-points the voice that is speaking: the next turn uses it, no reconnect."""
    from config import settings
    from voice.engine.speech import live_tts

    calls = []

    class FakeTTS:
        def update_options(self, voice_id=None, language=None):
            calls.append(voice_id)

    tts = FakeTTS()
    live_tts.attach(tts, "inworld")
    monkeypatch.setenv("ZAELAR_TTS", "inworld")
    try:
        r = settings.update({"assistant_voice": "Mercedes"})
    finally:
        live_tts.detach(tts)
    assert calls == ["Mercedes"]
    assert r["needs_reconnect"] is False
    assert settings.get("assistant_voice") == "Mercedes"


def test_the_catalogue_names_the_current_voice_by_its_id(monkeypatch):
    """`/api/voices` says which voice is in use from the saved id, never from an index of its own."""
    import asyncio

    from config import settings
    from server import voice_api
    from voice.engine.speech import voices

    monkeypatch.setattr(voices, "tts_provider", lambda: "inworld")
    monkeypatch.setattr(voices, "voices_for", lambda p=None, lang=None: [
        {"voice": "Alvaro", "label": "Alvaro"}, {"voice": "Mercedes", "label": "Mercedes"}])
    settings._write(dict(settings._read(), assistant_voice="Mercedes"))
    body = json.loads(asyncio.run(voice_api.voices()).body)
    assert body["voice"] == "Mercedes"
    assert body["ids"][body["current"]] == "Mercedes"
