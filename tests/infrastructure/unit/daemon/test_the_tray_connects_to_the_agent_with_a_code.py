"""The installed daemon asks for the pairing code itself (INI-056 §4.1, I-08): the step the install wizard points at.

  · with a relay to pair with, the menu carries «Connect to my agent…» (in the computer's language: the wizard quotes
    that label), first after the status line; without one, no such item;
  · choosing it opens the system's input dialog and hands what was typed to the relay's own `pair_and_connect`; a
    cancel does nothing; every refusal is said in words he can act on (wrong/used/expired → get a new code);
  · the first start of an unpaired copy asks at once; a paired one never does;
  · the dialog's text is spliced into AppleScript / PowerShell, so a quote in it can never close the string;
  · `zaelar-daemon pair CODE` exists — the screen's «from a terminal» fold names it.

Disarm (seen red 2026-11-28): the `relay.get("available")` guard in `tray/model.py` replaced by `True` →
`test_the_item_needs_a_relay` fails.
"""
from __future__ import annotations

import pytest

from daemon.relay.pair import PairingError

HEALTH = {"ok": True, "version": "0.9.3", "configured": True, "browser": {"state": "ready"}}
LOCAL = {"enabled": True, "reason": ""}


class _FakePairing:
    def __init__(self, available=True, paired=False, fail=""):
        self.available, self.paired, self.fail, self.codes = available, paired, fail, []

    def state(self):
        return {"available": self.available, "paired": self.paired}

    def pair(self, code):
        self.codes.append(code)
        if self.fail:
            raise PairingError(self.fail, "refused")
        return {"account_hint": "", "relay_url": "https://relay.invalid", "connecting": True}


def _controller(pairing, typed="ABCD-EFGH", lang="en"):
    from daemon.tray.controller import Controller
    said, asked = [], []

    def ask(prompt, ok, cancel):
        asked.append((prompt, ok, cancel))
        return typed
    c = Controller(43918, notify=lambda title, msg: said.append(msg), health_fn=lambda: HEALTH,
                   target_fn=lambda: LOCAL, ask=ask, pairing=pairing, lang=lang)
    return c, said, asked


@pytest.mark.parametrize("lang,label", [("en", "Connect to my agent…"), ("es", "Conectar con mi agente…")])
def test_the_menu_offers_to_connect_in_the_computers_language(lang, label):
    from daemon.tray import model
    v = model.view(HEALTH, LOCAL, relay={"available": True, "paired": False}, lang=lang)
    assert [i.id for i in v.items][:2] == ["status", "pair"]
    assert v.items[1].label == label and v.items[1].enabled


def test_the_item_needs_a_relay():
    from daemon.tray import model
    for relay in (None, {"available": False, "paired": False}):
        assert "pair" not in [i.id for i in model.view(HEALTH, LOCAL, relay=relay).items], relay


def test_the_wizards_label_is_the_trays_label():
    """The wizard quotes the tray item verbatim, per language: the two must never drift apart."""
    import json
    from pathlib import Path

    from daemon.tray.words import say
    root = Path(__file__).resolve().parents[4]
    for lang in ("en", "es"):
        where = json.loads((root / f"i18n/genesis/{lang}/ui.json").read_text(encoding="utf-8"))["daemon.wiz.s4.where"]
        assert f"«{say('pair', lang)}»" in where, (lang, where)


def test_choosing_it_pairs_with_what_was_typed():
    pairing = _FakePairing()
    c, said, asked = _controller(pairing, typed="abcd efgh", lang="es")
    c.act("pair")
    assert asked == [("Escribe el código que ves en la página de tu agente", "Conectar", "Cancelar")]
    assert pairing.codes == ["abcd efgh"], "the relay's own normaliser reads it"
    assert said == ["Conectado con tu agente."]


def test_a_cancel_does_nothing():
    pairing = _FakePairing()
    c, said, _ = _controller(pairing, typed="")
    c.act("pair")
    assert pairing.codes == [] and said == []


@pytest.mark.parametrize("code,key", [("rejected", "pair_rejected"), ("bad_code", "pair_bad_code"),
                                      ("unreachable", "pair_unreachable"), ("no_relay", "pair_no_relay")])
def test_every_refusal_says_what_to_do(code, key):
    from daemon.tray.words import say
    c, said, _ = _controller(_FakePairing(fail=code))
    c.act("pair")
    assert said == [say(key, "en")]


def test_the_first_start_asks_only_when_unpaired(monkeypatch):
    for pairing, expected in ((_FakePairing(), True), (_FakePairing(paired=True), False),
                              (_FakePairing(available=False), False)):
        c, _, _ = _controller(pairing)
        started = []
        monkeypatch.setattr(c, "act_async", lambda item: started.append(item))
        assert c.ask_to_pair_on_first_run() is expected
        assert started == (["pair"] if expected else [])


def test_the_dialog_text_cannot_close_its_string(monkeypatch):
    from daemon import picker
    for platform in ("darwin", "win32"):
        monkeypatch.setattr(picker.sys, "platform", platform)
        cmd = picker._ask_command('code"); do shell script "x', "Connect'", "Cancel\\")
        body = cmd[-1]
        assert 'do shell script "x' not in body and "Connect'" not in body and "Cancel\\" not in body, body


def test_the_terminal_has_a_pair_command(monkeypatch):
    from daemon import cli
    from daemon.relay import pair as pairing
    seen = []
    monkeypatch.setattr(pairing, "pair", lambda code, url="": seen.append((code, url)) or {"account_hint": ""})
    assert cli.main(["zaelar-daemon", "pair", "ABCD-EFGH"]) == 0
    assert seen == [("ABCD-EFGH", "")]


def test_the_language_follows_the_override(monkeypatch):
    from daemon.tray import words
    for raw, expected in (("es_ES.UTF-8", "es"), ("es", "es"), ("en-GB", "en"), ("fr", "en"), ("", "en")):
        assert words._pick(raw) == expected, raw
    words.lang.cache_clear()
    monkeypatch.setenv("ZAELAR_DAEMON_LANG", "es")
    try:
        assert words.lang() == "es"
    finally:
        words.lang.cache_clear()
