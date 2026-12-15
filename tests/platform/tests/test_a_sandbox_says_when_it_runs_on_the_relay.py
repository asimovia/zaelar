"""A sandbox lent no key for a service's TITULAR answers on its stand-in, and a round measured there is not the
product. The lending reads the model table (`config/models.default.json`, each titular's `key_env`) and names every
titular it boots without: the engine log says so, the lab's status prints it. Class: credentials lent as a copy of a
store, never checked against the table that names which keys the product needs."""
from __future__ import annotations

from pathlib import Path

from tests.platform import sandbox_engine as SE


def _table(monkeypatch, titulars: dict):
    from config import models
    monkeypatch.setattr(models, "services", lambda: dict.fromkeys(titulars))
    monkeypatch.setattr(models, "titular", lambda name: {"key_env": titulars[name]})
    monkeypatch.setattr(SE, "ENGINE", Path("/nonexistent-engine"))       # no `.env` of the code root counts here


def test_a_titular_key_in_no_place_is_named(monkeypatch, tmp_path):
    _table(monkeypatch, {"voice_brain": "VOICE_KEY", "stt": "STT_KEY", "reranker": ""})
    store = tmp_path / "zaelar.env"
    store.write_text("STT_KEY=x\nVOICE_KEY=\n# VOICE_KEY=y\n", encoding="utf-8")   # empty and commented are not keys
    assert SE.titular_keys_missing({}, store) == ["voice_brain (VOICE_KEY)"]


def test_a_key_in_the_environment_or_the_store_is_enough(monkeypatch, tmp_path):
    _table(monkeypatch, {"voice_brain": "VOICE_KEY", "stt": "STT_KEY"})
    store = tmp_path / "zaelar.env"
    store.write_text("STT_KEY=x\n", encoding="utf-8")
    assert SE.titular_keys_missing({"VOICE_KEY": "y"}, store) == []
    assert SE.titular_keys_missing({"VOICE_KEY": "y", "STT_KEY": "z"}, None) == []


def test_the_real_table_names_a_key_for_its_voice_titular():
    from config import models
    assert models.titular("voice_brain").get("key_env"), "the check reads `key_env` off the table's titular"


def test_disarm_a_lending_that_reads_no_table_says_nothing(monkeypatch, tmp_path):
    """Disarmed: the check reading no service — the missing key goes unsaid, the guard above sees it."""
    _table(monkeypatch, {"voice_brain": "VOICE_KEY"})
    from config import models
    monkeypatch.setattr(models, "services", lambda: {})
    assert SE.titular_keys_missing({}, None) == []
