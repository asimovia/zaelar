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
    def __init__(self, available=True, paired=False, fail="", dismissed=False):
        self.available, self.paired, self.fail, self.codes = available, paired, fail, []
        self.was_dismissed = dismissed

    def dismissed(self):
        return self.was_dismissed

    def dismiss(self):
        self.was_dismissed = True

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
    from daemon.tray.words import say
    v = model.view(HEALTH, LOCAL, relay={"available": True, "paired": False}, egress={"enabled": False}, lang=lang)
    assert [i.id for i in v.items][:2] == ["status", "pair"]
    assert v.items[1].label == label and v.items[1].enabled
    tunnel = next(i for i in v.items if i.id == "egress")
    assert tunnel.tooltip == say("egress_consent", lang), "the tooltip that IS his consent speaks his language"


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
        quoted = f"“{say('pair', lang)}”" if lang == "en" else f"«{say('pair', lang)}»"
        assert quoted in where, (lang, where)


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


def test_the_first_start_asks_only_when_unpaired_and_not_dismissed(monkeypatch):
    from daemon.tray import controller
    for pairing, expected in ((_FakePairing(), True), (_FakePairing(paired=True), False),
                              (_FakePairing(available=False), False), (_FakePairing(dismissed=True), False)):
        c, _, _ = _controller(pairing)
        started = []
        monkeypatch.setattr(controller.threading, "Thread", lambda target, **k: type("T", (), {
            "start": lambda self: started.append(target)})())
        assert c.ask_to_pair_on_first_run() is expected
        assert len(started) == (1 if expected else 0)


def test_a_cancelled_first_run_prompt_is_not_asked_again_but_the_item_still_asks():
    pairing = _FakePairing()
    c, _, asked = _controller(pairing, typed="")
    c._first_run_pair()
    assert pairing.was_dismissed and len(asked) == 1, "a cancel at first run is remembered"
    assert c.ask_to_pair_on_first_run() is False
    c.act("pair")
    assert len(asked) == 2 and pairing.was_dismissed, "the tray item always asks"


def test_the_dismissed_flag_lives_in_the_daemons_state_dir():
    from daemon.tray.controller import _Pairing
    p = _Pairing()
    assert not p.dismissed()
    p.dismiss()
    assert p.dismissed()
    p._flag().unlink()


def test_every_pair_prompt_builds_a_windows_command_that_holds(monkeypatch):
    """PowerShell takes ‘ ’ as quote delimiters too: a typographic apostrophe in a prompt closed the string early and
    the dialog never opened, in silence."""
    from daemon import picker
    from daemon.tray import words
    monkeypatch.setattr(picker.sys, "platform", "win32")
    for lang in words.shipped():
        cmd = picker._ask_command(words.say("pair_prompt", lang), words.say("pair_ok_button", lang),
                                  words.say("pair_cancel_button", lang))
        call = cmd[-1].split("InputBox(", 1)[1]
        assert sum(call.count(q) for q in "'\u2018\u2019\u201a\u201b") == 6, (lang, call)
    assert picker._clean("agent\u2019s \u201cpage\u201d") == "agents page"


def test_the_dialog_text_cannot_close_its_string(monkeypatch):
    from daemon import picker
    for platform in ("darwin", "win32"):
        monkeypatch.setattr(picker.sys, "platform", platform)
        cmd = picker._ask_command('code"); do shell script "x', "Connect\u2019", "Cancel\\")
        body = cmd[-1]
        assert 'do shell script "x' not in body and "Connect\u2019" not in body and "Cancel\\" not in body, body


def test_the_terminal_has_a_pair_command(monkeypatch):
    from daemon import cli
    from daemon.relay import pair as pairing
    seen = []
    monkeypatch.setattr(pairing, "pair", lambda code, url="": seen.append((code, url)) or {"account_hint": ""})
    assert cli.main(["zaelar-daemon", "pair", "ABCD-EFGH"]) == 0
    assert seen == [("ABCD-EFGH", "")]


def test_every_pack_has_every_word():
    from daemon.tray import words
    assert words.shipped()[0] == "en" and "es" in words.shipped()
    for code in words.shipped():
        assert set(words.pack(code)) == set(words.pack("en")), code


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
